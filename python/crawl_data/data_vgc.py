"""
Battle log scraping module, from VGC-Bench.

Scrapes battle replay logs from Pokemon Showdown's replay database into
<logs>/logs_<format>.json (a rerun continues from it) and, with --out, writes each finished
format as <out>/<format>.parquet, the source files of parser/runner.py (#206).

By default only the replays VGC-Bench can learn from are kept: both teams declared (open team
sheets), no Zoroark. --all-replays keeps every replay: the population of our metrics.
"""

import argparse
import json
import os
import re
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

def to_id_str(name):
    return re.sub(r"[^a-z0-9]",
        "",
        name.lower()
)


def scrape_logs(
    num_workers: int, increment: int, battle_format: str, max_logs: int | None = None,
    logs_dir: Path = Path("battle_logs"), all_replays: bool = False,
) -> bool:
    """
    Scrape battle logs from Pokemon Showdown replay database.

    Fetches new battle logs for a given format, filters them based on
    completeness criteria, and saves them to a JSON file.

    Args:
        num_workers: Number of parallel download threads (0 for sequential).
        increment: Number of battles to search through when finding logs.
        battle_format: Pokemon Showdown format string to scrape.
        max_logs: If set, stop after collecting this many total valid logs.
        logs_dir: Folder of the JSON files.
        all_replays: Keep every replay instead of those is_training_log accepts.

    Returns:
        True if no new logs were found (scraping complete), False otherwise.
    """
    logs_path = logs_dir / f"logs_{battle_format}.json"
    if logs_path.exists():
        with logs_path.open("r") as f:
            old_logs = json.load(f)
    else:
        old_logs = {}
    log_times = [
        int(time) for f, (time, _) in old_logs.items() if f.startswith(battle_format)
    ]
    oldest = min(log_times) if log_times else 2_000_000_000
    newest = max(log_times) if log_times else None
    battle_idents = get_battle_idents(increment, battle_format, oldest, newest)
    battle_idents = [ident for ident in battle_idents if ident not in old_logs.keys()]
    if num_workers == 0:
        log_jsons = [get_log_json(ident) for ident in battle_idents]
    else:
        with ThreadPoolExecutor(max_workers=num_workers) as executor:
            log_jsons = list(executor.map(get_log_json, battle_idents))
    new_logs = {
        lj["id"]: (lj["uploadtime"], lj["log"])
        for lj in log_jsons
        if lj is not None and (all_replays or is_training_log(lj["log"]))
    }
    logs = {**old_logs, **new_logs}
    if max_logs is not None:
        logs = dict(list(logs.items())[:max_logs])
    print(f"{battle_format}:", len(logs))
    logs_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = logs_path.with_suffix(".tmp")      # an interrupted write must not lose the replays already there
    with tmp.open("w") as f:
        json.dump(logs, f)
    os.replace(tmp, logs_path)
    return len(logs) == len(old_logs)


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


def write_source_file(logs: dict[str, tuple[int, str]], battle_format: str, out: Path) -> Path:
    """Write the replays of one format as a source file of the parser; complete or not there at all."""
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{battle_format}.parquet"
    tmp = path.with_suffix(".tmp")
    rows = list(logs.items())
    schema = pa.schema({"id": pa.string(), "log": pa.string(), "uploadtime": pa.int64(), "formatid": pa.string()})
    with pq.ParquetWriter(tmp, schema) as writer:
        for i in range(0, len(rows), 1000):
            writer.write_table(pa.Table.from_pylist(
                [{"id": ident, "log": log, "uploadtime": int(time), "formatid": battle_format}
                 for ident, (time, log) in rows[i:i + 1000]], schema=schema))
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
        requests, f"{site}/search.json?format={battle_format}&before={oldest + 1}"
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
        return fetch_json(requests, f"{site}/{ident}.json")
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


def main(argv=None) -> None:
    """Scrape every requested format and print its rating distribution."""
    parser = argparse.ArgumentParser(description="Scrape replay logs from Pokemon Showdown")
    parser.add_argument("--formats", nargs="+", choices=FORMATS, default=FORMATS, metavar="FORMAT",
                        help="replay formats (default: those of every active regulation)")
    parser.add_argument("--all-replays", action="store_true",
                        help="keep every replay, not only open-team-sheet battles without Zoroark")
    parser.add_argument("--logs", type=Path, default=Path("battle_logs"), help="folder of the JSON files")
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
        with (args.logs / f"logs_{fmt}.json").open() as file:
            log_dict = json.load(file)
            logs = [log for _, log in log_dict.values()]
        if not logs:
            raise SystemExit(f"{fmt}: no replays kept")
        if args.out:
            print(f"{fmt}: wrote {write_source_file(log_dict, fmt, args.out)}")

        def players_in_range(logs, low, high):
            return len(
                [log for log in logs if low <= (get_rating(log, "p1") or 0) <= high]
            ) + len(
                [log for log in logs if low <= (get_rating(log, "p2") or 0) <= high]
            )

        max_date_epoch = max([t for t, _ in log_dict.values()])
        dt = datetime.fromtimestamp(max_date_epoch, tz=timezone.utc)
        timestr = dt.strftime("%m/%d/%Y %H:%M:%S")
        p1_unrated = len([log for log in logs if (get_rating(log, "p1") or 0) < 1000])
        p2_unrated = len([log for log in logs if (get_rating(log, "p2") or 0) < 1000])
        print(
            f"""
{fmt} stats:
most recent log date = {timestr} GMT
total logs = {len(logs)}
# of players w/ rating...
    unrated:   {p1_unrated + p2_unrated}
    1000-1099: {players_in_range(logs, 1000, 1099)}
    1100-1199: {players_in_range(logs, 1100, 1199)}
    1200-1299: {players_in_range(logs, 1200, 1299)}
    1300-1399: {players_in_range(logs, 1300, 1399)}
    1400-1499: {players_in_range(logs, 1400, 1499)}
    1500-1599: {players_in_range(logs, 1500, 1599)}
    1600-1699: {players_in_range(logs, 1600, 1699)}
    1700-1799: {players_in_range(logs, 1700, 1799)}
    1800+:     {players_in_range(logs, 1800, 3000)}
""",
            flush=True,
        )


if __name__ == "__main__":
    main()
