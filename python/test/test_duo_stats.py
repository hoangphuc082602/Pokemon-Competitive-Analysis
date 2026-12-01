import pandas as pd
import pytest

from python.analytics.duo_stats import duo_counts, duo_matchup_table
from python.test.test_pokemon_usage import REG, _write

# b1: alice (p1, WIN, 1250) vs bob (p2, LOSS, no rating); b2: carol (p1, LOSS, 1600) vs dave (p2, WIN, 1100)
LEADS = [  # battle, username, nickname, species
    ("b1", "alice", "Fishy", "Urshifu-Rapid-Strike"), ("b1", "alice", "Cat", "Incineroar"),
    ("b1", "bob", "Rilla", "Rillaboom"), ("b1", "bob", "Shroom", "Amoonguss"),
    ("b2", "carol", "A", "Incineroar"), ("b2", "carol", "B", "Rillaboom"),
    ("b2", "dave", "Cat", "Amoonguss"), ("b2", "dave", "X", "Incineroar"),      # same nickname as alice's Incineroar
    ("b3", "eve", "Cat", "Incineroar"), ("b3", "eve", "Grass", "Rillaboom"),    # other format
]
SWITCHES = [("b1", 2, "alice", "Grass", "Rillaboom")]                           # Grass replaces Cat at the end of turn 2
FAINTS = [("b1", 3, "bob", "Shroom", "Amoonguss")]                              # no replacement left for bob
FIELD = [  # battle, turn, p1_left, p1_right, p2_left, p2_right
    ("b1", 1, "Fishy", "Cat", "Rilla", "Shroom"),
    ("b1", 2, "Fishy", "Cat", "Rilla", "Shroom"),
    ("b1", 3, "Fishy", "Grass", "Rilla", "Shroom"),
    ("b1", 4, "Fishy", "Grass", "Rilla", "Shroom"),        # Shroom fainted on turn 3: not on the field any more
    ("b2", 1, "A", "B", "Cat", "X"),
    ("b3", 1, "Cat", "Grass", "", ""),
]
EXTRA_MAP = [("Rillaboom", 812, "rillaboom", 812, "exact", "known"), ("Amoonguss", 591, "amoonguss", 591, "exact", "known")]


def _write_events(tmp_path):
    out, name_map = _write(tmp_path)
    pd.DataFrame([(b, u, n, s, 1) for b, u, n, s in LEADS],
                 columns=["battle_id", "username", "pokemon_name", "species", "lead_slot"]).to_parquet(out / "battle_leads.parquet")
    pd.DataFrame(SWITCHES, columns=["battle_id", "turn_no", "username", "pokemon_name", "species"]).to_parquet(
        out / "battle_switch.parquet")
    pd.DataFrame(FAINTS, columns=["battle_id", "turn_no", "username", "pokemon_name", "species"]).to_parquet(
        out / "battle_faint.parquet")
    pd.DataFrame(FIELD, columns=["battle_id", "turn_no", "p1_left", "p1_right", "p2_left", "p2_right"]).to_parquet(
        out / "battle_field_state.parquet", row_group_size=3)       # groups that cut battle b1 in the middle
    extra = pd.DataFrame(EXTRA_MAP, columns=name_map.columns)
    return out, pd.concat([name_map, extra], ignore_index=True)


@pytest.fixture
def counts(tmp_path):
    return duo_counts(*_write_events(tmp_path))


def _rows(counts, band="all"):
    t = counts[counts["rating_band"] == band]
    return {(r.species_a_id, r.species_b_id, r.turns_together): (r.battles, r.wins) for r in t.itertuples()}


def test_each_player_battle_counts_a_duo_once_with_its_turns_together(counts):
    assert set(counts["regulation"]) == {REG}
    assert _rows(counts) == {
        (727, 892, 2): (1, 1),      # alice: Urshifu + Incineroar, turns 1-2, won
        (812, 892, 2): (1, 1),      # alice: Urshifu + Rillaboom, turns 3-4, won
        (591, 812, 3): (1, 0),      # bob: Rillaboom + Amoonguss, turns 1-3 (Amoonguss fainted on turn 3), lost
        (727, 812, 1): (1, 0),      # carol, lost
        (591, 727, 1): (1, 1),      # dave: his 'Cat' is an Amoonguss, won
    }


def test_each_side_counts_in_its_own_rating_band(counts):
    assert _rows(counts, "1200_1399") == {(727, 892, 2): (1, 1), (812, 892, 2): (1, 1)}     # alice 1250
    assert _rows(counts, "unknown") == {(591, 812, 3): (1, 0)}                              # bob, no rating
    assert _rows(counts, "1500_plus") == {(727, 812, 1): (1, 0)}                            # carol 1600
    assert _rows(counts, "below_1200") == {(591, 727, 1): (1, 1)}                           # dave 1100


# --- candidate x opposing duo (step 2): a candidate faces a duo when both are on the field at >= min_turns turn starts
def _faced(table, band="all"):
    t = table[table["rating_band"] == band]
    return {(r.species_id, r.duo_a_id, r.duo_b_id): (r.battles, r.wins) for r in t.itertuples()}


def test_a_candidate_counts_against_a_duo_it_faced_for_at_least_min_turns(tmp_path):
    t = duo_matchup_table(*_write_events(tmp_path), min_support=1)
    assert _faced(t) == {
        (892, 591, 812): (1, 1),    # alice's Urshifu faced Rillaboom + Amoonguss on turns 1-3, won
        (727, 591, 812): (1, 1),    # alice's Incineroar on turns 1-2, won (her Rillaboom only on turn 3: left out)
        (812, 727, 892): (1, 0),    # bob's Rillaboom faced Urshifu + Incineroar on turns 1-2, lost
        (591, 727, 892): (1, 0),    # bob's Amoonguss too
        (812, 812, 892): (1, 0),    # bob's Rillaboom faced Urshifu + Rillaboom on turns 3-4 (Amoonguss fainted on turn 3)
    }                               # b2: every pair shares one turn only
    assert _faced(t, "1200_1399") == {(892, 591, 812): (1, 1), (727, 591, 812): (1, 1)}     # the candidate's band
    assert _faced(t, "unknown") == {(812, 727, 892): (1, 0), (591, 727, 892): (1, 0), (812, 812, 892): (1, 0)}


def test_one_turn_is_enough_when_min_turns_is_one(tmp_path):
    t = duo_matchup_table(*_write_events(tmp_path), min_turns=1, min_support=1)
    assert _faced(t)[(812, 591, 812)] == (1, 1)            # alice's Rillaboom, turn 3 only
    assert _faced(t)[(727, 727, 812)] == (1, 1)            # b2: dave's Incineroar vs carol's Incineroar + Rillaboom, turn 1


def _incineroar_vs_bobs_duo(t):
    return t[(t["rating_band"] == "all") & (t["species_id"] == 727) & (t["duo_a_id"] == 591)
             & (t["duo_b_id"] == 812)].iloc[0]


def test_expected_win_rate_combines_the_candidate_and_the_duo_log5(tmp_path):
    r = _incineroar_vs_bobs_duo(duo_matchup_table(*_write_events(tmp_path), min_turns=1, min_support=1))
    assert r["species_win_rate"] == pytest.approx(2 / 3)    # Incineroar on the field: alice won, carol lost, dave won
    assert r["duo_win_rate"] == pytest.approx(0.0)          # bob's Rillaboom + Amoonguss lost
    assert r["expected_win_rate"] == pytest.approx(0.994975, rel=1e-5)    # log5 with the duo rate clipped to 0.01
    assert r["win_rate_vs_expected"] == pytest.approx(1 - 0.994975, abs=1e-5)


def test_the_candidate_baseline_needs_the_same_turns_on_the_field_as_the_observation(tmp_path):
    r = _incineroar_vs_bobs_duo(duo_matchup_table(*_write_events(tmp_path), min_support=1))      # T = 2
    assert r["species_win_rate"] == pytest.approx(1.0)      # carol's and dave's Incineroar stayed one turn: left out


def test_band_all_is_the_sum_of_the_candidates_bands(tmp_path):
    t = duo_matchup_table(*_write_events(tmp_path), min_support=1)
    assert t[t["rating_band"] == "all"]["battles"].sum() == t[~t["rating_band"].isin(["all", "1400_plus"])]["battles"].sum() == 5


def test_rows_below_min_support_are_hidden_and_battle_ids_restrict_every_rate(tmp_path):
    out, name_map = _write_events(tmp_path)
    assert duo_matchup_table(out, name_map).empty                         # default min_support 100
    r = _incineroar_vs_bobs_duo(duo_matchup_table(out, name_map, min_turns=1, min_support=1, battle_ids=["b1"]))
    assert r["species_win_rate"] == pytest.approx(1.0)                    # b2 left out of the candidate's rate too


def test_band_1400_plus_pools_the_two_high_bands(tmp_path):
    t = duo_matchup_table(*_write_events(tmp_path), min_turns=1, min_support=1)
    high = {(727, 591, 727): (1, 0), (812, 591, 727): (1, 0)}     # carol (1600) faced dave's Amoonguss + Incineroar, lost
    assert _faced(t, "1500_plus") == high
    assert _faced(t, "1400_plus") == high                         # 1400_1499 + 1500_plus; no one in 1400_1499 here
    assert set(t["rating_band"]) >= {"all", "1400_plus"}
