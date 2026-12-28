"""
Battle log scraping module, from VGC-Bench.

Scrapes battle replay logs from Pokemon Showdown's replay database into
<logs>/<format>/<n>.parquet, one file per batch of about --read_increment replays (a rerun
continues after the last batch, #211; everything uploaded since the last crawl is one batch) and, with --out, writes each finished format as <out>/<format>.parquet, the source
files of parser/runner.py (#206).

By default only the replays VGC-Bench can learn from are kept: both teams declared (open team
sheets), no Zoroark. --all-replays keeps every replay: the population of our metrics.
"""

import argparse
import os
import re
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import requests

from python.analytics.regulation_registry import REGISTRY
from python.crawl_data.pokeapi_crawl import fetch_json

FORMATS = REGISTRY.crawl_formats()   # python/analytics/regulations.json (#203)
SCHEMA = pa.schema({"id": pa.string(), "log": pa.string(), "uploadtime": pa.int64(), "formatid": pa.string()})
SESSION = requests.Session()         # keeps connections open: about twice the replays per second
RETRIES = 8                          # waits up to about 4 minutes: a crawl of days meets short outages

def to_id_str(name):
    return re.sub(r"[^a-z0-9]",
        "",
        name.lower()
)


def batch_files(logs_dir: Path, battle_format: str) -> list[Path]:
    """The batches of one format crawled so far, in crawl order."""
    return sorted((logs_dir / battle_format).glob("*.parquet"))


def known_replays(logs_dir: Path, battle_format: str) -> dict[str, int]:
    """Replay id -> upload time of every replay crawled so far."""
    known = {}
    for path in batch_files(logs_dir, battle_format):
        t = pq.read_table(path, columns=["id", "uploadtime"])
        known.update(zip(t["id"].to_pylist(), t["uploadtime"].to_pylist()))
    return known


def scrape_logs(
    num_workers: int, increment: int, battle_format: str,
    logs_dir: Path = Path("battle_logs"), all_replays: bool = False,
) -> bool:
    """
    Scrape battle logs from Pokemon Showdown replay database.

    Fetches new battle logs for a given format, filters them based on
    completeness criteria, and saves them as one new batch file. A batch is
    written whole or not at all: part of one would leave a gap that a rerun,
    which looks before the oldest and after the newest replay, never fills.

    Args:
        num_workers: Number of parallel download threads (0 for sequential).
        increment: Number of battles to search through when finding logs.
        battle_format: Pokemon Showdown format string to scrape.
        logs_dir: Folder of the batch files.
        all_replays: Keep every replay instead of those is_training_log accepts.

    Returns:
        True if no new logs were found (scraping complete), False otherwise.
    """
    known = known_replays(logs_dir, battle_format)
    oldest = min(known.values(), default=2_000_000_000)
    newest = max(known.values(), default=None)
    battle_idents = get_battle_idents(increment, battle_format, oldest, newest)
    battle_idents = [ident for ident in battle_idents if ident not in known]
    if num_workers == 0:
        log_jsons = [get_log_json(ident) for ident in battle_idents]
    else:
        with ThreadPoolExecutor(max_workers=num_workers) as executor:
            log_jsons = list(executor.map(get_log_json, battle_idents))
    rows = [
        {"id": lj["id"], "log": lj["log"], "uploadtime": int(lj["uploadtime"]), "formatid": battle_format}
        for lj in log_jsons
        if lj is not None and (all_replays or is_training_log(lj["log"]))
    ]
    print(f"{battle_format}:", len(known) + len(rows), flush=True)
    if rows:
        path = logs_dir / battle_format / f"{len(batch_files(logs_dir, battle_format)) + 1:05d}.parquet"
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        pq.write_table(pa.Table.from_pylist(rows, schema=SCHEMA), tmp, row_group_size=1000)
        os.replace(tmp, path)
    return not rows


def is_training_log(log: str) -> bool:
    """VGC-Bench's selection: a started battle whose two teams of six are declared and can be told apart."""
    preview = log.split("\n|\n")[0]
    return (
        log.count("|poke|p1|") == 6
        and log.count("|poke|p2|") == 6
        and "|turn|1" in log
        and "|showteam|" in preview
        and can_distinguish_team_members(preview, "p1")
        and can_distinguish_team_members(preview, "p2")
        and "Zoroark" not in log
        and "Zorua" not in log
    )


def crawled_tables(logs_dir: Path, battle_format: str) -> Iterator[pa.Table]:
    """The replays of one format crawled so far, a row group at a time."""
    for path in batch_files(logs_dir, battle_format):
        with pq.ParquetFile(path) as file:
            for i in range(file.num_row_groups):
                yield file.read_row_group(i)


def write_source_file(logs_dir: Path, battle_format: str, out: Path) -> Path:
    """Write the replays of one format as a source file of the parser; complete or not there at all."""
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{battle_format}.parquet"
    tmp = path.with_suffix(".tmp")
    with pq.ParquetWriter(tmp, SCHEMA) as writer:
        for table in crawled_tables(logs_dir, battle_format):
            writer.write_table(table)
    os.replace(tmp, path)
    return path


def can_distinguish_team_members(log: str, player_role: str) -> bool:
    """
    Check if all Pokemon on a team can be uniquely identified.

    Verifies that the teampreview Pokemon names match exactly one entry
    in the showteam data, which is necessary for accurate log parsing.

    Args:
        log: The battle log string.
        player_role: Player role to check ("p1" or "p2").

    Returns:
        True if all Pokemon can be uniquely distinguished.
    """
    from poke_env.battle import Pokemon     # only this selection needs poke-env

    teampreview_mons = [
        Pokemon(9, details=dets)
        for dets in re.findall(r"\|poke\|" + player_role + r"\|([^,|]+)", log)
    ]
    showteam = [
        line for line in log.split("\n") if line.startswith(f"|showteam|{player_role}|")
    ][0]
    showteam_names = [
        mon.split("|")[0] for mon in "|".join(showteam.split("|")[3:]).split("]")
    ]
    for mon in teampreview_mons:
        matches = [
            name
            for name in showteam_names
            if mon.base_species == to_id_str(name)
            or mon.base_species in [to_id_str(substr) for substr in name.split("-")]
        ]
        if len(matches) != 1:
            return False
    return True


def get_battle_idents(
    num_battles: int, battle_format: str, oldest: int, newest: int | None
) -> set[str]:
    """
    Collect battle identifiers from Pokemon Showdown's replay search.

    Queries the replay search API to find battle IDs, searching both
    forward (newer than last seen) and backward (older than oldest seen).

    Args:
        num_battles: Target number of battle identifiers to collect.
        battle_format: Pokemon Showdown format string.
        oldest: Unix timestamp of the oldest known log.
        newest: Unix timestamp of the newest known log (None if no logs yet).

    Returns:
        Set of battle identifier strings.
    """
    battle_idents = set()
    # Collecting games that happened after we first started collecting
    if newest is not None:
        oldest_ = 2_000_000_000
        while oldest_ >= newest:
            before = oldest_
            battle_idents, oldest_ = update_battle_idents(
                battle_idents, battle_format, oldest_
            )
            if oldest_ == before:
                break
    # Collecting games that are older than anything we've seen yet
    while len(battle_idents) < num_battles:
        o = oldest
        battle_idents, oldest = update_battle_idents(
            battle_idents, battle_format, oldest
        )
        if oldest == o:
            break
    return battle_idents


def update_battle_idents(
    battle_idents: set[str], battle_format: str, oldest: int
) -> tuple[set[str], int]:
    """
    Fetch a page of battle identifiers from the replay search API.

    Args:
        battle_idents: Existing set of battle identifiers to update.
        battle_format: Pokemon Showdown format string.
        oldest: Timestamp to search before.

    Returns:
        Tuple of (updated battle_idents set, new oldest timestamp).
    """
    site = "https://replay.pokemonshowdown.com"
    new_battle_jsons = fetch_json(
        SESSION, f"{site}/search.json?format={battle_format}&before={oldest + 1}", RETRIES
    )
    if not new_battle_jsons:
        return battle_idents, oldest
    oldest = new_battle_jsons[-1]["uploadtime"]
    battle_idents |= {
        bj["id"] for bj in new_battle_jsons if bj["id"].startswith(battle_format)
    }
    return battle_idents, oldest


def get_log_json(ident: str) -> dict[str, Any] | None:
    """
    Fetch the full battle log JSON for a given battle identifier.

    Args:
        ident: Battle identifier string.

    Returns:
        Dictionary containing log data, or None if the replay no longer exists.
        Any other failure is raised after retries: a replay skipped here would never be fetched again.
    """
    site = "https://replay.pokemonshowdown.com"
    try:
        return fetch_json(SESSION, f"{site}/{ident}.json", RETRIES)
    except requests.HTTPError as e:
        if e.response is not None and e.response.status_code == 404:
            return None
        raise


def get_rating(log: str, role: str) -> int | None:
    """
    Extract a player's rating from a battle log.

    Args:
        log: The battle log string.
        role: Player role ("p1" or "p2").

    Returns:
        Player's rating as an integer, or None if not available.
    """
    start_index = log.find(f"|player|{role}|")
    if start_index < 0:
        return None
    split_str = log[start_index : log.index("\n", start_index)].split("|")
    if len(split_str) > 5:
        rating_str = split_str[5]
        rating = int(rating_str) if rating_str else None
        return rating


def print_stats(logs_dir: Path, battle_format: str) -> None:
    """Number of replays, the newest one's date and the players per rating range."""
    total, newest, ratings = 0, 0, Counter()
    for table in crawled_tables(logs_dir, battle_format):
        total += table.num_rows
        newest = max(newest, *table["uploadtime"].to_pylist())
        for log in table["log"].to_pylist():
            for role in ("p1", "p2"):
                ratings[min((get_rating(log, role) or 0) // 100, 18)] += 1
    print(f"\n{battle_format} stats:")
    print(f"most recent log date = {datetime.fromtimestamp(newest, tz=timezone.utc):%m/%d/%Y %H:%M:%S} GMT")
    print(f"total logs = {total}")
    print("# of players w/ rating...")
    print(f"    unrated:   {sum(n for r, n in ratings.items() if r < 10)}")
    for r in range(10, 18):
        print(f"    {r}00-{r}99: {ratings[r]}")
    print(f"    1800+:     {ratings[18]}\n", flush=True)


def main(argv=None) -> None:
    """Scrape every requested format and print its rating distribution."""
    parser = argparse.ArgumentParser(description="Scrape replay logs from Pokemon Showdown")
    parser.add_argument("--formats", nargs="+", choices=FORMATS, default=FORMATS, metavar="FORMAT",
                        help="replay formats (default: those of every active regulation)")
    parser.add_argument("--all-replays", action="store_true",
                        help="keep every replay, not only open-team-sheet battles without Zoroark")
    parser.add_argument("--logs", type=Path, default=Path("battle_logs"), help="folder of the crawled batches")
    parser.add_argument("--out", type=Path,
                        help="also write <format>.parquet here for parser/runner.py (data/vgc_data)")
    parser.add_argument("--num_workers", type=int, default=1, help="number of parallel log scrapers")
    parser.add_argument(
        "--read_increment",
        type=int,
        default=4000,
        help=(
            "number of logs to read through when filtering through logs (if too low,"
            " scraper may prematurely think there are no more logs to scrape)"
        ),
    )
    args = parser.parse_args(argv)

    for fmt in args.formats:
        done = False
        while not done:
            done = scrape_logs(args.num_workers, args.read_increment, fmt, logs_dir=args.logs,
                               all_replays=args.all_replays)
        if not batch_files(args.logs, fmt):
            raise SystemExit(f"{fmt}: no replays kept")
        if args.out:
            print(f"{fmt}: wrote {write_source_file(args.logs, fmt, args.out)}")
        print_stats(args.logs, fmt)


if __name__ == "__main__":
    main()
