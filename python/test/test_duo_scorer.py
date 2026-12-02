"""Duo counter (#69 step 4a): ranking of the candidate forms against one opposing on-field duo."""
import pytest

from python.recommendation.duo_scorer import WEIGHTS, band_chain, rank_counters, showdown_term

A, B, C, D = (1, 1), (2, None), (3, 30), (4, 4)          # members: (species_id, poke_id), None = species only


def test_band_chain_pools_only_the_high_bands_and_ends_at_all():
    assert band_chain("1500_plus") == ("1500_plus", "1400_plus", "all")
    assert band_chain("1400_1499") == ("1400_1499", "1400_plus", "all")
    assert band_chain("1200_1399") == ("1200_1399", "all")
    assert band_chain("all") == ("all",)


def test_showdown_term_takes_the_first_band_of_the_chain_with_a_row_and_shrinks_by_n():
    rows = {"1400_plus": {A: (300, 0.10)}, "all": {A: (5000, 0.02), B: (100, 0.20)}}
    s = showdown_term(rows, A, "1500_plus", shrink_n=100)
    assert (s.band, s.battles, s.deviation) == ("1400_plus", 300, 0.10)
    assert s.shrunk == pytest.approx(0.10 * 300 / 400)
    assert showdown_term(rows, B, "1500_plus", shrink_n=100).band == "all"
    assert showdown_term(rows, C, "1500_plus", shrink_n=100) is None


def test_low_band_never_reads_the_pooled_high_band():
    rows = {"1400_plus": {A: (300, 0.10)}}
    assert showdown_term(rows, A, "1200_1399", shrink_n=100) is None


def test_candidates_with_showdown_data_rank_above_type_only_candidates_even_when_negative():
    rows = {"all": {A: (200, -0.05)}}
    out = rank_counters([B, A], rows, {A: -1.0, B: 1.0}, "all")
    assert [c.member for c in out] == [A, B]
    assert out[0].showdown is not None and out[1].showdown is None


def test_type_weight_orders_within_the_showdown_group():
    rows = {"all": {A: (10_000, 0.010), B: (10_000, 0.000)}}
    types = {A: -0.5, B: 0.5}
    assert [c.member for c in rank_counters([A, B], rows, types, "all", {"type": 0.0, "shrink_n": 0.0})] == [A, B]
    assert [c.member for c in rank_counters([A, B], rows, types, "all", {"type": 0.1, "shrink_n": 0.0})] == [B, A]


def test_score_is_shrunk_deviation_plus_weighted_type():
    rows = {"all": {A: (100, 0.08)}}
    c = rank_counters([A], rows, {A: 0.5}, "all", {"type": 0.1, "shrink_n": 100.0})[0]
    assert c.score == pytest.approx(0.04 + 0.05)
    assert c.type_value == 0.5


def test_type_only_group_orders_by_type_with_unknown_last_and_ties_in_candidate_order():
    out = rank_counters([A, B, C, D], {}, {A: 0.0, B: 0.5, C: None, D: 0.0}, "all")
    assert [c.member for c in out] == [B, A, D, C]
    assert out[-1].type_value is None


def test_a_species_only_candidate_matches_only_the_species_only_row():
    rows = {"all": {(2, None): (150, 0.05)}}
    assert showdown_term(rows, (2, None), "all", shrink_n=0).battles == 150
    assert showdown_term(rows, (2, 2), "all", shrink_n=0) is None


def test_weights_are_checked():
    with pytest.raises(ValueError):
        rank_counters([A], {}, {}, "all", {"type": -1.0, "shrink_n": 0.0})
    with pytest.raises(ValueError):
        rank_counters([A], {}, {}, "all", {"type": 0.1})
    assert set(WEIGHTS) == {"type", "shrink_n"}
