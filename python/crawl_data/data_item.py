"""Crawl PokéAPI items -> data/raw/item_raw.csv (item_id, item_name, category, effect = English short effect).

    python -m python.crawl_data.data_item                       # every id listed by /item not yet in the CSV
    python -m python.crawl_data.data_item --ids 2232 2233       # small test range (add --to-mysql to load MySQL)

Ids come from the /item list, so items added to PokéAPI later (the Champions Mega Stones, #147) are crawled too; rows
already in the CSV are kept as they are. An item with no English effect keeps its row with an empty effect.
Resumable, retried with backoff, rate-limited; failures in item_raw_failures.csv, crawled ids in
item_raw_progress.csv: see python/crawl_data/pokeapi_crawl.py. Nothing runs on import; with --to-mysql the MySQL
table item is rebuilt from the full CSV (if_exists="replace").
"""
from __future__ import annotations

import argparse
import logging
from pathlib import Path
from typing import Callable, Iterable

import pandas as pd
import requests

from python.crawl_data.pokeapi_crawl import API_URL, crawl_rows, fetch_json, list_ids

ITEM_URL = f"{API_URL}item/"
COLUMNS = ["item_id", "item_name", "category", "effect"]


def extract_item(data: dict) -> list[dict]:
    """The row of one /item response; effect is None when there is no English short effect."""
    effect = next((e.get("short_effect") for e in data.get("effect_entries") or []
                   if e["language"]["name"] == "en"), None)
    return [{"item_id": int(data["id"]), "item_name": str(data["name"]),
             "category": (data.get("category") or {}).get("name"), "effect": effect}]


def crawl_items(ids: Iterable[int], fetch: Callable[[int], dict], out_csv: Path, failures_csv: Path,
                progress_csv: Path, delay: float = 0.2) -> dict[str, int]:
    """Fetch every item id not yet crawled, appending its row; returns counts of this run."""
    return crawl_rows(ids, fetch, extract_item, COLUMNS, out_csv, failures_csv, progress_csv, delay,
                      id_column="item_id")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ids", type=int, nargs="+", help="crawl only these /item ids (default: all)")
    ap.add_argument("--out", type=Path, default=Path("data/raw/item_raw.csv"))
    ap.add_argument("--delay", type=float, default=0.2, help="seconds between requests")
    ap.add_argument("--retries", type=int, default=4, help="retries of a 429 / 5xx / timeout, with backoff")
    ap.add_argument("--to-mysql", action="store_true", help="rebuild the MySQL table item from the CSV")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    out = args.out
    failures, progress = (out.with_name(f"{out.stem}_{s}.csv") for s in ("failures", "progress"))

    session = requests.Session()
    ids = args.ids or list_ids(session, ITEM_URL, args.retries)
    counts = crawl_items(ids, lambda iid: fetch_json(session, f"{ITEM_URL}{iid}/", retries=args.retries),
                         out, failures, progress, args.delay)
    df = pd.read_csv(out)
    print(f"this run: {counts}")
    print(f"{out}: {len(df)} items (ids {df['item_id'].min()}..{df['item_id'].max()}), "
          f"{(df['category'] == 'mega-stones').sum()} Mega Stones; failures this run: {counts['failed']} -> {failures}")
    if args.to_mysql:
        from python.database.db_connection import engine
        df.to_sql(name="item", con=engine, if_exists="replace", index=False)
        print(f"MySQL item replaced: {len(df)} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
