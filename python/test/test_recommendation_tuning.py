"""Hybrid weights (#55): grid search on the validation split only, frozen versioned weights, single test run."""
import json

import numpy as np
import pandas as pd
import pytest

from python.recommendation.evaluation import (_rank, leave_one_out, lift_component, main, matchup_component, metrics,
                                              suggested_win_rates)
from python.recommendation.components import usage_component
from python.recommendation.scorer import COMPONENTS, ComponentTables, component_values, rank
from python.recommendation.tuning import load_weights, query_ranks, tune, weight_grid, weights_record
from python.test.test_recommendation_evaluation import REG, _write_weeks
from python.test.test_recommendation_gaps import MASTER

GRID = {"usage": (0.0, 1.0), "lift": (0.0, 1.0), "matchup": (0.0, 10.0), "gaps": (0.0, 1.0)}
LIFT_ONLY = {"usage": (1.0,), "lift": (0.0, 1.0), "matchup": (0.0,), "gaps": (0.0,)}


def _battles(weeks=10, per_week=40):
    """S7 and S8 always on the same team; S1 on every team; one new user per team (no dedup)."""
    return [(w, (f"p{w}_{i}", "S7 S8 S1" if i % 2 == 0 else "S1 S2 S3"), (f"q{w}_{i}", "S1 S2 S4"))
            for w in range(weeks) for i in range(per_week)]


@pytest.fixture(scope="module")
def tables(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("tuning")
    battles = _battles(weeks=1, per_week=200)
    ids = [f"b{i}" for i in range(len(battles))]
    out, name_map = _write_weeks(tmp, battles=battles, ids=ids)
    comps = (usage_component(out, name_map, battle_ids=ids), lift_component(out, name_map, ids),
             matchup_component(out, name_map, ids))
    return comps, ComponentTables(*comps, mechanics=MASTER)


def _valid(*teams, split="validation"):
    return pd.DataFrame({"regulation": REG, "split": split, "members": list(teams)})


TEAMS = ["7:7 8:8 1:1", "1:1 2:2 3:3", "1:1 2:- 4:4", "1:1 9:9 4:4"]   # 2:- form unknown; S9 is never a candidate


def test_grid_ranks_are_the_hybrid_scorers_leave_one_out_ranks(tables):
    _, t = tables
    combos = weight_grid(GRID)                                    # includes all-zero weights: tie order alone
    w = np.array([[c[n] for c in combos] for n in COMPONENTS])
    checked = 0
    for members in TEAMS:
        team = tuple((int(s), None if p == "-" else int(p)) for s, p in (tok.split(":") for tok in members.split()))
        for i, hidden in enumerate(team):
            context = team[:i] + team[i + 1:]
            got = query_ranks(component_values(context, REG, "all", tables=t), hidden, w)
            for j, combo in enumerate(combos):
                want = _rank(rank(context, REG, "all", tables=t, weights=combo), hidden, context)
                assert (np.isnan(got[j]) and want is None) or got[j] == want, (members, hidden, combo)
                checked += want is not None
    assert checked > 0


def test_grid_metrics_match_the_evaluators_on_band_all(tables):
    (component, pairs, matchups), t = tables
    res = tune(_valid(*TEAMS), t, grid=LIFT_ONLY, max_teams=None)
    from python.recommendation.evaluation import hybrid_scorer
    for _, row in res.grid.iterrows():
        weights = {c: row[c] for c in COMPONENTS}
        teams = _valid(*TEAMS).assign(rating_band="1500_plus",
                                      members=lambda d: d["members"].map(lambda m: tuple(
                                          (int(s), None if p == "-" else int(p))
                                          for s, p in (tok.split(":") for tok in m.split()))))
        ranks = leave_one_out(teams, hybrid_scorer(component, pairs, matchups, weights, mechanics=MASTER))
        m = metrics(ranks, min_test=1).set_index("rating_band").loc["all"]
        assert row["mrr"] == pytest.approx(m["mrr"]) and row["hit_at_10"] == pytest.approx(m["hit_at_10"])
        assert row["queries"] == m["queries"]


def test_tune_picks_the_best_validation_mrr(tables):
    _, t = tables
    res = tune(_valid("7:7 8:8 1:1"), t, grid=LIFT_ONLY, max_teams=None)
    # hidden S8 from {S7, S1}: lift (S7-S8, 4.0 on 100 teams) puts it first; by usage alone it is behind S2, S4, S3
    assert res.weights == {"usage": 1.0, "lift": 1.0, "matchup": 0.0, "gaps": 0.0}
    assert res.grid.set_index("lift")["rank"].to_dict() == {1.0: 1, 0.0: 2}
    # usage alone: S8 4th (S3 ties at 100 appearances, lower species_id), S7 4th, S1 1st
    at1 = tune(_valid("7:7 8:8 1:1"), t, grid=LIFT_ONLY, k=3, max_teams=None).grid.set_index("lift")
    assert at1["hit_at_3"].to_dict() == pytest.approx({1.0: 1.0, 0.0: 1 / 3})
    assert at1.loc[0.0, "mrr"] == pytest.approx((1 / 4 + 1 / 4 + 1) / 3)


def test_tune_never_reads_the_test_split(tables):
    _, t = tables
    clean = tune(_valid(*TEAMS), t, grid=LIFT_ONLY, max_teams=None)
    poisoned = pd.concat([_valid(*TEAMS), _valid("not a team", "8:8 7:7", split="test"),
                          _valid("1:1 7:7 8:8", split="train")], ignore_index=True)
    res = tune(poisoned, t, grid=LIFT_ONLY, max_teams=None)        # "not a team" would raise if it were parsed
    pd.testing.assert_frame_equal(res.grid, clean.grid)
    assert res.teams == {REG: len(TEAMS)}
    with pytest.raises(ValueError, match="no validation team"):
        tune(_valid(*TEAMS, split="test"), t, grid=LIFT_ONLY)


def test_max_teams_samples_each_regulation(tables):
    _, t = tables
    res = tune(_valid(*TEAMS * 5), t, grid=LIFT_ONLY, max_teams=3)
    assert res.teams == {REG: 3} and res.grid["queries"].iloc[0] == 9   # 3 teams x 3 members, band 'all' only
    assert tune(_valid(*TEAMS * 5), t, grid=LIFT_ONLY, max_teams=3).grid.equals(res.grid)   # seeded


def test_the_weights_file_is_versioned_by_its_content(tables, tmp_path):
    _, t = tables
    res = tune(_valid(*TEAMS), t, grid=LIFT_ONLY, max_teams=None)
    kw = {"train_frac": 0.7, "test_frac": 0.15, "mechanics_sha256": "abc"}
    a, b = weights_record(res, **kw), weights_record(res, **kw)
    assert a["version"] == b["version"] and len(a["version"]) == 12
    assert weights_record(res, **{**kw, "test_frac": 0.2})["version"] != a["version"]
    assert a["weights"] == res.weights and a["validation"]["teams"] == {REG: 4}
    assert a["grid"]["lift"] == [0.0, 1.0] and a["seed"] == 0              # the grid actually searched
    path = tmp_path / "w.json"
    path.write_text(json.dumps(a), encoding="utf-8")
    assert load_weights(path) == a
    path.write_text(json.dumps({**a, "weights": {"usage": 1.0}}), encoding="utf-8")
    with pytest.raises(ValueError, match="not a hybrid weights file"):
        load_weights(path)


def test_suggested_win_rates_against_the_band_baseline():
    ranks = pd.DataFrame({"regulation": REG, "rating_band": ["all"] * 5 + ["1500_plus"],
                          "team": [0, 0, 1, 2, 3, 0], "rank": [1.0, None, 3.0, 12.0, None, 2.0]})
    won = pd.Series([True, False, True, False], index=[0, 1, 2, 3])
    r = suggested_win_rates(ranks, won, k=10, min_n=1).set_index("rating_band")
    # all: teams 0 (won, hit + miss), 1 (lost, hit), 2 (won, miss), 3 (lost, miss)
    assert r.loc["all", "test_player_battles"] == 4 and r.loc["all", "baseline_win_rate"] == 0.5
    assert (r.loc["all", "suggested_player_battles"], r.loc["all", "suggested_win_rate"]) == (2, 0.5)
    assert r.loc["all", "other_player_battles"] == 3 and r.loc["all", "other_win_rate"] == pytest.approx(2 / 3)
    assert r.loc["all", "other_vs_baseline"] == pytest.approx(2 / 3 - 0.5)
    assert r.loc["1500_plus", "other_player_battles"] == 0 and np.isnan(r.loc["1500_plus", "other_win_rate"])
    hidden = suggested_win_rates(ranks, won, k=10).set_index("rating_band")   # n < 100: no win rate
    assert hidden["suggested_win_rate"].isna().all() and hidden["baseline_win_rate"].isna().all()


def test_cli_tunes_on_validation_then_scores_the_test_split_once_with_the_frozen_weights(tmp_path, capsys):
    out, name_map = _write_weeks(tmp_path, battles=_battles(), ids=[f"b{i}" for i in range(400)])
    name_map.to_csv(tmp_path / "map.csv", index=False)
    master = tmp_path / "calc_master.json"
    master.write_text(json.dumps(MASTER), encoding="utf-8")
    weights = tmp_path / "hybrid_weights.json"
    base = ["--output-dir", str(out), "--map", str(tmp_path / "map.csv"), "--work", str(tmp_path / "work"),
            "--train-frac", "0.6", "--test-frac", "0.2", "--min-test", "1", "--scorers", "popularity", "hybrid",
            "--calc-master", str(master), "--weights", str(weights)]
    with pytest.raises(SystemExit, match="tune the hybrid first"):          # no frozen weights: no test run
        main(base)
    with pytest.raises(SystemExit):
        main(base + ["--tune"])                                             # tuning on the test split is refused
    assert main(base + ["--split", "validation", "--tune"]) == 0
    rec = load_weights(weights)
    assert rec["split"] == "validation" and rec["validation"]["teams"] == {REG: 160}   # weeks 6-7, 80 battles x 2
    grid = pd.read_csv(tmp_path / "work" / "tuning_grid.csv")
    assert grid["rank"].iloc[0] == 1 and len(grid) == len(weight_grid())
    report = tmp_path / "documents" / "recommendation_evaluation.md"
    capsys.readouterr()
    assert main(base + ["--report", str(report)]) == 0
    md = report.read_text(encoding="utf-8")
    assert f"version {rec['version']}" in md and "test split" in md and "placeholder" not in md
    assert "Secondary (correlational)" in md and "popularity on MRR" in md
    settings = json.loads((tmp_path / "work" / "ranks_test" / "hybrid" / "settings.json").read_text(encoding="utf-8"))
    assert settings["weights"] == rec["weights"]
    sw = pd.read_csv(tmp_path / "work" / "evaluation_suggested_win_rates.csv").set_index("rating_band")
    assert sw.loc["all", "test_player_battles"] == 160 and sw.loc["all", "baseline_win_rate"] == 0.5   # p1 always wins
    with pytest.raises(SystemExit, match="tune again"):                     # weights of another split
        main([a if a != "0.2" else "0.3" for a in base])


def test_a_team_whose_battle_is_unknown_has_no_result():
    from python.recommendation.evaluation import team_results
    teams = pd.DataFrame({"battle_id": ["b1", "b1", "b2"], "side": ["p1", "p2", "p1"]})
    battles = pd.DataFrame({"p1_win": [True]}, index=["b1"])
    with pytest.raises(ValueError, match="not in the split battles"):
        team_results(teams, battles)
    assert team_results(teams.iloc[:2], battles).tolist() == [True, False]


def test_the_report_leads_with_champions_reg_m_a(monkeypatch):
    import python.recommendation.evaluation as ev
    m = pd.DataFrame({"scorer": ["popularity", "hybrid"], "regulation": REG, "rating_band": "all", "test_teams": 150,
                      "queries": 900, "hit_at_10": [0.5, 0.4], "mrr": [0.2, 0.25], "skipped": False,
                      "train_player_battles": 1000})
    params = {"train_frac": 0.7, "test_frac": 0.15, "split": "test", "w2v_min_count": 100, "min_test": 100}
    assert "is not in this data" in ev._markdown(m, 10, params)
    monkeypatch.setattr(ev, "HEADLINE", REG)
    md = ev._markdown(m, 10, params)
    assert md.index("## Headline: Champions Reg M-A") < md.index(f"## {REG}")
    assert ("the hybrid does not beat popularity on Hit@10 (0.400 vs 0.500) and beats popularity on MRR "
            "(0.250 vs 0.200)") in md
    assert "not tuned on" not in md                                          # placeholders: nothing to say
    md = ev._markdown(m, 10, params, tuned_teams={"gen9vgc2025regh": 3000})   # REG had no validation team
    assert f"Not tuned on: {REG} (no validation team)" in md
    assert md.count(f"The weights were not tuned on {REG}") == 2              # headline and regulation sections
    assert "Not tuned on" not in ev._markdown(m, 10, params, tuned_teams={REG: 150})
