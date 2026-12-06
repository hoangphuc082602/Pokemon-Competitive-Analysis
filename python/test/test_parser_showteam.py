"""|showteam| (#98): declared sets from Open Team Sheet packed teams, from recorded Showdown protocol lines."""
import pytest

from parser.showteam import DeclaredSet, parse_showteam_line

# recorded from a [Gen 9] VGC 2026 Reg I replay (Open Team Sheets: no nicknames, no nature / EVs)
OTS_P2 = (
    "|showteam|p2|Incineroar||RockyHelmet|Intimidate|FakeOut,PartingShot,WillOWisp,KnockOff|||M|||50|,,,,,Bug]"
    "Urshifu-Rapid-Strike||ChoiceBand|UnseenFist|SurgingStrikes,Uturn,AquaJet,CloseCombat|||M|||50|,,,,,Ghost]"
    "Iron Hands||AssaultVest|QuarkDrive|FakeOut,LowKick,WildCharge,DrainPunch||||||50|,,,,,Water"
)


def test_open_team_sheet_line_declares_every_member_with_species_item_ability_moves_tera():
    side, team = parse_showteam_line(OTS_P2)
    assert side == "p2"
    assert team == [
        DeclaredSet(name="Incineroar", species="Incineroar", item="RockyHelmet", ability="Intimidate",
                    moves=("FakeOut", "PartingShot", "WillOWisp", "KnockOff"), gender="M", level=50,
                    tera_type="Bug", nicknamed=False),
        DeclaredSet(name="Urshifu-Rapid-Strike", species="Urshifu-Rapid-Strike", item="ChoiceBand",
                    ability="UnseenFist", moves=("SurgingStrikes", "Uturn", "AquaJet", "CloseCombat"),
                    gender="M", level=50, tera_type="Ghost", nicknamed=False),
        DeclaredSet(name="Iron Hands", species="Iron Hands", item="AssaultVest", ability="QuarkDrive",
                    moves=("FakeOut", "LowKick", "WildCharge", "DrainPunch"), gender="", level=50,
                    tera_type="Water", nicknamed=False),
    ]


def test_nicknamed_member_keeps_the_nickname_and_takes_the_species_from_the_packed_species_field():
    # format coverage, not a recorded line: Open Team Sheets blank nicknames, but the packed format allows them
    _, team = parse_showteam_line(
        "|showteam|p1|Fishy|UrshifuRapidStrike|MysticWater|UnseenFist|SurgingStrikes,Protect|||F|||50|,,,,,Water")
    assert (team[0].name, team[0].species, team[0].nicknamed) == ("Fishy", "UrshifuRapidStrike", True)


def test_species_and_item_ids_are_the_same_for_display_names_and_packed_ids():
    _, (sheet,) = parse_showteam_line("|showteam|p1|Urshifu-Rapid-Strike||ChoiceScarf|UnseenFist|AquaJet||||||50|")
    _, (nick,) = parse_showteam_line("|showteam|p1|Fishy|UrshifuRapidStrike|Choice Scarf|UnseenFist|AquaJet||||||50|")
    assert (sheet.species_id, sheet.item_id) == (nick.species_id, nick.item_id) == ("urshifurapidstrike", "choicescarf")


def test_member_without_item_declares_an_empty_item():
    _, team = parse_showteam_line(
        "|showteam|p1|Ogerpon-Wellspring|||WaterAbsorb|IvyCudgel,FollowMe,SpikyShield,HornLeech|||F|||50|,,,,,Water]"
        "Amoonguss||SitrusBerry|Regenerator|Spore,RagePowder,Protect,PollenPuff|||M|||50|,,,,,Water")
    assert [(m.species, m.item) for m in team] == [("Ogerpon-Wellspring", ""), ("Amoonguss", "SitrusBerry")]


def test_member_without_the_misc_field_has_no_tera_type_and_no_level():
    # Showdown omits ',HPTYPE,...,TERA' when none of them is set, and LEVEL when it is 100
    _, team = parse_showteam_line("|showteam|p1|Pikachu||LightBall|Static|Thunderbolt|||M||||")
    assert (team[0].tera_type, team[0].level, team[0].moves) == ("", None, ("Thunderbolt",))


def test_other_lines_are_refused():
    with pytest.raises(ValueError):
        parse_showteam_line("|poke|p1|Amoonguss, L50, F|")
