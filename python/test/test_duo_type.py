"""Duo counter (#69 step 3): type matchup of a candidate against an opposing on-field duo."""
import pytest

from python.recommendation.duo_type import (ability_slug, duo_type_matchup, fighter, fighter_from_set, move_slug, score_of)
from python.recommendation.team_gaps import Mechanics

CHART = [["fire", "grass", 2.0], ["fire", "water", 0.5], ["fire", "fire", 0.5],
         ["water", "fire", 2.0], ["water", "water", 0.5], ["water", "grass", 0.5],
         ["grass", "water", 2.0], ["grass", "grass", 0.5], ["grass", "fire", 0.5],
         ["electric", "water", 2.0], ["electric", "ground", 0.0], ["normal", "ghost", 0.0],
         ["ghost", "ghost", 2.0], ["ghost", "normal", 0.0], ["fighting", "normal", 2.0]]
MOVES = [{"id": 1, "name": "tackle", "type": "normal", "power": 40, "damage_class": "physical"},
         {"id": 2, "name": "surf", "type": "water", "power": 90, "damage_class": "special"},
         {"id": 3, "name": "flamethrower", "type": "fire", "power": 90, "damage_class": "special"},
         {"id": 4, "name": "u-turn", "type": "bug", "power": 70, "damage_class": "physical"},
         {"id": 5, "name": "thunderbolt", "type": "electric", "power": 90, "damage_class": "special"},
         {"id": 6, "name": "night-shade", "type": "ghost", "power": None, "damage_class": "special", "fixed_damage": True},
         {"id": 7, "name": "low-kick", "type": "fighting", "power": None, "damage_class": "physical", "fixed_damage": False}]


def _form(pid, types, abilities=()):
    return {"poke_id": pid, "species": f"S{pid}", "form": f"s{pid}", "types": list(types),
            "base_stats": {s: 80 for s in ("hp", "atk", "def", "spatk", "spdef", "spe")},
            "abilities": list(abilities), "abilities_from": None, "learnsets": {}}


MECH = Mechanics({"forms": [_form(1, ["water"]), _form(2, ["fire"]), _form(3, ["grass"]), _form(4, ["ground"]),
                            _form(5, ["ghost"]), _form(6, ["normal"], ["scrappy"]), _form(7, ["grass"], ["flash-fire"]),
                            _form(10, ["water"])],
                  "moves": MOVES, "type_chart": CHART, "regulations": []})


def test_score_is_clipped_log2_with_immunity_at_minus_one():
    assert [score_of(m) for m in (4, 2, 1, 0.5, 0.25, 0.125, 0)] == [1.0, 0.5, 0.0, -0.5, -1.0, -1.0, -1.0]


def test_water_candidate_against_two_fire_pokemon_scores_offense_and_defense():
    c = fighter(1, None, "", [2])                              # water, Surf
    duo = [fighter(2, None, "", [3]), fighter(2, None, "", [3])]   # fire, Flamethrower
    r = duo_type_matchup(MECH, c, duo)
    assert r.offense == pytest.approx(0.5)                     # Surf x2 on each
    assert r.defense == pytest.approx(0.5)                     # Flamethrower x0.5 on water
    assert r.value == pytest.approx(0.5)
    assert [(h.move, h.multiplier) for h in r.hits] == [("surf", 2.0), ("surf", 2.0)]
    assert [h.target for h in r.threats] == [1, 1]
    assert r.stab_only == [] and r.unknown == []


def test_the_best_move_is_kept_on_each_member_separately():
    c = fighter(10, None, "", [2, 3])                          # Surf + Flamethrower
    r = duo_type_matchup(MECH, c, [fighter(2, None, "", [3]), fighter(3, None, "", [3])])
    assert [(h.move, h.multiplier) for h in r.hits] == [("surf", 2.0), ("flamethrower", 2.0)]
    assert r.offense == pytest.approx(0.5)
    assert r.defense == pytest.approx(0.5)                     # both members' Flamethrower x0.5 on water


def test_a_threat_super_effective_on_the_candidate_lowers_defense():
    c = fighter(3, None, "", [1])                              # grass, Tackle only
    r = duo_type_matchup(MECH, c, [fighter(2, None, "", [3]), fighter(1, None, "", [2])])
    assert [t.multiplier for t in r.threats] == [2.0, 0.5]     # Flamethrower x2, Surf x0.5 on grass
    assert r.defense == pytest.approx(-(0.5 - 0.5) / 2)
    assert r.offense == pytest.approx(0.0)


def test_abilities_count_through_type_calc():
    duo = [fighter(5, None), fighter(7, None, "Flash Fire", [3])]
    tackle = duo_type_matchup(MECH, fighter(1, None, "", [1]), duo)
    assert tackle.hits[0].multiplier == 0.0                    # Normal on Ghost
    scrappy = duo_type_matchup(MECH, fighter(6, None, "Scrappy", [1]), duo)
    assert scrappy.hits[0].multiplier == 1.0                   # Scrappy hits Ghost
    fire = duo_type_matchup(MECH, fighter(2, None, "", [3]), duo)
    assert fire.hits[1].multiplier == 0.0                      # Flash Fire immunity, grass otherwise x2


def test_no_damaging_move_falls_back_to_stab_and_is_flagged():
    r = duo_type_matchup(MECH, fighter(1, None, "", [99]), [fighter(2, None), fighter(4, None, "", [5])])
    assert r.stab_only == [1, 2]                               # move 99 unknown; member 2 without moves
    assert [(h.move, h.multiplier) for h in r.hits] == [("water", 2.0), ("water", 1.0)]
    assert r.threats[0].move == "fire"


def test_an_unknown_form_gives_no_value():
    r = duo_type_matchup(MECH, fighter(999, None, "", [2]), [fighter(2, None), fighter(3, None)])
    assert r.value is None and r.unknown == [999]


def test_a_duo_is_exactly_two_fighters():
    with pytest.raises(ValueError):
        duo_type_matchup(MECH, fighter(1, None), [fighter(2, None)])


def test_fighter_from_set_maps_showdown_names_and_picks_the_ability():
    s = {"abilities": [{"name": "Flash Fire", "n": 300, "share": 0.5}],
         "moves": [{"name": "Flamethrower", "n": 500, "share": 0.8}, {"name": "Protect", "n": 400, "share": 0.6},
                   {"name": "U-turn", "n": 200, "share": 0.3}]}
    f = fighter_from_set(MECH, 7, None, s)
    assert f.ability == "flash-fire" and f.moves == (3, 4)     # Protect is not a damaging move: left out
    assert fighter_from_set(MECH, 6, None, None).ability == "scrappy"   # the form's only ability
    assert fighter_from_set(MECH, 1, None, {}).ability == "" and fighter_from_set(MECH, 1, None, {}).moves == ()


def test_a_species_level_common_set_keeps_only_what_the_form_has():
    shadow = {**_form(20, ["ghost"], ["as-one-spectrier", "unnerve"]),     # two abilities: no only-ability fallback
              "learnsets": {"sv": {"moves": [1, 4], "version_group": "sv", "poke_id": 20}}}
    mech = Mechanics({"forms": [shadow], "moves": MOVES, "type_chart": CHART, "regulations": []})
    s = {"abilities": [{"name": "As One (Glastrier)", "n": 900, "share": 0.5}, {"name": "As One (Spectrier)", "n": 800, "share": 0.4}],
         "moves": [{"name": "Surf", "n": 900, "share": 0.5}, {"name": "U-turn", "n": 500, "share": 0.3}]}
    f = fighter_from_set(mech, 20, 20, s, "sv")
    assert f.ability == "as-one-spectrier"                     # the other form's ability is left out
    assert f.moves == (4,)                                     # Surf is not in this form's learnset
    assert fighter_from_set(mech, 20, 20, s).moves == (2, 4)   # no version group: no learnset filter
    assert fighter_from_set(mech, 20, 20, s, "champions").moves == (2, 4)   # no own learnset there: no filter


def test_ability_slug():
    assert [ability_slug(n) for n in ("As One (Spectrier)", "Flash Fire", "Mind's Eye")] ==         ["as-one-spectrier", "flash-fire", "minds-eye"]


def test_move_slug():
    assert [move_slug(n) for n in ("U-turn", "Sludge Bomb", "King's Shield", "Mr. Move")] == \
        ["u-turn", "sludge-bomb", "kings-shield", "mr-move"]


def test_moves_without_a_base_power_are_mapped_from_the_common_set():
    """#103: Low Kick (weight-based power) and Night Shade (level-based damage) are in calc_master with power null."""
    f = fighter_from_set(MECH, 6, None, {"moves": [{"name": "Low Kick"}, {"name": "Night Shade"}]})
    assert f.moves == (7, 6)


def test_a_variable_power_move_keeps_its_type_effectiveness():
    r = duo_type_matchup(MECH, fighter(1, None, "", [7]), [fighter(6, None), fighter(2, None)])
    assert r.hits[0].multiplier == 2.0                         # Low Kick x2 on Normal
    assert r.stab_only == [6, 2]


def test_a_fixed_damage_move_is_neutral_unless_the_target_is_immune():
    """Night Shade deals the user's level whatever the typing: x1 on Ghost (not x2), x0 on Normal."""
    r = duo_type_matchup(MECH, fighter(1, None, "", [6]), [fighter(5, None), fighter(6, None)])
    assert [(h.move, h.multiplier) for h in r.hits] == [("night-shade", 1.0), ("night-shade", 0.0)]


# --- Tera (#104) ----------------------------------------------------------------------------------------------------
def test_fighter_from_set_takes_the_most_used_tera_type():
    s = {"tera_types": [{"name": "Grass", "n": 600, "share": 0.6}, {"name": "Fire", "n": 400, "share": 0.4}]}
    assert fighter_from_set(MECH, 1, None, s).tera == "grass"
    assert fighter_from_set(MECH, 1, None, {}).tera == "" and fighter(1, None).tera == ""


def test_with_tera_the_candidate_defends_with_its_tera_type_only():
    c = fighter(1, None, "", [2], tera="Grass")                       # water, Surf, Tera Grass
    duo = [fighter(2, None, "", [3]), fighter(2, None, "", [3])]       # fire, Flamethrower
    base, tera = duo_type_matchup(MECH, c, duo), duo_type_matchup(MECH, c, duo, tera=True)
    assert base.tera is None and base.value == pytest.approx(0.5)      # opt-in: the Tera type is ignored by default
    assert tera.tera == "grass"
    assert [t.multiplier for t in tera.threats] == [2.0, 2.0]          # Flamethrower x2 on Grass, no longer x0.5 on Water
    assert tera.offense == pytest.approx(0.5)                          # Surf x2: Tera does not change a type multiplier
    assert tera.defense == pytest.approx(-0.5) and tera.value == pytest.approx(0.0)


def test_tera_keeps_the_ability_and_stellar_keeps_the_base_types():
    duo = [fighter(2, None, "", [3]), fighter(1, None, "", [2])]       # Flamethrower, Surf
    ff = duo_type_matchup(MECH, fighter(7, None, "Flash Fire", [3], tera="Water"), duo, tera=True)
    assert [t.multiplier for t in ff.threats] == [0.0, 0.5]            # Flash Fire still blocks Fire; Surf x0.5 on Tera Water
    c = fighter(1, None, "", [2], tera="Stellar")
    stellar, base = duo_type_matchup(MECH, c, duo, tera=True), duo_type_matchup(MECH, c, duo)
    assert stellar.tera == "stellar" and stellar.value == base.value


def test_tera_without_a_tera_type_is_the_base_value_and_the_duo_never_terastallizes():
    duo = [fighter(3, None, "", [3], tera="Water"), fighter(2, None, "", [3], tera="Grass")]
    c = fighter(1, None, "", [2])
    r, base = duo_type_matchup(MECH, c, duo, tera=True), duo_type_matchup(MECH, c, duo)
    assert r.tera is None and r.value == base.value
    assert [h.multiplier for h in r.hits] == [0.5, 2.0]                # Surf on base Grass and base Fire


def test_a_form_with_a_fixed_tera_type_ignores_the_species_common_set():
    """Ogerpon's masks Terastallize only into their own type, Terapagos only into Stellar: a game rule, so no n."""
    mech = Mechanics({"forms": [{**_form(10273, ["grass", "water"]), "form": "ogerpon-wellspring-mask"},
                                {**_form(1024, ["normal"]), "form": "terapagos"}],
                      "moves": MOVES, "type_chart": CHART, "regulations": []})
    s = {"tera_types": [{"name": "Grass", "n": 900, "share": 0.9}]}
    w = fighter_from_set(mech, 1017, 10273, s)
    assert (w.tera, w.tera_n) == ("water", None)
    assert fighter_from_set(mech, 1024, None, {}).tera == "stellar"
    other = fighter_from_set(MECH, 1, None, s)
    assert (other.tera, other.tera_n) == ("grass", 900)                # observed: the Tera events behind the type


# ---------- Variable-type moves (#118, opt-in: move_types=True) ----------
VT_MOVES = MOVES + [{"id": 851, "name": "tera-blast", "type": "normal", "power": 80, "damage_class": "special"}]
VT_CHART = CHART + [["fairy", "fighting", 2.0], ["fairy", "fire", 0.5]]
VT = Mechanics({"forms": [_form(1, ["water"]), _form(2, ["fire"]), _form(5, ["ghost"]),
                          _form(8, ["fighting"]), _form(9, ["fairy"], ["pixilate"])],
                "moves": VT_MOVES, "type_chart": VT_CHART, "regulations": []})


def test_tera_blast_takes_the_candidates_tera_type_only_when_terastallized():
    c = fighter(1, None, "", [851], tera="Water")
    duo = [fighter(2, None), fighter(5, None)]                         # Fire, Ghost
    tb = duo_type_matchup(VT, c, duo, tera=True, move_types=True)
    assert [(h.move, h.multiplier) for h in tb.hits] == [("tera-blast", 2.0), ("tera-blast", 1.0)]
    listed = duo_type_matchup(VT, c, duo, tera=True)                  # opt-in: listed Normal by default
    assert [h.multiplier for h in listed.hits] == [1.0, 0.0]
    no_tera = duo_type_matchup(VT, c, duo, move_types=True)           # not Terastallized: Normal
    assert [h.multiplier for h in no_tera.hits] == [1.0, 0.0]


def test_stellar_tera_blast_hits_every_untera_type_neutrally():
    c = fighter(1, None, "", [851], tera="Stellar")
    r = duo_type_matchup(VT, c, [fighter(5, None), fighter(2, None)], tera=True, move_types=True)
    assert [h.multiplier for h in r.hits] == [1.0, 1.0]               # the Ghost no longer immune
    rowed = Mechanics({"forms": list(VT.forms.values()), "moves": VT_MOVES,
                       "type_chart": VT_CHART + [["stellar", "ghost", 0.0]], "regulations": []})
    explicit = duo_type_matchup(rowed, c, [fighter(5, None), fighter(2, None)], tera=True, move_types=True)
    assert [h.multiplier for h in explicit.hits] == [1.0, 1.0]        # x1 by rule, not by a missing chart row


def test_pixilate_changes_tera_blast_only_while_it_is_normal():
    duo = [fighter(8, None), fighter(5, None)]                         # Fighting, Ghost
    c = fighter(9, None, "Pixilate", [851], tera="Normal")
    base = duo_type_matchup(VT, c, duo, tera=False, move_types=True)
    assert [h.multiplier for h in base.hits] == [2.0, 1.0]            # Normal -> Fairy
    tera = duo_type_matchup(VT, c, duo, tera=True, move_types=True)
    assert [h.multiplier for h in tera.hits] == [1.0, 0.0]            # Tera Normal stays Normal: Pixilate no longer applies


FORM_MOVES = MOVES + [{"id": 904, "name": "ivy-cudgel", "type": "grass", "power": 100, "damage_class": "physical"},
                      {"id": 873, "name": "raging-bull", "type": "normal", "power": 90, "damage_class": "physical"}]
FORMS = Mechanics({"forms": [_form(2, ["fire"]), _form(3, ["grass"]), _form(5, ["ghost"]),
                             {**_form(1017, ["grass"]), "form": "ogerpon"},
                             {**_form(10273, ["grass", "water"]), "form": "ogerpon-wellspring-mask"},
                             {**_form(10274, ["grass", "fire"]), "form": "ogerpon-hearthflame-mask"},
                             {**_form(10275, ["grass", "rock"]), "form": "ogerpon-cornerstone-mask"},
                             {**_form(10252, ["fighting", "water"]), "form": "tauros-paldea-aqua-breed"},
                             {**_form(128, ["normal"]), "form": "tauros"},
                             {**_form(10250, ["fighting"]), "form": "tauros-paldea-combat-breed"},
                             {**_form(10251, ["fighting", "fire"]), "form": "tauros-paldea-blaze-breed"}],
                   "moves": FORM_MOVES, "type_chart": CHART + [["rock", "fire", 2.0]], "regulations": []})


def test_ivy_cudgel_takes_the_type_of_ogerpons_mask():
    duo = [fighter(2, None), fighter(3, None)]                         # Fire, Grass
    well = duo_type_matchup(FORMS, fighter(1017, 10273, "", [904]), duo, move_types=True)
    assert [h.multiplier for h in well.hits] == [2.0, 0.5]            # Water
    hearth = duo_type_matchup(FORMS, fighter(1017, 10274, "", [904]), duo, move_types=True)
    assert [h.multiplier for h in hearth.hits] == [0.5, 2.0]          # Fire
    corner = duo_type_matchup(FORMS, fighter(1017, 10275, "", [904]), duo, move_types=True)
    assert corner.hits[0].move == "ivy-cudgel" and corner.hits[0].multiplier == 2.0   # Rock on Fire
    teal = duo_type_matchup(FORMS, fighter(1017, None, "", [904]), duo, move_types=True)
    assert [h.multiplier for h in teal.hits] == [0.5, 0.5]            # Grass, its listed type
    listed = duo_type_matchup(FORMS, fighter(1017, 10273, "", [904]), duo)
    assert [h.multiplier for h in listed.hits] == [0.5, 0.5]          # opt-in


def test_raging_bull_takes_the_type_of_tauros_paldeas_breed_also_as_a_threat():
    c = fighter(3, None)                                               # Grass, STAB only
    duo = [fighter(128, 10251, "", [873]), fighter(128, 10250, "", [873])]   # Blaze, Combat breeds
    r = duo_type_matchup(FORMS, c, duo, move_types=True)
    assert [t.multiplier for t in r.threats] == [2.0, 1.0]            # Fire on Grass; Fighting on Grass
    aqua = duo_type_matchup(FORMS, fighter(128, 10252, "", [873]), [fighter(2, None), fighter(3, None)], move_types=True)
    assert [h.multiplier for h in aqua.hits] == [2.0, 0.5]            # Water
    tauros = duo_type_matchup(FORMS, fighter(128, None, "", [873]), [fighter(5, None), fighter(2, None)],
                              move_types=True)
    assert tauros.hits[0].multiplier == 0.0                            # Kantonian Tauros: Normal, on Ghost


RD = Mechanics({"forms": [_form(2, ["fire"]), _form(3, ["grass"]), _form(5, ["ghost"]),
                          {**_form(741, ["fire", "flying"]), "form": "oricorio-baile"},
                          {**_form(10125, ["ghost", "flying"]), "form": "oricorio-sensu"}],
                "moves": MOVES + [{"id": 686, "name": "revelation-dance", "type": "normal", "power": 90,
                                  "damage_class": "special"}],
                "type_chart": CHART, "regulations": []})


def test_revelation_dance_takes_the_users_first_type_or_its_tera_type():
    duo = [fighter(3, None), fighter(2, None)]                         # Grass, Fire
    baile = fighter(741, None, "Dancer", [686], tera="Water")
    assert [h.multiplier for h in duo_type_matchup(RD, baile, duo, move_types=True).hits] == [2.0, 0.5]   # Fire
    tera = duo_type_matchup(RD, baile, duo, tera=True, move_types=True)
    assert [h.multiplier for h in tera.hits] == [0.5, 2.0]            # Tera Water
    stellar = fighter(741, None, "Dancer", [686], tera="Stellar")
    assert [h.multiplier for h in duo_type_matchup(RD, stellar, duo, tera=True, move_types=True).hits] == [2.0, 0.5]
    assert [h.multiplier for h in duo_type_matchup(RD, baile, duo).hits] == [1.0, 1.0]   # opt-in: Normal


def test_a_duo_members_revelation_dance_is_its_first_type():
    r = duo_type_matchup(RD, fighter(5, None), [fighter(741, 10125, "Dancer", [686]), fighter(2, None)], move_types=True)
    assert r.threats[0].multiplier == 2.0                              # Sensu: Ghost on Ghost


def test_item_and_weather_dependent_moves_keep_their_listed_type_and_ignore_ate():
    """Judgment / Multi-Attack / Techno Blast need the held item, Weather Ball the weather: listed type, and Showdown's
    noModifyType keeps -ate / Normalize off them."""
    mech = Mechanics({"forms": [_form(8, ["fighting"]), _form(5, ["ghost"]), _form(9, ["fairy"], ["pixilate"]),
                                {**_form(493, ["normal"]), "form": "arceus"}],
                      "moves": MOVES + [{"id": 311, "name": "weather-ball", "type": "normal", "power": 50,
                                         "damage_class": "special"},
                                        {"id": 449, "name": "judgment", "type": "normal", "power": 100,
                                         "damage_class": "special"}],
                      "type_chart": VT_CHART, "regulations": []})
    duo = [fighter(8, None), fighter(5, None)]                         # Fighting, Ghost
    wb = duo_type_matchup(mech, fighter(9, None, "Pixilate", [311]), duo, move_types=True)
    assert [h.multiplier for h in wb.hits] == [1.0, 0.0]              # Normal, not Fairy
    assert [h.multiplier for h in duo_type_matchup(mech, fighter(9, None, "Pixilate", [311]), duo).hits] == [2.0, 1.0]
    judgment = duo_type_matchup(mech, fighter(493, None, "Multitype", [449]), duo, move_types=True)
    assert [h.multiplier for h in judgment.hits] == [1.0, 0.0]        # no plate known: Normal


# ---------- Weather and terrain from the duo's setters (#119, opt-in: field=True) ----------
FIELD = Mechanics({"forms": [_form(1, ["water"]), _form(2, ["fire"]), _form(3, ["grass"]),
                             _form(324, ["fire"], ["drought"]), _form(279, ["water", "flying"], ["drizzle"])],
                   "moves": MOVES, "type_chart": CHART, "regulations": []})


def test_sun_from_the_duos_drought_powers_fire_and_weakens_water():
    c = fighter(1, None, "", [2])                                      # Water, Surf
    duo = [fighter(324, None, "Drought", [3]), fighter(3, None)]       # Torkoal (Flamethrower), Grass
    r = duo_type_matchup(FIELD, c, duo, field=True)
    assert r.weather == "sun" and r.terrain is None
    assert [h.multiplier for h in r.hits] == [1.0, 0.25]              # Surf x2 x0.5 on Fire; x0.5 x0.5 on Grass
    assert r.threats[0].multiplier == 0.75                             # Flamethrower x0.5 x1.5 on Water
    off = duo_type_matchup(FIELD, c, duo)                              # opt-in
    assert off.weather is None and [h.multiplier for h in off.hits] == [2.0, 0.5]


def test_rain_from_a_move_in_the_common_set_and_only_the_duo_sets_the_field():
    s = {"abilities": [{"name": "Water Absorb", "n": 500}], "moves": [{"name": "Rain Dance", "n": 400},
                                                                      {"name": "Surf", "n": 300}]}
    pelipper = fighter_from_set(FIELD, 1, None, s)                     # a status move (not in calc_master), read by name
    assert pelipper.field_moves == ("rain-dance",)
    c = fighter(324, None, "Drought", [3])                             # the candidate's Drought is ignored
    r = duo_type_matchup(FIELD, c, [pelipper, fighter(3, None)], field=True)
    assert r.weather == "rain"
    assert [h.multiplier for h in r.hits] == [0.25, 1.0]              # Flamethrower x0.5 x0.5 on Water; x2 x0.5 on Grass
    assert r.threats[0].multiplier == 3.0                              # Surf x2 x1.5 on Fire


def test_an_ability_setter_beats_a_move_setter_then_the_first_member():
    sunny = fighter(3, None, "", field_moves=["Sunny Day"])
    drizzle = fighter(279, None, "Drizzle")
    c = fighter(2, None, "", [3])
    assert duo_type_matchup(FIELD, c, [sunny, drizzle], field=True).weather == "rain"
    assert duo_type_matchup(FIELD, c, [fighter(324, None, "Drought"), drizzle], field=True).weather == "sun"


WB = Mechanics({"forms": [_form(2, ["fire"]), _form(3, ["grass"]), _form(5, ["ghost"]), _form(9, ["fairy"], ["pixilate"]),
                          _form(324, ["fire"], ["drought"]), _form(449, ["ground"], ["sand-stream"])],
                "moves": MOVES + [{"id": 311, "name": "weather-ball", "type": "normal", "power": 50,
                                   "damage_class": "special"}],
                "type_chart": CHART + [["rock", "fire", 2.0], ["ice", "grass", 2.0], ["ice", "fire", 0.5]],
                "regulations": []})


def test_weather_ball_takes_the_weathers_type_and_ignores_ate():
    c = fighter(9, None, "Pixilate", [311])                            # Fairy, Pixilate, Weather Ball
    sun = duo_type_matchup(WB, c, [fighter(324, None, "Drought"), fighter(3, None)], field=True)
    assert [h.multiplier for h in sun.hits] == [1.5, 6.0]              # Fire, power x2: x0.5 x1.5 x2 on Fire, x2 x1.5 x2 on Grass
    sand = duo_type_matchup(WB, c, [fighter(449, None, "Sand Stream"), fighter(2, None)], field=True)
    assert sand.weather == "sand" and [h.multiplier for h in sand.hits] == [2.0, 4.0]   # Rock x2 power: on Ground, on Fire
    snow = duo_type_matchup(WB, c, [fighter(3, None, "", field_moves=["Snowscape"]), fighter(5, None)], field=True)
    assert [h.multiplier for h in snow.hits] == [4.0, 2.0]             # Ice x2 power, so the Ghost is hit
    none = duo_type_matchup(WB, c, [fighter(3, None), fighter(5, None)], field=True)
    assert [h.multiplier for h in none.hits] == [1.0, 1.0]             # no weather: as without field (listed Normal, -ate
                                                                       # applies unless move_types=True)


def test_cloud_nine_or_air_lock_on_the_field_cancels_the_weather():
    c = fighter(1, None, "Air Lock", [2])                              # Water, Surf
    r = duo_type_matchup(FIELD, c, [fighter(324, None, "Drought", [3]), fighter(3, None)], field=True)
    assert r.weather is None and [h.multiplier for h in r.hits] == [2.0, 0.5]
    r = duo_type_matchup(FIELD, fighter(1, None, "", [2]), [fighter(324, None, "Drought"), fighter(3, None, "Cloud Nine")],
                         field=True)
    assert r.weather is None and r.hits[0].multiplier == 2.0


TERRAIN = Mechanics({"forms": [_form(1, ["water"]), _form(3, ["grass"]), _form(16, ["water", "flying"]),
                               _form(92, ["water"], ["levitate"]), _form(871, ["electric"], ["electric-surge"]),
                               _form(858, ["psychic", "fairy"], ["magic-bounce"]), _form(149, ["dragon"]),
                               _form(876, ["psychic"], ["psychic-surge"])],
                     "moves": MOVES + [{"id": 82, "name": "dragon-pulse", "type": "dragon", "power": 85,
                                        "damage_class": "special"},
                                       {"id": 94, "name": "psychic", "type": "psychic", "power": 90,
                                        "damage_class": "special"}],
                     "type_chart": CHART + [["dragon", "dragon", 2.0]], "regulations": []})


def test_electric_terrain_boosts_a_grounded_attackers_electric_moves():
    duo = [fighter(871, None, "Electric Surge"), fighter(1, None)]     # Electric, Water
    r = duo_type_matchup(TERRAIN, fighter(1, None, "", [5]), duo, field=True)
    assert r.terrain == "electric" and r.weather is None
    assert r.hits[1].multiplier == pytest.approx(2.6)                  # Thunderbolt x2 x1.3 on Water
    flying = duo_type_matchup(TERRAIN, fighter(16, None, "", [5]), duo, field=True)
    assert flying.hits[1].multiplier == 2.0                            # a Flying attacker is not grounded
    levitate = duo_type_matchup(TERRAIN, fighter(92, None, "Levitate", [5]), duo, field=True)
    assert levitate.hits[1].multiplier == 2.0
    assert duo_type_matchup(TERRAIN, fighter(1, None, "", [5]), duo).hits[1].multiplier == 2.0   # opt-in


def test_psychic_terrain_from_a_surge_ability_boosts_psychic_moves():
    r = duo_type_matchup(TERRAIN, fighter(1, None, "", [94]), [fighter(876, None, "Psychic Surge"), fighter(1, None)],
                         field=True)
    assert r.terrain == "psychic" and r.hits[1].multiplier == pytest.approx(1.3)


def test_misty_terrain_halves_dragon_moves_on_a_grounded_target():
    duo = [fighter(858, None, "Magic Bounce", field_moves=["Misty Terrain"]), fighter(149, None, "", [82])]
    r = duo_type_matchup(TERRAIN, fighter(149, None, "", [82]), duo, field=True)
    assert r.terrain == "misty"
    assert r.threats[1].multiplier == 1.0                              # Dragon Pulse x2 x0.5 on the grounded Dragon
    assert r.hits[1].multiplier == 1.0                                 # and the candidate's on the Dragon
    flying = duo_type_matchup(TERRAIN, fighter(16, None, "", [5]), duo, field=True)
    assert flying.threats[1].multiplier == 1.0                         # not grounded: Dragon x1 (no halving needed)


def test_a_candidate_terastallized_into_flying_is_not_grounded():
    duo = [fighter(871, None, "Electric Surge"), fighter(1, None)]
    c = fighter(1, None, "", [5], tera="Flying")
    assert duo_type_matchup(TERRAIN, c, duo, field=True, tera=True).hits[1].multiplier == 2.0
    assert duo_type_matchup(TERRAIN, c, duo, field=True).hits[1].multiplier == pytest.approx(2.6)


def test_terrain_pulse_takes_the_terrains_type_for_a_grounded_user():
    mech = Mechanics({"forms": list(TERRAIN.forms.values()) + [_form(9, ["fairy"], ["pixilate"])],
                      "moves": MOVES + [{"id": 805, "name": "terrain-pulse", "type": "normal", "power": 50,
                                         "damage_class": "special"}],
                      "type_chart": CHART + [["fairy", "dragon", 2.0]], "regulations": []})
    duo = [fighter(871, None, "Electric Surge"), fighter(1, None)]     # Electric Terrain; Water
    r = duo_type_matchup(mech, fighter(9, None, "Pixilate", [805]), duo, field=True)
    assert r.hits[1].multiplier == pytest.approx(5.2)                  # Electric x2 x1.3, power x2, Pixilate ignored
    assert duo_type_matchup(mech, fighter(16, None, "", [805]), duo, field=True).hits[1].multiplier == 1.0   # airborne: Normal
    misty = [fighter(1, None, field_moves=["Misty Terrain"]), fighter(149, None)]
    assert duo_type_matchup(mech, fighter(1, None, "", [805]), misty, field=True).hits[1].multiplier == 4.0  # Fairy on Dragon, power x2


def test_grassy_terrain_from_the_common_sets_ability_boosts_grass_moves():
    mech = Mechanics({"forms": [_form(1, ["water"]), _form(3, ["grass"]), _form(16, ["water", "flying"]),
                                _form(812, ["grass"], ["overgrow", "grassy-surge"])],
                      "moves": MOVES + [{"id": 202, "name": "giga-drain", "type": "grass", "power": 75,
                                         "damage_class": "special"}],
                      "type_chart": CHART, "regulations": []})
    s = {"abilities": [{"name": "Grassy Surge", "n": 900}], "moves": [{"name": "Grassy Glide", "n": 800}]}
    rillaboom = fighter_from_set(mech, 812, None, s)                   # the most revealed ability: a setter
    r = duo_type_matchup(mech, fighter(3, None, "", [202]), [rillaboom, fighter(1, None)], field=True)
    assert r.terrain == "grassy" and r.hits[1].multiplier == pytest.approx(2.6)   # Giga Drain x2 x1.3 on Water
    airborne = duo_type_matchup(mech, fighter(16, None, "", [202]), [rillaboom, fighter(1, None)], field=True)
    assert airborne.hits[1].multiplier == 2.0


# ---------- Items on the field (#119): Utility Umbrella, Air Balloon, Iron Ball ----------
def test_utility_umbrella_cancels_sun_on_hits_the_holder_takes_and_its_weather_ball():
    duo = [fighter(324, None, "Drought", [3]), fighter(3, None)]       # sun; Flamethrower
    c = fighter(1, None, "", [2], item="Utility Umbrella")             # Water, Surf
    r = duo_type_matchup(FIELD, c, duo, field=True, items=True)
    assert r.threats[0].multiplier == 0.5                              # Flamethrower on the holder: no x1.5
    assert r.hits[0].multiplier == 1.0                                 # its Surf on a target without one: still x0.5
    wb = duo_type_matchup(WB, fighter(3, None, "", [311], item="utility-umbrella"),
                          [fighter(324, None, "Drought"), fighter(5, None)], field=True, items=True)
    assert [h.multiplier for h in wb.hits] == [1.0, 0.0]              # the holder's Weather Ball: Normal, power x1
    sand = duo_type_matchup(WB, fighter(3, None, "", [311], item="utility-umbrella"),
                            [fighter(449, None, "Sand Stream"), fighter(2, None)], field=True, items=True)
    assert sand.hits[1].multiplier == 4.0                              # sand is not cancelled: Rock x2, power x2


def test_air_balloon_and_iron_ball_decide_grounding_and_ground_hits():
    duo = [fighter(871, None, "Electric Surge"), fighter(1, None)]
    balloon = duo_type_matchup(TERRAIN, fighter(1, None, "", [5], item="Air Balloon"), duo, field=True, items=True)
    assert balloon.hits[1].multiplier == 2.0                           # not grounded: no x1.3
    ball = duo_type_matchup(TERRAIN, fighter(16, None, "", [5], item="Iron Ball"), duo, field=True, items=True)
    assert ball.hits[1].multiplier == pytest.approx(2.6)               # grounded Flying: x1.3


def test_fighter_from_set_takes_the_most_used_item():
    s = {"items": [{"name": "Utility Umbrella", "n": 300, "share": 0.6}, {"name": "Sitrus Berry", "n": 120}]}
    assert fighter_from_set(FIELD, 1, None, s).item == "utility-umbrella"
    assert fighter_from_set(FIELD, 1, None, {}).item == ""


def test_a_setter_move_counts_only_when_revealed_often_enough_and_learnable():
    rare = {"moves": [{"name": "Sunny Day", "n": 120, "share": 0.05}, {"name": "Rain Dance", "n": 600, "share": 0.6}]}
    assert fighter_from_set(FIELD, 1, None, rare).field_moves == ("rain-dance",)   # share < MIN_SETTER_SHARE dropped
    mech = Mechanics({"forms": [{**_form(1, ["water"]), "learnsets": {
                          "sv": {"moves": [2], "field_moves": ["sunny-day"], "version_group": "sv", "poke_id": 1}}}],
                      "moves": MOVES, "type_chart": CHART, "regulations": []})
    s = {"moves": [{"name": "Rain Dance", "n": 600, "share": 0.6}, {"name": "Sunny Day", "n": 500, "share": 0.5}]}
    assert fighter_from_set(mech, 1, None, s, "sv").field_moves == ("sunny-day",)    # the form cannot learn Rain Dance
    assert fighter_from_set(mech, 1, None, s).field_moves == ("rain-dance", "sunny-day")   # no group: not filtered


# ---------- Held items, opt-in (#120): items=True ----------
def test_held_items_change_nothing_without_items_true():
    duo = [fighter(324, None, "Drought", [3]), fighter(3, None)]       # sun; Flamethrower
    c = fighter(1, None, "", [2], item="Utility Umbrella")
    assert duo_type_matchup(FIELD, c, duo, field=True).threats[0].multiplier == 0.75    # x0.5 x1.5: item ignored
    assert duo_type_matchup(FIELD, c, duo, field=True, items=True).threats[0].multiplier == 0.5


def test_a_resist_berry_halves_the_super_effective_hit_its_holder_takes():
    r = duo_type_matchup(MECH, fighter(1, None, "", [2]), [fighter(2, None, item="Passho Berry"), fighter(2, None)],
                         items=True)
    assert [h.multiplier for h in r.hits] == [1.0, 2.0]                # Surf on the Passho holder: x2 x0.5
    occa = fighter(3, None, "", [2], item="occa-berry")                # Grass candidate, Occa Berry
    duo = [fighter(2, None, "", [3]), fighter(2, None, "Unnerve", [3])]
    t = duo_type_matchup(MECH, occa, duo, items=True)
    assert [h.multiplier for h in t.threats] == [1.0, 2.0]             # Unnerve: the berry is not eaten
    assert duo_type_matchup(MECH, occa, duo).threats[0].multiplier == 2.0   # without items=True


def test_ring_target_lets_the_candidates_immune_typing_be_hit():
    duo = [fighter(2, None, "", [5]), fighter(2, None)]                # Thunderbolt; Ground candidate (4)
    assert duo_type_matchup(MECH, fighter(4, None, item="Ring Target"), duo, items=True).threats[0].multiplier == 1.0
    assert duo_type_matchup(MECH, fighter(4, None, item="Ring Target"), duo).threats[0].multiplier == 0.0


def test_chilan_berry_halves_a_neutral_normal_hit_and_a_resist_berry_not_a_neutral_one():
    r = duo_type_matchup(MECH, fighter(1, None, "", [1]), [fighter(3, None, item="Chilan Berry"), fighter(3, None)],
                         items=True)
    assert [h.multiplier for h in r.hits] == [0.5, 1.0]                # Tackle x1, x0.5 on the Chilan holder
    r = duo_type_matchup(MECH, fighter(1, None, "", [2]), [fighter(6, None, item="Passho Berry"), fighter(2, None)],
                         items=True)
    assert r.hits[0].multiplier == 1.0                                 # Surf x1 on a Normal type: Passho not eaten


def test_a_resist_berry_reads_the_type_effectiveness_before_thick_fat():
    # #126: Thick Fat halves the attack stat in game, not type effectiveness: Occa Berry still sees Fire x2
    tank = fighter(3, None, "Thick Fat", [2], item="Occa Berry")       # Grass candidate
    duo = [fighter(2, None, "", [3]), fighter(2, None, "Mold Breaker", [3])]   # Flamethrower
    t = duo_type_matchup(MECH, tank, duo, items=True)
    assert [h.multiplier for h in t.threats] == [0.5, 1.0]             # x2 x0.5 Thick Fat x0.5 berry; Mold Breaker: x2 x0.5
    assert duo_type_matchup(MECH, tank, duo).threats[0].multiplier == 1.0    # no items: Thick Fat only
