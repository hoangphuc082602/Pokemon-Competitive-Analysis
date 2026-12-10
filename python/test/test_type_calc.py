import pytest

from python.calculations.type_calc import calculate_type_multiplier, get_actual_move_type


def calc(chart, attacker, defender, move_type):
    return calculate_type_multiplier(chart, attacker, defender, {"type": move_type})


# ---------- type chart cơ bản ----------
def test_super_effective(type_chart, battler):
    assert calc(type_chart, battler(["fire"]), battler(["grass"]), "fire") == 2.0


def test_not_very_effective_double_resist(type_chart, battler):
    # fire vs water/fire = 0.5 * 0.5
    assert calc(type_chart, battler(["fire"]), battler(["water", "fire"]), "fire") == 0.25


def test_dual_type_neutralised(type_chart, battler):
    # electric vs water/ground: 2.0 * 0.0
    assert calc(type_chart, battler(["electric"]), battler(["water", "ground"]), "electric") == 0.0


def test_missing_pair_defaults_to_neutral(type_chart, battler):
    assert calc(type_chart, battler(["water"]), battler(["grass"]), "water") == 1.0


def test_none_second_type_is_ignored(type_chart, battler):
    assert calc(type_chart, battler(["fire"]), battler(["grass", None]), "fire") == 2.0


def test_type_names_are_case_insensitive(type_chart, battler):
    assert calc(type_chart, battler(["fire"], ability="Blaze"), battler(["Grass"]), "Fire") == 2.0


# ---------- ability phòng thủ ----------
@pytest.mark.parametrize(
    "ability, move_type, defender_types",
    [
        ("levitate", "ground", ["electric"]),       # ground vs electric vốn là 2x
        ("flash-fire", "fire", ["grass"]),
        ("water-absorb", "water", ["fire"]),
        ("lightning-rod", "electric", ["water"]),
        ("earth-eater", "ground", ["fire"]),
    ],
)
def test_ability_immunity(type_chart, battler, ability, move_type, defender_types):
    assert calc(type_chart, battler(["normal"]), battler(defender_types, ability=ability), move_type) == 0.0


def test_thick_fat_halves_fire(type_chart, battler):
    # fire vs grass 2x, thick-fat 0.5x
    assert calc(type_chart, battler(["fire"]), battler(["grass"], ability="thick-fat"), "fire") == 1.0


def test_thick_fat_does_not_affect_other_types(type_chart, battler):
    # water vs grass không có trong chart -> 1x; Thick Fat chỉ giảm fire/ice
    defender = battler(["grass"], ability="thick-fat")
    assert calc(type_chart, battler(["water"]), defender, "water") == 1.0


MOLD_BREAKERS = ["mold-breaker", "teravolt", "turboblaze"]   # #97: Teravolt / Turboblaze act as Mold Breaker


@pytest.mark.parametrize("breaker", MOLD_BREAKERS)
def test_mold_breaker_ignores_immunity(type_chart, battler, breaker):
    attacker = battler(["ground"], ability=breaker)
    defender = battler(["electric"], ability="levitate")
    assert calc(type_chart, attacker, defender, "ground") == 2.0


@pytest.mark.parametrize("breaker", MOLD_BREAKERS)
def test_mold_breaker_ignores_thick_fat(type_chart, battler, breaker):
    attacker = battler(["fire"], ability=breaker)
    defender = battler(["grass"], ability="thick-fat")
    assert calc(type_chart, attacker, defender, "fire") == 2.0


# ---------- ability tấn công ----------
@pytest.mark.parametrize("move_type", ["normal", "fighting"])
def test_scrappy_hits_ghost(type_chart, battler, move_type):
    assert calc(type_chart, battler(["normal"], ability="scrappy"), battler(["ghost"]), move_type) == 1.0


def test_normal_move_cannot_hit_ghost_without_scrappy(type_chart, battler):
    assert calc(type_chart, battler(["normal"]), battler(["ghost"]), "normal") == 0.0


def test_pixilate_turns_normal_move_into_fairy(type_chart, battler):
    attacker = battler(["normal"], ability="pixilate")
    assert get_actual_move_type(attacker, {"type": "normal"}) == "fairy"
    # fairy vs dragon = 2x
    assert calc(type_chart, attacker, battler(["dragon"]), "normal") == 2.0


def test_pixilate_does_not_change_non_normal_move(type_chart, battler):
    attacker = battler(["normal"], ability="pixilate")
    assert get_actual_move_type(attacker, {"type": "fire"}) == "fire"


# ---------- Cơ chế đã sửa (trước đây là xfail) ----------
def test_normalize_converts_any_move_to_normal(battler):
    assert get_actual_move_type(battler(["normal"], ability="normalize"), {"type": "fire"}) == "normal"


def test_wind_rider_does_not_block_all_flying_moves(type_chart, battler):
    # Wind Rider chỉ miễn nhiễm move "gió" (Tailwind, Hurricane...), không miễn nhiễm cả hệ Flying.
    defender = battler(["grass"], ability="wind-rider")
    assert calc(type_chart, battler(["flying"]), defender, "flying") == 2.0


@pytest.mark.parametrize("name", ["flash-fire", "Flash Fire", "flash fire", "FLASH_FIRE", " flash-fire "])
def test_ability_name_formats_are_normalised(type_chart, battler, name):
    defender = battler(["grass"], ability=name)
    assert calc(type_chart, battler(["fire"]), defender, "fire") == 0.0

def test_a_type_locked_move_keeps_its_type_under_normalize_and_ate(type_chart, battler):
    # #118: Showdown noModifyType / a Terastallized user's Tera Blast: Normalize and -ate do not change it
    assert get_actual_move_type(battler(["normal"], ability="pixilate"), {"type": "normal", "type_locked": True}) == "normal"
    assert get_actual_move_type(battler(["normal"], ability="normalize"), {"type": "fire", "type_locked": True}) == "fire"


# ---------- items on the type multiplier (#119) ----------
def test_air_balloon_makes_the_holder_immune_to_ground_even_against_mold_breaker(type_chart, battler):
    holder = {**battler(["fire"]), "item": "Air Balloon"}
    assert calc(type_chart, battler(["ground"]), holder, "ground") == 0.0
    assert calc(type_chart, battler(["ground"], ability="mold-breaker"), holder, "ground") == 0.0
    assert calc(type_chart, battler(["water"]), holder, "water") == 2.0


def test_iron_ball_lets_ground_moves_hit_flying_types_and_levitate(type_chart, battler):
    assert calc(type_chart, battler(["ground"]), {**battler(["flying"]), "item": "iron-ball"}, "ground") == 1.0
    levitate = {**battler(["electric"], ability="levitate"), "item": "iron-ball"}
    assert calc(type_chart, battler(["ground"]), levitate, "ground") == 2.0
    assert calc(type_chart, battler(["ground"]), battler(["flying"]), "ground") == 0.0


def test_grounded_reads_types_ability_and_item():
    from python.calculations.type_calc import grounded
    assert grounded(["water"], "") and not grounded(["water", "Flying"], "")
    assert not grounded(["water"], "Levitate") and not grounded(["water"], "", "air-balloon")
    assert grounded(["flying"], "levitate", "Iron Ball")


def test_iron_ball_does_not_stop_earth_eater(type_chart, battler):
    assert calc(type_chart, battler(["ground"]), {**battler(["fire"], ability="earth-eater"), "item": "iron-ball"},
                "ground") == 0.0


# ---------- Ring Target (#120) ----------
def test_ring_target_turns_the_holders_type_immunities_neutral(type_chart, battler):
    holder = {**battler(["fire", "flying"]), "item": "Ring Target"}
    assert calc(type_chart, battler(["ground"]), holder, "ground") == 2.0          # x2 on Fire, Flying x0 -> x1
    assert calc(type_chart, battler(["electric"]), {**battler(["ground"]), "item": "ring-target"}, "electric") == 1.0
    assert calc(type_chart, battler(["ground"]), battler(["fire", "flying"]), "ground") == 0.0


def test_ring_target_keeps_ability_immunities(type_chart, battler):
    levitate = {**battler(["fire"], ability="levitate"), "item": "ring-target"}
    assert calc(type_chart, battler(["ground"]), levitate, "ground") == 0.0
