"""Damage-calc master data export (#16, #37): only the forms of the species dimension (species_forms.json), a
learnset per game (PokéAPI version group) of the exported regulations, each with its source. Seam:
calc_master.build(master_dir, forms, regulations) -> dict."""
import json

import pandas as pd
import pytest

from python.analytics import calc_master
from python.analytics.calc_master import CalcMasterError, main, read_regulations
from python.analytics.regulation_registry import REGISTRY
from python.analytics.regulation_sources import UnmappedRegulationError

SV, CH = "scarlet-violet", "champions"
MOVE_COLUMNS = ["pokemon_id", "move_id", "learn_method", "level_learned"]
M_A = "gen9championsvgc2026regm-a"
MA_SOURCE = "Pokémon Showdown format data, Reg M-A @ 81c39fb3facd"


def build(master, forms, regulations):
    """calc_master.build with the rule and learnset files of the fixture, not the committed ones (they name forms the CSVs lack)."""
    return calc_master.build(master, forms, regulations, rules_dir=master / "rules", learnsets_dir=master / "showdown")


def _showdown(master, forms):
    """The Showdown learnsets of Champions: form -> (the form it comes from, moves)."""
    (master / "showdown").mkdir()
    (master / "showdown" / "champions.json").write_text(json.dumps({
        "schema_version": 1, "version_group": CH, "source": {"mod": "champions", "commit": "9913edb7882e" + "0" * 28},
        "forms": {f: {"from": source, "moves": moves} for f, (source, moves) in forms.items()}}), encoding="utf-8")


def _rules(master, forms=("charizard",), megas=("charizard-mega-x",), items=("charizardite-x", "leftovers")):
    (master / "rules").mkdir(exist_ok=True)
    (master / "rules" / f"{M_A}.json").write_text(json.dumps({
        "schema_version": 1, "regulation": M_A, "source": {"format": "Reg M-A", "commit": "81c39fb3facd" + "0" * 28},
        "forms": list(forms), "secondary_forms": [], "items": list(items), "mega_forms": {m: "x" for m in megas}}), encoding="utf-8")


def _csv(master, name, columns, rows):
    pd.DataFrame(rows, columns=columns).to_csv(master / name, index=False)


def _add(master, name, rows):
    df = pd.read_csv(master / name)
    pd.concat([df, pd.DataFrame(rows, columns=df.columns)]).to_csv(master / name, index=False)


@pytest.fixture
def master(tmp_path):
    """Synthetic PokéAPI CSVs in the crawl_data layout. Charizard (6) and Calyrex-Shadow (10194, form of 898) are in
    the species dimension; Pikachu (25) is not. Champions teaches Charizard Flare Blitz, Scarlet / Violet does not.
    Reg M-A has a rule file (#147) of names these CSVs hold; Reg I has none."""
    m = tmp_path / "raw"
    m.mkdir()
    _rules(m)
    _csv(m, "stats_raw.csv", ["poke_id", "pokemon", "species_id", "hp", "atk", "def", "spatk", "spdef", "spe"],
         [(6, "charizard", 6, 78, 84, 78, 109, 85, 100), (25, "pikachu", 25, 35, 55, 40, 50, 50, 90),
          (898, "calyrex", 898, 100, 80, 80, 80, 80, 80), (10194, "calyrex-shadow", 898, 100, 85, 80, 165, 100, 150),
          (10034, "charizard-mega-x", 6, 78, 130, 111, 130, 85, 100)])
    _csv(m, "pokemon_species.csv", ["species_id", "species"], [(6, "charizard"), (25, "pikachu"), (898, "calyrex")])
    _csv(m, "data_type.csv", ["type_id", "type"], [(1, "normal"), (2, "fighting"), (3, "flying"), (8, "ghost"),
                                                  (10, "fire"), (13, "electric"), (14, "psychic"), (16, "dragon")])
    _csv(m, "pokemon_type_raw.csv", ["pokemon_id", "type_id", "slot"],
         [(6, 10, 1), (6, 3, 2), (25, 13, 1), (898, 14, 1), (10194, 14, 1), (10194, 8, 2), (10034, 10, 1), (10034, 16, 2)])
    _csv(m, "type_effectiveness.csv", ["attack_type_id", "defense_type_id", "multiplier"],
         [(1, 8, 0.0), (10, 10, 0.5), (8, 8, 2.0)])
    _csv(m, "ability_raw.csv", ["ability_id", "ability_name", "effect"],
         [(66, "blaze", "x"), (94, "solar-power", "x"), (9, "static", "x"), (127, "unnerve", "x"), (266, "as-one-spectrier", "x")])
    _csv(m, "pokemon_ability.csv", ["pokemon_id", "abi_id", "hidden_abi"],
         [(6, 66, False), (6, 94, True), (25, 9, False), (898, 127, False)])   # no rows for the form 10194
    _csv(m, "data_damage_class.csv", ["damage_class_id", "damage_class"], [(1, "status"), (2, "physical"), (3, "special")])
    _csv(m, "move_raw.csv", ["move_id", "move_name", "type_id", "damage_class_id", "accuracy", "pp", "power", "priority", "effect"],
         [(53, "flamethrower", 10, 3, 100.0, 15, 90.0, 0, "x"), (14, "swords-dance", 1, 1, None, 20, None, 0, "x"),
          (85, "thunderbolt", 13, 3, 100.0, 15, 90.0, 0, "x"), (247, "shadow-ball", 8, 3, 100.0, 15, 80.0, 0, "x"),
          (68, "counter", 2, 2, 100.0, 20, None, -5, "x"), (394, "flare-blitz", 10, 2, 100.0, 15, 120.0, 0, "x"),
          (67, "low-kick", 2, 2, 100.0, 20, None, 0, "x")])
    _csv(m, "pokemon_moves.csv", MOVE_COLUMNS,
         [(6, 53, 1, 1), (6, 53, 4, 0), (6, 14, 4, 0), (6, 68, 4, 0), (6, 67, 4, 0), (25, 85, 1, 1), (898, 247, 4, 0)])
    _csv(m, "pokemon_moves_champions.csv", MOVE_COLUMNS, [(6, 53, 12, 0), (6, 394, 12, 0), (25, 85, 12, 0)])
    _csv(m, "pokemon_nature_info.csv", ["nature_id", "nature_name", "decreased_stat", "increased_stat"],
         [(1, "hardy", None, None), (4, "adamant", 4.0, 2.0), (16, "modest", 2.0, 4.0)])
    _csv(m, "item_raw.csv", ["item_id", "item_name", "category", "effect"],
         [(1, "master-ball", "standard-balls", "x"), (211, "leftovers", "held-items", "x"), (264, "choice-scarf", "choice", "x"),
          (135, "sitrus-berry", "medicine", "x"), (17, "potion", "healing", "x"), (190, "pecha-berry-x", "unused", "x"),
          (2000, "hondew-berry", "baking-only", "x"), (2001, "charizardite-x", "mega-stones", "x"),
          (2002, "choice-scarf", "choice", "x"),    # duplicate name in the crawl: kept once
          (669, "normal-gem", "jewels", "x")])
    return m


def _form(species, form, poke_id, types, stats):
    return {"species": species, "form": form, "poke_id": poke_id, "type_1": types[0],
            "type_2": types[1] if len(types) > 1 else None, **dict(zip(["hp", "atk", "def", "spatk", "spdef", "spe"], stats))}


FORMS = [_form("Charizard", "charizard", 6, ["fire", "flying"], [78, 84, 78, 109, 85, 100]),
         _form("Calyrex", "calyrex-shadow", 10194, ["psychic", "ghost"], [100, 85, 80, 165, 100, 150])]
MEGA_X = _form("Charizard", "charizard-mega-x", 10034, ["fire", "dragon"], [78, 130, 111, 130, 85, 100])
REGS = [{"id": "gen9vgc2025regi", "label": "Reg I 2025", "poke_ids": [6, 10194]},
        {"id": "gen9championsvgc2026regm-a", "label": "Champions Reg M-A 2026", "poke_ids": [6, 10034]}]


def _get(out, pid):
    return next(f for f in out["forms"] if f["poke_id"] == pid)


def test_only_forms_of_the_species_dimension_are_exported(master):
    out = build(master, FORMS, REGS)
    assert [f["poke_id"] for f in out["forms"]] == [10194, 6, 10034]       # by species, then form; #97: + Mega of a listed species
    assert {m["name"] for m in out["moves"]} == {"flamethrower", "flare-blitz", "shadow-ball", "counter", "low-kick"}   # thunderbolt: Pikachu only
    assert "static" not in json.dumps(out)


def test_a_form_has_a_learnset_per_game_of_the_exported_regulations(master):
    charizard = _get(build(master, FORMS, REGS), 6)
    assert charizard["learnsets"] == {SV: {"moves": [53, 67, 68], "version_group": SV, "poke_id": 6, "field_moves": [], "source": "pokeapi"},
                                      CH: {"moves": [53, 394], "version_group": CH, "poke_id": 6, "field_moves": [], "source": "pokeapi"}}


def test_only_the_games_of_the_exported_regulations_get_a_learnset(master):
    charizard = _get(build(master, FORMS, REGS[:1]), 6)
    assert list(charizard["learnsets"]) == [SV]


def test_a_form_keeps_its_own_typing_stats_and_abilities(master):
    charizard = _get(build(master, FORMS, REGS), 6)
    assert {k: v for k, v in charizard.items() if k != "learnsets"} == {
        "poke_id": 6, "species": "Charizard", "form": "charizard", "types": ["fire", "flying"],
        "base_stats": {"hp": 78, "atk": 84, "def": 78, "spatk": 109, "spdef": 85, "spe": 100},
        "abilities": ["blaze", "solar-power"], "abilities_from": None, "mega": False}


def test_regulations_are_listed_newest_first_with_their_game_and_exported_forms(master):
    out = build(master, FORMS + [MEGA_X], REGS + [{"id": "gen9vgc2026regf", "label": "Reg F 2026", "poke_ids": [6, 25]}])
    unchecked = {"allowed_forms": None, "mega_forms": [], "items": None, "rules_source": None}
    assert out["regulations"] == [
        {"id": M_A, "label": "Champions Reg M-A 2026", "version_group": CH, "forms": [6, 10034],      # a Mega in its
         "allowed_forms": [6, 10034], "mega_forms": [], "items": ["charizardite-x", "leftovers"],      # usage stays in forms
         "rules_source": MA_SOURCE},
        {"id": "gen9vgc2026regf", "label": "Reg F 2026", "version_group": SV, "forms": [6], **unchecked},   # Pikachu: not exported
        {"id": "gen9vgc2025regi", "label": "Reg I 2025", "version_group": SV, "forms": [6, 10194], **unchecked}]


def test_a_mega_evolution_game_lists_the_mega_forms_of_its_species_apart(master):
    """#97: team preview names the base form, so no Mega is in the team usage; a game with Mega Evolution (Champions)
    lists the PokéAPI Mega forms of the species it lists in mega_forms, never in forms (team builder, recommendation)."""
    out = build(master, FORMS, REGS)
    champions, reg_i = out["regulations"]
    assert (champions["forms"], champions["mega_forms"]) == ([6], [10034])
    assert (reg_i["forms"], reg_i["mega_forms"]) == ([6, 10194], [])         # Scarlet / Violet: no Mega Evolution


def _with_raichu(master):
    """Raichu (26) and Mega Raichu X (10300): PokéAPI lists the Mega, Champions Reg M-A does not allow it (#131)."""
    _add(master, "stats_raw.csv", [(26, "raichu", 26, 60, 90, 55, 90, 80, 110),
                                   (10300, "raichu-mega-x", 26, 60, 135, 95, 90, 95, 110)])
    _add(master, "pokemon_type_raw.csv", [(26, 13, 1), (10300, 13, 1), (10300, 2, 2)])
    _add(master, "pokemon_moves_champions.csv", [(26, 85, 12, 0)])
    return FORMS + [_form("Raichu", "raichu", 26, ["electric"], [60, 90, 55, 90, 80, 110])]


def test_a_regulation_with_a_mega_rule_lists_only_the_megas_it_allows(master):
    """#131: Reg M-A allows Mega Charizard X, not Mega Raichu X (Pokémon Showdown's championsregma format data), so
    the calc page cannot offer an illegal Mega; a Mega no regulation allows is not exported at all."""
    forms = _with_raichu(master)
    _rules(master, forms=("charizard", "raichu"))
    out = build(master, forms, [{**REGS[1], "poke_ids": [6, 26]}])
    reg = out["regulations"][0]
    assert (reg["forms"], reg["mega_forms"], reg["rules_source"]) == ([6, 26], [10034], MA_SOURCE)
    assert 10300 not in {f["poke_id"] for f in out["forms"]}


def test_a_mega_evolution_regulation_without_a_rule_lists_every_mega_and_says_so(master):
    """#131: a Champions regulation with no allowed list keeps the #97 behaviour (every PokéAPI Mega of the species
    it lists) and names no source, so the page says the Megas are not checked."""
    forms = _with_raichu(master)
    out = build(master, forms, [{"id": "gen9championsvgc2026regm-b", "label": "Champions Reg M-B 2026", "poke_ids": [6, 26]}])
    reg = out["regulations"][0]
    assert (reg["mega_forms"], reg["allowed_forms"], reg["items"], reg["rules_source"]) == ([10034, 10300], None, None, None)


def test_a_mega_another_regulation_allows_is_not_listed_where_it_is_banned(master):
    """Reg M-B (no rule file) exports Mega Raichu X; Reg M-A still lists only its own Megas."""
    _rules(master, forms=("charizard", "raichu"))
    regs = [{**REGS[1], "poke_ids": [6, 26]},
            {"id": "gen9championsvgc2026regm-b", "label": "Champions Reg M-B 2026", "poke_ids": [6, 26]}]
    megas = {r["id"]: r["mega_forms"] for r in build(master, _with_raichu(master), regs)["regulations"]}
    assert megas == {M_A: [10034], "gen9championsvgc2026regm-b": [10034, 10300]}


@pytest.mark.parametrize("wrong", [{"megas": ["charizard-mega-q"]}, {"forms": ["charizard-mega-q"]}, {"items": ["charizard-mega-q"]}])
def test_a_rule_naming_something_pokeapi_lacks_fails_the_export(master, wrong):
    """A misspelt name would silently drop a legal Pokémon, Mega or item: the export fails instead."""
    _rules(master, **wrong)
    with pytest.raises(CalcMasterError, match="charizard-mega-q"):
        build(master, FORMS, REGS)


def test_a_form_the_regulation_bans_is_listed_nowhere_for_it(master):
    """#147: seen in its team usage (replays of another rule set, 2024 Reg F's Groudon) but banned."""
    reg = build(master, FORMS, [{**REGS[1], "poke_ids": [6, 10194]}])["regulations"][0]
    assert (reg["forms"], reg["allowed_forms"]) == ([6], [6])


def test_an_allowed_form_not_seen_in_the_team_usage_can_be_listed_but_is_not_seen(master):
    _rules(master, forms=("charizard", "calyrex-shadow"))
    _add(master, "pokemon_moves_champions.csv", [(10194, 247, 12, 0)])
    reg = build(master, FORMS, [{**REGS[1], "poke_ids": [10194]}])["regulations"][0]
    assert (reg["forms"], reg["allowed_forms"], reg["mega_forms"]) == ([10194], [6, 10194], [10034])


def test_a_champions_form_the_rules_allow_is_exported_though_no_replay_has_it(master):
    """#232: a new regulation has rules before it has replays; its Pokémon come from PokéAPI, typing and stats included."""
    _rules(master, forms=("charizard", "pikachu"))
    out = build(master, FORMS, [{**REGS[1], "poke_ids": []}])
    reg, pikachu = out["regulations"][0], _get(out, 25)
    assert (reg["forms"], reg["allowed_forms"], reg["mega_forms"]) == ([], [6, 25], [10034])
    assert (pikachu["species"], pikachu["types"], pikachu["base_stats"]["spe"]) == ("Pikachu", ["electric"], 90)
    assert pikachu["learnsets"][CH]["moves"] == [85]


def test_an_added_form_has_the_species_name_of_the_forms_already_exported(master):
    _rules(master, forms=("charizard", "calyrex"))
    _add(master, "pokemon_moves_champions.csv", [(898, 247, 12, 0)])
    assert _get(build(master, [{**f, "species": f["species"].upper()} for f in FORMS], REGS), 898)["species"] == "CALYREX"


def test_the_mega_of_an_added_form_is_listed(master):
    out = build(master, FORMS[1:], [{**REGS[1], "poke_ids": []}])                       # Charizard: from the rules only
    assert out["regulations"][0]["mega_forms"] == [10034] and _get(out, 10034)["species"] == "Charizard"


def test_a_battle_only_form_and_an_unseen_scarlet_violet_form_are_not_added(master):
    """Scarlet / Violet rules allow hundreds of unevolved Pokémon nobody brings."""
    rule = json.loads((master / "rules" / f"{M_A}.json").read_text(encoding="utf-8"))
    (master / "rules" / f"{M_A}.json").write_text(json.dumps({**rule, "secondary_forms": ["pikachu"]}), encoding="utf-8")
    (master / "rules" / "gen9vgc2025regi.json").write_text(json.dumps(
        {**rule, "regulation": "gen9vgc2025regi", "forms": ["charizard", "calyrex"], "mega_forms": {}}), encoding="utf-8")
    assert {f["poke_id"] for f in build(master, FORMS, REGS)["forms"]} == {6, 10194, 10034}


def test_a_regulation_lists_the_exported_items_it_allows(master):
    """Potion is allowed by no rule here and not a held item: only names of `items` are listed."""
    _rules(master, items=("leftovers", "potion", "sitrus-berry"))
    out = build(master, FORMS, REGS)
    assert out["regulations"][0]["items"] == ["leftovers", "sitrus-berry"]
    assert "charizardite-x" in {i["name"] for i in out["items"]}                      # the full list is unchanged


def test_a_mega_form_has_its_own_typing_stats_abilities_and_learnset(master):
    """#97: Mega Floette's Fairy Aura was missing because the form was not exported; a Mega keeps its own data."""
    _add(master, "ability_raw.csv", [(181, "tough-claws", "x")])
    _add(master, "pokemon_ability.csv", [(10034, 181, False)])
    _add(master, "pokemon_moves_champions.csv", [(10034, 394, 12, 0)])
    mega = _get(build(master, FORMS, REGS), 10034)
    assert {k: v for k, v in mega.items() if k != "learnsets"} == {
        "poke_id": 10034, "species": "Charizard", "form": "charizard-mega-x", "types": ["fire", "dragon"],
        "base_stats": {"hp": 78, "atk": 130, "def": 111, "spatk": 130, "spdef": 85, "spe": 100},
        "abilities": ["tough-claws"], "abilities_from": None, "mega": True}
    assert mega["learnsets"][CH] == {"moves": [394], "version_group": CH, "poke_id": 10034, "field_moves": [], "source": "pokeapi"}


def test_no_mega_form_is_added_without_a_mega_evolution_game(master):
    out = build(master, FORMS, REGS[:1])
    assert 10034 not in {f["poke_id"] for f in out["forms"]} and out["regulations"][0]["mega_forms"] == []


def test_an_unmapped_regulation_fails_the_export(master):
    with pytest.raises(UnmappedRegulationError):
        build(master, FORMS, REGS + [{"id": "gen10vgc2027rega", "label": "Reg A 2027", "poke_ids": [6]}])


def test_a_game_without_its_crawled_learnsets_fails_the_export(master):
    (master / "pokemon_moves_champions.csv").unlink()
    with pytest.raises(CalcMasterError, match="pokemon_moves_champions.csv"):
        build(master, FORMS, REGS)


def test_an_alternate_form_without_rows_borrows_the_default_form_of_the_same_game_first(master):
    """A Mega form with its own Champions learnset but no Scarlet / Violet one (as in PokéAPI, #37)."""
    _add(master, "pokemon_moves_champions.csv", [(10034, 394, 12, 0)])
    _add(master, "pokemon_ability.csv", [(10034, 94, False)])
    mega = _get(build(master, FORMS + [MEGA_X], REGS), 10034)
    assert mega["learnsets"] == {SV: {"moves": [53, 67, 68], "version_group": SV, "poke_id": 6, "field_moves": [], "source": "pokeapi"},
                                 CH: {"moves": [394], "version_group": CH, "poke_id": 10034, "field_moves": [], "source": "pokeapi"}}
    assert mega["abilities"] == ["solar-power"] and mega["abilities_from"] is None


def test_a_game_without_data_for_the_form_or_its_default_falls_back_to_another_game_and_says_so(master):
    shadow = _get(build(master, FORMS, REGS), 10194)
    assert shadow["learnsets"][CH] == {"moves": [247], "version_group": SV, "poke_id": 898, "field_moves": [], "source": "pokeapi"}   # fallback: SV, Calyrex
    assert shadow["learnsets"][SV] == {"moves": [247], "version_group": SV, "poke_id": 898, "field_moves": [], "source": "pokeapi"}
    assert shadow["abilities"] == ["unnerve"] and shadow["abilities_from"] == 898
    assert shadow["types"] == ["psychic", "ghost"] and shadow["base_stats"]["spatk"] == 165   # never borrowed


def test_a_form_with_no_learnset_in_any_game_has_none_and_no_source(master):
    pd.read_csv(master / "pokemon_moves.csv").query("pokemon_id != 898").to_csv(master / "pokemon_moves.csv", index=False)
    shadow = _get(build(master, FORMS, REGS), 10194)
    assert shadow["learnsets"][SV] == {"moves": [], "version_group": None, "poke_id": None, "field_moves": [], "source": None}


def test_a_form_with_its_own_learnset_and_abilities_borrows_nothing(master):
    _add(master, "pokemon_moves.csv", [(10194, 247, 1, 1)])
    _add(master, "pokemon_ability.csv", [(10194, 266, False)])
    shadow = _get(build(master, FORMS, REGS[:1]), 10194)
    assert shadow["learnsets"][SV] == {"moves": [247], "version_group": SV, "poke_id": 10194, "field_moves": [], "source": "pokeapi"}
    assert shadow["abilities"] == ["as-one-spectrier"] and shadow["abilities_from"] is None


def test_a_form_whose_learnset_has_only_status_moves_keeps_it_and_borrows_nothing(master):
    """Borrow only where PokéAPI has no learnset rows at all, not where the rows hold no damaging move."""
    _add(master, "pokemon_moves.csv", [(10194, 14, 4, 0)])
    shadow = _get(build(master, FORMS, REGS[:1]), 10194)
    assert shadow["learnsets"][SV] == {"moves": [], "version_group": SV, "poke_id": 10194, "field_moves": [], "source": "pokeapi"}


def test_status_moves_are_left_out(master):
    assert "swords-dance" not in {m["name"] for m in build(master, FORMS, REGS)["moves"]}


def test_damaging_moves_without_a_base_power_are_kept_with_power_null_and_fixed_damage_flagged(master):
    """#103: type-only consumers (duo type matchup, team gaps) use them; the damage calculator refuses power null.
    Counter deals damage the type chart does not scale (only an immunity applies), Low Kick a weight-based power."""
    moves = {m["name"]: m for m in build(master, FORMS, REGS)["moves"]}
    assert moves["counter"] == {"id": 68, "name": "counter", "type": "fighting", "power": None,
                                "damage_class": "physical", "fixed_damage": True}
    assert moves["low-kick"] == {"id": 67, "name": "low-kick", "type": "fighting", "power": None,
                                 "damage_class": "physical", "fixed_damage": False}



def test_a_placeholder_power_of_0_or_1_counts_as_no_base_power(master):
    """PokéAPI lists Ruination / Comeuppance with power 1 and Hard Press with 0: no move has such a base power (#103)."""
    _add(master, "move_raw.csv", [(877, "ruination", 8, 3, 90.0, 10, 1.0, 0, "x"), (912, "hard-press", 1, 2, 100.0, 10, 0.0, 0, "x")])
    _add(master, "pokemon_moves.csv", [(6, 877, 4, 0), (6, 912, 4, 0)])
    moves = {m["name"]: m for m in build(master, FORMS, REGS)["moves"]}
    assert (moves["ruination"]["power"], moves["ruination"]["fixed_damage"]) == (None, True)
    assert (moves["hard-press"]["power"], moves["hard-press"]["fixed_damage"]) == (None, False)

def test_moves_natures_and_type_chart_use_names_not_ids(master):
    out = build(master, FORMS, REGS)
    assert {"id": 53, "name": "flamethrower", "type": "fire", "power": 90, "damage_class": "special",
            "fixed_damage": False} in out["moves"]
    assert {"name": "adamant", "increased": "atk", "decreased": "spatk"} in out["natures"]
    assert {"name": "hardy", "increased": None, "decreased": None} in out["natures"]
    assert sorted(out["type_chart"]) == [["fire", "fire", 0.5], ["ghost", "ghost", 2.0], ["normal", "ghost", 0.0]]


def test_items_are_the_holdable_battle_items_by_name(master):
    """Team builder (#17): held items, choice items, mega stones, gems and berries; not balls, medicine or baking berries."""
    assert build(master, FORMS, REGS)["items"] == [
        {"name": "charizardite-x", "category": "mega-stones"}, {"name": "choice-scarf", "category": "choice"},
        {"name": "leftovers", "category": "held-items"}, {"name": "normal-gem", "category": "jewels"},
        {"name": "sitrus-berry", "category": "berries"}]


def test_a_form_without_base_stats_or_typing_cannot_be_calculated_and_is_left_out(master):
    broken = _form("Arceus", "arceus", 493, [None], [None] * 6)
    out = build(master, FORMS + [broken], [{**REGS[0], "poke_ids": [6, 493]}])
    assert 493 not in {f["poke_id"] for f in out["forms"]} and out["regulations"][0]["forms"] == [6]
    assert out["skipped"] == ["arceus"]


def test_a_forbidden_column_in_the_master_data_fails(master):
    pd.read_csv(master / "move_raw.csv").assign(username="x").to_csv(master / "move_raw.csv", index=False)
    with pytest.raises(CalcMasterError):
        build(master, FORMS, REGS)


def test_cli_reads_species_forms_and_the_regulations_of_the_web_export(master, tmp_path, monkeypatch):
    monkeypatch.setattr(calc_master.build, "__defaults__", (master / "rules", master / "showdown"))
    monkeypatch.setattr(calc_master.read_regulations, "__defaults__", (REGISTRY, master / "rules"))
    data, out = tmp_path / "data", tmp_path / "web" / "calc_master.json"
    (data / "team_usage").mkdir(parents=True)
    (data / "species_forms.json").write_text(json.dumps(FORMS), encoding="utf-8")
    (data / "manifest.json").write_text(json.dumps({"regulations": [{"id": r["id"], "label": r["label"]} for r in REGS]}),
                                        encoding="utf-8")
    for r in REGS:
        (data / "team_usage" / f"{r['id']}__all.json").write_text(
            json.dumps({"rows": [{"poke_id": p, "n": 500} for p in r["poke_ids"]]}), encoding="utf-8")
    assert main(["--master", str(master), "--data", str(data), "--out", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8")) == build(master, FORMS, REGS)


def test_species_level_rows_of_the_team_usage_add_no_form(master, tmp_path):
    """#24: a masked / unlisted species row has poke_id null: no form is guessed for it (BR-05)."""
    data = tmp_path / "data"
    (data / "team_usage").mkdir(parents=True)
    (data / "manifest.json").write_text(json.dumps({"regulations": [{"id": "gen9vgc2025regi", "label": "Reg I 2025"}]}),
                                        encoding="utf-8")
    (data / "team_usage" / "gen9vgc2025regi__all.json").write_text(json.dumps({"rows": [
        {"poke_id": 6, "form_basis": "listed"}, {"poke_id": None, "form_basis": "unobserved"}]}), encoding="utf-8")
    assert read_regulations(data, rules_dir=master / "rules")[0] == {"id": "gen9vgc2025regi", "label": "Reg I 2025", "poke_ids": [6]}


def _export(tmp_path, ids):
    """A web export of the regulations `ids`, Charizard in each one's team usage."""
    (tmp_path / "team_usage").mkdir()
    (tmp_path / "manifest.json").write_text(json.dumps({"regulations": [{"id": i, "label": i} for i in ids]}), encoding="utf-8")
    for i in ids:
        (tmp_path / "team_usage" / f"{i}__all.json").write_text(json.dumps({"rows": [{"poke_id": 6}]}), encoding="utf-8")
    return tmp_path


def _registry(active):
    return REGISTRY._replace(regulations=tuple(r._replace(active=active) for r in REGISTRY.regulations))


def test_an_active_regulation_with_rules_but_no_replays_is_listed_with_nothing_seen(master, tmp_path):
    """#232: M-A stands for a new regulation; the other active ones have no rule file here, so nothing to list."""
    data = _export(tmp_path, ["gen9vgc2025regi"])
    regs = read_regulations(data, _registry(True), master / "rules")
    assert regs == [{"id": "gen9vgc2025regi", "label": "gen9vgc2025regi", "poke_ids": [6]},
                    {"id": M_A, "label": "Champions Reg M-A 2026", "poke_ids": []}]
    assert [r["id"] for r in read_regulations(data, _registry(False), master / "rules")] == ["gen9vgc2025regi"]


def test_a_regulation_of_the_web_export_without_its_team_usage_file_still_fails(master, tmp_path):
    data = _export(tmp_path, [M_A])
    (data / "team_usage" / f"{M_A}__all.json").unlink()
    with pytest.raises(CalcMasterError, match="export_web"):
        read_regulations(data, _registry(True), master / "rules")


def test_a_learnset_lists_the_weather_and_terrain_moves_the_form_learns(master):
    """#119: status moves are not exported, but the setters of a weather / terrain are named per learnset (slugs), so
    the duo type matchup keeps only the setters a form can learn."""
    _add(master, "move_raw.csv", [(241, "sunny-day", 10, 1, None, 5, None, 0, "x"),
                                  (604, "grassy-terrain", 12, 1, None, 10, None, 0, "x")])
    _add(master, "pokemon_moves.csv", [(6, 241, 4, 0), (898, 604, 4, 0)])
    out = build(master, FORMS, REGS)
    assert _get(out, 6)["learnsets"][SV]["field_moves"] == ["sunny-day"]
    assert _get(out, 6)["learnsets"][CH]["field_moves"] == []                  # not taught in Champions
    assert _get(out, 10194)["learnsets"][SV]["field_moves"] == ["grassy-terrain"]   # borrowed with its source (Calyrex)
    assert {m["name"] for m in out["moves"]} == {"flamethrower", "flare-blitz", "shadow-ball", "counter", "low-kick"}
    assert out["schema_version"] == 9


def test_without_rules_only_the_megas_of_the_listed_species_are_listed():      # #210: the forms are the whole document's
    forms = [{"poke_id": i, "species": s, "form": f, "mega": "mega" in f} for i, s, f in [
        (6, "Charizard", "charizard"), (10034, "Charizard", "charizard-mega-x"), (10037, "Alakazam", "alakazam-mega")]]
    entry, = calc_master.regulation_entries(forms, [], [{"id": M_A, "label": "M-A", "poke_ids": [6]}], {M_A: None})
    assert (entry["forms"], entry["mega_forms"], entry["allowed_forms"]) == ([6], [10034], None)


# ---------------------------------------------------------------- Showdown learnsets (#231)
def test_a_form_without_a_champions_learnset_takes_showdowns_and_says_so(master):
    _add(master, "move_raw.csv", [(241, "sunny-day", 10, 1, None, 5, None, 0, "x")])
    _showdown(master, {"calyrex-shadow": ("calyrex", ["thunderbolt", "sunny-day", "swords-dance"])})
    out = build(master, FORMS, REGS)
    learnsets = _get(out, 10194)["learnsets"]
    assert learnsets[CH] == {"moves": [85], "version_group": CH, "poke_id": 898, "field_moves": ["sunny-day"], "source": "showdown"}
    assert learnsets[SV]["source"] == "pokeapi" and learnsets[SV]["moves"] == [247]        # the other game is untouched
    assert out["learnset_sources"] == {CH: "Pokémon Showdown learnsets, champions @ 9913edb7882e"}
    assert "thunderbolt" in {m["name"] for m in out["moves"]}


def test_a_pokeapi_learnset_is_never_replaced_or_merged(master):
    """The form's own rows, and its default form's rows, both come before Showdown."""
    without = build(master, FORMS + [MEGA_X], REGS)
    _showdown(master, {"charizard": ("charizard", ["thunderbolt"]), "charizard-mega-x": ("charizard", ["thunderbolt"])})
    out = build(master, FORMS + [MEGA_X], REGS)
    assert out["forms"] == without["forms"] and without["learnset_sources"] == {}
    assert _get(out, 10034)["learnsets"][CH] == {"moves": [53, 394], "version_group": CH, "poke_id": 6, "field_moves": [], "source": "pokeapi"}


@pytest.mark.parametrize("forms, name", [({"mewthree": ("mewthree", ["thunderbolt"])}, "mewthree"),
                                         ({"calyrex-shadow": ("mewthree", ["thunderbolt"])}, "mewthree"),
                                         ({"calyrex-shadow": ("calyrex", ["thunder-bolt"])}, "thunder-bolt")])
def test_a_showdown_form_or_move_name_pokeapi_lacks_fails_the_export(master, forms, name):
    _showdown(master, forms)
    with pytest.raises(CalcMasterError, match=name):
        build(master, FORMS, REGS)


def test_an_allowed_champions_form_without_a_champions_learnset_fails_the_export(master):
    _rules(master, forms=("charizard", "calyrex-shadow"))
    with pytest.raises(CalcMasterError, match="calyrex-shadow"):
        build(master, FORMS, REGS)
    _showdown(master, {"calyrex-shadow": ("calyrex-shadow", ["shadow-ball"])})
    assert _get(build(master, FORMS, REGS), 10194)["learnsets"][CH]["source"] == "showdown"
