"""Damage-calc façade for the browser (ADR-014, #16): the only module the web app calls through Pyodide.

JSON in, JSON out. Builds level-50 stats from base stats + nature + EVs / IVs (stats_calc) and runs the existing
engine (damage_calc_v2) on a {(attack_type, defense_type): multiplier} type chart. Standard library and engine
modules only: no pandas, no database, no type_v2.

Request:
    {"attacker": side, "defender": side,
     "move": {"type": "fire", "power": 90, "damage_class": "physical" | "special",
              "critical_hit": false,                        # optional
              "name": "facade",                             # optional: Facade, multi-hit moves, move flags (#95)
              "hits": 3},                                   # optional: hits of a multi-hit move (damage_calc_v2)
     "type_chart": [["fire", "grass", 2.0], ...],          # pairs not listed are 1.0
     "field": {"multiple_targets": true,                    # optional: a spread move hitting more than one target
               "weather": "sun" | "rain" | "snow" | "sand" | null,   # optional
               "defender_screens": ["reflect", "light-screen", "aurora-veil"],   # optional: screens on the defender's side
               "doubles": true}}                            # optional, default true: more than one Pokémon per side
    side = {"types": ["fire"], "ability": "blaze", "base_stats": {hp, atk, def, spatk, spdef, spe},
            "nature": {"increased": "atk" | None, "decreased": "spatk" | None},
            "evs": {hp..spe: 0-252, total <= 508}, "ivs": {hp..spe: 0-31},
            "burned": false,                                # optional, read for the attacker only
            "boosts": {"atk": 1, "def": 0, "spatk": 0, "spdef": -1},   # optional stat stages, -6..+6 each
            "tera_type": "ground" | null,                   # optional, attacker only: one of the 18 types (STAB)
            "item": "charcoal" | null}                      # optional held item (PokéAPI slug; see damage_calc_v2)
Response: both sides' level-50 stats, min / max damage and the 16 rolls (lowest first), min / max as % of the defender's
HP, OHKO / 2HKO chance (% of the 16 rolls), focus_sash_chance (% of the rolls the defender's Focus Sash stops from OHKOing it,
0 without one; ohko_chance is then 0), spread modifier (0.75 or 1), crit modifier (1.5 or 1), weather modifier (1.5, 0.5 or 1),
weather defence modifier (1.5 when snow / sand boosts the defender's Def / SpD, or 1), burn modifier (0.5 or 1), Guts attack modifier (1.5 or 1),
hits used, the move's hit range [fewest, most], the 16 rolls and the power of each hit
(hit_rolls / hit_powers; rolls = the sum of roll i of every hit, KO chances over every combination of the hits' rolls),
the attack / defence stages applied (0 where a critical hit or Unaware ignores them), the stages ignored
(ignored_stages: [{"side", "stat", "stage", "ignored_by": "critical-hit" | "unaware"}]), the attack stat used
(attack_stat_used: {"side": "attacker" | "defender", "stat"}: Foul Play the target's Atk, Body Press the user's Def), the power used (after Facade and
the base-power modifiers), the items / abilities that changed the power (power_modifiers) and the screen / items /
abilities that changed the final damage (final_modifiers), type modifier, STAB (Tera / Adaptability: 1, 1.5, 2 or 2.25), category. Only the
mechanics the engine models (see damage_calc_v2).

Team analysis (#19), team_summary / team_summary_json:
    {"members": [side + {"name": str, "item": "choice-scarf" | ""}], "type_chart": [...]}   # at most 6 members
Response: per member level-50 stats, Speed after held item (speed_calc: Choice Scarf, Iron Ball) and role (role_label
thresholds on level-50 stats); speed tiers (fastest first, with the member's index in the request); role counts; for every attacking type in the chart, each
member's multiplier (type_calc, defender ability included) and the number of members weak / resisting / immune;
synergy score = (resisted + immune) - weak over that table (team_synergy). Weather, Tera, field effects: not modelled.
"""
import json

from python.calculations.damage_calc_v2 import SCREENS, WEATHER_DEFENSE, WEATHER_MODIFIERS, calculate_damage
from python.calculations.speed_calc import calculate_speed
from python.calculations.role_label import label_role
from python.calculations.team_synergy import analyze_role_distribution, calculate_team_synergy
from python.calculations.type_calc import calculate_type_multiplier
from python.calculations.stats_calc import calculate_final_stats

LEVEL = 50
STATS = ("hp", "atk", "def", "spatk", "spdef", "spe")
WEATHERS = (None, *WEATHER_MODIFIERS, *WEATHER_DEFENSE)
MAX_EV, MAX_EV_TOTAL, MAX_IV = 252, 508, 31
STAGE_STATS, MAX_STAGE = ("atk", "def", "spatk", "spdef"), 6
TERA_TYPES = ("normal", "fire", "water", "electric", "grass", "ice", "fighting", "poison", "ground", "flying",
              "psychic", "bug", "rock", "ghost", "dragon", "dark", "steel", "fairy")   # Stellar not modelled


def nature_modifiers(nature):
    """{"increased": "atk", "decreased": "spatk"} -> {atk: 1.1, spatk: 0.9, others 1.0}; same stat or None -> neutral."""
    mods = {s: 1.0 for s in STATS[1:]}
    up, down = (nature or {}).get("increased"), (nature or {}).get("decreased")
    for stat in (up, down):
        if stat is not None and stat not in mods:
            raise ValueError(f"unknown nature stat {stat!r}")
    if up != down:
        if up is not None:
            mods[up] = 1.1
        if down is not None:
            mods[down] = 0.9
    return mods


def _spread(values, name, top):
    out = {s: int((values or {}).get(s, 0)) for s in STATS}
    if any(v < 0 or v > top for v in out.values()):
        raise ValueError(f"{name} must be between 0 and {top}: {out}")
    return out


def level_50_stats(side):
    evs = _spread(side.get("evs"), "EVs", MAX_EV)
    if sum(evs.values()) > MAX_EV_TOTAL:
        raise ValueError(f"EVs total {sum(evs.values())} > {MAX_EV_TOTAL}")
    ivs = _spread(side.get("ivs", {s: MAX_IV for s in STATS}), "IVs", MAX_IV)
    base = {s: int(side["base_stats"][s]) for s in STATS}
    return calculate_final_stats(base, ivs, evs, LEVEL, nature_modifiers(side.get("nature")))


def stat_boosts(side, name):
    """side["boosts"] checked: {atk, def, spatk, spdef: an integer -6..+6}, missing stats 0."""
    boosts = side.get("boosts")
    boosts = {} if boosts is None else boosts
    if not isinstance(boosts, dict) or set(boosts) - set(STAGE_STATS) or any(
            type(v) is not int or abs(v) > MAX_STAGE for v in boosts.values()):
        raise ValueError(f"{name}.boosts must map {STAGE_STATS} to integers -{MAX_STAGE}..+{MAX_STAGE}, got {boosts!r}")
    return {s: boosts.get(s, 0) for s in STAGE_STATS}


def held_item(side, name):
    """side["item"] checked: a string (PokéAPI slug) or null / missing = no item."""
    item = side.get("item")
    if item is not None and not isinstance(item, str):
        raise ValueError(f"{name}.item must be a string or null, got {item!r}")
    return item or ""


def _battler(side, stats, name="side"):
    return {"types": [str(t).lower() for t in side["types"] if t], "ability": side.get("ability") or "",
            "item": held_item(side, name), "level": LEVEL, "stats": stats}


def calculate(request):
    move = request["move"]
    if move.get("power") is None or move.get("damage_class") not in ("physical", "special"):
        raise ValueError(f"move has no base power to calculate (damage class {move.get('damage_class')!r})")
    critical = move.get("critical_hit", False)
    if not isinstance(critical, bool):
        raise ValueError(f"move.critical_hit must be true or false, got {critical!r}")
    move = {"type": str(move["type"]).lower(), "power": float(move["power"]), "damage_class": move["damage_class"],
            "critical_hit": critical, "name": str(move.get("name") or ""), "hits": move.get("hits")}
    burned = request["attacker"].get("burned", False)
    if not isinstance(burned, bool):
        raise ValueError(f"attacker.burned must be true or false, got {burned!r}")
    chart = {(str(a).lower(), str(d).lower()): float(m) for a, d, m in request["type_chart"]}
    a_stats, d_stats = level_50_stats(request["attacker"]), level_50_stats(request["defender"])
    raw_field = request.get("field") or {}
    multiple, weather = raw_field.get("multiple_targets", False), raw_field.get("weather")
    if not isinstance(multiple, bool):
        raise ValueError(f"field.multiple_targets must be true or false, got {multiple!r}")
    if weather not in WEATHERS:
        raise ValueError(f"field.weather must be one of {WEATHERS}, got {weather!r}")
    screens, doubles = raw_field.get("defender_screens", []), raw_field.get("doubles", True)
    if not isinstance(screens, list) or any(s not in SCREENS for s in screens):
        raise ValueError(f"field.defender_screens must be a list of {tuple(SCREENS)}, got {screens!r}")
    if not isinstance(doubles, bool):
        raise ValueError(f"field.doubles must be true or false, got {doubles!r}")
    field = {"multiple_targets": multiple, "weather": weather, "defender_screens": screens, "doubles": doubles}
    tera_type = request["attacker"].get("tera_type")
    if tera_type is not None and tera_type not in TERA_TYPES:
        raise ValueError(f"attacker.tera_type must be null or one of the 18 types (Stellar not modelled), got {tera_type!r}")
    attacker = {**_battler(request["attacker"], a_stats, "attacker"), "burned": burned, "tera_type": tera_type,
                "boosts": stat_boosts(request["attacker"], "attacker")}
    defender = {**_battler(request["defender"], d_stats, "defender"), "boosts": stat_boosts(request["defender"], "defender")}
    r = calculate_damage(attacker, defender, move, chart, field)
    hp = d_stats["hp"]
    return {"attacker_stats": a_stats, "defender_stats": d_stats,
            "min_damage": r["min_damage"], "max_damage": r["max_damage"], "rolls": r["rolls"],
            "min_percent": round(100 * r["min_damage"] / hp, 1), "max_percent": round(100 * r["max_damage"] / hp, 1),
            "ohko_chance": r["ohko_chance"], "two_hko_chance": r["two_hko_chance"], "focus_sash_chance": r["focus_sash_chance"],
            "spread_modifier": r["spread_modifier"], "crit_modifier": r["crit_modifier"],
            "weather_modifier": r["weather_modifier"], "weather_defense_modifier": r["weather_defense_modifier"],
            "burn_modifier": r["burn_modifier"], "guts_modifier": r["guts_modifier"],
            "attack_modifiers": r["attack_modifiers"],
            "attack_stage": r["attack_stage"], "defense_stage": r["defense_stage"],
            "ignored_stages": r["ignored_stages"], "attack_stat_used": r["attack_stat_used"],
            "power": r["power"], "power_modifiers": r["power_modifiers"],
            "hits": r["hits"], "hit_range": r["hit_range"], "hit_rolls": r["hit_rolls"], "hit_powers": r["hit_powers"],
            "final_modifiers": r["final_modifiers"],
            "type_modifier": r["type_modifier"], "stab": r["stab"],
            "category": r["category"]}


def calculate_json(text):
    """String in, string out: what the web worker calls (no Python objects cross the JS boundary)."""
    return json.dumps(calculate(json.loads(text)), allow_nan=False)


MAX_MEMBERS = 6


def _team_member(m):
    stats = level_50_stats(m)
    ivs = _spread(m.get("ivs", {s: MAX_IV for s in STATS}), "IVs", MAX_IV)
    evs = _spread(m.get("evs"), "EVs", MAX_EV)
    speed = calculate_speed(int(m["base_stats"]["spe"]), ivs["spe"], evs["spe"], LEVEL,
                            nature_modifiers(m.get("nature"))["spe"], m.get("item"))
    return {"name": str(m.get("name") or ""), "stats": stats, "speed": speed, "role": label_role({"stats": stats})}


def team_summary(request):
    """Team analysis (#19). Request: {"members": [side + "name" + "item"], "type_chart": [...]}, at most 6 members."""
    members = request["members"]
    if len(members) > MAX_MEMBERS:
        raise ValueError(f"a team has at most {MAX_MEMBERS} Pokémon, got {len(members)}")
    rows = [_team_member(m) for m in members]
    order = sorted(range(len(rows)), key=lambda i: -rows[i]["speed"])   # stable: ties keep team order
    chart = {(str(a).lower(), str(d).lower()): float(m) for a, d, m in request["type_chart"]}
    table = []
    for attack_type in sorted({a for a, _ in chart}):
        # a neutral attacker (no -ate / Scrappy); the defender's ability counts (Levitate, Flash Fire, Thick Fat...)
        mults = [calculate_type_multiplier(chart, {"ability": ""}, _battler(m, row["stats"]), {"type": attack_type})
                 for m, row in zip(members, rows)]
        table.append({"type": attack_type, "multipliers": mults, "weak": sum(x > 1 for x in mults),
                      "resist": sum(0 < x < 1 for x in mults), "immune": sum(x == 0 for x in mults)})
    synergy = calculate_team_synergy({r["type"]: r["weak"] for r in table},
                                     {r["type"]: r["resist"] + r["immune"] for r in table})
    return {"members": rows, "speed_tiers": [{"index": i, "name": rows[i]["name"], "speed": rows[i]["speed"]} for i in order],
            "roles": analyze_role_distribution(rows), "type_table": table, "synergy_score": synergy}


def team_summary_json(text):
    """String in, string out, like calculate_json."""
    return json.dumps(team_summary(json.loads(text)), allow_nan=False)
