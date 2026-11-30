"""Recommendation façade (#56): the JSON entry points the web page calls through Pyodide, on an exported dataset."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from python.recommendation import recommend_facade as facade
from python.recommendation.scorer import SWAP_THRESHOLD, ComponentTables, recommend, suggest_swaps

REPO_ROOT = Path(__file__).resolve().parents[2]
REG = "gen9vgc2024regg"
W = {"usage": 1.0, "lift": 2.0, "matchup": 10.0}

# An exported dataset (export_web.recommendation_payload): members with >= 100 appearances, top species totals as meta.
DATASET = {
    "regulation": REG, "rating_band": "all", "version_group": "scarlet-violet", "player_battles": 1000, "min_n": 100,
    "top_meta": 20, "weights": W, "species": {"S1": 1, "S2": 2, "S3": 3, "S4": 4, "S5": 5},
    "usage": {"species_id": [1, 2, 4, 5], "poke_id": [1, 2, 4, None],
              "label": ["S1", "S2", "S4", "S5 (form unknown)"], "appearances": [600, 500, 300, 200]},
    "meta": {"species_id": [1, 2, 4, 5, 3], "appearances": [600, 500, 300, 200, 150]},
    "lift": {"species_a_id": [1], "species_b_id": [4], "teams_both": [200], "lift": [1.5]},
    "matchup": {"species_a_id": [4, 4], "species_b_id": [1, 2], "battles": [300, 150],
                "win_rate_vs_expected": [0.02, -0.01]},
}


def _tables():
    """The same dataset indexed directly by the scorer."""
    u, m = DATASET["usage"], DATASET["meta"]
    const = lambda n: {"regulation": [REG] * n, "rating_band": ["all"] * n}
    return ComponentTables(
        usage={**const(len(u["species_id"])), **u, "player_battles": [1000] * len(u["species_id"])},
        lift={**const(1), **DATASET["lift"]}, matchup={**const(2), **DATASET["matchup"]},
        meta={**const(len(m["species_id"])), **m})


def _python_side(team):
    return recommend(team, REG, "all", k=None, tables=_tables(), weights=W)


def test_recommend_json_returns_the_scorers_candidates_with_components_and_n():
    assert json.loads(facade.load_dataset_json(json.dumps(DATASET))) == \
        {"regulation": REG, "rating_band": "all", "candidates": 4}
    out = json.loads(facade.recommend_json(json.dumps({"regulation": REG, "rating_band": "all", "team": [[1, 1]], "k": None})))
    expected = _python_side([(1, 1)])
    assert [(c["species_id"], c["poke_id"]) for c in out["candidates"]] == [(c.species_id, c.poke_id) for c in expected]
    s4 = next(c for c in out["candidates"] if c["species_id"] == 4)
    e4 = next(c for c in expected if c.species_id == 4)
    assert s4["score"] == pytest.approx(e4.score) and s4["contributions"] == pytest.approx(e4.contributions)
    assert s4["usage"] == {"share": 0.3, "appearances": 300, "n": 1000}
    assert s4["lift"]["pairs"] == [{"species_id": 1, "lift": 1.5, "n": 200}]
    assert s4["matchup"]["missing"] == [5, 3] and s4["matchup"]["pairs"][0]["n"] == 300
    assert s4["score"] == pytest.approx(sum(s4["contributions"].values()))


def test_the_species_clause_and_k_apply_through_the_facade():
    facade.load_dataset_json(json.dumps(DATASET))
    out = json.loads(facade.recommend_json(json.dumps({"regulation": REG, "rating_band": "all", "team": [[2, 2], [4, None]], "k": 1})))
    assert [c["species_id"] for c in out["candidates"]] == [1]


def test_a_dataset_that_was_not_loaded_is_refused():
    with pytest.raises(KeyError, match="not loaded"):
        facade.recommend_json(json.dumps({"regulation": "gen9vgc2099regz", "rating_band": "all", "team": [], "k": 10}))


def test_the_facade_imports_no_pandas():
    code = ("import sys, json; sys.path.insert(0, sys.argv[1]); import python.recommendation.recommend_facade; "
            "print(json.dumps(sorted(m for m in ('pandas', 'numpy', 'pyarrow', 'sqlalchemy') if m in sys.modules)))")
    proc = subprocess.run([sys.executable, "-c", code, str(REPO_ROOT)], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout.strip().splitlines()[-1]) == []


def test_suggest_swaps_json_returns_the_scorers_swaps_and_the_unscored_members():
    facade.load_dataset_json(json.dumps(DATASET))
    # S5 (usage 0.2) out for S4 (0.3 + lift with S1 + matchup); S3 (no usage row) cannot be scored.
    team = [[1, 1], [5, None], [3, 3]]
    out = json.loads(facade.suggest_swaps_json(json.dumps({"regulation": REG, "rating_band": "all", "team": team,
                                                            "threshold": 0.0})))
    assert out["threshold"] == 0.0 and out["unscored"] == [[3, 3]]
    expected = suggest_swaps([tuple(m) for m in team], REG, "all", 0.0, tables=_tables(), weights=W)
    assert [(s["member_out"]["species_id"], s["candidate_in"]["species_id"]) for s in out["swaps"]] == \
        [(s.member_out.species_id, s.candidate_in.species_id) for s in expected]
    assert [(s["member_out"]["species_id"], s["candidate_in"]["species_id"]) for s in out["swaps"]] == [(5, 4)]
    assert out["swaps"][0]["member_out"]["usage"]["n"] == 1000


def test_suggest_swaps_json_defaults_to_the_scorers_threshold():
    facade.load_dataset_json(json.dumps(DATASET))
    out = json.loads(facade.suggest_swaps_json(json.dumps({"regulation": REG, "rating_band": "all", "team": [[1, 1]]})))
    assert out["threshold"] == SWAP_THRESHOLD and out["swaps"] == []
