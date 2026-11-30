"""JSON façade of the hybrid scorer for the web team page (#56, ADR-014): the same scorer the evaluator runs.

The page loads one exported dataset (recommendation/<regulation>__<band>.json, python.analytics.export_web) with
load_dataset_json, then calls recommend_json on every team change. No pandas, no I/O: it runs in Pyodide.
"""
from __future__ import annotations

import json
from dataclasses import asdict

from python.recommendation.scorer import SWAP_THRESHOLD, ComponentTables, recommend, suggest_swaps, unscored_members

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


def _request(r: dict):
    """(tables, weights, team) of a request on a loaded dataset."""
    key = (r["regulation"], r["rating_band"])
    if key not in _loaded:
        raise KeyError(f"dataset {key[0]} / {key[1]} not loaded")
    tables, weights = _loaded[key]
    return tables, weights, [(int(s), None if p is None else int(p)) for s, p in r["team"]]


def recommend_json(request: str) -> str:
    """{regulation, rating_band, team: [[species_id, poke_id | null]], k} -> {candidates: [...]}, each candidate with
    its score, per-component contributions and usage / lift / matchup with n (python.recommendation.scorer)."""
    r = json.loads(request)
    key = (r["regulation"], r["rating_band"])
    tables, weights, team = _request(r)
    cands = recommend(team, key[0], key[1], r.get("k"), tables=tables, weights=weights)
    return json.dumps({"candidates": [asdict(c) for c in cands]}, allow_nan=False)


def suggest_swaps_json(request: str) -> str:
    """{regulation, rating_band, team, threshold?} -> {threshold, swaps: [{member_out, candidate_in, gain}], unscored}
    (#57): suggest_swaps with the scorer's SWAP_THRESHOLD unless one is given; unscored = members never swapped out
    because they have no score in the cell."""
    r = json.loads(request)
    tables, weights, team = _request(r)
    threshold = float(r.get("threshold", SWAP_THRESHOLD))
    swaps = suggest_swaps(team, r["regulation"], r["rating_band"], threshold, tables=tables, weights=weights)
    unscored = unscored_members(team, r["regulation"], r["rating_band"], tables=tables)
    return json.dumps({"threshold": threshold, "swaps": [asdict(s) for s in swaps], "unscored": [list(m) for m in unscored]},
                      allow_nan=False)
