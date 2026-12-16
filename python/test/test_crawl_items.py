"""#147: PokéAPI item crawl (python.crawl_data.data_item). Fake fetches: no network, no MySQL."""
import importlib
import sys

import pandas as pd
import requests

from python.crawl_data.data_item import crawl_items, extract_item

# Trimmed /item payloads.
LEFTOVERS = {"id": 211, "name": "leftovers", "category": {"name": "held-items", "url": "x"},
             "effect_entries": [{"short_effect": "Heals 1/16.", "language": {"name": "en"}}]}
FROSLASSITE = {"id": 2240, "name": "froslassite", "category": {"name": "mega-stones", "url": "x"}, "effect_entries": []}


def test_an_item_row_has_its_id_name_category_and_english_effect():
    assert extract_item(LEFTOVERS) == [{"item_id": 211, "item_name": "leftovers", "category": "held-items",
                                        "effect": "Heals 1/16."}]
    assert extract_item(FROSLASSITE)[0]["effect"] is None


def test_only_items_missing_from_an_older_csv_are_fetched_and_its_rows_are_kept(tmp_path):
    """The old crawler stopped at id 2176 and wrote no progress file."""
    out = tmp_path / "item_raw.csv"
    pd.DataFrame([(211, "leftovers", "held-items", "old text")],
                 columns=["item_id", "item_name", "category", "effect"]).to_csv(out, index=False)
    calls = []

    def fetch(iid):
        calls.append(iid)
        return {2240: FROSLASSITE}[iid]
    counts = crawl_items([211, 2240], fetch, out, tmp_path / "f.csv", tmp_path / "p.csv", delay=0)
    assert calls == [2240] and counts["already_done"] == 1
    df = pd.read_csv(out)
    assert df["item_name"].tolist() == ["leftovers", "froslassite"] and df["effect"].iloc[0] == "old text"


def test_importing_the_item_crawler_fetches_and_writes_nothing(monkeypatch, tmp_path):
    def no_network(*a, **k):
        raise AssertionError("network used on import")
    monkeypatch.setattr(requests.Session, "request", no_network)
    monkeypatch.setattr(requests, "get", no_network)
    monkeypatch.chdir(tmp_path)
    sys.modules.pop("python.database.db_connection", None)
    importlib.reload(importlib.import_module("python.crawl_data.data_item"))
    assert list(tmp_path.iterdir()) == [] and "python.database.db_connection" not in sys.modules
