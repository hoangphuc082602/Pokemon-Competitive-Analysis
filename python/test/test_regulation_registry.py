"""#203 (ADR-026): one list of regulations. Seams: regulation_registry.parse_registry (pure) and the committed file."""
import ast
import copy
import json
import re
from pathlib import Path

import pytest

from python.analytics.dim_tables import parse_regulation
from python.analytics.regulation_registry import REGISTRY, REGISTRY_PATH, RegistryError, parse_registry
from python.analytics.regulation_sources import RULES_DIR

ROOT = Path(__file__).resolve().parents[2]
DATA = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
FORMAT_ID = re.compile(r"gen9(champions)?vgc\d{4}reg[a-z0-9-]+")


def test_ids_are_unique_and_the_label_and_game_match_the_dimension_table():
    ids = [r.id for r in REGISTRY.regulations]
    assert len(set(ids)) == len(ids) > 0
    for r in REGISTRY.regulations:
        game, _, _, label = parse_regulation(r.id)
        assert (r.game.name, r.label) == (game, label)


def test_replay_formats_are_the_id_without_its_dash_ladder_or_bo3():
    for r in REGISTRY.regulations:
        assert r.replay_formats and {f.removesuffix("bo3") for f in r.replay_formats} == {r.id.replace("-", "")}


def test_an_inactive_regulation_is_listed_but_not_crawled():
    data = copy.deepcopy(DATA)
    data["regulations"][0]["active"] = False
    before, after = REGISTRY.crawl_formats(), parse_registry(data).crawl_formats()
    assert [f for f in before if f not in after] == data["regulations"][0]["replay_formats"]
    assert len(parse_registry(data).regulations) == len(REGISTRY.regulations)


def test_champions_m_b_and_m_c_wait_for_the_local_pipeline():     # activated by #211
    """The update job may append more inactive ones (#210), in a pull request this suite has to pass."""
    assert {"Champions Reg M-B 2026", "Champions Reg M-C 2026"} <= {r.label for r in REGISTRY.regulations if not r.active}


def test_every_regulation_has_the_smogon_ladder_format_of_its_usage():        # #208; Bo3 is another ladder
    for r in REGISTRY.regulations:
        assert r.usage_format and not r.usage_format.endswith("bo3")
        assert r.usage_format.replace("regulation", "reg") == r.id.replace("-", "")


def test_the_rules_format_is_the_one_each_rule_file_was_read_from():
    sources = {p.stem: json.loads(p.read_text(encoding="utf-8"))["source"]["format"] for p in RULES_DIR.glob("*.json")}
    listed = {r.id: r.rules_format for r in REGISTRY.regulations}
    assert sources and {k: listed.get(k) for k in sources} == sources


def _set(key, value):
    return lambda d: d["regulations"][0].__setitem__(key, value)


@pytest.mark.parametrize("change, message", [
    (_set("game", "Champions"), "prefix"),
    (_set("id", "gen10vgc2027rega"), "no Game"),
    (_set("replay_formats", ["gen9championsvgc2026regma"]), "not of"),
    (_set("spread_sources", [{"format": "gen9vgc2023regd", "months": ["2023-13"]}]), "YYYY-MM"),
    (_set("spread_sources", [{"format": "gen9vgc2023regd", "months": []}]), "YYYY-MM"),
    (_set("usage_format", "gen9championsvgc2026regma"), "not of"),
    (lambda d: d["regulations"].append(d["regulations"][0]), "twice"),
    (lambda d: d.__setitem__("evaluation_headline", "gen9vgc2099regz"), "evaluation_headline"),
])
def test_a_mistake_in_the_file_raises(change, message):
    data = copy.deepcopy(DATA)
    change(data)
    with pytest.raises(RegistryError, match=message):
        parse_registry(data)


def test_no_format_id_literal_is_left_in_the_code():
    found = []
    for path in (ROOT / "python").rglob("*.py"):
        if "test" in path.relative_to(ROOT).parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and FORMAT_ID.fullmatch(node.value):
                found.append(f"{path.relative_to(ROOT)}:{node.lineno} {node.value}")
    assert not found
