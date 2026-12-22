"""Speed comparison façade for the browser (#177, ADR-025): what speed.html calls through Pyodide. JSON in, JSON out.

Request:
    {"subject": side + {"name": str, "item": "choice-scarf" | ""},          # side as in calc_facade; only base_stats.spe,
                                                                            # nature, EVs / IVs and item are read
     "others": [{"name": str, "base_spe": int}, ...]}                        # at most MAX_SPEED_OTHERS
Response: the subject's level-50 Speed after its held item (speed_calc: Choice Scarf x1.5, Iron Ball x0.5); SPEED_SPREADS,
the spreads assumed for every other Pokémon (no held item); per other Pokémon its Speed under each spread and the
subject's verdict against it ("faster" / "tie" / "slower"). Tailwind, Trick Room, paralysis, stat stages and Speed
abilities are not modelled. A separate module so that the pages without it do not download it (bundle budgets).
"""
import json

from python.calculations.calc_facade import LEVEL, MAX_EV, MAX_IV, _team_member
from python.calculations.speed_calc import calculate_speed

MAX_SPEED_OTHERS = 2000
# The spreads assumed for the other Pokémon (#177), fastest first; none holds an item.
SPEED_SPREADS = (
    {"id": "max", "label": "Max Speed: 252 EVs, 31 IVs, +Spe nature", "ev": MAX_EV, "iv": MAX_IV, "nature": 1.1},
    {"id": "neutral", "label": "252 EVs, 31 IVs, neutral nature", "ev": MAX_EV, "iv": MAX_IV, "nature": 1.0},
    {"id": "none", "label": "No Speed EVs: 0 EVs, 31 IVs, neutral nature", "ev": 0, "iv": MAX_IV, "nature": 1.0},
    {"id": "min", "label": "Min Speed (Trick Room): 0 EVs, 0 IVs, −Spe nature", "ev": 0, "iv": 0, "nature": 0.9},
)


def _verdict(mine, theirs):
    return "faster" if mine > theirs else "tie" if mine == theirs else "slower"


def speed_compare(request):
    """Speed comparison (#177): the subject's level-50 Speed against every other Pokémon under SPEED_SPREADS."""
    subject, others = request["subject"], request["others"]
    if len(others) > MAX_SPEED_OTHERS:
        raise ValueError(f"at most {MAX_SPEED_OTHERS} Pokémon to compare, got {len(others)}")
    speed = _team_member(subject)["speed"]
    rows = []
    for o in others:
        base = int(o["base_spe"])
        if base < 1:
            raise ValueError(f"base Speed must be positive: {o!r}")
        speeds = [calculate_speed(base, sp["iv"], sp["ev"], LEVEL, sp["nature"]) for sp in SPEED_SPREADS]
        rows.append({"name": str(o.get("name") or ""), "base_spe": base, "speeds": speeds,
                     "verdicts": [_verdict(speed, x) for x in speeds]})
    return {"speed": speed, "spreads": [{"id": sp["id"], "label": sp["label"]} for sp in SPEED_SPREADS], "others": rows}


def speed_compare_json(text):
    """String in, string out, like calculate_json."""
    return json.dumps(speed_compare(json.loads(text)), allow_nan=False)
