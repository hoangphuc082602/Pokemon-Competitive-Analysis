"""#231, ADR-028: Showdown learnsets for the forms PokéAPI has none of. Synthetic sources, no network. Seams:
data_showdown_learnsets.learnset_reader / build / differences / main, and the committed file."""
import json

import pandas as pd
import pytest

from python.analytics.regulation_registry import REGISTRY
from python.analytics.regulation_sources import LEARNSETS_DIR, load_rules, load_showdown_learnsets, version_group
from python.crawl_data import data_showdown_learnsets as job
from python.crawl_data.data_showdown_learnsets import Learnset, PokeApi, Regulation
from python.crawl_data.showdown_ts import ShowdownDataError

STATS = "baseStats: { hp: 1, atk: 1 }"
DEX = f"""export const Pokedex: T = {{
	rillaboom: {{ name: "Rillaboom", types: ["Grass"], {STATS} }},
	salamence: {{ name: "Salamence", types: ["Dragon"], {STATS} }},
	salamencemega: {{ name: "Salamence-Mega", baseSpecies: "Salamence", forme: "Mega", types: ["Dragon"], baseStats: {{ hp: 1, atk: 9 }} }},
	squawkabilly: {{ name: "Squawkabilly", types: ["Normal"], {STATS} }},
	squawkabillyblue: {{ name: "Squawkabilly-Blue", baseSpecies: "Squawkabilly", types: ["Normal"], {STATS} }},
	persian: {{ name: "Persian", types: ["Normal"], {STATS} }},
	persianalola: {{ name: "Persian-Alola", baseSpecies: "Persian", types: ["Dark"], {STATS} }},
	golisopod: {{ name: "Golisopod", types: ["Bug"], {STATS} }},
}};
"""
FILES = {
    "data/pokedex.ts": DEX,
    "data/learnsets.ts": 'export const Learnsets: T = {\n\tgolisopod: { learnset: { slash: ["9M"] } },\n};\n',
    "data/mods/champions/scripts.ts": "export const Scripts: T = {\n\tinherit: 'gen9',\n};\n",
    "data/mods/champions/learnsets.ts": """export const Learnsets: T = {
	rillaboom: { learnset: { woodhammer: ["9M"], uturn: ["9M"] } },
	salamence: { learnset: { slash: ["9M"] } },
	squawkabilly: { learnset: { uturn: ["9M"] } },
	persian: { learnset: { slash: ["9M"] } },
};
""",
    "data/mods/championsregmb/scripts.ts": "export const Scripts: T = {\n\tinherit: 'champions',\n};\n",
    "data/mods/championsregmb/learnsets.ts": 'export const Learnsets: T = {\n\trillaboom: { learnset: { uturn: ["9M"] } },\n};\n',
}
MOVES = {"woodhammer": "wood-hammer", "uturn": "u-turn", "slash": "slash", "protect": "protect"}
SPECIES = {"rillaboom": "rillaboom", "salamence": "salamence", "salamence-mega": "salamence", "golisopod": "golisopod",
           "squawkabilly-green-plumage": "squawkabilly-green-plumage", "persian": "persian", "persian-alola": "persian",
           "squawkabilly-blue-plumage": "squawkabilly-green-plumage"}


def _reader(mod="champions", moves=MOVES):
    return job.learnset_reader(FILES.get, mod, moves)


def _pokeapi(**learnsets):
    return PokeApi(SPECIES, MOVES, frozenset({"protect"}), {f: frozenset(m) for f, m in learnsets.items()})


def test_a_learnset_comes_from_the_forms_own_entry_or_is_marked_as_the_base_species():
    learnset = _reader()
    assert learnset("rillaboom") == Learnset("rillaboom", frozenset({"wood-hammer", "u-turn"}))
    assert learnset("salamence-mega") == Learnset("salamence", frozenset({"slash"}))
    assert learnset("squawkabilly-blue-plumage") == Learnset("squawkabilly-green-plumage", frozenset({"u-turn"}))


def test_a_regional_form_never_takes_the_base_species_learnset():
    assert _reader()("persian-alola") is None


def test_the_learnsets_of_showdowns_base_data_are_never_used():
    assert _reader()("golisopod") is None      # only data/learnsets.ts, another game, has it


def test_a_mod_overrides_the_entries_of_its_parent_and_keeps_the_others():
    learnset = _reader("championsregmb")
    assert learnset("rillaboom").moves == {"u-turn"} and learnset("salamence").moves == {"slash"}


def test_an_unknown_move_or_form_fails():
    with pytest.raises(ShowdownDataError, match="woodhammer"):
        _reader(moves={"uturn": "u-turn"})("rillaboom")
    with pytest.raises(ShowdownDataError, match="mewthree"):
        _reader()("mewthree")


def test_only_the_forms_pokeapi_lacks_are_taken():
    forms = frozenset({"rillaboom", "salamence", "salamence-mega"})
    regulation = Regulation("m-c", forms, _reader())
    assert set(job.build([regulation], _pokeapi(salamence=["protect"]))) == {"rillaboom"}   # the Mega has its default form's


def test_a_form_neither_source_has_fails():
    with pytest.raises(ShowdownDataError, match="golisopod"):
        job.build([Regulation("m-c", frozenset({"golisopod"}), _reader())], _pokeapi())


def test_an_allowed_form_missing_from_the_crawl_fails():
    with pytest.raises(ShowdownDataError, match="mewthree"):
        job.build([Regulation("m-c", frozenset({"mewthree"}), _reader())], _pokeapi())


def test_a_learnset_that_differs_between_regulations_fails_only_where_both_allow_the_form():
    newest = Regulation("m-c", frozenset({"rillaboom"}), _reader())
    with pytest.raises(ShowdownDataError, match=r"rillaboom \(m-b\)"):
        job.build([Regulation("m-b", frozenset({"rillaboom"}), _reader("championsregmb")), newest], _pokeapi())
    other = Regulation("m-b", frozenset({"salamence"}), _reader("championsregmb"))
    assert job.build([other, newest], _pokeapi())["rillaboom"].moves == {"wood-hammer", "u-turn"}


def test_differences_compare_damaging_moves_of_non_mega_forms():
    regulation = Regulation("m-c", frozenset({"rillaboom", "salamence", "salamence-mega"}), _reader())
    pokeapi = _pokeapi(**{"rillaboom": ["u-turn", "slash"], "salamence": ["slash", "protect"], "salamence-mega": ["u-turn"]})
    assert job.differences(regulation, pokeapi) == (2, {"rillaboom": (["slash"], ["wood-hammer"])})


def test_the_pokeapi_crawl_is_read_by_name(tmp_path):
    pd.DataFrame({"poke_id": [6, 10034], "pokemon": ["charizard", "charizard-mega-x"], "species_id": [6, 6]}).to_csv(tmp_path / "stats_raw.csv")
    pd.DataFrame({"move_id": [1, 2], "move_name": ["u-turn", "protect"], "damage_class_id": [2, 1]}).to_csv(tmp_path / "move_raw.csv")
    pd.DataFrame({"damage_class_id": [1, 2], "damage_class": ["status", "physical"]}).to_csv(tmp_path / "data_damage_class.csv")
    pd.DataFrame({"pokemon_id": [6, 6, 10326], "move_id": [1, 2, 1]}).to_csv(tmp_path / "pokemon_moves_champions.csv")
    assert job.read_pokeapi(tmp_path, "champions") == PokeApi(
        {"charizard": "charizard", "charizard-mega-x": "charizard"}, {"uturn": "u-turn", "protect": "protect"},
        frozenset({"protect"}), {"charizard": frozenset({"u-turn", "protect"})})


# ---------------------------------------------------------------- the committed file
def test_the_committed_learnsets_are_read_at_the_newest_active_regulations_commit():
    source = json.loads((LEARNSETS_DIR / "champions.json").read_text(encoding="utf-8"))["source"]
    active = [r.id for r in REGISTRY.regulations if r.active and version_group(r.id) == "champions"]
    assert source["regulation"] == active[-1]
    assert load_rules(active[-1]).source.endswith(source["commit"][:12])


def test_the_committed_learnsets_cover_the_forms_of_the_issue():
    """#231: 32 forms of Reg M-C; #232: 31 more of Reg M-D."""
    forms = load_showdown_learnsets("champions").forms
    of_mc = load_rules("gen9championsvgc2026regm-c")
    assert (len(forms), len(forms.keys() & (of_mc.forms | of_mc.mega_forms))) == (63, 32) and all(moves for _, moves in forms.values())
    assert {f: s for f, (s, _) in forms.items() if s != f} == {
        "salamence-mega": "salamence", "golisopod-mega": "golisopod", "baxcalibur-mega": "baxcalibur",
        "heatran-mega": "heatran", "latias-mega": "latias", "latios-mega": "latios",
        **{f"tatsugiri-{f}": "tatsugiri-curly" for f in ("droopy", "stretchy", "curly-mega", "droopy-mega", "stretchy-mega")},
        **{f"squawkabilly-{c}-plumage": "squawkabilly-green-plumage" for c in ("blue", "white", "yellow")}}


def test_a_learnset_file_of_another_schema_fails(tmp_path):
    (tmp_path / "champions.json").write_text(json.dumps({"schema_version": 99, "version_group": "champions"}), encoding="utf-8")
    with pytest.raises(ValueError, match="schema 99"):
        load_showdown_learnsets("champions", tmp_path)
    assert load_showdown_learnsets("scarlet-violet", tmp_path) is None
