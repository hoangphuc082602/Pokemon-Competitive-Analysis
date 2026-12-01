import pandas as pd
import pytest

from python.analytics.duo_stats import duo_counts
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


@pytest.fixture
def counts(tmp_path):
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
    return duo_counts(out, pd.concat([name_map, extra], ignore_index=True))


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
