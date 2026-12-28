"""#147: the rules of a regulation (allowed Pokémon, items, Mega forms) from Pokémon Showdown's format data. Excerpts of
the files at 81c39fb3facd (fixtures/showdown): no network. Seams: showdown_ts.read_table, data_regulation_rules.build
and main, regulation_sources.load_rules."""
import json
from pathlib import Path

import pandas as pd
import pytest
import requests

from python.analytics.regulation_registry import REGISTRY
from python.analytics.regulation_sources import RULES_DIR, load_rules
from python.crawl_data import data_regulation_rules as job
from python.crawl_data.showdown_ts import OPAQUE, ShowdownDataError, read_table

FIXTURES = Path(__file__).parent / "fixtures" / "showdown"
COMMIT = "81c39fb3facd0c82bc6753295b2b079190fa3e6f"
M_A, REG_I = "gen9championsvgc2026regm-a", "gen9vgc2025regi"
POKEMON = {"charizard", "charizard-mega-x", "charizard-mega-y", "blaziken", "blaziken-mega", "meowstic-male",
           "meowstic-female", "meowstic-mega", "raichu", "raichu-alola", "raichu-mega-x", "raichu-mega-y", "mew",
           "vivillon", "zacian", "zacian-crowned", "aegislash-shield", "aegislash-blade", "pikachu", "koraidon", "sinistea",
           "garchomp", "garchomp-mega", "garchomp-mega-z", "greninja", "greninja-battle-bond"}
ITEMS = {"charizardite-x", "charizardite-y", "blazikenite", "meowsticite", "raichunite-x", "raichunite-y", "leftovers",
         "life-orb", "sitrus-berry", "choice-scarf", "choice-specs", "rusted-sword", "kings-rock", "garchompite",
         "garchompite-z", "cornn-berry", "pretty-wing"}
# The 59 Megas typed by hand for #131, which the job must reproduce.
MEGAS_M_A = """abomasnow absol aerodactyl aggron alakazam altaria ampharos audino banette beedrill blastoise camerupt
chandelure chesnaught chimecho clefable crabominable delphox dragonite drampa emboar excadrill feraligatr floette froslass
gallade garchomp gardevoir gengar glalie glimmora golurk greninja gyarados hawlucha heracross houndoom kangaskhan lopunny
lucario manectric medicham meganium meowstic pidgeot pinsir sableye scizor scovillain sharpedo skarmory slowbro starmie
steelix tyranitar venusaur victreebel""".split()


REG_I_RESTRICTED = "'Open Team Sheets', 'Limit Two Restricted'],\n\t\trestricted: ['Restricted Legendary'],"   # only Reg I


def _reader(**changed):
    """Reads the fixtures; `changed`: path -> (old, new) text replaced in that file."""
    def read(path):
        p = FIXTURES / path
        if not p.exists():
            return None
        text = p.read_text(encoding="utf-8")
        for old, new in changed.get(path, []):
            assert text.count(old) == 1, old
            text = text.replace(old, new)
        return text
    return read


def _build(regulation, read=None, pokemon=POKEMON, items=ITEMS):
    return job.build(read or _reader(), regulation, COMMIT, pokemon, items, "2026-12-16")


# ---------------------------------------------------------------- reader
def test_a_table_is_read_past_comments_functions_and_braces_in_strings():
    text = """/*
export const T: X = {
	decoy: {},
};
*/
export const T: import('../x').Table = {
	a: { name: "King's {Rock", n: -1, half: 0.5, "q-k": null, list: ['x', 'it\\'s'] }, // } not a brace
	b: {
		onTry(source) { if (source.a?.["b"]) { return `${source}}`; } return [1, 2]; },
		call: (this.x as any).y(1, 2),
		joined: 'a' + 'b',
		yes: true,
	},
};
"""
    assert read_table(text, "T") == {"a": {"name": "King's {Rock", "n": -1, "half": 0.5, "q-k": None, "list": ["x", "it's"]},
                                     "b": {"onTry": OPAQUE, "call": OPAQUE, "joined": OPAQUE, "yes": True}}


@pytest.mark.parametrize("text", [
    "export const T = {\n\ta: {},\n\ta: {},\n};", "export const T = {\n\ta: {\n};", "export const U = {\n};"])
def test_a_table_of_another_shape_fails(text):
    with pytest.raises(ShowdownDataError):
        read_table(text, "T")


# ---------------------------------------------------------------- legality
def test_a_champions_regulation_allows_what_its_mod_chain_leaves_standard():
    rule, _ = _build(M_A)
    assert set(rule["forms"]) == {"aegislash-shield", "charizard", "garchomp", "greninja", "meowstic-female", "meowstic-male", "pikachu",
                                  "raichu", "raichu-alola", "vivillon"}
    assert rule["mega_forms"] == {"charizard-mega-x": "charizardite-x", "charizard-mega-y": "charizardite-y",
                                  "garchomp-mega": "garchompite", "meowstic-mega": "meowsticite"}


def test_items_follow_the_last_mod_that_sets_them():
    """Blazikenite: Past in the base data, re-allowed by champions (null), banned again by championsregma."""
    rule, _ = _build(M_A)
    assert set(rule["items"]) == {"charizardite-x", "charizardite-y", "garchompite", "meowsticite", "leftovers",
                                  "sitrus-berry", "choice-scarf", "kings-rock"}
    assert rule["mega_stones"] == ["charizardite-x", "charizardite-y", "garchompite", "meowsticite"]
    assert "blazikenite" in _build("gen9championsvgc2026regm-b")[0]["items"]


def test_the_flat_rules_ban_is_lifted_for_a_restricted_tag():
    """Reg I: restricted Pokémon allowed (capped per team), Mythical ones not; no Mega outside Champions."""
    rule, _ = _build(REG_I)
    assert rule["restricted_forms"] == ["koraidon", "zacian"] and "mew" not in rule["forms"]
    assert "zacian-crowned" in rule["secondary_forms"]            # battle-only: reached with its Rusted Sword
    assert rule["mega_forms"] == {} and rule["mega_stones"] == []


def test_a_format_banlist_bans_pokemon_and_items():
    read = _reader(**{"config/formats.ts": [(REG_I_RESTRICTED,
                                             REG_I_RESTRICTED + " banlist: ['Raichu', 'Leftovers', 'Meowstic-F'],")]})
    rule, _ = _build(REG_I, read)
    assert not {"raichu", "raichu-alola", "meowstic-female"} & set(rule["forms"])       # a base name bans every form
    assert "meowstic-male" in rule["forms"] and "leftovers" not in rule["items"]


@pytest.mark.parametrize("new", ["banlist: ['Sky Drop'],", "unbanlist: ['Mew'],"])
def test_a_ban_this_job_cannot_apply_fails(new):
    """A move or ability ban, or a misspelt name."""
    read = _reader(**{"config/formats.ts": [(REG_I_RESTRICTED, REG_I_RESTRICTED + new)]})
    with pytest.raises(ShowdownDataError, match="Sky Drop|Mew"):
        _build(REG_I, read)


def test_an_unknown_rule_fails():
    read = _reader(**{"config/formats.ts": [(REG_I_RESTRICTED, "'Paldea Pokedex'],")]})
    with pytest.raises(ShowdownDataError, match="Paldea Pokedex"):
        _build(REG_I, read)


def test_the_older_shape_of_mega_stones_is_read():
    """Before 2026 megaStone was a name and megaEvolves the base."""
    read = _reader(**{"data/items.ts": [('megaStone: { "Garchomp": "Garchomp-Mega" }',
                                         'megaStone: "Garchomp-Mega", megaEvolves: "Garchomp"')]})
    assert _build(M_A, read)[0]["mega_forms"]["garchomp-mega"] == "garchompite"


def test_a_format_missing_at_the_commit_fails():
    with pytest.raises(ShowdownDataError, match="0 formats"):
        _build("gen9championsvgc2026regm-z")


# ---------------------------------------------------------------- PokéAPI names
def test_a_pokemon_or_item_without_a_pokeapi_name_fails_with_every_such_name():
    with pytest.raises(ShowdownDataError, match=r"(?s)Garchomp.*Leftovers"):
        _build(M_A, pokemon=POKEMON - {"garchomp"}, items=ITEMS - {"leftovers"})


def test_names_merged_into_one_pokeapi_form_are_reported():
    rule, notes = _build(M_A)
    assert "Meowstic-F-Mega + Meowstic-M-Mega -> meowstic-mega" in notes["merged"]
    assert "aegislash-blade" in rule["secondary_forms"]


def test_item_overrides_map_renamed_items():
    assert "pretty-wing" in _build(REG_I)[0]["items"]


# ---------------------------------------------------------------- command line
@pytest.fixture
def master(tmp_path):
    m = tmp_path / "raw"
    m.mkdir()
    pd.DataFrame({"pokemon": sorted(POKEMON)}).to_csv(m / "stats_raw.csv", index=False)
    pd.DataFrame({"item_name": sorted(ITEMS)}).to_csv(m / "item_raw.csv", index=False)
    return m


class _Response:
    def __init__(self, path):
        self.status_code = 200 if path.exists() else 404
        self.content = path.read_bytes() if path.exists() else b""

    def raise_for_status(self):
        pass


def _args(master, tmp_path, *more):
    return ["--regulation", M_A, "--master", str(master), "--cache", str(tmp_path / "cache"), "--out", str(tmp_path / "rules"), *more]


def test_the_job_writes_a_rule_file_with_its_source_and_resumes_from_the_cache(master, tmp_path, monkeypatch, capsys):
    calls = []

    def get(url, timeout):
        calls.append(url)
        return _Response(FIXTURES / url.split(f"/{COMMIT}/")[1])
    monkeypatch.setattr(job.cached_reader, "__defaults__", (job.CACHE, get, 4, 1.0))
    assert job.main(_args(master, tmp_path, "--commit", COMMIT)) == 0
    written = json.loads((tmp_path / "rules" / f"{M_A}.json").read_text(encoding="utf-8"))
    assert written["source"]["commit"] == COMMIT and written["source"]["format"] == "[Gen 9 Champions] VGC 2026 Reg M-A"
    rules = load_rules(M_A, tmp_path / "rules")
    assert "blazikenite" not in rules.items and "aegislash-blade" in rules.forms and COMMIT[:12] in rules.source
    n = len(calls)
    assert len(set(calls)) == n
    assert job.main(_args(master, tmp_path)) == 0                 # commit from the rule file, every file from the cache
    assert len(calls) == n and "added [], removed []" in capsys.readouterr().out


@pytest.mark.parametrize("more", [[], ["--commit", "81c39fb3facd"], ["--commit", "master"]])
def test_the_job_needs_a_full_commit_sha(master, tmp_path, more):
    with pytest.raises(SystemExit):
        job.main(_args(master, tmp_path, *more))


def test_a_failed_download_is_retried_and_leaves_no_file(tmp_path):
    def get(url, timeout):
        raise requests.ConnectionError("down")
    with pytest.raises(requests.ConnectionError):
        job.cached_reader(COMMIT, tmp_path, get, retries=2, backoff=0)("data/items.ts")
    assert list(tmp_path.rglob("*.*")) == []


# ---------------------------------------------------------------- committed rule files
def test_the_committed_rules_of_reg_m_a_reproduce_the_59_megas_of_131():
    rules = load_rules(M_A)
    assert rules.mega_forms == {f"{n}-mega" for n in MEGAS_M_A} | {"charizard-mega-x", "charizard-mega-y"}
    assert len(rules.mega_forms) == 59 and len(rules.items) == 117
    assert "froslassite" in rules.items and "blazikenite" not in rules.items and "blaziken" not in rules.forms


def test_every_published_regulation_has_a_committed_rule_file():
    manifest = Path(__file__).resolve().parents[2] / "web" / "public" / "data" / "manifest.json"
    for r in json.loads(manifest.read_text(encoding="utf-8"))["regulations"]:
        rules = load_rules(r["id"])
        assert rules is not None and rules.forms and rules.items, r["id"]
        raw = json.loads((RULES_DIR / f"{r['id']}.json").read_text(encoding="utf-8"))
        assert job.SHA.fullmatch(raw["source"]["commit"]) and set(raw["mega_stones"]) == set(raw["mega_forms"].values())


def test_an_active_champions_regulation_has_its_rules_before_its_replays_are_published():      # #211
    """calc_master, near the end of the pipeline, would export the regulation with nothing checked."""
    for r in REGISTRY.regulations:
        if r.active and r.game.name == "Champions":
            rules = load_rules(r.id)
            assert rules is not None and rules.forms and rules.items and rules.mega_forms, r.id


def test_a_regulation_without_a_rule_file_has_no_rules():
    assert load_rules("gen9championsvgc2099regm-z") is None


def test_a_rule_file_of_another_schema_fails(tmp_path):
    (tmp_path / f"{M_A}.json").write_text(json.dumps({"schema_version": 99, "regulation": M_A}), encoding="utf-8")
    with pytest.raises(ValueError, match="schema 99"):
        load_rules(M_A, tmp_path)
