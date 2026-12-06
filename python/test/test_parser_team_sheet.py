"""battle_team_sheet (#98): declared sets from |showteam|, kept apart from the observed events."""
from parser.parser import BatchParser, InMemoryDB
from parser.runner import _rows_to_df

HEAD = """|player|p1|alice|1|1500
|player|p2|bob|2|1500
|gametype|doubles
|tier|[Gen 9] VGC 2025 Reg I (Bo3)
|poke|p1|Incineroar, L50, M|
|poke|p1|Urshifu-*, L50, M|
|poke|p2|Ogerpon-Wellspring, L50, F|
|poke|p2|Amoonguss, L50, F|
|teampreview|4
"""
SHEETS = (
    "|showteam|p1|Incineroar||RockyHelmet|Intimidate|FakeOut,PartingShot,WillOWisp,KnockOff|||M|||50|,,,,,Bug]"
    "Urshifu-Rapid-Strike||ChoiceBand|UnseenFist|SurgingStrikes,U-turn,AquaJet,CloseCombat|||M|||50|,,,,,Ghost\n"
    "|showteam|p2|Ogerpon-Wellspring|||WaterAbsorb|IvyCudgel,FollowMe,SpikyShield|||F|||50|,,,,,Water]"
    "Amoonguss||SitrusBerry|Regenerator|Spore,RagePowder,Protect,PollenPuff|||M|||50|,,,,,Water\n"
)
START = """|
|start
|switch|p1a: Incineroar|Incineroar, L50, M|100/100
|switch|p1b: Urshifu|Urshifu-Rapid-Strike, L50, M|100/100
|switch|p2a: Ogerpon|Ogerpon-Wellspring, L50, F|100/100
|switch|p2b: Amoonguss|Amoonguss, L50, F|100/100
|turn|1
"""


def _sheet(log: str):
    return [(r.username, r.slot_no, r.species, r.item, r.ability, r.move_1, r.move_2, r.move_3, r.move_4, r.tera_type)
            for r in BatchParser().parse_text(log, battle_id="b-sheet").team_sheet]


def test_every_declared_member_of_both_sides_is_one_row_with_showdown_ids():
    assert _sheet(HEAD + SHEETS + START + "|win|alice\n") == [
        ("alice", 1, "Incineroar", "rockyhelmet", "intimidate", "fakeout", "partingshot", "willowisp", "knockoff",
         "Bug"),
        ("alice", 2, "Urshifu-Rapid-Strike", "choiceband", "unseenfist", "surgingstrikes", "uturn", "aquajet",
         "closecombat", "Ghost"),
        ("bob", 1, "Ogerpon-Wellspring", "", "waterabsorb", "ivycudgel", "followme", "spikyshield", "", "Water"),
        ("bob", 2, "Amoonguss", "sitrusberry", "regenerator", "spore", "ragepowder", "protect", "pollenpuff", "Water"),
    ]


def test_a_team_sheet_adds_no_observed_item_event():
    parsed = BatchParser().parse_text(HEAD + SHEETS + START + "|win|alice\n", battle_id="b-sheet")
    assert parsed.items == []


def test_a_battle_without_team_sheet_has_no_rows():
    assert _sheet(HEAD + START + "|win|alice\n") == []


def test_a_team_sheet_sent_after_start_is_still_read():
    assert len(_sheet(HEAD + START + SHEETS + "|win|alice\n")) == 4


def test_a_malformed_showteam_line_is_skipped_and_the_battle_still_parses():
    parsed = BatchParser().parse_text(HEAD + "|showteam|p1\n" + START + "|win|alice\n", battle_id="b-sheet")
    assert parsed.team_sheet == []
    assert parsed.battle.winner_name == "alice"


def test_battle_team_sheet_rows_reach_the_typed_table():
    db = InMemoryDB()
    db.ingest(BatchParser().parse_text(HEAD + SHEETS + START + "|win|alice\n", battle_id="b-sheet"))
    df = _rows_to_df("battle_team_sheet", db.tables["battle_team_sheet"])
    assert list(df.columns) == ["battle_id", "username", "slot_no", "species", "item", "ability",
                                "move_1", "move_2", "move_3", "move_4", "tera_type"]
    assert df.iloc[2].to_dict() == {"battle_id": "b-sheet", "username": "bob", "slot_no": 1,
                                    "species": "Ogerpon-Wellspring", "item": "", "ability": "waterabsorb",
                                    "move_1": "ivycudgel", "move_2": "followme", "move_3": "spikyshield",
                                    "move_4": "", "tera_type": "Water"}
    assert str(df["slot_no"].dtype) == "Int8"


def test_a_repeated_team_sheet_replaces_the_side_s_rows_instead_of_doubling_them():
    assert len(_sheet(HEAD + SHEETS + SHEETS + START + "|win|alice\n")) == 4


def test_an_empty_team_sheet_is_skipped_and_keeps_the_side_s_earlier_rows():
    assert len(_sheet(HEAD + SHEETS + "|showteam|p1|\n" + START + "|win|alice\n")) == 4


def test_a_team_sheet_of_a_side_without_a_player_line_is_skipped():
    log = HEAD.replace("|player|p2|bob|2|1500\n", "") + SHEETS + START + "|win|alice\n"
    assert [r[0] for r in _sheet(log)] == ["alice", "alice"]


def test_team_sheet_stats_count_rows_battles_and_rule_breaks(tmp_path):
    import pandas as pd
    from python.data_quality.validate_v2_output import team_sheet_stats

    rows = [("b1", "alice", s) for s in range(1, 7)] + [("b1", "bob", s) for s in range(1, 7)] \
        + [("b2", "carol", s) for s in range(1, 8)] + [("b3", "", 1)]
    pd.DataFrame(rows, columns=["battle_id", "username", "slot_no"]).to_parquet(tmp_path / "battle_team_sheet.parquet")
    pd.DataFrame({"battle_id": ["b1", "b2"]}).to_parquet(tmp_path / "battle.parquet")
    assert team_sheet_stats(tmp_path) == {"rows": 20, "battles": 3, "players": 4, "no_username": 1,
                                          "slot_out_of_range": 1, "players_over_6": 1, "battles_not_in_battle": 1}
