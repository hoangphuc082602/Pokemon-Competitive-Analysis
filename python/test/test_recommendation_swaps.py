"""Member swap (#57): suggest_swaps() drops each member, completes the other five, and flags a clearly better candidate."""
import pytest

from python.recommendation.scorer import ComponentTables, suggest_swaps

REG = "gen9vgc2024regg"
W = {"usage": 1.0, "lift": 0.0, "matchup": 0.0}      # usage only: score = appearances / 1000


def _tables(*rows, n=1000):
    """rows: (species_id, poke_id, appearances) of REG / all."""
    cols = ["species_id", "poke_id", "appearances"]
    usage = {c: [r[i] for r in rows] for i, c in enumerate(cols)}
    k = len(rows)
    usage.update(regulation=[REG] * k, rating_band=["all"] * k, player_battles=[n] * k)
    empty = lambda *names: {c: [] for c in ("regulation", "rating_band", *names)}
    return ComponentTables(usage=usage, lift=empty("species_a_id", "species_b_id", "teams_both", "lift"),
                           matchup=empty("species_a_id", "species_b_id", "battles", "win_rate_vs_expected"))


# Six members S1..S6 (S6 the weakest, 150) and two outsiders S7 (400) and S8 (300).
TEAM = [(1, 1), (2, 2), (3, 3), (4, 4), (5, 5), (6, 6)]
TABLES = _tables((1, 1, 900), (2, 2, 800), (3, 3, 700), (4, 4, 600), (5, 5, 500), (6, 6, 150), (7, 7, 400), (8, 8, 300))


def test_no_swap_when_the_gain_is_below_the_threshold():
    # Best gain: S6 (0.15) -> S7 (0.40) = 0.25.
    assert suggest_swaps(TEAM, REG, "all", threshold=0.25, tables=TABLES, weights=W) == []


def test_a_swap_above_the_threshold_names_the_member_out_and_the_candidate_in():
    swaps = suggest_swaps(TEAM, REG, "all", threshold=0.2, tables=TABLES, weights=W)
    assert len(swaps) == 1
    s = swaps[0]
    assert (s.member_out.species_id, s.member_out.poke_id) == (6, 6)
    assert (s.candidate_in.species_id, s.candidate_in.poke_id) == (7, 7)
    assert s.gain == pytest.approx(0.25)
    assert s.member_out.score == pytest.approx(0.15) and s.candidate_in.score == pytest.approx(0.40)
    assert s.member_out.usage.n == 1000                  # both carry their full explanation


def test_the_candidate_in_respects_the_species_clause_against_the_remaining_five():
    # Another form of S1 (950) outscores everything, but S1 stays on the team: never suggested.
    tables = _tables((1, 1, 900), (1, 10, 950), (2, 2, 800), (3, 3, 700), (4, 4, 600), (5, 5, 500), (6, 6, 150),
                     (7, 7, 400))
    swaps = suggest_swaps(TEAM, REG, "all", threshold=0.0, tables=tables, weights=W)
    remaining = lambda s: {m[0] for m in TEAM if m != (s.member_out.species_id, s.member_out.poke_id)}
    assert swaps and all(s.candidate_in.species_id not in remaining(s) for s in swaps)
    # Largest gain first; S1 itself may only be swapped for its own other form (0.95 vs 0.90).
    pairs = [((s.member_out.species_id, s.member_out.poke_id), (s.candidate_in.species_id, s.candidate_in.poke_id))
             for s in swaps]
    assert pairs == [((6, 6), (7, 7)), ((1, 1), (1, 10))]


def test_a_member_below_100_appearances_has_no_score_and_is_not_swapped_out():
    tables = _tables((1, 1, 900), (2, 2, 800), (3, 3, 700), (4, 4, 600), (5, 5, 500), (6, 6, 99), (7, 7, 400))
    assert suggest_swaps(TEAM, REG, "all", threshold=0.0, tables=tables, weights=W) == []
