"""Evaluator of the v2.0 recommender (#51): leave-one-out Hit@10 / MRR, temporal split, team dedup."""
from collections.abc import Mapping

import pandas as pd
import pytest

from python.recommendation.evaluation import (evaluate, hybrid_scorer, leave_one_out, lift_component, lift_scorer, main,
                                               matchup_component, metrics, report, train_corpus, word2vec_scorer)
from python.recommendation.components import usage_component
from python.recommendation.scorer import ComponentTables, recommend

REG = "gen9vgc2024regg"
A, A2, B, C = (1, 1), (1, 99), (2, 2), (3, None)          # A2: another form of A's species; C: form unknown
FILLERS = [(100 + i, 100 + i) for i in range(10)]


def _stub(ranking):
    calls = []

    def scorer(team, regulation, band):
        calls.append((tuple(team), regulation, band))
        return ranking
    scorer.calls = calls
    return scorer


def _teams(*members, band="1500_plus"):
    return pd.DataFrame({"regulation": REG, "rating_band": band, "members": list(members)})


def test_hand_computed_hit_at_10_and_mrr_with_team_members_excluded():
    scorer = _stub([A, A2] + FILLERS + [B])               # C is never ranked
    ranks = leave_one_out(_teams((A, B, C)), scorer)
    # hide A: context {B, C} -> A first. hide B: context {A, C} -> A and A2 excluded (species clause), B 11th.
    # hide C: not ranked -> a miss with reciprocal rank 0.
    got = ranks[ranks["rating_band"] == "1500_plus"].set_index("hidden_species_id")["rank"].to_dict()
    assert got[1] == 1 and got[2] == 11 and pd.isna(got[3])               # one member per species on a team
    m = metrics(ranks, min_test=1).set_index("rating_band")
    for band in ("all", "1500_plus"):                     # every team is scored in 'all' and in its own band
        row = m.loc[band]
        assert (row["test_teams"], row["queries"]) == (1, 3)
        assert row["hit_at_10"] == pytest.approx(1 / 3)
        assert row["mrr"] == pytest.approx((1 + 1 / 11 + 0) / 3)
    assert {c[2] for c in scorer.calls} == {"all", "1500_plus"} and len(scorer.calls) == 6
    assert all(len(team) == 2 for team, _, _ in scorer.calls)          # the hidden member is never shown


def test_cells_below_the_minimum_test_size_are_listed_as_skipped_with_their_size():
    ranks = leave_one_out(_teams((A, B), (A, C), (B, C)).assign(rating_band=["1500_plus", "1500_plus", "unknown"]),
                          _stub([A, B, C]))
    m = metrics(ranks, min_test=2)
    assert m.set_index("rating_band")["test_teams"].to_dict() == {"all": 3, "1500_plus": 2, "unknown": 1}
    assert m.set_index("rating_band")["skipped"].to_dict() == {"all": False, "1500_plus": False, "unknown": True}
    assert m.set_index("rating_band")["hit_at_10"].isna().to_dict() == {"all": False, "1500_plus": False, "unknown": True}


# --- End to end on synthetic Parquet (same tables and columns as test_pokemon_usage.py::_write) --------------
WEEK0 = 1704067200                                        # Monday 2024-01-01 00:00 UTC
S = {f"S{i}": (i, i) for i in range(1, 10)}               # S1..S9: one listed form each, poke_id = species_id
BATTLES = [  # week, (p1 user, team), (p2 user, team): one battle a week, every player rated 1500
    (0, ("alice", "S1 S2 S3"), ("bob", "S1 S4 S5")),
    (1, ("bob", "S1 S4 S5"), ("erin", "S2 S4 S6")),
    (2, ("Carol", "S1 S2 S6"), ("erin", "S2 S4 S6")),
    (3, ("alice", "S1 S2 S3"), ("bob", "S1 S4 S5")),
    (4, ("alice", "S1 S2 S3"), ("bob", "S1 S4 S5")),
    (5, ("alice", "S1 S2 S3"), ("bob", "S1 S4 S5")),     # weeks 0-5 -> train (60% of the battles)
    (6, ("erin", "S2 S4 S6"), ("frank", "S3 S5 S6")),
    (7, ("erin", "S2 S4 S6"), ("frank", "S3 S5 S6")),    # weeks 6-7 -> validation
    (8, ("alice", "S1 S2 S4"), ("dave", "S9 S5 S6")),    # weeks 8-9 -> test; S9 is only ever seen in test
    (9, ("alice", "S4 S2 S1"), ("carol", "S6 S1 S2")),   # alice: same team as week 8; carol: same as week 2 (train)
]


def _write_weeks(tmp_path, extra_slots=(), battles=BATTLES, ids=None):
    out = tmp_path / "out"
    out.mkdir()
    ids = ids or [f"w{w}" for w, _, _ in battles]
    pd.DataFrame({"battle_id": ids, "format_id": REG, "turn_count": 5,
                  "upload_time": [WEEK0 + w * 604800 + 3600 for w, _, _ in battles]}).to_parquet(out / "battle.parquet")
    players, slots = [], []
    for bid, (_, p1, p2) in zip(ids, battles):
        for side, (user, team), result in (("p1", p1, "WIN"), ("p2", p2, "LOSS")):
            players.append((bid, side, result, 1500.0, user))
            slots += [(bid, side, name, name, "listed", 1, 0) for name in team.split()]
    pd.DataFrame(players, columns=["battle_id", "side", "result", "rating_before", "username"]).to_parquet(out / "battle_players.parquet")
    slots += list(extra_slots)
    pd.DataFrame(slots, columns=["battle_id", "player_side", "pokemon_name", "species_observed", "form_status",
                                 "was_sent_out", "is_lead"]).to_parquet(out / "battle_team_slot.parquet", row_group_size=4)
    name_map = pd.DataFrame([(n, p, n.lower(), s, "exact", "known") for n, (s, p) in S.items()],
                            columns=["showdown_name", "poke_id", "pokemon", "species_id", "method", "form_status"])
    return out, name_map


def _evaluate(tmp_path, **kw):
    out, name_map = _write_weeks(tmp_path)
    return evaluate(out, name_map, train_frac=0.6, test_frac=0.2, min_test=1, scorers=("popularity",), **kw)


def test_popularity_report_matches_hand_computed_hit_at_10_and_mrr(tmp_path):
    res = _evaluate(tmp_path)
    m = res.metrics[res.metrics["scorer"] == "popularity"].set_index("rating_band")
    assert list(m.index) == ["1500_plus", "all"] and set(m["regulation"]) == {REG}
    # Train popularity (weeks 0-5): S1 10, S2 7, S4 7 (tie -> lower species_id first), S5 5, S3 4, S6 3.
    # alice S1 S2 S4: every hidden member ranks 1st. dave S9 S5 S6: S9 unranked, S5 4th, S6 5th.
    for band in ("all", "1500_plus"):
        row = m.loc[band]
        assert (row["test_teams"], row["queries"], row["train_player_battles"]) == (2, 6, 12)
        assert row["hit_at_10"] == pytest.approx(5 / 6)
        assert row["mrr"] == pytest.approx((3 + 1 / 4 + 1 / 5) / 6)


def test_no_test_week_battle_reaches_the_train_component(tmp_path):
    res = _evaluate(tmp_path)
    alls = res.component[res.component["rating_band"] == "all"]
    assert set(alls["player_battles"]) == {12}                                   # 6 train battles x 2 sides
    assert 9 not in set(res.component["species_id"])                             # S9 is only in test weeks
    split = res.teams.groupby("split")["battle_id"].agg(set).to_dict()
    assert split["test"] == {"w8"} and split["validation"] == {"w6"}           # erin: team first seen in week 1
    assert split["train"] <= {f"w{w}" for w in range(6)}


def test_identical_teams_of_one_player_count_once_and_the_earliest_copy_is_kept(tmp_path):
    teams = _evaluate(tmp_path).teams
    test = teams[teams["split"] == "test"]
    assert sorted(test["player"]) == ["alice", "dave"]        # alice week 9 = week 8; carol week 9 = week 2 (train)
    carol = teams[teams["player"] == "carol"]
    assert list(carol["battle_id"]) == ["w2"]                  # 'Carol' and 'carol' are one Showdown user
    assert not teams.duplicated(["regulation", "player", "team_key"]).any()


def test_cli_writes_the_report_and_resumes_from_its_work_dir(tmp_path, capsys):
    out, name_map = _write_weeks(tmp_path)
    name_map.to_csv(tmp_path / "map.csv", index=False)
    args = ["--output-dir", str(out), "--map", str(tmp_path / "map.csv"), "--work", str(tmp_path / "work"),
            "--train-frac", "0.6", "--test-frac", "0.2", "--min-test", "1", "--placeholder-weights"]
    assert main(args) == 0
    report = pd.read_csv(tmp_path / "work" / "evaluation_baselines.csv").set_index(["scorer", "rating_band"])
    assert set(report.index.get_level_values("scorer")) == {"popularity", "lift", "word2vec", "hybrid"}
    assert report.loc[("popularity", "all"), "test_teams"] == 2
    assert report.loc[("popularity", "all"), "mrr"] == pytest.approx((3 + 1 / 4 + 1 / 5) / 6)
    assert report.loc[("lift", "all"), "mrr"] == 0                              # every train pair is under 100 teams
    md = (tmp_path / "work" / "evaluation_baselines.md").read_text(encoding="utf-8")
    assert "Word2Vec corpus: 4 kept train teams" in md                       # alice, bob, erin, carol (deduplicated)
    assert ("| Hit@10 popularity | MRR popularity | Hit@10 lift | MRR lift | Hit@10 word2vec | MRR word2vec "
            "| Hit@10 hybrid | MRR hybrid |") in md
    capsys.readouterr()
    assert main(args) == 0                                                      # second run: every step cached
    printed = capsys.readouterr().out
    assert printed.count("reusing") == 8                         # teams, usage, pairs, matchups, 4 scorers' ranks
    assert "test teams with 6 mapped members: 0.0%" in printed                 # the fixture teams have 3
    with pytest.raises(SystemExit, match="--fresh"):                            # other split, same work dir
        main(args[:-5] + ["--test-frac", "0.3", "--placeholder-weights"])
    name_map.to_csv(tmp_path / "map2.csv", index=False)
    with pytest.raises(SystemExit, match="--fresh"):                            # other mapping, same work dir
        main([a if a != str(tmp_path / "map.csv") else str(tmp_path / "map2.csv") for a in args])
    assert main(args[:-5] + ["--test-frac", "0.3", "--fresh", "--placeholder-weights"]) == 0
    with pytest.raises(SystemExit):                                             # below the n >= 100 rule
        main(args + ["--w2v-min-count", "5"])


def test_a_regulation_without_test_teams_is_listed_as_skipped_with_size_0():
    ranks = leave_one_out(_teams((A, B)), _stub([A, B]))
    component = pd.DataFrame({"regulation": [REG, "gen9vgc2025regh"], "rating_band": "all", "player_battles": [500, 40]})
    m = report(ranks, component, min_test=1).set_index(["regulation", "rating_band"])
    other = m.loc[("gen9vgc2025regh", "all")]
    assert (other["test_teams"], other["skipped"], other["train_player_battles"]) == (0, True, 40)
    assert m.loc[(REG, "all"), "train_player_battles"] == 500 and not m.loc[(REG, "all"), "skipped"]


def test_a_hidden_member_of_unknown_form_is_hit_by_its_species():
    # Urshifu masked and never sent out: (3, None) is found by the first candidate of species 3, whatever form.
    ranks = leave_one_out(_teams((A, C)), _stub([B, (3, 7), (3, None), A]))
    got = ranks[ranks["rating_band"] == "all"].set_index("hidden_species_id")["rank"].to_dict()
    assert got[3] == 2                                     # (3, 7) counts as the hit; (3, None) is never reached
    assert got[1] == 2                                     # hiding A: both species-3 candidates are on the team


def test_teams_that_differ_only_by_an_unmapped_pokemon_are_not_merged(tmp_path):
    out, name_map = _write_weeks(tmp_path, extra_slots=[("w9", "p1", "Miasmaw", "Miasmaw", "listed", 1, 0)])
    res = evaluate(out, name_map, train_frac=0.6, test_frac=0.2, min_test=1)
    test = res.teams[res.teams["split"] == "test"]
    assert sorted(test["player"]) == ["alice", "alice", "dave"]          # week 9 team = week 8 team + Miasmaw
    assert set(test.loc[test["player"] == "alice", "members"]) == {"1:1 2:2 4:4"}   # Miasmaw is not a member


def test_a_team_slot_table_from_an_older_parse_fails_with_the_missing_columns(tmp_path):
    out, name_map = _write_weeks(tmp_path)
    slots = pd.read_parquet(out / "battle_team_slot.parquet").drop(columns=["species_observed", "form_status"])
    slots.to_parquet(out / "battle_team_slot.parquet")
    with pytest.raises(ValueError, match="species_observed.*form_status"):
        evaluate(out, name_map, train_frac=0.6, test_frac=0.2, min_test=1)


# --- lift scorer (#52) -----------------------------------------------------------------------------------------
def _pairs(*rows, band="all"):
    return pd.DataFrame([(REG, band, a, b, n, lift) for a, b, n, lift in rows],
                        columns=["regulation", "rating_band", "species_a_id", "species_b_id", "teams_both", "lift"])


def _usage(*rows, band="all"):
    return pd.DataFrame([(REG, band, s, p, n) for s, p, n in rows],
                        columns=["regulation", "rating_band", "species_id", "poke_id", "appearances"])


def test_lift_ranks_the_partner_that_always_comes_along_first(tmp_path):
    # S7 and S8 are always on the same team (100 teams); S1 is on every team, so popularity would rank it first.
    battles = [(0, ("p%d" % i, "S7 S8 S1" if i % 2 == 0 else "S1 S2 S3"), ("q%d" % i, "S1 S2 S4")) for i in range(200)]
    ids = [f"b{i}" for i in range(200)]
    out, name_map = _write_weeks(tmp_path, battles=battles, ids=ids)
    scorer = lift_scorer(lift_component(out, name_map, ids), usage_component(out, name_map, battle_ids=ids))
    ranked = scorer([(7, 7)], REG, "all")
    assert ranked[0] == (8, 8)                          # lift 100 x 400 / (100 x 100) = 4 against S1's 1
    assert ranked == [(8, 8), (1, 1)]                   # S2, S3, S4 never share a team with S7: not ranked
    assert scorer([(7, 7)], REG, "1500_plus")[0] == (8, 8)
    assert scorer([(7, 7)], "gen9vgc2025regh", "all") == []


def test_pairs_below_100_teams_never_contribute():
    usage = _usage((7, 7, 500), (8, 8, 300), (5, 5, 99), (6, 6, 200))
    scorer = lift_scorer(_pairs((5, 7, 99, 50.0), (7, 8, 100, 2.0), (6, 8, 400, 3.0)), usage)
    assert scorer([(7, 7)], REG, "all") == [(8, 8)]                  # S5: lift 50 on 99 teams, ignored
    assert scorer([(5, 5)], REG, "all") == []


def test_lift_sums_over_the_chosen_members_and_lists_the_forms_of_a_species_by_usage():
    usage = _usage((1, 1, 900), (2, 2, 800), (3, 31, 50), (3, 30, 400), (3, None, 10), (4, 4, 700))
    pairs = _pairs((1, 3, 200, 1.5), (2, 3, 150, 1.5), (1, 4, 300, 2.5), (2, 4, 300, 0.2))
    ranked = lift_scorer(pairs, usage)([(1, 1), (2, 2)], REG, "all")
    assert ranked == [(3, 30), (3, 31), (3, None), (4, 4)]           # 1.5 + 1.5 = 3.0 > 2.5 + 0.2 = 2.7


# --- Word2Vec scorer (#52) -------------------------------------------------------------------------------------
W2V_TEAMS = [["1:1", "2:2", "3:30", "4:4"], ["1:1", "2:2", "5:5", "6:-"], ["3:31", "4:4", "5:5", "6:-"]] * 20
W2V_KW = {"min_count": 1, "vector_size": 8, "workers": 1, "epochs": 5}


def test_word2vec_ranks_the_vocabulary_without_the_team_members():
    scorer = word2vec_scorer({REG: W2V_TEAMS}, **W2V_KW)
    ranked = scorer([(1, 1), (3, 30)], REG, "all")
    assert set(ranked) == {(2, 2), (4, 4), (5, 5), (6, None)}       # species 1 and 3 (any form) are on the team
    assert len(ranked) == len(set(ranked))
    assert scorer([(1, 1), (3, 30)], REG, "1500_plus") == ranked    # one model per regulation, every band
    assert scorer([(9, 9)], REG, "all") == []                         # no member in the vocabulary
    assert scorer([(1, 1)], "gen9vgc2025regh", "all") == []           # no corpus for that regulation


class _SpyCorpus(Mapping):
    """A corpus that records which regulation is read (each read = one model training)."""
    def __init__(self, data):
        self.data, self.reads = data, []

    def __getitem__(self, reg):
        self.reads.append(reg)
        return self.data[reg]

    def __iter__(self):
        return iter(self.data)

    def __len__(self):
        return len(self.data)


def test_word2vec_keeps_only_the_current_regulation_model_in_memory():
    corpus = _SpyCorpus({REG: W2V_TEAMS, "gen9vgc2025regi": W2V_TEAMS})
    scorer = word2vec_scorer(corpus, **W2V_KW)
    scorer([(1, 1)], REG, "all")
    scorer([(2, 2)], REG, "1500_plus")                                # same regulation: model reused
    scorer([(1, 1)], "gen9vgc2025regi", "all")
    scorer([(1, 1)], REG, "all")                                       # REG's model was released: trained again
    assert corpus.reads == [REG, "gen9vgc2025regi", REG]


def test_word2vec_ranking_cache_is_bounded():
    scorer = word2vec_scorer({REG: W2V_TEAMS}, cache_size=2, **W2V_KW)
    first = scorer([(1, 1)], REG, "all")
    for team in ([(2, 2)], [(4, 4)], [(5, 5)], [(1, 1), (2, 2)]):
        scorer(team, REG, "all")
        assert scorer.cached() <= 2
    assert scorer([(1, 1)], REG, "all") == first                       # evicted, recomputed from the same model


def test_train_corpus_reads_one_regulation_at_a_time():
    teams = pd.DataFrame({"regulation": [REG, REG, "gen9vgc2025regi", REG, "gen9vgc2023regd"],
                          "split": ["train", "train", "train", "test", "train"],
                          "members": ["1:1 2:2", "3:- 4:4", "5:5 6:6", "7:7 8:8", None]})
    corpus = train_corpus(teams)
    assert sorted(corpus) == [REG, "gen9vgc2025regi"]                 # regd: no member mapped in train
    assert corpus[REG] == [["1:1", "2:2"], ["3:-", "4:4"]]               # test teams never in the corpus
    assert corpus.get("gen9vgc2024regf", []) == []
    assert corpus.sizes() == {"gen9vgc2025regi": 1, REG: 2}


def test_word2vec_with_no_species_above_min_count_ranks_nothing():
    scorer = word2vec_scorer({REG: W2V_TEAMS}, **{**W2V_KW, "min_count": 100})   # 60 teams: every token < 100
    assert scorer([(1, 1)], REG, "all") == []


def test_the_baselines_and_the_hybrid_are_scored_on_the_same_test_queries_side_by_side(tmp_path):
    out, name_map = _write_weeks(tmp_path)
    res = evaluate(out, name_map, train_frac=0.6, test_frac=0.2, min_test=1, word2vec_kw=W2V_KW)
    m = res.metrics.set_index(["scorer", "rating_band"])
    assert set(m.index.get_level_values("scorer")) == {"popularity", "lift", "word2vec", "hybrid"}
    for band in ("all", "1500_plus"):
        sizes = {m.loc[(s, band), "test_teams"] for s in ("popularity", "lift", "word2vec", "hybrid")}
        assert sizes == {2}                                                     # same test teams for every scorer
    assert m.loc[("popularity", "all"), "mrr"] == pytest.approx((3 + 1 / 4 + 1 / 5) / 6)
    assert m.loc[("lift", "all"), "hit_at_10"] == 0                             # 12 train player-battles: no pair >= 100
    assert m.loc[("word2vec", "all"), "hit_at_10"] > 0                          # S1, S2, S4 are in the train vocabulary (< 10 tokens)
    w2v = res.ranks[res.ranks["scorer"] == "word2vec"]
    assert w2v.loc[w2v["hidden_species_id"] == 9, "rank"].isna().all()          # S9 is only seen in test weeks


# --- hybrid v1 (#53) -------------------------------------------------------------------------------------------
def _component_fixture(tmp_path):
    # S7 and S8 are always on the same team (100 teams); S1 is on every team.
    battles = [(0, ("p%d" % i, "S7 S8 S1" if i % 2 == 0 else "S1 S2 S3"), ("q%d" % i, "S1 S2 S4")) for i in range(200)]
    ids = [f"b{i}" for i in range(200)]
    out, name_map = _write_weeks(tmp_path, battles=battles, ids=ids)
    return (usage_component(out, name_map, battle_ids=ids), lift_component(out, name_map, ids),
            matchup_component(out, name_map, ids))


def test_the_hybrid_scorer_ranks_in_the_order_of_recommend(tmp_path):
    component, pairs, matchups = _component_fixture(tmp_path)
    assert matchups["battles"].min() >= 100 and len(matchups) > 0
    for weights in (None, {"usage": 0.0, "lift": 1.0, "matchup": 0.0}):
        kw = {} if weights is None else {"weights": weights}
        scorer = hybrid_scorer(component, pairs, matchups, **kw)
        tables = ComponentTables(component, pairs, matchups)
        expected = [(c.species_id, c.poke_id) for c in recommend([(7, 7)], REG, "all", k=None, tables=tables, **kw)]
        assert scorer([(7, 7)], REG, "all") == expected and len(expected) == 5      # S1 S2 S3 S4 S8; S7 is taken
    assert scorer([(7, 7)], REG, "all")[0] == (8, 8)                               # lift alone: S8 (lift 4) first
    assert scorer([(7, 7)], "gen9vgc2025regh", "all") == []


def test_cached_hybrid_ranks_are_computed_again_when_the_weights_change(tmp_path, capsys, monkeypatch):
    out, name_map = _write_weeks(tmp_path)
    name_map.to_csv(tmp_path / "map.csv", index=False)
    args = ["--output-dir", str(out), "--map", str(tmp_path / "map.csv"), "--work", str(tmp_path / "work"),
            "--train-frac", "0.6", "--test-frac", "0.2", "--min-test", "1", "--scorers", "popularity", "hybrid", "--placeholder-weights"]
    assert main(args) == 0
    capsys.readouterr()
    monkeypatch.setattr("python.recommendation.evaluation.WEIGHTS", {"usage": 0.0, "lift": 1.0, "matchup": 0.0})
    assert main(args) == 0
    printed = capsys.readouterr().out
    assert "hybrid: settings changed" in printed and "reusing ranks hybrid" not in printed
    assert "reusing ranks popularity" in printed                                # the baselines keep their cache


# --- gaps component (#54) --------------------------------------------------------------------------------------
def test_the_hybrid_scorer_with_mechanics_ranks_in_the_order_of_recommend(tmp_path):
    from python.test.test_recommendation_gaps import MASTER
    component, pairs, matchups = _component_fixture(tmp_path)
    w = {"usage": 0.0, "lift": 0.0, "matchup": 0.0, "gaps": 1.0}
    scorer = hybrid_scorer(component, pairs, matchups, w, mechanics=MASTER)
    tables = ComponentTables(component, pairs, matchups, mechanics=MASTER)
    expected = [(c.species_id, c.poke_id) for c in recommend([(1, 1)], REG, "all", k=None, tables=tables, weights=w)]
    assert scorer([(1, 1)], REG, "all") == expected
    # gaps 0.5 each (S2 resists fire, S4 fills the physical sweeper role, S7 is immune to fire), ties by usage
    assert expected[:3] == [(2, 2), (4, 4), (7, 7)]


def test_cli_hybrid_needs_the_calc_master_and_reranks_when_it_changes(tmp_path, capsys):
    import json
    from python.test.test_recommendation_gaps import MASTER
    out, name_map = _write_weeks(tmp_path)
    name_map.to_csv(tmp_path / "map.csv", index=False)
    master = tmp_path / "calc_master.json"
    master.write_text(json.dumps(MASTER), encoding="utf-8")
    args = ["--output-dir", str(out), "--map", str(tmp_path / "map.csv"), "--work", str(tmp_path / "work"),
            "--train-frac", "0.6", "--test-frac", "0.2", "--min-test", "1", "--scorers", "hybrid", "--placeholder-weights",
            "--calc-master", str(master)]
    with pytest.raises(SystemExit, match="calc_master"):
        main(args[:-1] + [str(tmp_path / "missing.json")])
    assert main(args) == 0
    assert "gaps" in (tmp_path / "work" / "evaluation_baselines.md").read_text(encoding="utf-8")
    master.write_text(json.dumps({**MASTER, "forms": MASTER["forms"][:2]}), encoding="utf-8")
    capsys.readouterr()
    assert main(args) == 0
    assert "hybrid: settings changed" in capsys.readouterr().out
