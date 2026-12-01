"""battle_item (#67): held-item reveals / consumption, from recorded Showdown protocol lines."""
from parser.parser import BatchParser

HEAD = """|player|p1|alice|1|1500
|player|p2|bob|2|1500
|gametype|doubles
|tier|[Gen 9] VGC 2024 Reg G
|poke|p1|Ogerpon-Cornerstone, L50, F|
|poke|p1|Amoonguss, L50, F|
|poke|p2|Incineroar, L50, M|
|poke|p2|Charizard, L50, M|
|teampreview|4
|
|start
|switch|p1a: Ogerpon|Ogerpon-Cornerstone, L50, F|100/100
|switch|p1b: Shroom|Amoonguss, L50, F|100/100
|switch|p2a: Incineroar|Incineroar, L50, M|100/100
|switch|p2b: Charizard|Charizard, L50, M|100/100
"""


def _items(body: str):
    parsed = BatchParser().parse_text(HEAD + body + "|win|alice\n", battle_id="b-items")
    return [(i.turn_no, i.username, i.pokemon_name, i.species, i.item_name, i.event_type, i.source)
            for i in parsed.items]


def test_item_line_without_source_is_a_reveal():
    # Air Balloon announces itself on switch-in
    assert _items("|-item|p1b: Shroom|Air Balloon\n|turn|1\n") == [
        (0, "alice", "Shroom", "Amoonguss", "Air Balloon", "REVEALED", ""),
    ]


def test_frisk_identifies_the_held_item_of_the_frisked_pokemon():
    line = "|-item|p2a: Incineroar|Safety Goggles|[from] ability: Frisk|[of] p1a: Ogerpon|[identify]\n"
    assert _items(line) == [(0, "bob", "Incineroar", "Incineroar", "Safety Goggles", "REVEALED", "ability: Frisk")]


def test_item_received_from_a_move_or_ability_is_gained_not_revealed():
    body = ("|turn|1\n"
            "|-activate|p1b: Shroom|move: Trick|[of] p2b: Charizard\n"
            "|-item|p2b: Charizard|Iron Ball|[from] move: Trick\n"
            "|-item|p1b: Shroom|Choice Scarf|[from] move: Trick\n"
            "|-item|p1a: Ogerpon|Sitrus Berry|[from] ability: Harvest\n")
    assert [(r[2], r[4], r[5], r[6]) for r in _items(body)] == [
        ("Charizard", "Iron Ball", "GAINED", "move: Trick"),
        ("Shroom", "Choice Scarf", "GAINED", "move: Trick"),
        ("Ogerpon", "Sitrus Berry", "GAINED", "ability: Harvest"),
    ]


def test_enditem_used_up_by_the_holder_is_consumed():
    body = ("|turn|1\n"
            "|-enditem|p1b: Shroom|Sitrus Berry|[eat]\n"
            "|-enditem|p2b: Charizard|Focus Sash\n"
            "|-enditem|p1a: Ogerpon|Booster Energy\n")
    assert [(r[2], r[4], r[5], r[6]) for r in _items(body)] == [
        ("Shroom", "Sitrus Berry", "CONSUMED", ""),
        ("Charizard", "Focus Sash", "CONSUMED", ""),
        ("Ogerpon", "Booster Energy", "CONSUMED", ""),
    ]


def test_enditem_taken_by_an_opponent_is_removed_and_belongs_to_the_victim():
    body = ("|turn|2\n"
            "|-enditem|p2a: Incineroar|Sitrus Berry|[from] move: Knock Off|[of] p1a: Ogerpon\n"
            "|-enditem|p1b: Shroom|Leftovers|[from] stealeat|[move] Bug Bite|[of] p2b: Charizard\n")
    assert _items(body) == [
        (2, "bob", "Incineroar", "Incineroar", "Sitrus Berry", "REMOVED", "move: Knock Off"),
        (2, "alice", "Shroom", "Amoonguss", "Leftovers", "REMOVED", "stealeat"),
    ]


def test_from_item_tag_reveals_the_item_once_per_pokemon():
    body = ("|turn|1\n"
            "|-heal|p2a: Incineroar|60/100|[from] item: Leftovers\n"
            "|-damage|p1a: Ogerpon|80/100|[from] item: Life Orb\n"
            "|turn|2\n"
            "|-heal|p2a: Incineroar|66/100|[from] item: Leftovers\n"
            "|-status|p2b: Charizard|brn|[from] item: Flame Orb\n")
    assert [(r[0], r[2], r[4], r[5]) for r in _items(body)] == [
        (1, "Incineroar", "Leftovers", "REVEALED"),
        (1, "Ogerpon", "Life Orb", "REVEALED"),
        (2, "Charizard", "Flame Orb", "REVEALED"),
    ]


def test_from_item_with_of_tag_belongs_to_the_of_pokemon():
    # Rocky Helmet hurts the attacker; the holder is the [of] Pokemon
    body = "|turn|1\n|-damage|p2a: Incineroar|70/100|[from] item: Rocky Helmet|[of] p1b: Shroom\n"
    assert _items(body) == [(1, "alice", "Shroom", "Amoonguss", "Rocky Helmet", "REVEALED", "")]


def test_activate_and_block_item_lines_reveal_the_item():
    body = ("|turn|1\n"
            "|-activate|p2b: Charizard|item: Quick Claw\n"
            "|-block|p1a: Ogerpon|item: Clear Amulet|[of] p2a: Incineroar\n")
    assert [(r[2], r[4], r[5]) for r in _items(body)] == [
        ("Charizard", "Quick Claw", "REVEALED"),
        ("Ogerpon", "Clear Amulet", "REVEALED"),
    ]


def test_consumed_berry_is_not_revealed_again_by_its_heal_line():
    body = ("|turn|1\n"
            "|-enditem|p1b: Shroom|Sitrus Berry|[eat]\n"
            "|-heal|p1b: Shroom|75/100|[from] item: Sitrus Berry\n")
    assert [(r[4], r[5]) for r in _items(body)] == [("Sitrus Berry", "CONSUMED")]


def test_mega_evolution_reveals_the_mega_stone():
    body = ("|turn|1\n"
            "|detailschange|p2b: Charizard|Charizard-Mega-X, L50, M\n"
            "|-mega|p2b: Charizard|Charizard|Charizardite X\n")
    assert _items(body) == [(1, "bob", "Charizard", "Charizard-Mega-X", "Charizardite X", "REVEALED", "")]


def test_battle_item_rows_reach_the_typed_table():
    from parser.parser import InMemoryDB
    from parser.runner import _rows_to_df

    db = InMemoryDB()
    db.ingest(BatchParser().parse_text(HEAD + "|turn|3\n|-enditem|p1b: Shroom|Sitrus Berry|[eat]\n|win|alice\n",
                                       battle_id="b-items"))
    df = _rows_to_df("battle_item", db.tables["battle_item"])
    assert list(df.columns) == ["battle_id", "turn_no", "username", "pokemon_name", "species",
                                "item_name", "event_type", "source"]
    assert df.iloc[0].to_dict() == {"battle_id": "b-items", "turn_no": 3, "username": "alice",
                                    "pokemon_name": "Shroom", "species": "Amoonguss", "item_name": "Sitrus Berry",
                                    "event_type": "CONSUMED", "source": ""}
    assert str(df["turn_no"].dtype) == "Int16"


def test_berry_eaten_by_bug_bite_is_not_revealed_on_the_eater():
    body = ("|turn|1\n"
            "|move|p1a: Ogerpon|Bug Bite|p2a: Incineroar\n"
            "|-enditem|p2a: Incineroar|Sitrus Berry|[from] stealeat|[move] Bug Bite|[of] p1a: Ogerpon\n"
            "|-heal|p1a: Ogerpon|100/100|[from] item: Sitrus Berry\n")
    assert [(r[2], r[4], r[5]) for r in _items(body)] == [("Incineroar", "Sitrus Berry", "REMOVED")]


def test_item_stolen_by_pickpocket_is_removed():
    body = ("|turn|1\n"
            "|-enditem|p2a: Incineroar|Safety Goggles|[silent]|[from] ability: Pickpocket|[of] p1b: Shroom\n"
            "|-item|p1b: Shroom|Safety Goggles|[from] ability: Pickpocket|[of] p2a: Incineroar\n")
    assert [(r[2], r[5]) for r in _items(body)] == [("Incineroar", "REMOVED"), ("Shroom", "GAINED")]
