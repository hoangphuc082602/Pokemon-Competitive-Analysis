"""Seam: parser event tables (battle_move, battle_ability) -> pokemon_set_stats (python.analytics.set_stats, #58)."""
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from python.analytics.pokemon_usage import build_tables
from python.analytics.set_stats import build_set_table
from python.test.test_pokemon_usage import _write

MOVES = [  # battle, user, species at the time, move (rows of one battle contiguous, as the parser writes them)
    ("b1", "alice", "Urshifu-Rapid-Strike", "Surging Strikes"),
    ("b1", "alice", "Urshifu-Rapid-Strike", "Close Combat"),
    ("b1", "alice", "Incineroar", "Fake Out"),
    ("b1", "alice", "Incineroar", "Struggle"),                  # not a move of the set
    ("b1", "zed", "Incineroar", "Fake Out"),                    # not a player of b1
    ("b1", "bob", "Miasmaw", "Tackle"),                         # species not in the mapping
    ("b1", "alice", "Urshifu-Rapid-Strike", "Surging Strikes"), # same player, battle and move: counted once
    ("b2", "dave", "Urshifu", "Wicked Blow"),
    ("b2", "dave", "Urshifu", "Close Combat"),
    ("b3", "eve", "Incineroar", "Fake Out"),                    # other format
]
ABILITIES = [
    ("b1", "alice", "Incineroar", "Intimidate"),
    ("b1", "alice", "Incineroar", "Intimidate"),
    ("b2", "carol", "Arceus-Fire", "Multitype"),
]


def _events(path, rows, value_col, row_group_size):
    df = pd.DataFrame(rows, columns=["battle_id", "username", "species", value_col])
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), path, row_group_size=row_group_size)


@pytest.fixture
def sets(tmp_path):
    out, name_map = _write(tmp_path)
    _events(out / "battle_move.parquet", MOVES, "move_name", 2)      # b1 straddles row groups
    _events(out / "battle_ability.parquet", ABILITIES, "ability_name", 1)
    usage, _, _ = build_tables(out, name_map)
    return build_set_table(out, usage, name_map)


def _rows(table, species_id, kind, band="all"):
    t = table[(table["species_id"] == species_id) & (table["kind"] == kind) & (table["rating_band"] == band)]
    return {r.name: (r.n, r.sent_out, r.share) for r in t.itertuples(index=False)}


def test_moves_are_counted_once_per_player_battle_over_sent_out_appearances(sets):
    table, _, _, _ = sets
    assert _rows(table, 892, "move") == {"Close Combat": (2, 2, 1.0), "Surging Strikes": (1, 2, 0.5),
                                         "Wicked Blow": (1, 2, 0.5)}
    assert _rows(table, 727, "move") == {"Fake Out": (1, 1, 1.0)}         # Struggle, zed and b3 left out


def test_abilities_are_counted_once_per_player_battle(sets):
    table, _, _, _ = sets
    assert _rows(table, 727, "ability") == {"Intimidate": (1, 1, 1.0)}
    assert _rows(table, 493, "ability") == {"Multitype": (1, 1, 1.0)}


def test_unmapped_and_unattributed_events_are_reported(sets):
    _, unmapped, unattributed, no_denominator = sets
    assert unmapped == 1 and unattributed == 1 and no_denominator == 0


def test_events_of_a_species_without_a_sent_out_row_are_counted_not_kept(tmp_path):
    out, name_map = _write(tmp_path)
    _events(out / "battle_move.parquet", MOVES, "move_name", 2)
    _events(out / "battle_ability.parquet", ABILITIES, "ability_name", 1)
    usage, _, _ = build_tables(out, name_map)
    table, _, _, no_denominator = build_set_table(out, usage[usage["species_id"] != 727], name_map)
    assert no_denominator == 2                                   # alice's Incineroar: Fake Out and Intimidate
    assert 727 not in set(table["species_id"])


def test_illusion_species_have_set_info(tmp_path):
    """Since #84 the parser counts a Pokemon revealed by |replace| as sent out: Zorua / Zoroark are no longer left out."""
    out, name_map = _write(tmp_path)
    name_map = pd.concat([name_map, pd.DataFrame([{"showdown_name": "Zoroark-Hisui", "poke_id": 10239,
                                                   "pokemon": "zoroark-hisui", "species_id": 571, "method": "exact",
                                                   "form_status": "known"}])], ignore_index=True)
    _events(out / "battle_move.parquet", MOVES + [("b1", "alice", "Zoroark-Hisui", "Hyper Voice")], "move_name", 2)
    _events(out / "battle_ability.parquet", ABILITIES, "ability_name", 1)
    usage, _, _ = build_tables(out, name_map)
    usage = pd.concat([usage, usage.head(1).assign(species_id=571, sent_out=1)], ignore_index=True)
    table, _, _, no_denominator = build_set_table(out, usage, name_map)
    zoroark = table[table["species_id"] == 571]
    assert set(zoroark["name"]) == {"Hyper Voice"} and no_denominator == 0


def test_each_player_is_banded_by_their_own_rating(sets):
    table, _, _, _ = sets
    assert _rows(table, 892, "move", "1200_1399") == {"Close Combat": (1, 1, 1.0), "Surging Strikes": (1, 1, 1.0)}
    assert _rows(table, 892, "move", "below_1200") == {"Close Combat": (1, 1, 1.0), "Wicked Blow": (1, 1, 1.0)}


def test_output_columns_and_species_label(sets):
    table, _, _, _ = sets
    assert list(table.columns) == ["regulation", "rating_band", "species_id", "species", "kind", "name", "n",
                                   "sent_out", "share"]
    assert set(table.loc[table["species_id"] == 892, "species"]) == {"Urshifu"}


ITEMS = [  # battle, user, species, item, event_type (parser battle_item)
    ("b1", "alice", "Incineroar", "Sitrus Berry", "REVEALED"),     # Frisk / start of battle
    ("b1", "alice", "Incineroar", "Sitrus Berry", "CONSUMED"),     # same item, same player-battle: counted once
    ("b2", "dave", "Urshifu", "Focus Sash", "REMOVED"),            # Knocked Off: it was held
    ("b2", "dave", "Urshifu", "Choice Scarf", "GAINED"),           # Tricked onto it: not its own item
]


def test_items_held_from_the_start_are_counted_once_per_player_battle(tmp_path):
    """#119: battle_item gives the common set its items; an item GAINED in battle (Trick, Bestow...) is not the set's."""
    out, name_map = _write(tmp_path)
    _events(out / "battle_move.parquet", MOVES, "move_name", 2)
    _events(out / "battle_ability.parquet", ABILITIES, "ability_name", 1)
    df = pd.DataFrame(ITEMS, columns=["battle_id", "username", "species", "item_name", "event_type"])
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), out / "battle_item.parquet", row_group_size=1)
    usage, _, _ = build_tables(out, name_map)
    table, _, _, _ = build_set_table(out, usage, name_map)
    assert _rows(table, 727, "item") == {"Sitrus Berry": (1, 1, 1.0)}
    assert _rows(table, 892, "item") == {"Focus Sash": (1, 2, 0.5)}


def test_a_parse_without_an_item_table_builds_no_item_rows(sets):
    table, _, _, _ = sets
    assert "item" not in set(table["kind"])
