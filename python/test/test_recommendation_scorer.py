"""Hybrid scorer v1 (#53): recommend() from component tables passed in, per-component scores and n."""
import pytest

from python.recommendation.scorer import ComponentTables, recommend

REG, OTHER = "gen9vgc2024regg", "gen9vgc2025regh"
W = {"usage": 1.0, "lift": 2.0, "matchup": 10.0}


def _usage(*rows, reg=REG, band="all", n=1000):
    """rows: (species_id, poke_id, appearances) -> column mapping, `n` player-battles in the cell."""
    return [(reg, band, s, p, a, n) for s, p, a in rows]


def _cols(rows, names):
    return {name: [r[i] for r in rows] for i, name in enumerate(names)}


def _tables(usage, lift=(), matchup=(), **kw):
    return ComponentTables(
        usage=_cols(usage, ["regulation", "rating_band", "species_id", "poke_id", "appearances", "player_battles"]),
        lift=_cols([(REG, "all", *r) if len(r) == 4 else r for r in lift],
                   ["regulation", "rating_band", "species_a_id", "species_b_id", "teams_both", "lift"]),
        matchup=_cols([(REG, "all", *r) if len(r) == 4 else r for r in matchup],
                      ["regulation", "rating_band", "species_a_id", "species_b_id", "battles", "win_rate_vs_expected"]),
        **kw)


# Cell REG / all, 1000 player-battles. Species-level usage: S1 600, S2 500, S3 600 (3 forms), S4 300, S5 200.
USAGE = _usage((1, 1, 600), (2, 2, 500), (3, 30, 400), (3, 31, 150), (3, None, 50), (4, 4, 300), (5, 5, 200))


def _by_member(cands):
    return {(c.species_id, c.poke_id): c for c in cands}


def test_component_contributions_are_returned_and_sum_to_the_score():
    tables = _tables(USAGE,
                     lift=[(1, 4, 200, 1.5), (1, 5, 99, 9.0)],                     # S1-S5 on 99 teams: ignored
                     matchup=[(4, 1, 300, 0.02), (4, 2, 150, -0.01), (4, 3, 99, 0.5)])   # S4-S3 on 99 battles: ignored
    c = _by_member(recommend([(1, 1)], REG, "all", k=None, tables=tables, weights=W))[(4, 4)]
    # usage 300 / 1000; lift (1.5 - 1) with S1; matchup weighted by the opponents' usage share, S5 missing:
    # (0.6 x 0.02 + 0.5 x -0.01) / (0.6 + 0.5), coverage (0.6 + 0.5) / (0.6 + 0.5 + 0.6 + 0.2).
    assert c.usage.share == pytest.approx(0.3) and (c.usage.appearances, c.usage.n) == (300, 1000)
    assert c.lift.value == pytest.approx(0.5) and [(p.species_id, p.lift, p.n) for p in c.lift.pairs] == [(1, 1.5, 200)]
    assert c.matchup.value == pytest.approx(0.007 / 1.1)
    assert c.matchup.coverage == pytest.approx(1.1 / 1.9) and not c.matchup.low_coverage
    assert sorted(c.matchup.missing) == [3, 5]
    assert c.contributions == pytest.approx({"usage": 0.3, "lift": 1.0, "matchup": 0.07 / 1.1, "gaps": 0.0})
    assert c.score == pytest.approx(sum(c.contributions.values()))
    assert c.score == pytest.approx(1.3 + 0.07 / 1.1)
    s5 = _by_member(recommend([(1, 1)], REG, "all", k=None, tables=tables, weights=W))[(5, 5)]
    assert s5.lift.value == 0 and s5.lift.pairs == []                                # the 99-team pair never counts


def test_team_members_and_every_form_of_their_species_are_excluded():
    ranked = recommend([(3, 31), (2, 2)], REG, "all", k=None, tables=_tables(USAGE))
    assert [(c.species_id, c.poke_id) for c in ranked] == [(1, 1), (4, 4), (5, 5)]     # no S3 form, no S2
    assert {c.species_id for c in recommend([(3, None)], REG, "all", k=None, tables=_tables(USAGE))} == {1, 2, 4, 5}


def test_forms_below_100_appearances_are_hidden_and_k_cuts_the_list():
    ranked = recommend([(1, 1)], REG, "all", k=None, tables=_tables(USAGE))
    assert (3, None) not in _by_member(ranked)                                          # 50 appearances
    assert [(c.species_id, c.poke_id) for c in recommend([(1, 1)], REG, "all", k=2, tables=_tables(USAGE))] \
        == [(2, 2), (3, 30)]                                                            # by usage when nothing else differs


def test_a_missing_matchup_pair_is_left_out_of_the_mean_not_counted_as_0():
    usage = _usage((1, 1, 500), (2, 2, 500), (4, 4, 300), (5, 5, 300))
    # Opponents S1 and S2 have equal weight. S4 has a pair with S1 only; S5 has the same pair and 0.0 against S2.
    tables = _tables(usage, matchup=[(4, 1, 200, 0.04), (5, 1, 200, 0.04), (5, 2, 200, 0.0)])
    c = _by_member(recommend([(9, 9)], REG, "all", k=None, tables=tables, weights=W))
    s4, s5 = c[(4, 4)], c[(5, 5)]
    assert s4.matchup.value == pytest.approx(0.04) and s4.matchup.missing == [2, 5]    # S5 is an opponent too
    assert s5.matchup.value == pytest.approx(0.02)
    assert s4.score > s5.score                                                          # same usage, no lift
    assert s4.matchup.coverage == pytest.approx(0.5 / 1.3) and s4.matchup.low_coverage


def test_a_candidate_without_any_matchup_pair_has_no_value_and_a_neutral_contribution():
    c = _by_member(recommend([(1, 1)], REG, "all", k=None, tables=_tables(USAGE)))[(4, 4)]
    assert c.matchup.value is None and c.matchup.coverage == 0 and c.matchup.low_coverage
    assert c.contributions["matchup"] == 0 and sorted(c.matchup.missing) == [1, 2, 3, 5]


def test_candidates_come_from_the_regulation_and_band_only():
    usage = USAGE + _usage((7, 7, 900), reg=OTHER) + _usage((8, 8, 900), band="1500_plus", n=1000)
    tables = _tables(usage, lift=[(1, 6, 500, 5.0), (OTHER, "all", 1, 7, 500, 5.0)],      # S6: in no usage table
                     matchup=[(OTHER, "all", 7, 1, 500, 0.3)])
    species = {c.species_id for c in recommend([(1, 1)], REG, "all", k=None, tables=tables)}
    assert species == {2, 3, 4, 5}
    assert [c.species_id for c in recommend([(1, 1)], OTHER, "all", k=None, tables=tables)] == [7]
    assert recommend([(1, 1)], "gen9vgc2099regz", "all", tables=tables) == []


def test_lift_with_the_chosen_members_moves_a_less_used_candidate_up():
    tables = _tables(USAGE, lift=[(1, 5, 300, 1.4), (2, 5, 300, 1.2), (1, 4, 300, 0.5)])
    ranked = recommend([(1, 1), (2, 2)], REG, "all", k=None, tables=tables, weights=W)
    assert [(c.species_id, c.poke_id) for c in ranked] == [(5, 5), (3, 30), (3, 31), (4, 4)]
    top = ranked[0]                                       # 0.2 + 2 x (0.4 + 0.2) = 1.4 against S3's 0.4
    assert top.lift.value == pytest.approx(0.6) and [p.species_id for p in top.lift.pairs] == [1, 2]
    assert ranked[-1].lift.value == pytest.approx(-0.5)   # lift below 1 pushes S4 down


def _ranked(cands):
    return [(c.species_id, c.poke_id, c.score, c.matchup.coverage, sorted(c.matchup.missing)) for c in cands]


def test_meta_given_as_species_totals_scores_like_the_full_usage_table():
    # The web export drops members below 100 appearances (BR-10) and sends the top species' totals as `meta` instead.
    matchup = [(4, 1, 300, 0.02), (4, 3, 200, -0.01), (5, 3, 200, 0.03)]
    full = _tables(USAGE, matchup=matchup)
    kept = [r for r in USAGE if r[4] >= 100]                                           # S3 form unknown (50) dropped
    meta = _cols([(REG, "all", 1, 600), (REG, "all", 3, 600), (REG, "all", 2, 500), (REG, "all", 4, 300),
                  (REG, "all", 5, 200)], ["regulation", "rating_band", "species_id", "appearances"])
    given = _tables(kept, matchup=matchup, meta=meta)
    assert _ranked(recommend([(2, 2)], REG, "all", k=None, tables=given, weights=W)) == \
        _ranked(recommend([(2, 2)], REG, "all", k=None, tables=full, weights=W))
    without = _tables(kept, matchup=matchup)                                           # S3 would weigh 550, not 600
    assert _ranked(recommend([(2, 2)], REG, "all", k=None, tables=without, weights=W)) != \
        _ranked(recommend([(2, 2)], REG, "all", k=None, tables=full, weights=W))


def test_meta_keeps_the_top_meta_most_used_species_of_the_cell_only():
    meta = _cols([(REG, "all", 1, 600), (REG, "all", 2, 500), (REG, "all", 5, 200), (OTHER, "all", 4, 900)],
                 ["regulation", "rating_band", "species_id", "appearances"])
    c = _by_member(recommend([(9, 9)], REG, "all", k=None, tables=_tables(USAGE, meta=meta, top_meta=2), weights=W))
    assert sorted(c[(4, 4)].matchup.missing) == [1, 2]                                 # S5 below the top 2, S4 other reg
