from collections.abc import Mapping

# DEFENSIVE ABILITIES
DEFENSIVE_ABILITY_IMMUNITIES = {
    "levitate": ["ground"],
    "flash-fire": ["fire"],
    "water-absorb": ["water"],
    "volt-absorb": ["electric"],
    "lightning-rod": ["electric"],
    "motor-drive": ["electric"],
    "sap-sipper": ["grass"],
    "storm-drain": ["water"],
    "dry-skin": ["water"],
    "earth-eater": ["ground"],
    "well-baked-body": ["fire"]
}

DEFENSIVE_ABILITY_RESISTANCES = {
    "thick-fat": {
        "fire": 0.5,
        "ice": 0.5
    },
    "heatproof": {
        "fire": 0.5
    },
    "purifying-salt": {
        "ghost": 0.5
    }
}

# OFFENSIVE ABILITIES
OFFENSIVE_ABILITY_BYPASS = {

    "scrappy": {
        "normal": ["ghost"],
        "fighting": ["ghost"]
    }
}

OFFENSIVE_TYPE_OVERRIDE = {
    "normalize": "normal",
    "pixilate": "fairy",
    "refrigerate": "ice",
    "aerilate": "flying",
    "galvanize": "electric"
}

def normalize_ability_name(ability):
    """'Flash Fire' / 'flash fire' / 'flash_fire' -> 'flash-fire' (slug dùng trong các bảng bên trên)."""
    return str(ability or "").strip().lower().replace(" ", "-").replace("_", "-")


# Abilities that break the target's ability (Mold Breaker; #97: Teravolt / Turboblaze act the same, as in
# @smogon/calc hasAbility('Mold Breaker', 'Teravolt', 'Turboblaze')).
MOLD_BREAKERS = frozenset({"mold-breaker", "teravolt", "turboblaze"})


def breaks_abilities(ability):
    """True when `ability` (any spelling normalize_ability_name accepts) ignores the target's ability."""
    return normalize_ability_name(ability) in MOLD_BREAKERS


# #119: held items that decide grounding (Air Balloon: Ground immunity; Iron Ball: Ground hits Flying / Levitate)
AIR_BALLOON, IRON_BALL = "air-balloon", "iron-ball"
# #120: Ring Target: the holder's type immunities become x1 (Showdown onNegateImmunity; ability immunities stay)
RING_TARGET = "ring-target"


def grounded(types, ability, item=""):
    """#119: touches the ground (terrain applies): Iron Ball grounds; else not Flying-type, not Levitate, no Air
    Balloon. Gravity and Magnet Rise are not modelled."""
    item = normalize_ability_name(item)
    if item == IRON_BALL:
        return True
    return ("flying" not in [str(t).lower() for t in types if t] and normalize_ability_name(ability) != "levitate"
            and item != AIR_BALLOON)


# BASE TYPE LOOKUP
def get_type_multiplier(type_chart_df,attack_type,defense_type):
    """type_chart_df: DataFrame (attack_type, defense_type, multiplier) hoặc Mapping
    {(attack_type, defense_type): multiplier} với key lowercase (ADR-014, chạy Pyodide không cần pandas).
    Cặp không có trong chart -> 1.0."""
    if isinstance(type_chart_df, Mapping):
        return float(
            type_chart_df.get((attack_type.lower(), defense_type.lower()), 1.0)
        )
    result = type_chart_df[
        (type_chart_df["attack_type"]== attack_type.lower())
        &
        (type_chart_df["defense_type"]== defense_type.lower())
    ]
    if result.empty:
        return 1.0
    return float(
        result.iloc[0]["multiplier"]
    )

# TYPE OVERRIDE
def get_actual_move_type(attacker,move):
    move_type = (
        move["type"]
        .lower()
    )
    ability = normalize_ability_name(attacker["ability"])

    # #118: a type-locked move (Showdown noModifyType, a Terastallized user's Tera Blast) keeps its type
    if move.get("type_locked"):
        return move_type

    # Normalize đổi MỌI move thành Normal
    if ability == "normalize":
        return "normal"

    # -ate abilities chỉ đổi move vốn là Normal
    if (move_type == "normal"
        and
        ability in OFFENSIVE_TYPE_OVERRIDE):
        return OFFENSIVE_TYPE_OVERRIDE[ability]
    return move_type

# SCRAPPY
def bypass_immunity(
    attacker,
    move_type,
    defense_type
):
    ability = (
        normalize_ability_name(attacker["ability"])
    )
    bypass_map = (
        OFFENSIVE_ABILITY_BYPASS
        .get(ability,{})
    )
    ignored_types = (
        bypass_map
        .get(
            move_type,
            []
        )
    )
    return (
        defense_type
        in ignored_types
    )

# IMMUNITY CHECK
def apply_defensive_immunity(
    move_type,
    defender
):
    ability = (
        normalize_ability_name(defender["ability"])
    )
    immune_types = (
        DEFENSIVE_ABILITY_IMMUNITIES
        .get(
            ability,
            []
        )
    )
    if move_type in immune_types:
        return 0.0
    return None

# RESISTANCE CHECK
def apply_defensive_resistance(
    multiplier,
    move_type,
    defender
):
    ability = (
        normalize_ability_name(defender["ability"])
    )
    resist_map = (
        DEFENSIVE_ABILITY_RESISTANCES
        .get(
            ability,
            {}
        )
    )
    if move_type in resist_map:
        multiplier *= (
            resist_map[
                move_type
            ]
        )
    return multiplier


def ability_resistance(attacker, defender, move_type):
    """#126: the defender's ability resistance to a move of `move_type` (Thick Fat, Heatproof, Purifying Salt: 0.5),
    1.0 when none or when the attacker breaks abilities (Mold Breaker). In game it halves the attack stat (Showdown
    onSourceModifyAtk / SpA), it is not type effectiveness: the damage engine applies it there."""
    if breaks_abilities(attacker.get("ability")):
        return 1.0
    return float(apply_defensive_resistance(1.0, move_type, defender))


# MAIN FUNCTION
def calculate_type_multiplier(
    type_chart_df,
    attacker,
    defender,
    move,
    ability_resistances=True
):
    """The type multiplier of `move` on `defender`: type chart, ability immunities, held items. ability_resistances=False
    (#126): without the defender's ability resistances (ability_resistance()), the type effectiveness a resist berry
    reads and the damage engine's type step."""
    move_type = (
        get_actual_move_type(
            attacker,
            move
        )
    )
    attacker_ability = (
        normalize_ability_name(attacker["ability"])
    )
    multiplier = 1.0
    # #119: held items (an item, so Mold Breaker does not ignore it)
    defender_item = normalize_ability_name(defender.get("item"))
    if move_type == "ground" and defender_item == AIR_BALLOON:
        return 0.0
    iron_ball_ground = move_type == "ground" and defender_item == IRON_BALL

    # TYPE CHART
    for defense_type in defender["types"]:
        if defense_type is None:
            continue
        defense_type = (
            defense_type.lower()
        )
        type_multiplier = (
            get_type_multiplier(
                type_chart_df,
                move_type,
                defense_type
            )
        )

        # SCRAPPY; IRON BALL grounds a Flying type (#119); RING TARGET (#120)
        if (
            type_multiplier == 0
            and
            (bypass_immunity(
                attacker,
                move_type,
                defense_type
            ) or (iron_ball_ground and defense_type == "flying") or defender_item == RING_TARGET)
        ):
            type_multiplier = 1
        multiplier *= (
            type_multiplier
        )

    # MOLD BREAKER
    if attacker_ability not in MOLD_BREAKERS:
        immunity_result = (
            None if iron_ball_ground and normalize_ability_name(defender["ability"]) == "levitate"   # #119 Iron Ball
            else apply_defensive_immunity(
                move_type,
                defender
            )
        )
        if immunity_result == 0:
            return 0.0
        if ability_resistances:
            multiplier = (
                apply_defensive_resistance(
                    multiplier,
                    move_type,
                    defender
                )
            )
    return float(
        multiplier
    )