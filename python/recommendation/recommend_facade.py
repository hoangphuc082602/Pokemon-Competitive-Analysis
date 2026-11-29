"""JSON façade of the hybrid scorer for the web team page (#56, ADR-014): the same scorer the evaluator runs.

The page loads one exported dataset (recommendation/<regulation>__<band>.json, python.analytics.export_web) with
load_dataset_json, then calls recommend_json on every team change. No pandas, no I/O: it runs in Pyodide.
"""
from __future__ import annotations

import json
from dataclasses import asdict

from python.recommendation.scorer import ComponentTables, recommend

_loaded: dict = {}          # (regulation, band) -> (ComponentTables, weights)


def _with_cell(table: dict, regulation: str, band: str, **extra) -> dict:
    n = len(next(iter(table.values()), []))
    return {"regulation": [regulation] * n, "rating_band": [band] * n, **table, **{k: [v] * n for k, v in extra.items()}}


def load_dataset_json(payload: str) -> str:
    """Index one exported dataset; returns {regulation, rating_band, candidates}."""
    d = json.loads(payload)
    reg, band = d["regulation"], d["rating_band"]
    tables = ComponentTables(
        usage=_with_cell(d["usage"], reg, band, player_battles=d["player_battles"]),
        lift=_with_cell(d["lift"], reg, band), matchup=_with_cell(d["matchup"], reg, band),
        meta=_with_cell(d["meta"], reg, band), top_meta=d["top_meta"])
    _loaded[(reg, band)] = (tables, d["weights"])
    cell = tables.cells.get((reg, band))
    return json.dumps({"regulation": reg, "rating_band": band, "candidates": len(cell.candidates) if cell else 0})


def recommend_json(request: str) -> str:
    """{regulation, rating_band, team: [[species_id, poke_id | null]], k} -> {candidates: [...]}, each candidate with
    its score, per-component contributions and usage / lift / matchup with n (python.recommendation.scorer)."""
    r = json.loads(request)
    key = (r["regulation"], r["rating_band"])
    if key not in _loaded:
        raise KeyError(f"dataset {key[0]} / {key[1]} not loaded")
    tables, weights = _loaded[key]
    team = [(int(s), None if p is None else int(p)) for s, p in r["team"]]
    cands = recommend(team, key[0], key[1], r.get("k"), tables=tables, weights=weights)
    return json.dumps({"candidates": [asdict(c) for c in cands]}, allow_nan=False)
