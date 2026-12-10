"""Damage rolls checked against a reference calculator (#59).

Source: @smogon/calc 0.10.0 (npm), `calculate(Generations.get(9), ...)`, level 50, IVs 31, no items, abilities that do
not change damage, no field effects; the 16 rolls are copied from `result.damage` (computed 2026-11-30). Base stats
are the ones that calculator uses for the species named. Seam: calc_facade.calculate (what the calc page calls).
"""
import pytest

from python.calculations.calc_facade import calculate

STATS = ("hp", "atk", "def", "spatk", "spdef", "spe")
NATURE = {"adamant": ("atk", "spatk"), "modest": ("spatk", "atk"), "calm": ("spdef", "atk"),
          "careful": ("spdef", "spatk"), "bold": ("def", "atk"), "hardy": (None, None)}
BASE = {"garchomp": (["dragon", "ground"], [108, 130, 95, 80, 85, 102]),
        "heatran": (["fire", "steel"], [91, 90, 106, 130, 106, 77]),
        "flutter-mane": (["ghost", "fairy"], [55, 55, 55, 135, 135, 135]),
        "rillaboom": (["grass"], [100, 125, 90, 60, 70, 85]),
        "incineroar": (["fire", "dark"], [95, 115, 90, 80, 90, 60]),
        "amoonguss": (["grass", "poison"], [114, 85, 70, 85, 80, 30]),
        "pelipper": (["water", "flying"], [60, 50, 100, 95, 70, 65]),
        "conkeldurr": (["fighting"], [105, 140, 95, 55, 65, 45]),
        "porygon-z": (["normal"], [85, 80, 70, 135, 75, 90]),
        "tyranitar": (["rock", "dark"], [100, 134, 110, 95, 100, 61]),
        "baxcalibur": (["dragon", "ice"], [115, 145, 92, 75, 86, 87]),
        "abomasnow": (["grass", "ice"], [90, 92, 75, 92, 85, 60])}
TYPE_CHART = [["ground", "fire", 2.0], ["ground", "steel", 2.0], ["fairy", "dragon", 2.0], ["grass", "fire", 0.5],
              ["rock", "fire", 2.0], ["fire", "grass", 2.0], ["water", "fire", 2.0], ["fighting", "dark", 2.0]]


def side(name, nature, **evs):
    types, base = BASE[name]
    up, down = NATURE[nature]
    return {"types": types, "ability": "", "base_stats": dict(zip(STATS, base)),
            "nature": {"increased": up, "decreased": down}, "evs": {s: evs.get(s, 0) for s in STATS}}


GARCHOMP = side("garchomp", "adamant", atk=252, spe=252)
HEATRAN = side("heatran", "calm", hp=252, spdef=252)
FLUTTER = side("flutter-mane", "modest", spatk=252, spe=252)
GARCHOMP_DEF = side("garchomp", "hardy", hp=4)
RILLABOOM = side("rillaboom", "adamant", hp=252, atk=252)
INCINEROAR_DEF = side("incineroar", "careful", hp=252, **{"def": 100})
INCINEROAR = side("incineroar", "careful", hp=252, atk=4)
AMOONGUSS = side("amoonguss", "bold", hp=252, **{"def": 252})

EARTHQUAKE = {"type": "ground", "power": 100, "damage_class": "physical"}
MOONBLAST = {"type": "fairy", "power": 95, "damage_class": "special"}
WOOD_HAMMER = {"type": "grass", "power": 120, "damage_class": "physical"}
BODY_SLAM = {"type": "normal", "power": 85, "damage_class": "physical"}

SINGLE_TARGET = [
    # id, attacker, defender, move, reference rolls (lowest to highest)
    ("garchomp earthquake vs heatran: stab, 4x", GARCHOMP, HEATRAN, EARTHQUAKE,
     [360, 364, 364, 372, 376, 376, 384, 388, 396, 396, 400, 408, 408, 412, 420, 424]),
    ("flutter mane moonblast vs garchomp: stab, 2x", FLUTTER, GARCHOMP_DEF, MOONBLAST,
     [210, 212, 216, 218, 218, 222, 224, 228, 230, 234, 234, 236, 240, 242, 246, 248]),
    ("rillaboom wood hammer vs incineroar: stab, 0.5x", RILLABOOM, INCINEROAR_DEF, WOOD_HAMMER,
     [54, 54, 54, 55, 56, 57, 57, 58, 59, 59, 60, 60, 61, 62, 63, 63]),
    ("incineroar body slam vs amoonguss: no stab, 1x", INCINEROAR, AMOONGUSS, BODY_SLAM,
     [33, 33, 33, 34, 34, 35, 35, 35, 36, 36, 37, 37, 37, 38, 38, 39]),
]


def run(attacker, defender, move, **extra):
    return calculate({"attacker": attacker, "defender": defender, "move": move, "type_chart": TYPE_CHART, **extra})


def test_level_50_stats_match_the_reference():
    # reference stats: Garchomp 183/200/115/90/105/154, Heatran 198/99/126/150/173/97
    out = run(GARCHOMP, HEATRAN, EARTHQUAKE)
    assert list(out["attacker_stats"].values()) == [183, 200, 115, 90, 105, 154]
    assert list(out["defender_stats"].values()) == [198, 99, 126, 150, 173, 97]


@pytest.mark.parametrize("attacker,defender,move,rolls", [c[1:] for c in SINGLE_TARGET], ids=[c[0] for c in SINGLE_TARGET])
def test_single_target_rolls_match_the_reference(attacker, defender, move, rolls):
    out = run(attacker, defender, move)
    assert out["rolls"] == rolls
    assert (out["min_damage"], out["max_damage"]) == (rolls[0], rolls[-1])


# ---- Spread move modifier (#60): 0.75 when the move hits more than one target, applied right after base damage ----
# Reference: the same calculator with Field({gameType: "Doubles"}), where a move targeting all adjacent Pokémon is
# counted as hitting more than one; with gameType "Singles" the same move is not reduced.
DAZZLING_GLEAM = {"type": "fairy", "power": 80, "damage_class": "special"}
ROCK_SLIDE = {"type": "rock", "power": 75, "damage_class": "physical"}
SPREAD = [
    ("garchomp earthquake vs heatran: stab, 4x", GARCHOMP, HEATRAN, EARTHQUAKE,
     [268, 268, 276, 276, 280, 280, 288, 288, 292, 292, 300, 300, 304, 304, 312, 316]),
    ("flutter mane dazzling gleam vs garchomp: stab, 2x", FLUTTER, GARCHOMP_DEF, DAZZLING_GLEAM,
     [132, 132, 134, 134, 138, 138, 140, 140, 144, 144, 146, 146, 150, 150, 152, 156]),
    ("rillaboom rock slide vs incineroar: no stab, 2x", RILLABOOM, INCINEROAR_DEF, ROCK_SLIDE,
     [68, 68, 68, 70, 70, 72, 72, 72, 74, 74, 76, 76, 76, 78, 78, 80]),
]


@pytest.mark.parametrize("attacker,defender,move,rolls", [c[1:] for c in SPREAD], ids=[c[0] for c in SPREAD])
def test_spread_move_hitting_more_than_one_target_matches_the_reference(attacker, defender, move, rolls):
    out = run(attacker, defender, move, field={"multiple_targets": True})
    assert out["rolls"] == rolls
    assert out["spread_modifier"] == 0.75


def test_a_spread_move_hitting_one_target_is_not_reduced():
    # reference (Singles): Flutter Mane Dazzling Gleam vs Garchomp 176-210
    rolls = [176, 180, 180, 182, 186, 188, 188, 192, 194, 194, 198, 200, 200, 204, 206, 210]
    for extra in ({}, {"field": {}}, {"field": {"multiple_targets": False}}):
        out = run(FLUTTER, GARCHOMP_DEF, DAZZLING_GLEAM, **extra)
        assert out["rolls"] == rolls and out["spread_modifier"] == 1


@pytest.mark.parametrize("value", ["false", 1, None])
def test_a_non_boolean_multiple_targets_is_refused(value):
    with pytest.raises(ValueError, match="multiple_targets"):
        run(FLUTTER, GARCHOMP_DEF, DAZZLING_GLEAM, field={"multiple_targets": value})


def test_the_spread_modifier_is_rounded_before_the_random_roll():
    # Earthquake vs Heatran: base damage 71 -> 71 * 0.75 = 53.25 -> 53; roll 85: 45 -> STAB 67 -> x4 = 268.
    # Applying 0.75 last instead: 71 -> roll 60 -> STAB 90 -> x4 = 360 -> 270.
    out = run(GARCHOMP, HEATRAN, EARTHQUAKE, field={"multiple_targets": True})
    assert out["min_damage"] == 268


# ---- Critical hit (#61): floor(x1.5) after the spread modifier, before the random roll ----
# Reference: the same calculator with Move(..., {isCrit: true}); Singles unless stated.
CRIT = [
    ("garchomp earthquake vs heatran: stab, 4x", GARCHOMP, HEATRAN, EARTHQUAKE,
     [540, 544, 552, 556, 564, 568, 576, 580, 588, 592, 600, 604, 612, 616, 624, 636]),
    ("flutter mane moonblast vs garchomp: stab, 2x", FLUTTER, GARCHOMP_DEF, MOONBLAST,
     [314, 318, 320, 326, 330, 332, 336, 342, 344, 348, 350, 356, 360, 362, 366, 372]),
    ("rillaboom wood hammer vs incineroar: stab, 0.5x", RILLABOOM, INCINEROAR_DEF, WOOD_HAMMER,
     [80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 90, 92, 93, 93, 95]),
    ("incineroar body slam vs amoonguss: no stab, 1x", INCINEROAR, AMOONGUSS, BODY_SLAM,
     [49, 49, 50, 51, 51, 52, 52, 53, 53, 54, 55, 55, 56, 56, 57, 58]),
]


def crit(move):
    return {**move, "critical_hit": True}


@pytest.mark.parametrize("attacker,defender,move,rolls", [c[1:] for c in CRIT], ids=[c[0] for c in CRIT])
def test_a_critical_hit_matches_the_reference(attacker, defender, move, rolls):
    out = run(attacker, defender, crit(move))
    assert out["rolls"] == rolls
    assert out["crit_modifier"] == 1.5


def test_a_critical_spread_move_matches_the_reference():
    # reference (Doubles, isCrit): both modifiers apply, spread first
    cases = [(GARCHOMP, HEATRAN, EARTHQUAKE,
              [400, 400, 408, 412, 420, 424, 424, 432, 436, 444, 448, 448, 456, 460, 468, 472]),
             (FLUTTER, GARCHOMP_DEF, DAZZLING_GLEAM,
              [198, 200, 200, 204, 206, 210, 210, 212, 216, 218, 222, 222, 224, 228, 230, 234])]
    for attacker, defender, move, rolls in cases:
        out = run(attacker, defender, crit(move), field={"multiple_targets": True})
        assert out["rolls"] == rolls
        assert (out["spread_modifier"], out["crit_modifier"]) == (0.75, 1.5)


def test_a_hit_that_is_not_critical_is_not_boosted():
    rolls = SINGLE_TARGET[0][4]
    for move in (EARTHQUAKE, {**EARTHQUAKE, "critical_hit": False}):
        out = run(GARCHOMP, HEATRAN, move)
        assert out["rolls"] == rolls and out["crit_modifier"] == 1


@pytest.mark.parametrize("value", ["true", 1, None])
def test_a_non_boolean_critical_hit_is_refused(value):
    with pytest.raises(ValueError, match="critical_hit"):
        run(GARCHOMP, HEATRAN, {**EARTHQUAKE, "critical_hit": value})


def test_the_crit_modifier_is_rounded_before_the_random_roll():
    # Earthquake vs Heatran: base damage 71 -> crit 106.5 -> 106; roll 87: 92 -> STAB 138 -> x4 = 552.
    # Applying 1.5 after the roll instead: 71 -> roll 61 -> crit 91 -> STAB 136 -> x4 = 544.
    out = run(GARCHOMP, HEATRAN, crit(EARTHQUAKE))
    assert out["rolls"][2] == 552


# ---- Weather (#62): sun / rain x1.5 / x0.5 on Fire / Water moves, game rounding, after spread, before crit ----
# Reference: the same calculator with Field({weather: "Sun" | "Rain"}). Abilities that do not react to weather
# (Pelipper: Keen Eye; no Protosynthesis / Chlorophyll / Solar Power...).
HEATRAN_ATK = side("heatran", "modest", spatk=252, spe=252)
PELIPPER = side("pelipper", "modest", hp=252, spatk=252)
FLARE_BLITZ = {"type": "fire", "power": 120, "damage_class": "physical"}
FIRE_FANG = {"type": "fire", "power": 65, "damage_class": "physical"}
HYDRO_PUMP = {"type": "water", "power": 110, "damage_class": "special"}
HEAT_WAVE = {"type": "fire", "power": 95, "damage_class": "special"}
WEATHER = [
    # id, attacker, defender, move, weather, modifier, reference rolls
    ("incineroar flare blitz vs amoonguss in sun: stab, 2x", INCINEROAR, AMOONGUSS, FLARE_BLITZ, "sun", 1.5,
     [206, 210, 212, 216, 216, 218, 222, 224, 228, 230, 230, 234, 236, 240, 242, 246]),
    ("incineroar flare blitz vs amoonguss in rain", INCINEROAR, AMOONGUSS, FLARE_BLITZ, "rain", 0.5,
     [66, 68, 68, 68, 72, 72, 72, 72, 74, 74, 74, 74, 78, 78, 78, 80]),
    ("pelipper hydro pump vs heatran in rain: stab, 2x", PELIPPER, HEATRAN, HYDRO_PUMP, "rain", 1.5,
     [176, 180, 180, 182, 186, 188, 188, 192, 194, 194, 198, 200, 200, 204, 206, 210]),
    ("pelipper hydro pump vs heatran in sun", PELIPPER, HEATRAN, HYDRO_PUMP, "sun", 0.5,
     [56, 56, 60, 60, 60, 60, 60, 62, 62, 62, 62, 66, 66, 66, 66, 68]),
    ("garchomp fire fang vs amoonguss in sun: no stab, 2x", GARCHOMP, AMOONGUSS, FIRE_FANG, "sun", 1.5,
     [112, 112, 114, 116, 116, 118, 120, 120, 122, 124, 124, 126, 128, 128, 130, 132]),
]
NO_WEATHER = {  # the same matchups without weather, same reference
    "flare_blitz": [138, 140, 140, 144, 144, 146, 150, 150, 152, 152, 156, 156, 158, 158, 162, 164],
    "hydro_pump": [116, 120, 120, 122, 122, 126, 126, 128, 128, 132, 132, 134, 134, 138, 138, 140],
    "fire_fang": [74, 74, 76, 76, 78, 78, 80, 80, 80, 82, 82, 84, 84, 86, 86, 88],
}


@pytest.mark.parametrize("attacker,defender,move,weather,modifier,rolls", [c[1:] for c in WEATHER],
                         ids=[c[0] for c in WEATHER])
def test_weather_matches_the_reference(attacker, defender, move, weather, modifier, rolls):
    out = run(attacker, defender, move, field={"weather": weather})
    assert out["rolls"] == rolls
    assert out["weather_modifier"] == modifier


def test_no_weather_leaves_fire_and_water_moves_unchanged():
    cases = [(INCINEROAR, AMOONGUSS, FLARE_BLITZ, NO_WEATHER["flare_blitz"]),
             (PELIPPER, HEATRAN, HYDRO_PUMP, NO_WEATHER["hydro_pump"]),
             (GARCHOMP, AMOONGUSS, FIRE_FANG, NO_WEATHER["fire_fang"])]
    for attacker, defender, move, rolls in cases:
        for extra in ({}, {"field": {}}, {"field": {"weather": None}}):
            out = run(attacker, defender, move, **extra)
            assert out["rolls"] == rolls and out["weather_modifier"] == 1


def test_weather_does_not_change_other_types():
    # reference (Sun): Garchomp Earthquake vs Heatran, the same rolls as without weather
    for weather in ("sun", "rain"):
        out = run(GARCHOMP, HEATRAN, EARTHQUAKE, field={"weather": weather})
        assert out["rolls"] == SINGLE_TARGET[0][4] and out["weather_modifier"] == 1


def test_a_critical_spread_move_in_sun_matches_the_reference():
    # reference (Doubles, Sun): Heatran Heat Wave vs Rillaboom, without and with isCrit
    out = run(HEATRAN_ATK, RILLABOOM, HEAT_WAVE, field={"multiple_targets": True, "weather": "sun"})
    assert out["rolls"] == [266, 270, 272, 276, 278, 282, 284, 288, 290, 294, 296, 300, 302, 306, 308, 314]
    out = run(HEATRAN_ATK, RILLABOOM, crit(HEAT_WAVE), field={"multiple_targets": True, "weather": "sun"})
    assert out["rolls"] == [398, 404, 408, 414, 416, 422, 426, 432, 438, 440, 446, 450, 456, 458, 464, 470]
    assert (out["spread_modifier"], out["weather_modifier"], out["crit_modifier"]) == (0.75, 1.5, 1.5)


@pytest.mark.parametrize("value", ["Sun", "Sand", "hail", "harsh-sunlight", 1, True])
def test_an_unknown_weather_is_refused(value):
    with pytest.raises(ValueError, match="weather"):
        run(INCINEROAR, AMOONGUSS, FLARE_BLITZ, field={"weather": value})


def test_weather_is_applied_before_the_critical_hit():
    # reference (Rain, isCrit): Incineroar Flare Blitz vs Amoonguss. Base damage 55 -> rain 27.5 -> 27 -> crit 40;
    # roll 86: 34 -> STAB 51 -> x2 = 102. Crit first instead: 55 -> 82 -> rain 41 -> roll 35 -> STAB 52 -> x2 = 104.
    out = run(INCINEROAR, AMOONGUSS, crit(FLARE_BLITZ), field={"weather": "rain"})
    assert out["rolls"] == [102, 102, 102, 104, 104, 108, 108, 108, 110, 110, 114, 114, 114, 116, 116, 120]


# ---- Burn (#63): floor(x0.5) on physical moves after the type modifier, before "at least 1" ----
# Reference: the same calculator with the attacker's status "brn". Guts (with a status: Atk x1.5, game rounding, no
# halving) and Facade (with a status: power x2, no halving) are the exceptions, modelled here for a burn only.
CONK_GUTS = {**side("conkeldurr", "adamant", hp=252, atk=252), "ability": "guts"}
CONK = {**side("conkeldurr", "adamant", hp=252, atk=252), "ability": "iron-fist"}
CLOSE_COMBAT = {"type": "fighting", "power": 120, "damage_class": "physical"}
FACADE = {"name": "facade", "type": "normal", "power": 70, "damage_class": "physical"}


def burned(attacker):
    return {**attacker, "burned": True}


BURN = [
    # id, attacker (burned), defender, move, burn modifier, reference rolls
    ("garchomp earthquake vs heatran: stab, 4x", GARCHOMP, HEATRAN, EARTHQUAKE, 0.5,
     [180, 182, 182, 186, 188, 188, 192, 194, 198, 198, 200, 204, 204, 206, 210, 212]),
    ("incineroar body slam vs amoonguss: no stab, 1x", INCINEROAR, AMOONGUSS, BODY_SLAM, 0.5,
     [16, 16, 16, 17, 17, 17, 17, 17, 18, 18, 18, 18, 18, 19, 19, 19]),
    ("conkeldurr close combat vs incineroar: stab, 2x", CONK, INCINEROAR_DEF, CLOSE_COMBAT, 0.5,
     [117, 118, 120, 120, 121, 123, 124, 126, 127, 129, 130, 132, 133, 135, 136, 138]),
    ("flutter mane moonblast vs garchomp: special, not halved", FLUTTER, GARCHOMP_DEF, MOONBLAST, 1,
     SINGLE_TARGET[1][4]),
    ("guts conkeldurr close combat vs incineroar: atk x1.5, not halved", CONK_GUTS, INCINEROAR_DEF, CLOSE_COMBAT, 1,
     [348, 350, 356, 360, 362, 368, 372, 378, 380, 384, 390, 392, 396, 402, 404, 410]),
    ("conkeldurr facade vs amoonguss: power x2, not halved", CONK, AMOONGUSS, FACADE, 1,
     [83, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 96, 97, 98]),
    ("guts conkeldurr facade vs amoonguss: power x2, atk x1.5", CONK_GUTS, AMOONGUSS, FACADE, 1,
     [124, 126, 127, 129, 130, 132, 133, 135, 136, 138, 139, 141, 142, 144, 145, 147]),
]
NOT_BURNED = [  # the same calculator without a status: Guts and Facade do nothing
    (CONK_GUTS, INCINEROAR_DEF, CLOSE_COMBAT,
     [234, 236, 240, 240, 242, 246, 248, 252, 254, 258, 260, 264, 266, 270, 272, 276]),
    (CONK, AMOONGUSS, FACADE, [42, 43, 43, 44, 44, 45, 45, 46, 46, 47, 47, 48, 48, 49, 49, 50]),
    (GARCHOMP, HEATRAN, EARTHQUAKE, SINGLE_TARGET[0][4]),
]


@pytest.mark.parametrize("attacker,defender,move,modifier,rolls", [c[1:] for c in BURN], ids=[c[0] for c in BURN])
def test_a_burned_attacker_matches_the_reference(attacker, defender, move, modifier, rolls):
    out = run(burned(attacker), defender, move)
    assert out["rolls"] == rolls
    assert out["burn_modifier"] == modifier


def test_facade_reports_the_doubled_power_when_burned():
    assert run(burned(CONK), AMOONGUSS, FACADE)["power"] == 140
    assert run(CONK, AMOONGUSS, FACADE)["power"] == 70


def test_guts_reports_its_attack_modifier_only_when_burned_on_a_physical_move():
    assert run(burned(CONK_GUTS), INCINEROAR_DEF, CLOSE_COMBAT)["guts_modifier"] == 1.5
    assert run(CONK_GUTS, INCINEROAR_DEF, CLOSE_COMBAT)["guts_modifier"] == 1
    special = {"type": "fighting", "power": 120, "damage_class": "special"}
    out = run(burned(CONK_GUTS), INCINEROAR_DEF, special)
    assert (out["guts_modifier"], out["burn_modifier"]) == (1, 1)


@pytest.mark.parametrize("attacker,defender,move,rolls", NOT_BURNED)
def test_an_attacker_that_is_not_burned_is_not_changed(attacker, defender, move, rolls):
    for a in (attacker, {**attacker, "burned": False}):
        out = run(a, defender, move)
        assert out["rolls"] == rolls and out["burn_modifier"] == 1


def test_a_burned_critical_spread_move_in_sun_matches_the_reference():
    # reference (Doubles, Sun, isCrit, status brn): a critical hit does not remove the burn halving
    out = run(burned(GARCHOMP), HEATRAN, crit(EARTHQUAKE), field={"multiple_targets": True, "weather": "sun"})
    assert out["rolls"] == [200, 200, 204, 206, 210, 212, 212, 216, 218, 222, 224, 224, 228, 230, 234, 236]


@pytest.mark.parametrize("value", ["true", 1, None])
def test_a_non_boolean_burned_is_refused(value):
    with pytest.raises(ValueError, match="burned"):
        run({**GARCHOMP, "burned": value}, HEATRAN, EARTHQUAKE)


def test_burn_is_applied_after_the_type_modifier():
    # Earthquake vs Heatran, roll 86: 91 after STAB -> x4 = 364 -> burn 182. Burn before type: 45 -> x4 = 180.
    assert run(burned(GARCHOMP), HEATRAN, EARTHQUAKE)["rolls"][1] == 182


# ---- Tera STAB (#64): 1.5x on the Tera type, 2x when it is also an original type; Adaptability 2x / 2.25x ----
# Reference: the same calculator with the attacker's teraType (Stellar not modelled). STAB keeps its place in the
# chain (after the random roll, game rounding).
def tera(attacker, tera_type):
    return {**attacker, "tera_type": tera_type}


def test_tera_type_matching_an_original_type_gives_2x_stab():
    out = run(tera(GARCHOMP, "ground"), HEATRAN, EARTHQUAKE)
    assert out["rolls"] == [480, 488, 488, 496, 504, 504, 512, 520, 528, 528, 536, 544, 544, 552, 560, 568]
    assert out["stab"] == 2


FIRE_FANG = {"type": "fire", "power": 65, "damage_class": "physical"}
TERA = [
    # id, attacker, Tera type, defender, move, STAB, reference rolls
    ("garchomp tera fire earthquake vs heatran: original type kept, 1.5x", GARCHOMP, "fire", HEATRAN, EARTHQUAKE, 1.5,
     SINGLE_TARGET[0][4]),
    ("garchomp tera fire fire fang vs amoonguss: Tera type only, 1.5x", GARCHOMP, "fire", AMOONGUSS, FIRE_FANG, 1.5,
     [110, 110, 114, 114, 116, 116, 120, 120, 120, 122, 122, 126, 126, 128, 128, 132]),
    ("garchomp fire fang vs amoonguss: no Tera, no stab", GARCHOMP, None, AMOONGUSS, FIRE_FANG, 1,
     [74, 74, 76, 76, 78, 78, 80, 80, 80, 82, 82, 84, 84, 86, 86, 88]),
]


@pytest.mark.parametrize("attacker,tera_type,defender,move,stab,rolls", [c[1:] for c in TERA], ids=[c[0] for c in TERA])
def test_a_terastallized_attacker_matches_the_reference(attacker, tera_type, defender, move, stab, rolls):
    out = run(tera(attacker, tera_type), defender, move)
    assert out["rolls"] == rolls
    assert out["stab"] == stab


PZ_ADAPT = {**side("porygon-z", "modest", spatk=252, spe=252), "ability": "adaptability"}
PZ = {**side("porygon-z", "modest", spatk=252, spe=252), "ability": "analytic"}
TRI_ATTACK = {"type": "normal", "power": 80, "damage_class": "special"}
FLAMETHROWER = {"type": "fire", "power": 90, "damage_class": "special"}
ADAPTABILITY = [
    # id, attacker, Tera type, move, STAB, reference rolls (defender: Amoonguss)
    ("adaptability, no tera, original type: 2x", PZ_ADAPT, None, TRI_ATTACK, 2,
     [124, 126, 128, 130, 130, 132, 134, 136, 136, 138, 140, 142, 142, 144, 146, 148]),
    ("adaptability, tera = original type: 2.25x", PZ_ADAPT, "normal", TRI_ATTACK, 2.25,
     [139, 142, 144, 146, 146, 148, 151, 153, 153, 155, 157, 160, 160, 162, 164, 166]),
    ("adaptability, tera fire, original-type move: 1.5x (not boosted)", PZ_ADAPT, "fire", TRI_ATTACK, 1.5,
     [93, 94, 96, 97, 97, 99, 100, 102, 102, 103, 105, 106, 106, 108, 109, 111]),
    ("adaptability, tera fire, fire move: 2x", PZ_ADAPT, "fire", FLAMETHROWER, 2,
     [280, 284, 288, 292, 292, 296, 300, 304, 308, 312, 312, 316, 320, 324, 328, 332]),
    ("adaptability, no tera, off-type move: no stab", PZ_ADAPT, None, FLAMETHROWER, 1,
     [140, 142, 144, 146, 146, 148, 150, 152, 154, 156, 156, 158, 160, 162, 164, 166]),
    ("other ability, tera = original type: 2x", PZ, "normal", TRI_ATTACK, 2,
     [124, 126, 128, 130, 130, 132, 134, 136, 136, 138, 140, 142, 142, 144, 146, 148]),
    ("other ability, tera fire, fire move: 1.5x", PZ, "fire", FLAMETHROWER, 1.5,
     [210, 212, 216, 218, 218, 222, 224, 228, 230, 234, 234, 236, 240, 242, 246, 248]),
]


@pytest.mark.parametrize("attacker,tera_type,move,stab,rolls", [c[1:] for c in ADAPTABILITY],
                         ids=[c[0] for c in ADAPTABILITY])
def test_adaptability_with_and_without_tera_matches_the_reference(attacker, tera_type, move, stab, rolls):
    out = run(tera(attacker, tera_type), AMOONGUSS, move)
    assert out["rolls"] == rolls
    assert out["stab"] == stab


def test_a_terastallized_critical_spread_move_in_sun_matches_the_reference():
    # reference (Doubles, Sun, isCrit, teraType Ground): Tera STAB stays after the random roll
    out = run(tera(GARCHOMP, "ground"), HEATRAN, crit(EARTHQUAKE), field={"multiple_targets": True, "weather": "sun"})
    assert out["rolls"] == [536, 536, 544, 552, 560, 568, 568, 576, 584, 592, 600, 600, 608, 616, 624, 632]


@pytest.mark.parametrize("value", ["stellar", "Ground", "", 1, True])
def test_an_unknown_tera_type_is_refused(value):
    with pytest.raises(ValueError, match="tera_type"):
        run(tera(GARCHOMP, value), HEATRAN, EARTHQUAKE)


# ---- Stat stages (#65): -6..+6 on the attack / defence stat the move uses, floor(stat * (2+n)/2) or (2/(2-n)) ----
# Reference: the same calculator with boosts on the attacker / defender. The stage is applied to the level-50 stat before
# Guts and base damage; a critical hit ignores the attacker's negative and the defender's positive stage.
def boosted(side_, **boosts):
    return {**side_, "boosts": boosts}


EQ_VS_HEATRAN_PLUS_1 = [540, 544, 552, 556, 564, 568, 576, 580, 588, 592, 600, 604, 612, 616, 624, 636]
EQ_VS_HEATRAN_CRIT_PLUS_2 = [1072, 1084, 1096, 1108, 1120, 1132, 1152, 1164, 1176, 1188, 1200, 1212, 1224, 1236, 1248, 1264]
STAGES = [
    # id, attacker, defender, move, (attack stage, defence stage) applied, reference rolls
    ("garchomp +1 atk earthquake vs heatran", boosted(GARCHOMP, atk=1), HEATRAN, EARTHQUAKE, (1, 0),
     EQ_VS_HEATRAN_PLUS_1),
    ("garchomp +6 atk earthquake vs heatran", boosted(GARCHOMP, atk=6), HEATRAN, EARTHQUAKE, (6, 0),
     [1428, 1444, 1464, 1480, 1500, 1512, 1528, 1548, 1564, 1584, 1596, 1612, 1632, 1648, 1668, 1684]),
    ("garchomp -1 atk earthquake vs heatran", boosted(GARCHOMP, atk=-1), HEATRAN, EARTHQUAKE, (-1, 0),
     [240, 244, 244, 252, 252, 256, 256, 264, 264, 268, 268, 276, 276, 280, 280, 288]),
    ("garchomp -6 atk earthquake vs heatran", boosted(GARCHOMP, atk=-6), HEATRAN, EARTHQUAKE, (-6, 0),
     [96, 96, 96, 96, 96, 100, 100, 100, 100, 100, 108, 108, 108, 108, 108, 112]),
    ("garchomp earthquake vs heatran +2 def", GARCHOMP, boosted(HEATRAN, **{"def": 2}), EARTHQUAKE, (0, 2),
     [180, 180, 184, 184, 192, 192, 192, 196, 196, 196, 204, 204, 204, 208, 208, 216]),
    ("garchomp earthquake vs heatran -1 def", GARCHOMP, boosted(HEATRAN, **{"def": -1}), EARTHQUAKE, (0, -1),
     EQ_VS_HEATRAN_PLUS_1),
    ("flutter mane +2 spatk moonblast vs garchomp", boosted(FLUTTER, spatk=2), GARCHOMP_DEF, MOONBLAST, (2, 0),
     [420, 422, 428, 434, 438, 444, 450, 452, 458, 464, 468, 474, 480, 482, 488, 494]),
    ("flutter mane moonblast vs garchomp +1 spdef", FLUTTER, boosted(GARCHOMP_DEF, spdef=1), MOONBLAST, (0, 1),
     [140, 144, 144, 146, 146, 150, 150, 152, 156, 156, 158, 158, 162, 162, 164, 168]),
    ("flutter mane moonblast vs garchomp -2 spdef", FLUTTER, boosted(GARCHOMP_DEF, spdef=-2), MOONBLAST, (0, -2),
     [422, 426, 432, 438, 440, 446, 452, 456, 462, 468, 470, 476, 482, 486, 492, 498]),
    ("special move: atk / def stages are not used", boosted(FLUTTER, atk=2), boosted(GARCHOMP_DEF, **{"def": -2}),
     MOONBLAST, (0, 0), SINGLE_TARGET[1][4]),
    ("incineroar -1 atk body slam vs amoonguss +1 def", boosted(INCINEROAR, atk=-1), boosted(AMOONGUSS, **{"def": 1}),
     BODY_SLAM, (-1, 1), [15, 15, 15, 15, 16, 16, 16, 16, 16, 16, 17, 17, 17, 17, 17, 18]),
    # critical hit: the attacker's negative and the defender's positive stage are ignored, the others kept
    ("crit ignores the attacker's -2 atk", boosted(GARCHOMP, atk=-2), HEATRAN, crit(EARTHQUAKE), (0, 0),
     EQ_VS_HEATRAN_PLUS_1),
    ("crit keeps the attacker's +2 atk", boosted(GARCHOMP, atk=2), HEATRAN, crit(EARTHQUAKE), (2, 0),
     EQ_VS_HEATRAN_CRIT_PLUS_2),
    ("crit ignores the defender's +2 def", GARCHOMP, boosted(HEATRAN, **{"def": 2}), crit(EARTHQUAKE), (0, 0),
     EQ_VS_HEATRAN_PLUS_1),
    ("crit keeps the defender's -2 def", GARCHOMP, boosted(HEATRAN, **{"def": -2}), crit(EARTHQUAKE), (0, -2),
     EQ_VS_HEATRAN_CRIT_PLUS_2),
]


@pytest.mark.parametrize("attacker,defender,move,stages,rolls", [c[1:] for c in STAGES], ids=[c[0] for c in STAGES])
def test_stat_stages_match_the_reference(attacker, defender, move, stages, rolls):
    out = run(attacker, defender, move)
    assert out["rolls"] == rolls
    assert (out["attack_stage"], out["defense_stage"]) == stages


def test_no_stages_leave_the_damage_unchanged():
    for attacker in (GARCHOMP, boosted(GARCHOMP), boosted(GARCHOMP, atk=0, spatk=0, spdef=0, **{"def": 0})):
        out = run(attacker, HEATRAN, EARTHQUAKE)
        assert out["rolls"] == SINGLE_TARGET[0][4]
        assert (out["attack_stage"], out["defense_stage"]) == (0, 0)


def test_the_stage_is_applied_before_guts():
    # reference: Conkeldurr (Adamant, 12 Atk EVs: Atk 178) Guts, burned, -1 Atk, Close Combat vs Incineroar.
    # Stage first: 178 -> -1 floor(118.7) = 118 -> Guts 177. Guts first: 267 -> -1 = 178 (base damage differs).
    conk = burned(boosted({**side("conkeldurr", "adamant", hp=252, atk=12), "ability": "guts"}, atk=-1))
    out = run(conk, INCINEROAR_DEF, CLOSE_COMBAT)
    assert out["rolls"] == [194, 198, 198, 200, 204, 206, 210, 210, 212, 216, 218, 218, 222, 224, 228, 230]
    assert (out["attack_stage"], out["guts_modifier"]) == (-1, 1.5)


def test_a_stage_rounds_down():
    # reference: Garchomp (Adamant, 12 Atk EVs: Atk 167) -2 Atk, Earthquake vs Heatran: 167 / 2 = 83.5 -> 83
    out = run(boosted(side("garchomp", "adamant", atk=12), atk=-2), HEATRAN, EARTHQUAKE)
    assert out["rolls"] == [148, 148, 156, 156, 156, 160, 160, 160, 160, 168, 168, 168, 172, 172, 172, 180]


def test_a_stage_and_guts_together_match_the_reference():
    # reference: Conkeldurr (252 Atk EVs) Guts, burned, +1 Atk, Close Combat vs Incineroar
    out = run(burned(boosted(CONK_GUTS, atk=1)), INCINEROAR_DEF, CLOSE_COMBAT)
    assert out["rolls"] == [522, 528, 534, 540, 546, 552, 558, 564, 570, 576, 582, 588, 594, 600, 606, 614]


def test_stages_with_tera_a_critical_spread_move_and_sun_match_the_reference():
    # reference (Doubles, Sun, isCrit, teraType Ground): Garchomp +1 Atk vs Heatran -1 Def
    out = run(boosted(tera(GARCHOMP, "ground"), atk=1), boosted(HEATRAN, **{"def": -1}), crit(EARTHQUAKE),
              field={"multiple_targets": True, "weather": "sun"})
    assert out["rolls"] == [1208, 1224, 1232, 1248, 1264, 1280, 1288, 1304, 1320, 1336, 1352, 1360, 1376, 1392, 1408,
                            1424]


@pytest.mark.parametrize("boosts", [{"atk": 7}, {"atk": -7}, {"def": "1"}, {"spatk": 1.5}, {"spdef": True},
                                    {"spe": 1}, {"hp": 1}, {"accuracy": 1}, [1], "atk", [], "", 0])
def test_an_invalid_stage_is_refused(boosts):
    for attacker, defender in (({**GARCHOMP, "boosts": boosts}, HEATRAN), (GARCHOMP, {**HEATRAN, "boosts": boosts})):
        with pytest.raises(ValueError, match="boosts"):
            run(attacker, defender, EARTHQUAKE)


# ---- Items and abilities (#66): the 15 most used of each, Champions Reg M-A (Smogon usage stats 2026-05) ----
# Reference: the same calculator with the item / ability set (computed 2026-12-01). Base-power modifiers are chained
# (4096-based, rounded per link) onto the move's power in the calculator's order: Facade, Technician, Fairy Aura,
# -ate, type-boosting item; final modifiers (Multiscale, resist berry) after burn, before "at least 1".
CHART_66 = TYPE_CHART + [["dragon", "dragon", 2.0], ["ghost", "ghost", 2.0], ["dark", "ghost", 2.0],
                         ["dark", "fairy", 0.5], ["steel", "fairy", 2.0], ["flying", "grass", 2.0],
                         ["fighting", "steel", 2.0], ["fighting", "fairy", 0.5]]
SHADOW_BALL = {"type": "ghost", "power": 80, "damage_class": "special"}
DARKEST_LARIAT = {"type": "dark", "power": 85, "damage_class": "physical"}
DRAGON_CLAW = {"type": "dragon", "power": 80, "damage_class": "physical"}


def run66(attacker, defender, move, **extra):
    return run(attacker, defender, move, type_chart=CHART_66, **extra)


def holding(side_, item):
    return {**side_, "item": item}


# Type-boosting items: base power x1.2 (4915 / 4096) for a move of the item's type
TYPE_ITEMS = [
    ("flutter mane fairy feather moonblast vs garchomp", holding(FLUTTER, "fairy-feather"), GARCHOMP_DEF, MOONBLAST, 114,
     [252, 254, 258, 260, 264, 266, 270, 272, 276, 278, 282, 284, 288, 290, 294, 296]),
    ("pelipper mystic water hydro pump vs heatran", holding(PELIPPER, "mystic-water"), HEATRAN, HYDRO_PUMP, 132,
     [140, 144, 144, 146, 146, 150, 150, 152, 156, 156, 158, 158, 162, 162, 164, 168]),
    ("incineroar silk scarf body slam vs amoonguss", holding(INCINEROAR, "silk-scarf"), AMOONGUSS, BODY_SLAM, 102,
     [39, 40, 40, 41, 41, 42, 42, 43, 43, 44, 44, 45, 45, 46, 46, 47]),
    ("incineroar black glasses darkest lariat vs amoonguss", holding(INCINEROAR, "black-glasses"), AMOONGUSS,
     DARKEST_LARIAT, 102, [58, 60, 60, 61, 61, 63, 63, 64, 64, 66, 66, 67, 67, 69, 69, 70]),
    ("garchomp dragon fang dragon claw vs garchomp", holding(GARCHOMP, "dragon-fang"), GARCHOMP_DEF, DRAGON_CLAW, 96,
     [188, 192, 194, 198, 198, 200, 204, 206, 206, 210, 212, 216, 216, 218, 222, 224]),
    ("flutter mane spell tag shadow ball vs garchomp", holding(FLUTTER, "spell-tag"), GARCHOMP_DEF, SHADOW_BALL, 96,
     [106, 108, 109, 109, 111, 112, 114, 115, 117, 117, 118, 120, 121, 123, 124, 126]),
    ("garchomp charcoal earthquake vs heatran: another type, no boost", holding(GARCHOMP, "charcoal"), HEATRAN,
     EARTHQUAKE, 100, SINGLE_TARGET[0][4]),
]


@pytest.mark.parametrize("attacker,defender,move,power,rolls", [c[1:] for c in TYPE_ITEMS], ids=[c[0] for c in TYPE_ITEMS])
def test_a_type_boosting_item_matches_the_reference(attacker, defender, move, power, rolls):
    out = run66(attacker, defender, move)
    assert out["rolls"] == rolls
    assert out["power"] == power


def test_a_type_boosting_item_reports_itself_only_when_it_acts():
    assert run66(holding(FLUTTER, "fairy-feather"), GARCHOMP_DEF, MOONBLAST)["power_modifiers"] == ["fairy-feather"]
    assert run66(holding(GARCHOMP, "charcoal"), HEATRAN, EARTHQUAKE)["power_modifiers"] == []


def test_a_type_boosting_item_held_by_the_defender_does_nothing():
    out = run66(FLUTTER, holding(GARCHOMP_DEF, "fairy-feather"), MOONBLAST)
    assert out["rolls"] == SINGLE_TARGET[1][4]


def test_a_type_boosting_item_with_a_critical_spread_move_in_sun_matches_the_reference():
    # reference (Doubles, Sun, isCrit): Heatran Charcoal Heat Wave vs Amoonguss
    out = run66(holding(HEATRAN_ATK, "charcoal"), AMOONGUSS, crit(HEAT_WAVE),
                field={"multiple_targets": True, "weather": "sun"})
    assert out["rolls"] == [434, 440, 444, 450, 456, 458, 464, 470, 476, 480, 486, 492, 494, 500, 506, 512]


def test_facade_and_a_type_boosting_item_are_chained():
    # reference: burned Conkeldurr Silk Scarf Facade vs Incineroar: 70 x (8192 chained with 4915) -> 168
    out = run66(burned(holding(CONK, "silk-scarf")), INCINEROAR_DEF, FACADE)
    assert out["rolls"] == [108, 110, 111, 112, 113, 115, 116, 117, 119, 120, 121, 122, 124, 125, 126, 128]
    assert out["power"] == 168


@pytest.mark.parametrize("item", [1, True, ["charcoal"], {"name": "charcoal"}])
def test_a_non_string_item_is_refused(item):
    with pytest.raises(ValueError, match="item"):
        run66(holding(GARCHOMP, item), HEATRAN, EARTHQUAKE)


# Resist berries: a final modifier x0.5 (2048 / 4096) on a super-effective move of the berry's type; Unnerve / As One
# on the attacker stops the defender eating it
RESIST_BERRIES = [
    ("garchomp earthquake vs shuca heatran: 4x", GARCHOMP, holding(HEATRAN, "shuca-berry"), EARTHQUAKE,
     [180, 182, 182, 186, 188, 188, 192, 194, 198, 198, 200, 204, 204, 206, 210, 212]),
    ("flutter mane moonblast vs roseli garchomp", FLUTTER, holding(GARCHOMP_DEF, "roseli-berry"), MOONBLAST,
     [105, 106, 108, 109, 109, 111, 112, 114, 115, 117, 117, 118, 120, 121, 123, 124]),
    ("conkeldurr close combat vs chople incineroar", CONK, holding(INCINEROAR_DEF, "chople-berry"), CLOSE_COMBAT,
     [117, 118, 120, 120, 121, 123, 124, 126, 127, 129, 130, 132, 133, 135, 136, 138]),
    ("pelipper hydro pump vs passho heatran", PELIPPER, holding(HEATRAN, "passho-berry"), HYDRO_PUMP,
     [58, 60, 60, 61, 61, 63, 63, 64, 64, 66, 66, 67, 67, 69, 69, 70]),
    ("heatran heat wave vs occa amoonguss", HEATRAN_ATK, holding(AMOONGUSS, "occa-berry"), HEAT_WAVE,
     [108, 109, 109, 111, 112, 114, 115, 117, 118, 118, 120, 121, 123, 124, 126, 127]),
    ("flutter mane shadow ball vs kasib flutter mane", FLUTTER, holding(side("flutter-mane", "hardy", hp=4), "kasib-berry"),
     SHADOW_BALL, [60, 61, 61, 63, 63, 64, 64, 66, 66, 67, 67, 69, 69, 70, 70, 72]),
]
BERRY_NOT_EATEN = [  # the same calculator: the berry does nothing
    ("colbur, dark move only neutral (dark vs ghost / fairy)", INCINEROAR,
     holding(side("flutter-mane", "hardy", hp=4), "colbur-berry"), DARKEST_LARIAT,
     [87, 88, 90, 90, 91, 93, 93, 94, 96, 96, 97, 99, 99, 100, 102, 103]),
    ("occa, another type", GARCHOMP, holding(HEATRAN, "occa-berry"), EARTHQUAKE, SINGLE_TARGET[0][4]),
    ("shuca, unnerve attacker", {**GARCHOMP, "ability": "unnerve"}, holding(HEATRAN, "shuca-berry"), EARTHQUAKE,
     SINGLE_TARGET[0][4]),
    ("shuca, as one attacker", {**GARCHOMP, "ability": "as-one-spectrier"}, holding(HEATRAN, "shuca-berry"), EARTHQUAKE,
     SINGLE_TARGET[0][4]),
    ("shuca held by the attacker", holding(GARCHOMP, "shuca-berry"), HEATRAN, EARTHQUAKE, SINGLE_TARGET[0][4]),
]


@pytest.mark.parametrize("attacker,defender,move,rolls", [c[1:] for c in RESIST_BERRIES], ids=[c[0] for c in RESIST_BERRIES])
def test_a_resist_berry_matches_the_reference(attacker, defender, move, rolls):
    out = run66(attacker, defender, move)
    assert out["rolls"] == rolls
    assert out["final_modifiers"] == [defender["item"]]


@pytest.mark.parametrize("attacker,defender,move,rolls", [c[1:] for c in BERRY_NOT_EATEN], ids=[c[0] for c in BERRY_NOT_EATEN])
def test_a_resist_berry_that_does_not_act_changes_nothing(attacker, defender, move, rolls):
    out = run66(attacker, defender, move)
    assert out["rolls"] == rolls
    assert out["final_modifiers"] == []


def test_a_resist_berry_with_a_critical_spread_move_matches_the_reference():
    # reference (Doubles, isCrit): Garchomp Earthquake vs Shuca Berry Heatran
    out = run66(GARCHOMP, holding(HEATRAN, "shuca-berry"), crit(EARTHQUAKE), field={"multiple_targets": True})
    assert out["rolls"] == [200, 200, 204, 206, 210, 212, 212, 216, 218, 222, 224, 224, 228, 230, 234, 236]


def test_every_type_has_its_resist_berry():
    # #120: the 17 Gen 4+ resist berries (Bulbapedia / Showdown data/items.ts naturalGift + onSourceModifyDamage)
    from python.calculations.damage_calc_v2 import RESIST_BERRIES
    assert sorted(RESIST_BERRIES.values()) == sorted(
        ["fire", "water", "electric", "grass", "ice", "fighting", "poison", "ground", "flying", "psychic", "bug",
         "rock", "ghost", "dragon", "dark", "steel", "fairy"])
    assert RESIST_BERRIES["haban-berry"] == "dragon" and RESIST_BERRIES["yache-berry"] == "ice"


def test_a_berry_beyond_the_first_batch_halves_a_super_effective_hit():
    assert run66(GARCHOMP, holding(GARCHOMP_DEF, "haban-berry"), DRAGON_CLAW)["final_modifiers"] == ["haban-berry"]


def test_chilan_berry_halves_a_normal_move_of_any_effectiveness():
    # Showdown chilanberry / @smogon/calc: a Normal move, not only a super-effective one; Unnerve stops it
    plain = run66(GARCHOMP, HEATRAN, BODY_SLAM)
    out = run66(GARCHOMP, holding(HEATRAN, "chilan-berry"), BODY_SLAM)
    assert out["final_modifiers"] == ["chilan-berry"]
    assert all(abs(b - p / 2) <= 1 for b, p in zip(out["rolls"], plain["rolls"]))
    assert run66(GARCHOMP, holding(HEATRAN, "chilan-berry"), EARTHQUAKE)["final_modifiers"] == []
    unnerve = {**GARCHOMP, "ability": "unnerve"}
    assert run66(unnerve, holding(HEATRAN, "chilan-berry"), BODY_SLAM)["final_modifiers"] == []


def test_chilan_berry_is_not_eaten_by_a_move_its_holder_is_immune_to():
    from python.calculations.damage_calc_v2 import resist_berry_acts
    assert not resist_berry_acts("chilan-berry", "normal", 0.0, "")
    assert resist_berry_acts("Chilan Berry", "normal", 0.5, "")


def test_a_resist_berry_is_applied_after_the_type_modifier_with_game_rounding():
    # Earthquake vs Shuca Heatran, roll 86: 91 after STAB -> x4 = 364 -> x2048/4096 = 182 (rounded at the end).
    # Halving before the type modifier: floor(91 / 2) = 45 -> x4 = 180.
    assert run66(GARCHOMP, holding(HEATRAN, "shuca-berry"), EARTHQUAKE)["rolls"][1] == 182


# -ate abilities (Pixilate, Aerilate, Refrigerate, Galvanize) and Normalize: base power x1.2 (4915 / 4096) on a move
# whose type they changed; Normalize on every move
BASE.update({"sylveon": (["fairy"], [95, 65, 65, 110, 130, 60])})
SYLVEON = {**side("sylveon", "modest", hp=252, spatk=252), "ability": "pixilate"}
HYPER_VOICE = {"type": "normal", "power": 90, "damage_class": "special"}


def test_pixilate_matches_the_reference():
    # reference: Pixilate Sylveon Hyper Voice (Fairy, 90 -> 108) vs Garchomp
    out = run66(SYLVEON, GARCHOMP_DEF, HYPER_VOICE)
    assert out["rolls"] == [206, 210, 212, 216, 216, 218, 222, 224, 228, 230, 230, 234, 236, 240, 242, 246]
    assert (out["power"], out["power_modifiers"]) == (108, ["pixilate"])


def test_pixilate_does_not_boost_a_move_it_does_not_change():
    # reference: Pixilate Sylveon Moonblast vs Garchomp (no boost)
    out = run66(SYLVEON, GARCHOMP_DEF, MOONBLAST)
    assert out["rolls"] == [182, 182, 186, 188, 192, 192, 194, 198, 198, 200, 204, 206, 206, 210, 212, 216]
    assert out["power_modifiers"] == []


def test_normalize_boosts_every_move():
    out = run66({**INCINEROAR, "ability": "normalize"}, AMOONGUSS, DARKEST_LARIAT)
    assert (out["power"], out["power_modifiers"]) == (102, ["normalize"])


def test_pixilate_and_fairy_feather_on_a_spread_move_match_the_reference():
    # reference (Doubles): Pixilate Sylveon Fairy Feather Hyper Voice vs Garchomp: 90 x (4915 chained with 4915) -> 130
    out = run66(holding(SYLVEON, "fairy-feather"), GARCHOMP_DEF, HYPER_VOICE, field={"multiple_targets": True})
    assert out["rolls"] == [186, 186, 188, 192, 192, 194, 198, 200, 200, 204, 206, 210, 210, 212, 216, 218]
    assert out["power_modifiers"] == ["pixilate", "fairy-feather"]


# Technician: base power x1.5 (6144 / 4096) on a move of 60 power or less (its listed power, before Facade)
BASE.update({"scizor": (["bug", "steel"], [70, 130, 100, 55, 80, 65])})
SCIZOR = {**side("scizor", "adamant", hp=252, atk=252), "ability": "technician"}
TECHNICIAN = [
    ("scizor bullet punch (40) vs flutter mane", SCIZOR, side("flutter-mane", "hardy", hp=4),
     {"type": "steel", "power": 40, "damage_class": "physical"}, 60, ["technician"],
     [182, 182, 186, 188, 192, 192, 194, 198, 198, 200, 204, 206, 206, 210, 212, 216]),
    ("scizor aerial ace (60) vs amoonguss", SCIZOR, AMOONGUSS,
     {"type": "flying", "power": 60, "damage_class": "physical"}, 90, ["technician"],
     [102, 104, 106, 106, 108, 108, 110, 112, 112, 114, 114, 116, 118, 118, 120, 122]),
    ("scizor fire fang (65) vs amoonguss: no boost", SCIZOR, AMOONGUSS, FIRE_FANG, 65, [],
     [74, 74, 76, 76, 78, 78, 80, 80, 80, 82, 82, 84, 84, 86, 86, 88]),
    ("scizor silk scarf quick attack (40) vs amoonguss: chained", holding(SCIZOR, "silk-scarf"), AMOONGUSS,
     {"type": "normal", "power": 40, "damage_class": "physical"}, 72, ["technician", "silk-scarf"],
     [41, 42, 42, 43, 43, 44, 44, 45, 45, 46, 46, 47, 47, 48, 48, 49]),
]


@pytest.mark.parametrize("attacker,defender,move,power,mods,rolls", [c[1:] for c in TECHNICIAN], ids=[c[0] for c in TECHNICIAN])
def test_technician_matches_the_reference(attacker, defender, move, power, mods, rolls):
    out = run66(attacker, defender, move)
    assert out["rolls"] == rolls
    assert (out["power"], out["power_modifiers"]) == (power, mods)


def test_technician_reads_the_listed_power_not_the_doubled_facade():
    out = run66(burned({**CONK, "ability": "technician"}), AMOONGUSS, {**FACADE, "power": 60})
    assert (out["power"], out["power_modifiers"]) == (180, ["technician"])


# Fairy Aura: base power x1.33 (5448 / 4096) on a Fairy move when the attacker or the defender has it (allies and Aura
# Break are not modelled)
BASE.update({"xerneas": (["fairy"], [126, 131, 95, 131, 98, 99])})
XERNEAS = {**side("xerneas", "modest", spatk=252, spe=252), "ability": "fairy-aura"}
XERNEAS_DEF = {**side("xerneas", "calm", hp=252, spdef=252), "ability": "fairy-aura"}
FAIRY_AURA = [
    ("xerneas moonblast vs garchomp: attacker's aura", XERNEAS, GARCHOMP_DEF, MOONBLAST, 126, ["fairy-aura"],
     [272, 276, 278, 284, 288, 290, 294, 296, 300, 302, 306, 308, 312, 314, 318, 324]),
    ("flutter mane moonblast vs xerneas: defender's aura", FLUTTER, XERNEAS_DEF, MOONBLAST, 126, ["fairy-aura"],
     [88, 90, 90, 91, 93, 94, 94, 96, 97, 97, 99, 100, 100, 102, 103, 105]),
    ("xerneas focus blast vs heatran: not a fairy move", XERNEAS, HEATRAN,
     {"type": "fighting", "power": 120, "damage_class": "special"}, 120, [],
     [106, 108, 108, 110, 112, 112, 114, 114, 116, 118, 118, 120, 122, 122, 124, 126]),
    ("pixilate fairy feather sylveon hyper voice vs xerneas: aura, -ate, item chained", holding(SYLVEON, "fairy-feather"),
     XERNEAS_DEF, HYPER_VOICE, 172, ["fairy-aura", "pixilate", "fairy-feather"],
     [105, 106, 108, 109, 109, 111, 112, 114, 115, 117, 117, 118, 120, 121, 123, 124]),
]


@pytest.mark.parametrize("attacker,defender,move,power,mods,rolls", [c[1:] for c in FAIRY_AURA], ids=[c[0] for c in FAIRY_AURA])
def test_fairy_aura_matches_the_reference(attacker, defender, move, power, mods, rolls):
    out = run66(attacker, defender, move)
    assert out["rolls"] == rolls
    assert (out["power"], out["power_modifiers"]) == (power, mods)


# Multiscale: a final modifier x0.5 (2048 / 4096) at full HP (the calculator assumes full HP); Mold Breaker ignores it
BASE.update({"dragonite": (["dragon", "flying"], [91, 134, 95, 100, 100, 80])})
DRAGONITE = {**side("dragonite", "careful", hp=252, spdef=4), "ability": "multiscale"}
MULTISCALE = [
    ("flutter mane moonblast vs dragonite", FLUTTER, DRAGONITE, MOONBLAST, ["multiscale"],
     [84, 84, 85, 87, 87, 88, 90, 90, 91, 93, 93, 94, 96, 96, 97, 99]),
    ("flutter mane moonblast vs roseli dragonite: chained", FLUTTER, holding(DRAGONITE, "roseli-berry"), MOONBLAST,
     ["multiscale", "roseli-berry"], [42, 42, 42, 43, 43, 44, 45, 45, 45, 46, 46, 47, 48, 48, 48, 49]),
    ("mold breaker garchomp dragon claw vs dragonite: ignored", {**GARCHOMP, "ability": "mold-breaker"}, DRAGONITE,
     DRAGON_CLAW, [], [158, 162, 162, 164, 168, 168, 170, 170, 174, 176, 176, 180, 182, 182, 186, 188]),
    # #97: Teravolt / Turboblaze are Mold Breaker (@smogon/calc hasAbility('Mold Breaker', 'Teravolt', 'Turboblaze'))
    *((f"{a} garchomp dragon claw vs dragonite: ignored", {**GARCHOMP, "ability": a}, DRAGONITE, DRAGON_CLAW, [],
       [158, 162, 162, 164, 168, 168, 170, 170, 174, 176, 176, 180, 182, 182, 186, 188]) for a in ("teravolt", "turboblaze")),
    ("burned amoonguss body slam vs dragonite: rounding, at least 1", burned(side("amoonguss", "bold", hp=252, **{"def": 252})),
     DRAGONITE, BODY_SLAM, ["multiscale"], [6, 6, 6, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 8]),
]


@pytest.mark.parametrize("attacker,defender,move,mods,rolls", [c[1:] for c in MULTISCALE], ids=[c[0] for c in MULTISCALE])
def test_multiscale_matches_the_reference(attacker, defender, move, mods, rolls):
    out = run66(attacker, defender, move)
    assert out["rolls"] == rolls
    assert out["final_modifiers"] == mods


def test_a_final_modifier_never_takes_a_hit_below_1():
    # 1 damage x0.5 = 0.5 -> at least 1, before rounding (reference getFinalDamage: pokeRound(max(1, d x mod / 4096)))
    weak = burned({**side("amoonguss", "bold", hp=252), "boosts": {"atk": -6}})
    out = run66(weak, holding(DRAGONITE, "chople-berry"), {"type": "normal", "power": 10, "damage_class": "physical"})
    assert min(out["rolls"]) == 1 and out["final_modifiers"] == ["multiscale"]


def test_final_modifiers_use_the_game_rounding():
    # reference: burned Garchomp Play Rough vs Roseli Berry Multiscale Dragonite: chain 1024; roll 59 x 0.25 = 14.75 -> 15
    play_rough = {"type": "fairy", "power": 90, "damage_class": "physical"}
    out = run66(burned(GARCHOMP), holding(DRAGONITE, "roseli-berry"), play_rough)
    assert out["rolls"] == [15, 15, 15, 15, 15, 16, 16, 16, 16, 16, 16, 17, 17, 17, 17, 17]


def test_each_link_of_the_power_chain_is_rounded():
    # reference: Pixilate Fairy Feather Sylveon, a 83-power Hyper Voice vs Garchomp: 4915 x 4915 chains to 5898 (rounded
    # link; 5897 truncated), 83 x 5898 / 4096 = 119.5 -> 120 (119 with the truncated chain)
    out = run66(holding(SYLVEON, "fairy-feather"), GARCHOMP_DEF, {**HYPER_VOICE, "power": 83})
    assert out["rolls"] == [230, 234, 236, 240, 240, 242, 246, 248, 252, 254, 258, 260, 264, 266, 270, 272]
    assert out["power"] == 120


# ---- Screens (#86): Reflect (physical), Light Screen (special), Aurora Veil (both) on the defender's side, a final
# modifier (first in the chain): 2732 / 4096 with more than one Pokémon per side, 2048 / 4096 in singles; Reflect /
# Light Screen do not stack with Aurora Veil; a critical hit ignores them.
# Reference: @smogon/calc 0.10.0, Field({gameType: "Doubles" | "Singles", defenderSide: {isReflect | isLightScreen |
# isAuroraVeil}}), the abilities of the sides not changing damage (computed 2026-12-07). In Doubles the reference
# counts Earthquake as a spread move, so that case sets multiple_targets.
def screened(screens, doubles=True, **field):
    return {"field": {"defender_screens": screens, "doubles": doubles, **field}}


SCREENS = [
    # id, attacker, defender, move, screens, doubles, extra field, final modifiers, reference rolls
    ("reflect, doubles: wood hammer vs incineroar", RILLABOOM, INCINEROAR_DEF, WOOD_HAMMER, ["reflect"], True, {},
     ["reflect"], [36, 36, 36, 37, 37, 38, 38, 39, 39, 39, 40, 40, 41, 41, 42, 42]),
    ("reflect, singles: wood hammer vs incineroar", RILLABOOM, INCINEROAR_DEF, WOOD_HAMMER, ["reflect"], False, {},
     ["reflect"], [27, 27, 27, 27, 28, 28, 28, 29, 29, 29, 30, 30, 30, 31, 31, 31]),
    ("light screen, doubles: moonblast vs garchomp", FLUTTER, GARCHOMP_DEF, MOONBLAST, ["light-screen"], True, {},
     ["light-screen"], [140, 141, 144, 145, 145, 148, 149, 152, 153, 156, 156, 157, 160, 161, 164, 165]),
    ("light screen, singles: moonblast vs garchomp", FLUTTER, GARCHOMP_DEF, MOONBLAST, ["light-screen"], False, {},
     ["light-screen"], [105, 106, 108, 109, 109, 111, 112, 114, 115, 117, 117, 118, 120, 121, 123, 124]),
    ("aurora veil, doubles: special moonblast", FLUTTER, GARCHOMP_DEF, MOONBLAST, ["aurora-veil"], True, {},
     ["aurora-veil"], [140, 141, 144, 145, 145, 148, 149, 152, 153, 156, 156, 157, 160, 161, 164, 165]),
    ("aurora veil, singles: physical wood hammer", RILLABOOM, INCINEROAR_DEF, WOOD_HAMMER, ["aurora-veil"], False, {},
     ["aurora-veil"], [27, 27, 27, 27, 28, 28, 28, 29, 29, 29, 30, 30, 30, 31, 31, 31]),
    ("reflect, doubles: spread earthquake vs heatran", GARCHOMP, HEATRAN, EARTHQUAKE, ["reflect"], True,
     {"multiple_targets": True}, ["reflect"],
     [179, 179, 184, 184, 187, 187, 192, 192, 195, 195, 200, 200, 203, 203, 208, 211]),
    ("reflect, singles: earthquake vs heatran", GARCHOMP, HEATRAN, EARTHQUAKE, ["reflect"], False, {}, ["reflect"],
     [180, 182, 182, 186, 188, 188, 192, 194, 198, 198, 200, 204, 204, 206, 210, 212]),
    ("aurora veil and reflect do not stack", GARCHOMP, HEATRAN, EARTHQUAKE, ["reflect", "aurora-veil"], False, {},
     ["aurora-veil"], [180, 182, 182, 186, 188, 188, 192, 194, 198, 198, 200, 204, 204, 206, 210, 212]),
    ("light screen, multiscale, roseli berry chained", FLUTTER, holding(DRAGONITE, "roseli-berry"), MOONBLAST,
     ["light-screen"], True, {}, ["light-screen", "multiscale", "roseli-berry"],
     [28, 28, 28, 29, 29, 29, 30, 30, 30, 31, 31, 31, 32, 32, 32, 33]),
    # a screen of the other category does nothing (reference: the same rolls as without a screen)
    ("reflect does not act on a special move", FLUTTER, GARCHOMP_DEF, MOONBLAST, ["reflect"], True, {}, [],
     SINGLE_TARGET[1][4]),
    ("light screen does not act on a physical move", RILLABOOM, INCINEROAR_DEF, WOOD_HAMMER, ["light-screen"], True, {},
     [], SINGLE_TARGET[2][4]),
]


@pytest.mark.parametrize("attacker,defender,move,screens,doubles,extra,mods,rolls", [c[1:] for c in SCREENS],
                         ids=[c[0] for c in SCREENS])
def test_screens_match_the_reference(attacker, defender, move, screens, doubles, extra, mods, rolls):
    out = run66(attacker, defender, move, **screened(screens, doubles, **extra))
    assert out["rolls"] == rolls
    assert out["final_modifiers"] == mods


@pytest.mark.parametrize("attacker,defender,move,screens,doubles", [
    (GARCHOMP, HEATRAN, EARTHQUAKE, ["reflect"], False),
    (FLUTTER, GARCHOMP_DEF, MOONBLAST, ["aurora-veil"], True),
    (FLUTTER, GARCHOMP_DEF, MOONBLAST, ["light-screen", "reflect", "aurora-veil"], False),
])
def test_a_critical_hit_through_a_screen_equals_the_critical_hit_without_it(attacker, defender, move, screens, doubles):
    # reference: the same calculator, isCrit, with and without the screen: equal rolls
    out = run66(attacker, defender, crit(move), **screened(screens, doubles))
    assert out["rolls"] == run66(attacker, defender, crit(move))["rolls"]
    assert out["final_modifiers"] == []


def test_screens_default_to_doubles_and_none():
    # VGC: more than one Pokémon per side unless doubles is false; no screen when defender_screens is missing
    assert run66(RILLABOOM, INCINEROAR_DEF, WOOD_HAMMER, field={"defender_screens": ["reflect"]})["rolls"] == SCREENS[0][8]
    for extra in ({}, {"field": {}}, {"field": {"defender_screens": []}}):
        out = run66(RILLABOOM, INCINEROAR_DEF, WOOD_HAMMER, **extra)
        assert out["rolls"] == SINGLE_TARGET[2][4] and out["final_modifiers"] == []


@pytest.mark.parametrize("field", [{"defender_screens": ["safeguard"]}, {"defender_screens": "reflect"},
                                   {"defender_screens": None}, {"doubles": "true"}, {"doubles": None}])
def test_an_invalid_screen_or_format_is_refused(field):
    with pytest.raises(ValueError, match="defender_screens|doubles"):
        run66(RILLABOOM, INCINEROAR_DEF, WOOD_HAMMER, field=field)


# ---- Focus Sash (#94): a defender at full HP holding it survives a hit that would KO it, with 1 HP. The calc assumes
# full HP, so the sash changes the OHKO verdict, not the 16 rolls (the damage the hit would do).
# Rolls: @smogon/calc 0.10.0 with and without item "Focus Sash" gives the same rolls; that calculator does not model
# the sash in its KO text (it still says "87.5% chance to OHKO" / "guaranteed OHKO", computed 2026-12-07). The KO rule
# comes from Pokémon Showdown data/items.ts, focussash.onDamage: hp === maxhp and damage >= hp from a move -> hp - 1. It
# is an item: Mold Breaker (which ignores abilities, e.g. Sturdy) does not break it. Multi-hit moves are not modelled
# (one hit). The 2HKO estimate is unchanged: a roll that would OHKO also does at least half the HP.
GARCHOMP_BULKY = side("garchomp", "hardy", hp=252)    # 215 HP; Moonblast rolls as SINGLE_TARGET[1]: 14 / 16 KO


@pytest.mark.parametrize("attacker,defender,move,rolls,ohko,saved", [
    (FLUTTER, GARCHOMP_BULKY, MOONBLAST, SINGLE_TARGET[1][4], 87.5, 87.5),
    (GARCHOMP, HEATRAN, EARTHQUAKE, SINGLE_TARGET[0][4], 100.0, 100.0),
    (RILLABOOM, INCINEROAR_DEF, WOOD_HAMMER, SINGLE_TARGET[2][4], 0.0, 0.0),
], ids=["partial ohko", "guaranteed ohko", "no ohko"])
def test_focus_sash_keeps_the_rolls_and_stops_the_ohko(attacker, defender, move, rolls, ohko, saved):
    without = run(attacker, defender, move)
    out = run(attacker, holding(defender, "focus-sash"), move)
    assert out["rolls"] == without["rolls"] == rolls
    assert without["ohko_chance"] == ohko and without["focus_sash_chance"] == 0
    assert out["ohko_chance"] == 0 and out["focus_sash_chance"] == saved
    assert out["two_hko_chance"] == without["two_hko_chance"]
    assert out["final_modifiers"] == without["final_modifiers"] == []


def test_mold_breaker_does_not_break_focus_sash():
    out = run({**FLUTTER, "ability": "mold-breaker"}, holding(GARCHOMP_BULKY, "Focus Sash"), MOONBLAST)
    assert (out["ohko_chance"], out["focus_sash_chance"]) == (0, 87.5)


def test_focus_sash_held_by_the_attacker_does_nothing():
    out = run(holding(FLUTTER, "focus-sash"), GARCHOMP_BULKY, MOONBLAST)
    assert (out["ohko_chance"], out["focus_sash_chance"]) == (87.5, 0)


# ---- Multi-hit moves (#94): the hit count is move["hits"] (optional), checked against the move's range: PokéAPI
# move_meta.csv min_hits / max_hits, and for the Gen 9 moves it lacks (Population Bomb, Tachyon Cutter, Triple Dive, Twin
# Beam) @smogon/calc 0.10.0 move data. Default as the reference: a fixed count, 3 for 2-5 hits (5 with Skill Link), the
# most for a move that checks accuracy hit by hit (Triple Axel, Triple Kick, Population Bomb; 1..max allowed). Each hit
# is a full damage calculation; Triple Axel / Triple Kick hit n has n x the listed power; Multiscale and a resist berry
# act on the first hit only; Surging Strikes always crits.
# Reference: @smogon/calc 0.10.0, Move(gen, name, {hits}), abilities "Pressure" unless named (computed 2026-12-07). Its
# result.damage[i] is the sum of roll i of every hit (every hit on the same roll): `rolls` here. The KO chances count
# every combination of the hits' own rolls (each hit rolls on its own in the game), checked by brute force below.
from itertools import product

CHART_94 = CHART_66 + [["ice", "dragon", 2.0], ["ice", "ground", 2.0]]


def multi(name, type_, power, damage_class="physical", hits=None):
    move = {"name": name, "type": type_, "power": power, "damage_class": damage_class}
    return move if hits is None else {**move, "hits": hits}


def run94(attacker, defender, move, **extra):
    return run(attacker, defender, move, type_chart=CHART_94, **extra)


BULLET_SEED, SCALE_SHOT = multi("bullet-seed", "grass", 25), multi("scale-shot", "dragon", 25)
TRIPLE_AXEL, POPULATION_BOMB = multi("triple-axel", "ice", 20), multi("population-bomb", "normal", 20)
SURGING_STRIKES, DUAL_WINGBEAT = multi("surging-strikes", "water", 25), multi("dual-wingbeat", "flying", 40)

MULTI_HIT = [
    # id, attacker, defender, move, hits used, final modifiers (first hit), reference rolls (sum of every hit)
    ("bullet seed, default 3 hits", RILLABOOM, INCINEROAR_DEF, BULLET_SEED, 3, [],
     [36, 36, 36, 36, 36, 36, 36, 36, 36, 36, 39, 39, 39, 39, 39, 42]),
    ("bullet seed, 2 hits", RILLABOOM, INCINEROAR_DEF, {**BULLET_SEED, "hits": 2}, 2, [],
     [24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 26, 26, 26, 26, 26, 28]),
    ("bullet seed, 5 hits", RILLABOOM, INCINEROAR_DEF, {**BULLET_SEED, "hits": 5}, 5, [],
     [60, 60, 60, 60, 60, 60, 60, 60, 60, 60, 65, 65, 65, 65, 65, 70]),
    ("bullet seed, skill link: 5 hits", {**RILLABOOM, "ability": "skill-link"}, INCINEROAR_DEF, BULLET_SEED, 5, [],
     [60, 60, 60, 60, 60, 60, 60, 60, 60, 60, 65, 65, 65, 65, 65, 70]),
    ("bullet seed, technician, 4 hits", {**RILLABOOM, "ability": "technician"}, INCINEROAR_DEF, {**BULLET_SEED, "hits": 4},
     4, [], [64, 68, 68, 68, 72, 72, 72, 72, 72, 72, 72, 72, 76, 76, 76, 80]),
    ("scale shot vs multiscale: first hit only", GARCHOMP, DRAGONITE, SCALE_SHOT, 3, ["multiscale"],
     [125, 135, 135, 135, 135, 135, 140, 140, 140, 140, 140, 150, 150, 150, 150, 155]),
    ("dual wingbeat, 2 hits", GARCHOMP, RILLABOOM, DUAL_WINGBEAT, 2, [],
     [112, 116, 116, 116, 120, 120, 120, 124, 124, 124, 128, 128, 128, 132, 132, 136]),
    ("triple axel, 3 hits: 20 / 40 / 60 power", GARCHOMP, GARCHOMP_DEF, TRIPLE_AXEL, 3, [],
     [320, 324, 324, 332, 336, 340, 344, 348, 348, 356, 360, 364, 368, 372, 372, 384]),
    ("triple axel, 2 hits", GARCHOMP, GARCHOMP_DEF, {**TRIPLE_AXEL, "hits": 2}, 2, [],
     [164, 164, 164, 168, 172, 172, 176, 176, 176, 180, 184, 184, 188, 188, 188, 196]),
    ("population bomb, default 10 hits", INCINEROAR, AMOONGUSS, POPULATION_BOMB, 10, [],
     [80, 80, 80, 80, 80, 90, 90, 90, 90, 90, 90, 90, 90, 90, 90, 100]),
    ("population bomb, 6 hits", INCINEROAR, AMOONGUSS, {**POPULATION_BOMB, "hits": 6}, 6, [],
     [48, 48, 48, 48, 48, 54, 54, 54, 54, 54, 54, 54, 54, 54, 54, 60]),
    ("surging strikes: always critical", GARCHOMP, HEATRAN, SURGING_STRIKES, 3, [],
     [138, 144, 144, 144, 144, 150, 150, 150, 156, 156, 156, 156, 162, 162, 162, 168]),
    ("surging strikes vs passho berry: first hit only", GARCHOMP, holding(HEATRAN, "passho-berry"), SURGING_STRIKES, 3,
     ["passho-berry"], [115, 120, 120, 120, 120, 125, 125, 125, 130, 130, 130, 130, 135, 135, 135, 140]),
]


@pytest.mark.parametrize("attacker,defender,move,hits,mods,rolls", [c[1:] for c in MULTI_HIT], ids=[c[0] for c in MULTI_HIT])
def test_multi_hit_moves_match_the_reference(attacker, defender, move, hits, mods, rolls):
    out = run94(attacker, defender, move)
    assert out["hits"] == hits and len(out["hit_rolls"]) == hits
    assert out["rolls"] == rolls == [sum(r) for r in zip(*out["hit_rolls"])]
    assert (out["min_damage"], out["max_damage"]) == (rolls[0], rolls[-1])
    assert out["final_modifiers"] == mods


def _brute_force(hit_rolls, threshold):
    combos = list(product(*hit_rolls))
    return round(sum(sum(c) >= threshold for c in combos) / len(combos) * 100, 2)


@pytest.mark.parametrize("move", [{**TRIPLE_AXEL, "hits": 2}, TRIPLE_AXEL, {**TRIPLE_AXEL, "hits": 1}])
def test_multi_hit_ko_chances_count_every_combination_of_rolls(move):
    out = run94(GARCHOMP, GARCHOMP_DEF, move)
    hp = out["defender_stats"]["hp"]
    assert out["ohko_chance"] == _brute_force(out["hit_rolls"], hp)
    assert out["two_hko_chance"] == _brute_force(out["hit_rolls"], hp / 2)


def test_triple_axel_two_hits_ko_chance_is_not_the_same_roll_twice():
    # reference text "approx. 37.5% chance to OHKO" = 6 / 16 summed same-index rolls >= 184; independent rolls differ
    out = run94(GARCHOMP, GARCHOMP_DEF, {**TRIPLE_AXEL, "hits": 2})
    assert sum(r >= 184 for r in out["rolls"]) == 6
    assert 0 < out["ohko_chance"] < 100 and out["ohko_chance"] != 37.5


def test_triple_axel_powers_rise_hit_by_hit():
    assert run94(GARCHOMP, GARCHOMP_DEF, TRIPLE_AXEL)["hit_powers"] == [20, 40, 60]
    one = run94(GARCHOMP, GARCHOMP_DEF, {**TRIPLE_AXEL, "hits": 1})
    assert one["hit_powers"] == [20] and one["rolls"] == one["hit_rolls"][0]


def test_a_multi_hit_move_breaks_focus_sash():
    # the first hit leaves 1 HP, the next one KOs: the sash stops nothing (Showdown: it only acts at full HP)
    out = run94(GARCHOMP, holding(GARCHOMP_DEF, "focus-sash"), TRIPLE_AXEL)
    assert (out["ohko_chance"], out["focus_sash_chance"]) == (100.0, 0.0)
    one = run94(GARCHOMP, holding(GARCHOMP_DEF, "focus-sash"), {**TRIPLE_AXEL, "hits": 1})
    assert one["ohko_chance"] == 0 and one["max_damage"] < 184 and one["focus_sash_chance"] == 0


def test_a_single_hit_move_reports_one_hit():
    out = run94(GARCHOMP, HEATRAN, EARTHQUAKE)
    assert (out["hits"], out["hit_range"], out["hit_rolls"], out["hit_powers"]) == (1, [1, 1], [out["rolls"]], [100])


@pytest.mark.parametrize("move,hit_range", [(BULLET_SEED, [2, 5]), (TRIPLE_AXEL, [1, 3]), (POPULATION_BOMB, [1, 10]),
                                            (DUAL_WINGBEAT, [2, 2])])
def test_the_hit_range_is_reported(move, hit_range):
    assert run94(GARCHOMP, HEATRAN, move)["hit_range"] == hit_range


@pytest.mark.parametrize("move", [{**BULLET_SEED, "hits": 1}, {**BULLET_SEED, "hits": 6}, {**DUAL_WINGBEAT, "hits": 3},
                                  {**EARTHQUAKE, "hits": 2}, {**POPULATION_BOMB, "hits": 11}])
def test_a_hit_count_out_of_the_moves_range_is_refused(move):
    with pytest.raises(ValueError, match="hits"):
        run94(GARCHOMP, HEATRAN, move)


@pytest.mark.parametrize("hits", [True, 2.0, "3", 0])
def test_a_non_integer_hit_count_is_refused(hits):
    with pytest.raises(ValueError, match="hits"):
        run94(GARCHOMP, HEATRAN, {**BULLET_SEED, "hits": hits})


def test_the_hit_count_one_is_accepted_for_a_single_hit_move():
    assert run94(GARCHOMP, HEATRAN, {**EARTHQUAKE, "hits": 1})["rolls"] == SINGLE_TARGET[0][4]


# ---- Snow / sand (#96): Snow gives an Ice-type defender Def x1.5 (physical moves), Sand a Rock-type defender SpD x1.5
# (special moves), on the defence stat after its stage, game rounding (an exact half rounds down); a critical hit keeps it.
# Snow Warning / Sand Stream are not read: the weather is the caller's choice, as for Drought / Drizzle.
# Reference: @smogon/calc 0.10.0, mechanics/gen789.ts calculateDefenseSMSSSV (pokeRound(defense * 3 / 2) after the
# boost), Field({gameType: "Singles", weather: "Snow" | "Sand"}), the abilities of the sides not changing damage
# (Tyranitar Unnerve, Baxcalibur Ice Body, Abomasnow Soundproof; computed 2026-12-08).
CHART_96 = CHART_66 + [["fairy", "dark", 2.0], ["fire", "rock", 0.5], ["ground", "rock", 2.0], ["fire", "ice", 2.0]]
TYRANITAR = side("tyranitar", "careful", hp=252, spdef=252)   # SpD 167 -> 250.5 -> 250 in sand
BAXCALIBUR = side("baxcalibur", "hardy", hp=252)               # Def 112 -> 168 in snow
ABOMASNOW = side("abomasnow", "hardy", hp=252)                 # Def 95 -> 142.5 -> 142 in snow


def run96(attacker, defender, move, weather=None):
    return run(attacker, defender, move, type_chart=CHART_96, field={"weather": weather})


EQ_VS_BAX_SNOW = [67, 69, 69, 70, 72, 72, 73, 73, 75, 75, 76, 76, 78, 78, 79, 81]
CRIT_EQ_VS_BAX_SNOW = [102, 103, 105, 106, 108, 108, 109, 111, 112, 114, 114, 115, 117, 118, 120, 121]
SNOW_SAND = [
    # id, attacker, defender, move, weather, weather defence modifier, reference rolls
    ("sand: moonblast vs tyranitar", FLUTTER, TYRANITAR, MOONBLAST, "sand", 1.5,
     [90, 90, 92, 92, 96, 96, 96, 98, 98, 98, 102, 102, 102, 104, 104, 108]),
    ("sand: heat wave vs tyranitar", HEATRAN_ATK, TYRANITAR, HEAT_WAVE, "sand", 1.5,
     [21, 22, 22, 22, 23, 23, 23, 24, 24, 24, 24, 24, 24, 25, 25, 26]),
    ("sand: moonblast vs tyranitar +1 spdef", FLUTTER, boosted(TYRANITAR, spdef=1), MOONBLAST, "sand", 1.5,
     [60, 60, 60, 62, 62, 62, 62, 66, 66, 66, 66, 68, 68, 68, 68, 72]),
    ("snow: earthquake vs baxcalibur", GARCHOMP, BAXCALIBUR, EARTHQUAKE, "snow", 1.5, EQ_VS_BAX_SNOW),
    ("snow: flare blitz vs abomasnow", INCINEROAR, ABOMASNOW, FLARE_BLITZ, "snow", 1.5,
     [264, 264, 268, 268, 276, 276, 280, 280, 288, 288, 292, 292, 300, 300, 304, 312]),
    # Def 109 -> 163.5 -> 163; rounding the half up (164) would give other rolls
    ("snow: flare blitz vs abomasnow 108 def evs, 163.5 rounds down", INCINEROAR,
     side("abomasnow", "hardy", hp=252, **{"def": 108}), FLARE_BLITZ, "snow", 1.5,
     [232, 232, 240, 240, 240, 244, 244, 252, 252, 256, 256, 264, 264, 268, 268, 276]),
    # stage first: Def 113 -> +2 226 -> snow 339; snow first would give 169 -> +2 338 (the rolls differ)
    ("snow: after the stage, baxcalibur 4 def evs +2 def", GARCHOMP,
     boosted(side("baxcalibur", "hardy", hp=252, **{"def": 4}), **{"def": 2}), EARTHQUAKE, "snow", 1.5,
     [33, 34, 34, 34, 36, 36, 36, 36, 37, 37, 37, 37, 39, 39, 39, 40]),
    ("snow: earthquake vs baxcalibur +1 def", GARCHOMP, boosted(BAXCALIBUR, **{"def": 1}), EARTHQUAKE, "snow", 1.5,
     [45, 45, 46, 46, 48, 48, 48, 49, 49, 49, 51, 51, 51, 52, 52, 54]),
    ("snow: a crit ignores +2 def, keeps snow", GARCHOMP, boosted(BAXCALIBUR, **{"def": 2}), crit(EARTHQUAKE), "snow",
     1.5, CRIT_EQ_VS_BAX_SNOW),
    ("snow: a crit keeps snow", GARCHOMP, BAXCALIBUR, crit(EARTHQUAKE), "snow", 1.5, CRIT_EQ_VS_BAX_SNOW),
    # the other category, or a defender without the type: the same rolls as without weather (reference)
    ("sand: a physical move vs tyranitar", GARCHOMP, TYRANITAR, EARTHQUAKE, "sand", 1,
     [174, 176, 180, 180, 182, 186, 186, 188, 192, 192, 194, 198, 198, 200, 204, 206]),
    ("sand: a special move vs garchomp", FLUTTER, GARCHOMP_DEF, MOONBLAST, "sand", 1, SINGLE_TARGET[1][4]),
    ("snow: a special move vs baxcalibur", FLUTTER, BAXCALIBUR, MOONBLAST, "snow", 1,
     [206, 210, 212, 216, 216, 218, 222, 224, 228, 230, 230, 234, 236, 240, 242, 246]),
    ("snow: a physical move vs heatran", GARCHOMP, HEATRAN, EARTHQUAKE, "snow", 1, SINGLE_TARGET[0][4]),
]


@pytest.mark.parametrize("attacker,defender,move,weather,modifier,rolls", [c[1:] for c in SNOW_SAND],
                         ids=[c[0] for c in SNOW_SAND])
def test_snow_and_sand_defence_boosts_match_the_reference(attacker, defender, move, weather, modifier, rolls):
    out = run96(attacker, defender, move, weather)
    assert out["rolls"] == rolls
    assert out["weather_defense_modifier"] == modifier
    assert out["weather_modifier"] == 1          # snow / sand do not change the damage of any move type


def test_without_weather_the_defence_is_not_boosted():
    # reference: the same matchups without weather
    cases = [(FLUTTER, TYRANITAR, MOONBLAST, [134, 134, 138, 138, 140, 140, 144, 144, 146, 146, 150, 150, 152, 152, 156, 158]),
             (GARCHOMP, BAXCALIBUR, EARTHQUAKE, [102, 102, 103, 105, 106, 108, 108, 109, 111, 112, 114, 114, 115, 117, 118, 120]),
             (INCINEROAR, ABOMASNOW, FLARE_BLITZ, [388, 396, 396, 400, 408, 412, 420, 420, 424, 432, 436, 436, 444, 448, 456, 460])]
    for attacker, defender, move, rolls in cases:
        for weather in (None, "sun", "rain"):
            out = run96(attacker, defender, move, weather)
            assert out["weather_defense_modifier"] == 1
            if weather is None:
                assert out["rolls"] == rolls


def test_snow_is_the_plus_one_def_stage_for_an_even_def():
    # Baxcalibur Def 112: snow 168 = +1 Def 168, the reference gives the same rolls
    assert run96(GARCHOMP, boosted(BAXCALIBUR, **{"def": 1}), EARTHQUAKE)["rolls"] == EQ_VS_BAX_SNOW


# ---- Move-flag abilities (#95): Tough Claws (contact x1.3, 5325 / 4096), Mega Launcher (pulse x1.5), Sharpness
# (slicing x1.5, 6144 / 4096). Reference: @smogon/calc 0.10.0, doubles field, the same calculator's Gen 9 move data for
# the flags (computed 2026-12-08). Its order: Technician / Mega Launcher / Sharpness, Fairy Aura, Tough Claws, -ate,
# type-boosting item. The engine reads the flags from move["name"] (python/calculations/move_flags.py).
GARCHOMP_SPECIAL = side("garchomp", "modest", spatk=252, spe=252)
FLUTTER_DEF4 = side("flutter-mane", "hardy", hp=4)


def ability(side_, name):
    return {**side_, "ability": name}


def named(name, type_, power, category):
    return {"name": name, "type": type_, "power": power, "damage_class": category}


DRAGON_CLAW_N = named("dragon-claw", "dragon", 80, "physical")
LEAF_BLADE = named("leaf-blade", "grass", 90, "physical")
WATER_PULSE = named("water-pulse", "water", 60, "special")
MOVE_FLAG_ABILITIES = [
    # id, attacker, defender, move, power, power modifiers, reference rolls
    ("garchomp tough claws dragon claw vs garchomp", ability(GARCHOMP, "tough-claws"), GARCHOMP_DEF, DRAGON_CLAW_N, 104,
     ["tough-claws"], [204, 206, 210, 212, 216, 216, 218, 222, 224, 228, 228, 230, 234, 236, 240, 242]),
    ("garchomp tough claws earthquake vs heatran: no contact", ability(GARCHOMP, "tough-claws"), HEATRAN,
     named("earthquake", "ground", 100, "physical"), 100, [], SINGLE_TARGET[0][4]),
    ("garchomp tough claws dragon fang dragon claw vs garchomp: chained", holding(ability(GARCHOMP, "tough-claws"), "dragon-fang"),
     GARCHOMP_DEF, DRAGON_CLAW_N, 125, ["tough-claws", "dragon-fang"],
     [246, 248, 252, 254, 258, 260, 264, 266, 270, 272, 276, 278, 282, 284, 288, 290]),
    ("flutter mane tough claws play rough vs xerneas: fairy aura before tough claws", ability(FLUTTER, "tough-claws"),
     XERNEAS_DEF, named("play-rough", "fairy", 90, "physical"), 156, ["fairy-aura", "tough-claws"],
     [51, 52, 52, 54, 54, 54, 55, 55, 57, 57, 57, 58, 58, 60, 60, 61]),
    ("rillaboom tough claws leaf blade vs incineroar: contact and slicing", ability(RILLABOOM, "tough-claws"),
     INCINEROAR_DEF, LEAF_BLADE, 117, ["tough-claws"], [52, 53, 54, 54, 54, 55, 56, 57, 57, 58, 58, 59, 60, 60, 61, 62]),
    ("pelipper mega launcher water pulse vs heatran", ability(PELIPPER, "mega-launcher"), HEATRAN, WATER_PULSE, 90,
     ["mega-launcher"], [96, 96, 98, 98, 98, 102, 102, 102, 104, 104, 108, 108, 108, 110, 110, 114]),
    ("pelipper mega launcher hydro pump vs heatran: no pulse", ability(PELIPPER, "mega-launcher"), HEATRAN,
     {**HYDRO_PUMP, "name": "hydro-pump"}, 110, [],
     [116, 120, 120, 122, 122, 126, 126, 128, 128, 132, 132, 134, 134, 138, 138, 140]),
    ("pelipper mega launcher mystic water water pulse vs heatran: chained", holding(ability(PELIPPER, "mega-launcher"), "mystic-water"),
     HEATRAN, WATER_PULSE, 108, ["mega-launcher", "mystic-water"],
     [116, 116, 120, 120, 120, 122, 122, 126, 126, 128, 128, 132, 132, 134, 134, 138]),
    ("garchomp mega launcher dragon pulse vs garchomp", ability(GARCHOMP, "mega-launcher"), GARCHOMP_DEF,
     named("dragon-pulse", "dragon", 85, "special"), 127, ["mega-launcher"],
     [122, 126, 126, 128, 128, 132, 132, 134, 134, 138, 138, 140, 140, 144, 144, 146]),
    ("rillaboom sharpness leaf blade vs incineroar", ability(RILLABOOM, "sharpness"), INCINEROAR_DEF, LEAF_BLADE, 135,
     ["sharpness"], [60, 60, 61, 62, 63, 63, 64, 65, 66, 66, 67, 68, 69, 69, 70, 71]),
    ("rillaboom sharpness wood hammer vs incineroar: no slicing", ability(RILLABOOM, "sharpness"), INCINEROAR_DEF,
     {**WOOD_HAMMER, "name": "wood-hammer"}, 120, [], SINGLE_TARGET[2][4]),
    ("garchomp sharpness tachyon cutter vs flutter mane: every hit, 2 hits", ability(GARCHOMP_SPECIAL, "sharpness"),
     FLUTTER_DEF4, named("tachyon-cutter", "steel", 50, "special"), 75, ["sharpness"],
     [108, 108, 108, 112, 112, 112, 116, 116, 116, 120, 120, 120, 124, 124, 124, 128]),
]


@pytest.mark.parametrize("attacker,defender,move,power,mods,rolls", [c[1:] for c in MOVE_FLAG_ABILITIES],
                         ids=[c[0] for c in MOVE_FLAG_ABILITIES])
def test_move_flag_abilities_match_the_reference(attacker, defender, move, power, mods, rolls):
    out = run66(attacker, defender, move)
    assert out["rolls"] == rolls
    assert (out["power"], out["power_modifiers"]) == (power, mods)


def test_move_flags_are_read_from_the_display_name_too():
    out = run66(ability(GARCHOMP, "tough-claws"), GARCHOMP_DEF, {**DRAGON_CLAW_N, "name": "Dragon Claw"})
    assert out["power_modifiers"] == ["tough-claws"]


def test_a_move_without_a_name_has_no_flags():
    for name in ("tough-claws", "mega-launcher", "sharpness"):
        out = run66(ability(RILLABOOM, name), INCINEROAR_DEF, {k: v for k, v in LEAF_BLADE.items() if k != "name"})
        assert out["power_modifiers"] == []


# ---- Stage-related abilities and moves (#91): Unaware, Foul Play, Body Press. Reference: @smogon/calc 0.10.0
# (computed 2026-12-08), a singles field for Earthquake (a spread move in doubles), doubles for the others. Unaware on the
# defender ignores the attack stage (Foul Play's too), on the attacker the defence stage; Mold Breaker ignores a
# defender's Unaware; a critical hit decides first. Foul Play uses the target's Atk and Atk stage, Body Press the
# attacker's Def and Def stage. Intimidate / Simple / Contrary are not modelled: the visitor gives the final stage.
EQ_VS_HEATRAN = SINGLE_TARGET[0][4]
EQ_VS_HEATRAN_PLUS_2 = [712, 724, 732, 744, 748, 756, 768, 772, 784, 792, 796, 808, 816, 828, 832, 844]
FOUL_PLAY = named("foul-play", "dark", 95, "physical")
BODY_PRESS = named("body-press", "fighting", 80, "physical")
FOUL_PLAY_VS_GARCHOMP = [93, 94, 96, 97, 97, 99, 100, 102, 102, 103, 105, 106, 106, 108, 109, 111]
BODY_PRESS_VS_INCINEROAR = [68, 68, 68, 70, 70, 72, 72, 72, 74, 74, 76, 76, 76, 78, 78, 80]
UNAWARE_HEATRAN = ability(HEATRAN, "unaware")
STAGE_EFFECTS = [
    # id, attacker, defender, move, (attack stage, defence stage) applied, ignored stages, reference rolls
    ("unaware defender ignores +2 atk", boosted(GARCHOMP, atk=2), UNAWARE_HEATRAN, EARTHQUAKE, (0, 0),
     [{"side": "attacker", "stat": "atk", "stage": 2, "ignored_by": "unaware"}], EQ_VS_HEATRAN),
    ("unaware defender ignores -1 atk", boosted(GARCHOMP, atk=-1), UNAWARE_HEATRAN, EARTHQUAKE, (0, 0),
     [{"side": "attacker", "stat": "atk", "stage": -1, "ignored_by": "unaware"}], EQ_VS_HEATRAN),
    ("unaware defender keeps its own +2 def", GARCHOMP, boosted(UNAWARE_HEATRAN, **{"def": 2}), EARTHQUAKE, (0, 2), [],
     [180, 180, 184, 184, 192, 192, 192, 196, 196, 196, 204, 204, 204, 208, 208, 216]),
    ("unaware attacker ignores +2 def", ability(GARCHOMP, "Unaware"), boosted(HEATRAN, **{"def": 2}), EARTHQUAKE, (0, 0),
     [{"side": "defender", "stat": "def", "stage": 2, "ignored_by": "unaware"}], EQ_VS_HEATRAN),
    ("unaware attacker ignores -2 def", ability(GARCHOMP, "unaware"), boosted(HEATRAN, **{"def": -2}), EARTHQUAKE,
     (0, 0), [{"side": "defender", "stat": "def", "stage": -2, "ignored_by": "unaware"}], EQ_VS_HEATRAN),
    ("unaware attacker keeps its own +2 atk", boosted(ability(GARCHOMP, "unaware"), atk=2), HEATRAN, EARTHQUAKE, (2, 0),
     [], EQ_VS_HEATRAN_PLUS_2),
    ("unaware defender, special: ignores +2 spatk", boosted(FLUTTER, spatk=2), ability(GARCHOMP_DEF, "unaware"),
     MOONBLAST, (0, 0), [{"side": "attacker", "stat": "spatk", "stage": 2, "ignored_by": "unaware"}],
     SINGLE_TARGET[1][4]),
    ("unaware attacker, special: ignores +2 spdef", ability(FLUTTER, "unaware"), boosted(GARCHOMP_DEF, spdef=2),
     MOONBLAST, (0, 0), [{"side": "defender", "stat": "spdef", "stage": 2, "ignored_by": "unaware"}],
     SINGLE_TARGET[1][4]),
    ("mold breaker ignores the defender's unaware", boosted(ability(GARCHOMP, "mold-breaker"), atk=2), UNAWARE_HEATRAN,
     EARTHQUAKE, (2, 0), [], EQ_VS_HEATRAN_PLUS_2),
    *((f"{a} ignores the defender's unaware", boosted(ability(GARCHOMP, a), atk=2), UNAWARE_HEATRAN,
       EARTHQUAKE, (2, 0), [], EQ_VS_HEATRAN_PLUS_2) for a in ("teravolt", "turboblaze")),   # #97
    ("a defender's mold breaker does not stop the attacker's unaware", ability(GARCHOMP, "unaware"),
     boosted(ability(HEATRAN, "mold-breaker"), **{"def": 2}), EARTHQUAKE, (0, 0),
     [{"side": "defender", "stat": "def", "stage": 2, "ignored_by": "unaware"}], EQ_VS_HEATRAN),
    ("a critical hit decides before unaware", boosted(GARCHOMP, atk=-1), UNAWARE_HEATRAN, crit(EARTHQUAKE), (0, 0),
     [{"side": "attacker", "stat": "atk", "stage": -1, "ignored_by": "critical-hit"}],
     EQ_VS_HEATRAN_PLUS_1),
    ("a critical hit ignores the defender's +2 def", GARCHOMP, boosted(HEATRAN, **{"def": 2}), crit(EARTHQUAKE), (0, 0),
     [{"side": "defender", "stat": "def", "stage": 2, "ignored_by": "critical-hit"}], EQ_VS_HEATRAN_PLUS_1),
    # Foul Play: the target's Atk and its Atk stage; the user's own Atk stage is not read
    ("foul play uses the target's atk", INCINEROAR, GARCHOMP, FOUL_PLAY, (0, 0), [], FOUL_PLAY_VS_GARCHOMP),
    ("foul play ignores the user's +2 atk", boosted(INCINEROAR, atk=2), GARCHOMP, FOUL_PLAY, (0, 0), [],
     FOUL_PLAY_VS_GARCHOMP),
    ("foul play uses the target's +2 atk", INCINEROAR, boosted(GARCHOMP, atk=2), FOUL_PLAY, (2, 0), [],
     [186, 189, 190, 193, 195, 198, 199, 202, 204, 207, 208, 211, 213, 216, 217, 220]),
    ("foul play uses the target's -1 atk", INCINEROAR, boosted(GARCHOMP, atk=-1), FOUL_PLAY, (-1, 0), [],
     [63, 64, 64, 66, 66, 67, 67, 69, 69, 70, 70, 72, 72, 73, 73, 75]),
    ("foul play crit ignores the target's -1 atk", INCINEROAR, boosted(GARCHOMP, atk=-1), crit(FOUL_PLAY), (0, 0),
     [{"side": "defender", "stat": "atk", "stage": -1, "ignored_by": "critical-hit"}],
     [141, 142, 144, 145, 147, 148, 151, 153, 154, 156, 157, 159, 160, 162, 163, 166]),
    ("foul play: an unaware target ignores its own +2 atk", INCINEROAR, boosted(ability(GARCHOMP, "unaware"), atk=2),
     FOUL_PLAY, (0, 0), [{"side": "defender", "stat": "atk", "stage": 2, "ignored_by": "unaware"}],
     FOUL_PLAY_VS_GARCHOMP),
    ("foul play: a burned user is halved", burned(INCINEROAR), GARCHOMP, FOUL_PLAY, (0, 0), [],
     [46, 47, 48, 48, 48, 49, 50, 51, 51, 51, 52, 53, 53, 54, 54, 55]),
    # Body Press: the user's Def and its Def stage; its Atk stage is not read
    ("body press uses the user's def", AMOONGUSS, INCINEROAR_DEF, BODY_PRESS, (0, 0), [], BODY_PRESS_VS_INCINEROAR),
    ("body press uses the user's +1 def", boosted(AMOONGUSS, **{"def": 1}), INCINEROAR_DEF, BODY_PRESS, (1, 0), [],
     [100, 100, 102, 102, 104, 106, 106, 108, 108, 110, 112, 112, 114, 114, 116, 118]),
    ("body press ignores the user's +2 atk", boosted(AMOONGUSS, atk=2), INCINEROAR_DEF, BODY_PRESS, (0, 0), [],
     BODY_PRESS_VS_INCINEROAR),
    ("body press: an unaware target ignores the user's +1 def", boosted(AMOONGUSS, **{"def": 1}),
     ability(INCINEROAR_DEF, "unaware"), BODY_PRESS, (0, 0),
     [{"side": "attacker", "stat": "def", "stage": 1, "ignored_by": "unaware"}], BODY_PRESS_VS_INCINEROAR),
    ("body press crit ignores the user's -1 def", boosted(AMOONGUSS, **{"def": -1}), INCINEROAR_DEF, crit(BODY_PRESS),
     (0, 0), [{"side": "attacker", "stat": "def", "stage": -1, "ignored_by": "critical-hit"}],
     [102, 102, 104, 104, 106, 108, 108, 110, 110, 112, 114, 114, 116, 116, 118, 120]),
    ("body press keeps the target's +1 def", AMOONGUSS, boosted(INCINEROAR_DEF, **{"def": 1}), BODY_PRESS, (0, 1), [],
     [44, 46, 46, 46, 48, 48, 48, 48, 50, 50, 50, 50, 52, 52, 52, 54]),
]


@pytest.mark.parametrize("attacker,defender,move,stages,ignored,rolls", [c[1:] for c in STAGE_EFFECTS],
                         ids=[c[0] for c in STAGE_EFFECTS])
def test_stage_effects_match_the_reference(attacker, defender, move, stages, ignored, rolls):
    out = run(attacker, defender, move)
    assert out["rolls"] == rolls
    assert (out["attack_stage"], out["defense_stage"]) == stages
    assert out["ignored_stages"] == ignored


@pytest.mark.parametrize("attacker,defender,move,used", [
    (GARCHOMP, HEATRAN, EARTHQUAKE, {"side": "attacker", "stat": "atk"}),
    (FLUTTER, GARCHOMP_DEF, MOONBLAST, {"side": "attacker", "stat": "spatk"}),
    (INCINEROAR, GARCHOMP, FOUL_PLAY, {"side": "defender", "stat": "atk"}),
    (AMOONGUSS, INCINEROAR_DEF, BODY_PRESS, {"side": "attacker", "stat": "def"}),
])
def test_the_attack_stat_used_is_returned(attacker, defender, move, used):
    assert run(attacker, defender, move)["attack_stat_used"] == used


def test_foul_play_body_press_without_a_name_use_the_attackers_atk():
    out = run(INCINEROAR, GARCHOMP, {k: v for k, v in FOUL_PLAY.items() if k != "name"})
    assert out["attack_stat_used"] == {"side": "attacker", "stat": "atk"}


# ---- Defender ability resistances (#126): Thick Fat (Fire / Ice), Heatproof (Fire), Purifying Salt (Ghost) halve the
# attack stat (Showdown onSourceModifyAtk / SpA; @smogon/calc 0.10.0 Gen 9 atMods 2048, chained with Guts), not the type
# multiplier; so a resist berry still sees the super-effective hit. Reference: the same calculator, Singles, computed
# 2026-12-10; defenders Calm 252 HP / 252 SpD.
BASE.update({"venusaur-mega": (["grass", "poison"], [80, 100, 123, 122, 120, 80]),
             "bronzong": (["steel", "psychic"], [67, 89, 116, 79, 116, 33]),
             "garganacl": (["rock"], [100, 100, 130, 45, 90, 35])})
CHART_126 = TYPE_CHART + [["fire", "steel", 2.0], ["ice", "grass", 2.0]]
FLAMETHROWER = {"type": "fire", "power": 90, "damage_class": "special"}
ICE_PUNCH = {"name": "ice-punch", "type": "ice", "power": 75, "damage_class": "physical"}


def wall(name, ability, item=None):
    d = {**side(name, "calm", hp=252, spdef=252), "ability": ability}
    return holding(d, item) if item else d


def run126(attacker, defender, move):
    return run(attacker, defender, move, type_chart=CHART_126)


ABILITY_RESISTANCES = [
    # id, attacker, defender, move, attack modifiers, type modifier, final modifiers, reference rolls
    ("thick fat flamethrower", HEATRAN_ATK, wall("venusaur-mega", "thick-fat"), FLAMETHROWER, ["thick-fat"], 2.0, [],
     [54, 54, 56, 56, 56, 56, 60, 60, 60, 60, 60, 62, 62, 62, 62, 66]),
    ("heatproof flamethrower", HEATRAN_ATK, wall("bronzong", "heatproof"), FLAMETHROWER, ["heatproof"], 2.0, [],
     [56, 56, 60, 60, 60, 60, 60, 62, 62, 62, 62, 66, 66, 66, 66, 68]),
    ("purifying salt shadow ball", FLUTTER, wall("garganacl", "purifying-salt"), SHADOW_BALL, ["purifying-salt"], 1.0,
     [], [31, 31, 31, 33, 33, 33, 33, 34, 34, 34, 34, 36, 36, 36, 36, 37]),
    ("burned guts ice punch vs thick fat: chained", burned(CONK_GUTS), wall("venusaur-mega", "thick-fat"), ICE_PUNCH,
     ["thick-fat"], 2.0, [], [64, 64, 66, 66, 66, 68, 68, 68, 70, 70, 72, 72, 72, 74, 74, 76]),
    ("thick fat + occa berry: the berry is eaten", HEATRAN_ATK, wall("venusaur-mega", "thick-fat", "occa-berry"),
     FLAMETHROWER, ["thick-fat"], 2.0, ["occa-berry"], [27, 27, 28, 28, 28, 28, 30, 30, 30, 30, 30, 31, 31, 31, 31, 33]),
    ("heatproof + occa berry: the berry is eaten", HEATRAN_ATK, wall("bronzong", "heatproof", "occa-berry"),
     FLAMETHROWER, ["heatproof"], 2.0, ["occa-berry"], [28, 28, 30, 30, 30, 30, 30, 31, 31, 31, 31, 33, 33, 33, 33, 34]),
    ("mold breaker ignores thick fat, not the berry", {**HEATRAN_ATK, "ability": "mold-breaker"},
     wall("venusaur-mega", "thick-fat", "occa-berry"), FLAMETHROWER, [], 2.0, ["occa-berry"],
     [54, 54, 55, 55, 57, 57, 58, 58, 58, 60, 60, 61, 61, 63, 63, 64]),
    ("unnerve: thick fat, no berry", {**HEATRAN_ATK, "ability": "unnerve"},
     wall("venusaur-mega", "thick-fat", "occa-berry"), FLAMETHROWER, ["thick-fat"], 2.0, [],
     [54, 54, 56, 56, 56, 56, 60, 60, 60, 60, 60, 62, 62, 62, 62, 66]),
]


@pytest.mark.parametrize("attacker,defender,move,attack_mods,type_mod,final_mods,rolls",
                         [c[1:] for c in ABILITY_RESISTANCES], ids=[c[0] for c in ABILITY_RESISTANCES])
def test_a_defender_ability_resistance_halves_the_attack_stat(attacker, defender, move, attack_mods, type_mod,
                                                              final_mods, rolls):
    out = run126(attacker, defender, move)
    assert out["rolls"] == rolls
    assert (out["attack_modifiers"], out["type_modifier"], out["final_modifiers"]) == (attack_mods, type_mod, final_mods)


def test_an_ability_resistance_to_another_type_changes_nothing():
    out = run126(HEATRAN_ATK, wall("bronzong", "heatproof"), {"type": "ice", "power": 90, "damage_class": "special"})
    assert out["attack_modifiers"] == []
