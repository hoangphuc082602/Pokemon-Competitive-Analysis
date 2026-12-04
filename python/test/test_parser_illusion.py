"""#84: Illusion. A disguised Zoroark switches in under another party member's name and details;
|replace| reveals it. The revealed Pokemon is the one that was sent out, and the events of the
disguised stint are its own."""
import pytest

from parser.parser import BatchParser

HEAD = """|player|p1|alice|1|1500
|player|p2|bob|2|1500
|gametype|doubles
|tier|[Gen 9] VGC 2026 Reg F
|poke|p1|Zoroark-Hisui, L50|
|poke|p1|Incineroar, L50|
|poke|p1|Amoonguss, L50|
|poke|p2|Rillaboom, L50|
|poke|p2|Urshifu-*, L50|
|teampreview|4
|
|start
|switch|p1a: Incineroar|Incineroar, L50, M|100/100
|switch|p1b: Amoonguss|Amoonguss, L50, F|100/100
|switch|p2a: Rillaboom|Rillaboom, L50, M|100/100
|switch|p2b: Urshifu|Urshifu-Rapid-Strike, L50, M|100/100
|turn|1
|move|p1a: Incineroar|Hyper Voice|p2a: Rillaboom|[spread] p2a,p2b
|-damage|p2a: Rillaboom|70/100
|move|p2a: Rillaboom|Wood Hammer|p1a: Incineroar
|-damage|p1a: Incineroar|40/100
|-terastallize|p1a: Incineroar|Normal
|-status|p1a: Incineroar|brn
|replace|p1a: Zoroark|Zoroark-Hisui, L50, M
|-end|p1a: Zoroark|Illusion
|turn|2
|move|p1a: Zoroark|Shadow Ball|p2b: Urshifu
"""

LOG = HEAD + "|win|alice\n"

# the disguise's species also enters for real later: it stays sent out
LOG_DISGUISE_ENTERS = HEAD + """|switch|p1b: Incineroar|Incineroar, L50, M|100/100
|turn|3
|win|alice
"""


@pytest.fixture(scope="module")
def parsed():
    return BatchParser().parse_text(LOG, battle_id="illusion-test")


def _slot(parsed, name):
    return next(s for s in parsed.team_slots if s.player_side == "p1" and s.pokemon_name == name)


def test_revealed_pokemon_is_sent_out_and_lead(parsed):
    zoroark = _slot(parsed, "Zoroark-Hisui")
    assert zoroark.was_sent_out and zoroark.is_lead


def test_disguise_species_that_never_entered_is_not_sent_out(parsed):
    incineroar = _slot(parsed, "Incineroar")
    assert not incineroar.was_sent_out and not incineroar.is_lead


def test_lead_record_names_the_revealed_pokemon(parsed):
    assert ("Zoroark", "Zoroark-Hisui") in {(l.pokemon_name, l.species) for l in parsed.leads}
    assert "Incineroar" not in {l.species for l in parsed.leads}


def test_events_before_the_reveal_are_re_attributed(parsed):
    hyper_voice, wood_hammer, shadow_ball = parsed.moves
    assert (hyper_voice.pokemon_name, hyper_voice.species) == ("Zoroark", "Zoroark-Hisui")
    assert wood_hammer.target_name == "Zoroark"
    assert shadow_ball.species == "Zoroark-Hisui"
    on_rillaboom, on_zoroark = parsed.damages
    assert (on_rillaboom.attacker_pokemon, on_rillaboom.attacker_species) == ("Zoroark", "Zoroark-Hisui")
    assert (on_zoroark.defender_pokemon, on_zoroark.defender_species) == ("Zoroark", "Zoroark-Hisui")
    assert parsed.field_states[0].p1_left == "Zoroark"
    assert [(t.pokemon_name, t.species) for t in parsed.teras] == [("Zoroark", "Zoroark-Hisui")]
    assert [(s.pokemon_name, s.species) for s in parsed.statuses] == [("Zoroark", "Zoroark-Hisui")]


def test_other_slots_are_untouched(parsed):
    assert parsed.moves[1].species == "Rillaboom"
    assert parsed.damages[0].defender_species == "Rillaboom"
    assert parsed.field_states[0].p1_right == "Amoonguss"


def test_ko_scored_while_disguised_is_re_attributed():
    log = HEAD.replace("|-damage|p2a: Rillaboom|70/100", "|-damage|p2a: Rillaboom|0 fnt\n|faint|p2a: Rillaboom")
    parsed = BatchParser().parse_text(log + "|win|alice\n", battle_id="illusion-test-ko")
    (ko,) = parsed.kos
    assert (ko.killer_pokemon, ko.killer_species, ko.victim_species) == ("Zoroark", "Zoroark-Hisui", "Rillaboom")


def test_disguise_that_never_breaks_stays_the_impersonated_pokemon():
    head = HEAD.split("|replace|")[0]
    log = head + "|switch|p1a: Amoonguss|Amoonguss, L50, F|100/100\n|turn|2\n|win|alice\n"
    parsed = BatchParser().parse_text(log, battle_id="illusion-test-unbroken")
    assert parsed.moves[0].species == "Incineroar"
    assert _slot(parsed, "Incineroar").was_sent_out
    assert not _slot(parsed, "Zoroark-Hisui").was_sent_out


def test_disguise_species_that_also_entered_stays_sent_out():
    parsed = BatchParser().parse_text(LOG_DISGUISE_ENTERS, battle_id="illusion-test-2")
    incineroar = _slot(parsed, "Incineroar")
    assert incineroar.was_sent_out and not incineroar.is_lead
    assert _slot(parsed, "Zoroark-Hisui").was_sent_out
