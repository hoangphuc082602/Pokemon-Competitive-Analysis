"""Duo counter evaluator (#69 step 4b): train tables, queries, grid ranks, tuning."""
import random

import numpy as np
import pandas as pd
import pytest

from python.recommendation.duo_evaluation import (Cell, Scoring, build_queries, candidates_of, duo_rows, query_ranks,
                                                  top_duos, tune, weight_grid)
from python.recommendation.duo_scorer import rank_counters
from python.recommendation.evaluation import _rank

REG = "gen9vgc2025regi"
A, B, C, D, E = (1, 1), (2, None), (3, 30), (4, 4), (5, 5)


def _matchup(rows):
    """rows: (band, candidate, duo_a, duo_b, battles, dev, duo_battles)."""
    return pd.DataFrame([{"regulation": REG, "rating_band": band, "species_id": c[0], "poke_id": c[1],
                          "duo_a_id": a[0], "duo_a_poke_id": a[1], "duo_b_id": b[0], "duo_b_poke_id": b[1],
                          "battles": n, "win_rate_vs_expected": dev, "duo_battles": dn}
                         for band, c, a, b, n, dev, dn in rows]).astype({"poke_id": "Int64", "duo_a_poke_id": "Int64",
                                                                          "duo_b_poke_id": "Int64"})


def test_top_duos_are_the_most_frequent_of_the_band_with_n_at_least_100_and_skip_the_pooled_band():
    t = _matchup([("all", A, D, E, 150, 0.1, 900), ("all", B, D, E, 150, 0.1, 900),     # one duo, two candidates
                  ("all", A, C, D, 150, 0.1, 2000), ("all", A, B, D, 150, 0.1, 99),
                  ("1400_plus", A, D, E, 150, 0.1, 5000), ("1500_plus", A, D, E, 150, 0.1, 120)])
    top = top_duos(t, k=5)
    assert top[(REG, "all")] == [(C, D), (D, E)]
    assert top[(REG, "1500_plus")] == [(D, E)]
    assert (REG, "1400_plus") not in top
    assert top_duos(t, k=1)[(REG, "all")] == [(C, D)]


def test_duo_rows_index_the_candidates_of_each_band():
    rows = duo_rows(_matchup([("all", B, D, E, 150, 0.1, 900), ("1400_plus", B, D, E, 120, -0.2, 900)]))
    assert rows[(REG, D, E)] == {"all": {B: (150, 0.1)}, "1400_plus": {B: (120, -0.2)}}


def test_candidates_need_100_appearances_and_follow_usage():
    comp = pd.DataFrame({"regulation": REG, "rating_band": "all", "species_id": [1, 2, 3, 3], "poke_id": [1, None, 30, 30],
                         "appearances": [500, 900, 60, 60]}).astype({"poke_id": "Int64"})     # form 30 twice (form bases)
    assert candidates_of(comp)[(REG, "all")] == [B, A, C]
    assert candidates_of(comp, min_n=200)[(REG, "all")] == [B, A]


def test_grid_ranks_match_rank_counters_then_the_leave_one_out_rank():
    rng = random.Random(4)
    for _ in range(200):
        members = rng.sample([(s, p) for s in range(1, 9) for p in (None, s, 100 + s)], 10)
        rows = {b: {m: (rng.choice([100, 150, 400, 3000]), rng.choice([-0.1, 0.0, 0.03, 0.03, 0.1]))
                    for m in members if rng.random() < 0.3} for b in ("1500_plus", "1400_plus", "all")}
        types = {m: rng.choice([None, -0.5, 0.0, 0.0, 0.25, 0.5]) for m in members}
        band = rng.choice(["1500_plus", "1200_1399", "all"])
        context = tuple(rng.sample(members, 2))
        target = rng.choice(members + [(9, None), (members[0][0], None)])
        combos = weight_grid()
        cell = Cell(members, rows, types, band)
        got = cell.ranks(target, context, np.array([c["type"] for c in combos]), np.array([c["shrink_n"] for c in combos]))
        for j, w in enumerate(combos):
            want = _rank([c.member for c in rank_counters(members, rows, types, band, w)], target, context)
            assert (np.isnan(got[j]) and want is None) or got[j] == want, (target, context, w)


def _teams():
    return pd.DataFrame({"battle_id": ["b1", "b1", "b2", "b3"], "side": ["p1", "p2", "p1", "p1"],
                         "split": ["test", "test", "test", "validation"], "regulation": REG,
                         "rating_band": ["1500_plus", "1200_1399", "1200_1399", "1500_plus"],
                         "members": ["1:1 4:4 5:5", "2:- 3:30", "1:1 3:30", "1:1 2:-"]})


def _events():
    return pd.DataFrame({"battle_id": ["b1", "b1", "b2", "b3", "b1"], "side": ["p1", "p1", "p1", "p1", "p2"],   # b1 p2 lost
                         "c_species_id": [1, 4, 3, 1, 2], "c_poke_id": [1, 4, 30, 1, None],
                         "a_species_id": 4, "a_poke_id": 4, "b_species_id": 5, "b_poke_id": 5}).astype(
        {"c_poke_id": "Int64", "a_poke_id": "Int64", "b_poke_id": "Int64"})


def test_queries_are_winners_of_the_split_in_band_all_and_their_own_band_when_the_duo_is_top():
    teams = _teams()
    won = pd.Series([True, False, True, True], index=teams.index)
    top = {(REG, "all"): [(D, E)], (REG, "1500_plus"): [(D, E)]}          # not a top duo of 1200_1399
    q = build_queries(_events(), teams, won, top, "test")
    got = sorted((r.team, r.rating_band, r.t_sid) for r in q.itertuples())
    assert got == [(0, "1500_plus", 1), (0, "1500_plus", 4), (0, "all", 1), (0, "all", 4), (2, "all", 3)]
    assert set(build_queries(_events(), teams, won, top, "validation")["team"]) == {3}


class _Types:
    def __init__(self, values):
        self.values = values

    def of(self, reg, duo, candidates):
        return {m: self.values.get(m) for m in candidates}


def test_scorers_rank_the_target_after_removing_the_context_species():
    teams = _teams()
    won = pd.Series([True, False, True, True], index=teams.index)
    q = build_queries(_events(), teams, won, {(REG, "all"): [(D, E)]}, "test")
    q = q[(q["team"] == 2)]                                               # target 3:30, context 1:1
    scoring = Scoring({(REG, "all"): [A, B, C]}, {(REG, D, E): {"all": {C: (500, 0.1)}}}, _Types({A: 1.0, B: 0.5, C: -1.0}))
    r = query_ranks(q, scoring, ["duo", "type", "popularity", "hybrid"], {"type": 0.05, "shrink_n": 100.0},
                    hybrid=lambda context, reg, band: [A, B, C])
    assert dict(zip(r["scorer"], r["rank"])) == {"duo": 1.0, "type": 2.0, "popularity": 2.0, "hybrid": 2.0}


def test_tune_reads_validation_band_all_only_and_picks_the_best_weights():
    teams = pd.DataFrame({"battle_id": ["v1", "t1"], "side": "p1", "split": ["validation", "test"], "regulation": REG,
                          "rating_band": "1500_plus", "members": ["3:30", "1:1"]})
    events = pd.DataFrame({"battle_id": ["v1", "t1"], "side": "p1", "c_species_id": [3, 1], "c_poke_id": [30, 1],
                           "a_species_id": 4, "a_poke_id": 4, "b_species_id": 5, "b_poke_id": 5}).astype(
        {"c_poke_id": "Int64", "a_poke_id": "Int64", "b_poke_id": "Int64"})
    won = pd.Series([True, True])
    top = {(REG, "all"): [(D, E)], (REG, "1500_plus"): [(D, E)]}
    q = pd.concat([build_queries(events, teams, won, top, s) for s in ("validation", "test")], ignore_index=True)
    # C has a small positive deviation and a bad type value; A a large deviation: C ranks first only when w_type = 0
    scoring = Scoring({(REG, "all"): [A, C]}, {(REG, D, E): {"all": {A: (100, 0.02), C: (100, 0.03)}}},
                      _Types({A: 0.5, C: -0.5}))
    weights, grid, searched = tune(q, scoring, grid={"type": (0.0, 0.1), "shrink_n": (0.0,)})
    assert weights == {"type": 0.0, "shrink_n": 0.0}
    assert searched == {REG: 1} and grid["queries"].iat[0] == 1
    with pytest.raises(ValueError):
        tune(q[q["split"] == "test"], scoring)


def test_type_values_give_the_tera_value_only_for_forms_with_a_tera_type():
    """#104: the base values are unchanged; tera() is (Tera type, value with the candidate Terastallized, Tera events n)."""
    from python.recommendation.duo_evaluation import TypeValues
    from python.recommendation.team_gaps import Mechanics
    form = lambda pid, t: {"poke_id": pid, "types": [t], "abilities": [], "learnsets": {}}
    mech = Mechanics({"forms": [form(1, "water"), form(2, "fire")], "type_chart": [["fire", "water", 0.5],
                      ["fire", "grass", 2.0], ["water", "fire", 2.0]], "regulations": [],
                      "moves": [{"id": 2, "name": "surf", "type": "water", "power": 90},
                                {"id": 3, "name": "flamethrower", "type": "fire", "power": 90}]})
    sets = {REG: {1: {"moves": [{"name": "Surf"}], "tera_types": [{"name": "Grass", "n": 400}]},
                  2: {"moves": [{"name": "Flamethrower"}]}}}
    tv, duo = TypeValues(mech, sets), ((2, 2), (2, 2))
    assert tv.of(REG, duo, [(1, 1), (2, 2)]) == {(1, 1): pytest.approx(0.5), (2, 2): pytest.approx(0.0)}
    assert tv.tera(REG, duo, [(1, 1), (2, 2)]) == {(1, 1): ("grass", pytest.approx(0.0), 400)}   # Flamethrower x2 on Tera Grass
