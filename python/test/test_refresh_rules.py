"""#210 (ADR-026): legality rules and new regulations through the data-update entry point. Seam: refresh.refresh with the
Showdown excerpts of fixtures/showdown as the repository's head; asserted on the written files and the change report."""
import json

import pytest

from python.analytics import calc_master
from python.analytics import refresh as entry_point
from python.analytics.refresh import RefreshError
from python.analytics.regulation_registry import parse_registry
from python.analytics.regulation_sources import load_rules
from python.crawl_data import data_regulation_rules as job
from python.test.test_refresh import CALC, HEAD, MANIFEST, Site, _json, _snapshot, refresh, write_config
from python.test.test_regulation_rules import COMMIT, ITEMS, POKEMON, _reader

M_A, M_B, REG_D = "gen9championsvgc2026regm-a", "gen9championsvgc2026regm-b", "gen9vgc2023regd"
FORMATS = "config/formats.ts"
M_A_FORMAT = '''		name: "[Gen 9 Champions] VGC 2026 Reg M-A",
		mod: 'championsregma','''
IDS = {form: i for i, form in enumerate(sorted(POKEMON), 1)}


def _doc(without=()):
    """calc_master.json with every form and item of the excerpts, except `without`."""
    forms = [{"poke_id": i, "species": f.split("-")[0].title(), "form": f, "mega": "-mega" in f}
             for f, i in IDS.items() if f not in without]
    return {**CALC, "forms": forms, "items": [{"name": i, "category": "x"} for i in sorted(ITEMS - set(without))],
            "regulations": [{"id": M_A, "label": "Champions Reg M-A 2026"}]}


@pytest.fixture
def out(tmp_path):
    """A web export of Reg M-A whose files follow the rules of the excerpts; Charizard and Garchomp are in its usage."""
    out = tmp_path / "web"
    (out / "team_usage").mkdir(parents=True)
    (out / "manifest.json").write_text(json.dumps(MANIFEST), encoding="utf-8")
    (out / "team_usage" / f"{M_A}__all.json").write_text(json.dumps(
        {"rows": [{"poke_id": IDS["charizard"]}, {"poke_id": IDS["garchomp"]}, {"poke_id": None}]}), encoding="utf-8")
    config = write_config(tmp_path / "config", [M_A, M_B])
    rule, _ = job.build(_reader(), M_A, COMMIT, POKEMON, ITEMS, "2026-12-16")
    (config / "regulation_rules" / f"{M_A}.json").write_text(json.dumps(rule), encoding="utf-8")
    _write_doc(out, _doc())
    refresh(out, tmp_path / "raw", _head())                   # settles: the entry of M-A, the first rule file of M-B
    return out


def _write_doc(out, doc):
    (out / "calc_master.json").write_text(json.dumps(doc), encoding="utf-8")


def _head(*changes, path=FORMATS, months=None):
    """Showdown's head = the excerpts with `changes` (old, new) in one file."""
    return Site(months or {}, _reader(**{path: list(changes)}))


def _entry(out):
    """The Reg M-A entry of calc_master.json, forms by name."""
    doc = _json(out / "calc_master.json")
    names, (entry,) = {f["poke_id"]: f["form"] for f in doc["forms"]}, doc["regulations"]
    return {k: {names[p] for p in v} if k in ("forms", "allowed_forms", "mega_forms") else v for k, v in entry.items()}


def _files(out):
    return _snapshot(out.parent / "config") | _snapshot(out) | {"rules.json": (out.parent / "rules.json").read_bytes()}


BAN = (M_A_FORMAT, M_A_FORMAT + "\n\t\tbanlist: ['Garchomp', 'Leftovers'],")


def test_changed_rules_reach_the_dropdowns_and_the_report(out, tmp_path):
    before = _entry(out)
    assert "garchomp" in before["forms"] and "garchomp-mega" in before["mega_forms"] and "leftovers" in before["items"]
    report = refresh(out, tmp_path / "raw", _head(BAN))
    after = _entry(out)
    assert after["forms"] == {"charizard"}
    assert before["allowed_forms"] - after["allowed_forms"] == {"garchomp"}
    assert before["mega_forms"] - after["mega_forms"] == {"garchomp-mega"}
    assert set(before["items"]) - set(after["items"]) == {"leftovers"}
    assert HEAD[:12] in after["rules_source"]
    assert "garchomp" not in load_rules(M_A, tmp_path / "config" / "regulation_rules").forms
    assert report.changed
    assert "rules of gen9championsvgc2026regm-a, Pokémon: removed garchomp" in report.summary().splitlines()
    assert "rules of gen9championsvgc2026regm-a, items: removed leftovers" in report.summary().splitlines()
    assert _json(tmp_path / "rules.json") == [["Champions Reg M-A 2026", "[Gen 9 Champions] VGC 2026 Reg M-A", HEAD[:12]]]


def test_a_pokemon_allowed_again_returns_with_its_mega(out, tmp_path):
    settled = _entry(out)
    refresh(out, tmp_path / "raw", _head(BAN))
    report = refresh(out, tmp_path / "raw", _head())
    assert {**_entry(out), "rules_source": 0} == {**settled, "rules_source": 0}
    assert "rules of gen9championsvgc2026regm-a, Mega forms: added garchomp-mega" in report.summary().splitlines()


def test_the_same_rules_at_a_newer_commit_change_nothing(out, tmp_path):
    before = _files(out)
    report = refresh(out, tmp_path / "raw", _head())
    assert not report.changed and _files(out) == before
    assert COMMIT[:12] in _entry(out)["rules_source"]          # the commit the rules were read from stays


def test_a_form_missing_from_the_data_is_flagged_and_that_regulation_is_not_written(out, tmp_path):
    refresh(out, tmp_path / "raw", _head(BAN))
    _write_doc(out, {**_json(out / "calc_master.json"), "forms": [
        f for f in _json(out / "calc_master.json")["forms"] if f["form"] != "garchomp"]})
    before = _files(out)
    report = refresh(out, tmp_path / "raw", _head())           # allows Garchomp again, which the document lacks
    assert report.changed and set(report.flags) == {M_A}
    assert f"needs local PokéAPI refresh, rules of {M_A} not updated (steps: README, Data update job): garchomp" in report.summary().splitlines()
    assert {p for p, body in _files(out).items() if before[p] != body} == {"regulation_flags.json"}
    again = refresh(out, tmp_path / "raw", _head())
    assert not again.changed and "garchomp" in again.summary()          # one pull request per flag, not one a month


def test_a_new_battle_only_form_does_not_hold_the_rules_back(out, tmp_path):
    (tmp_path / "config" / "regulation_rules" / f"{M_B}.json").unlink()
    _write_doc(out, _doc(without=["aegislash-blade"]))
    report = refresh(out, tmp_path / "raw", _head())
    assert report.flags == {}
    assert "aegislash-blade" in load_rules(M_B, tmp_path / "config" / "regulation_rules").forms


def test_a_name_pokeapi_does_not_have_is_flagged_beside_the_updates_of_other_regulations(out, tmp_path):
    new = ('"[Gen 9 Champions] VGC 2026 Reg M-B",', '"[Gen 9 Champions] VGC 2026 Reg M-B",\n\t\tbanlist: ["Raichu"],')
    site = Site({}, _reader(**{FORMATS: [new], "data/mods/championsregma/items.ts": [(
        "export const Items: import('../../../sim/dex-items').ModdedItemDataTable = {",
        "export const Items: import('../../../sim/dex-items').ModdedItemDataTable = {\n"
        "\tbrandneworb: { name: \"Brand New Orb\", gen: 9 },")]}))
    report = refresh(out, tmp_path / "raw", site)
    assert report.flags[M_A]["names"] == ["Brand New Orb"] and M_B not in report.flags
    assert "raichu" not in load_rules(M_B, tmp_path / "config" / "regulation_rules").forms


def test_rules_that_cannot_be_read_are_flagged_with_the_reason(out, tmp_path):
    before = _entry(out)
    report = refresh(out, tmp_path / "raw", _head((M_A_FORMAT, M_A_FORMAT + "\n\t\tunbanlist: ['Mew'],")))
    assert _entry(out) == before
    assert any(line.startswith(f"rules of {M_A} not read: ") and "unbanlist" in line for line in report.summary().splitlines())


def test_a_flag_goes_once_the_rules_can_be_written(out, tmp_path):
    refresh(out, tmp_path / "raw", _head((M_A_FORMAT, M_A_FORMAT + "\n\t\tunbanlist: ['Mew'],")))
    report = refresh(out, tmp_path / "raw", _head())
    assert _json(tmp_path / "config" / "regulation_flags.json") == {} and report.changed
    assert f"flag resolved: {M_A}" in report.summary().splitlines()


def test_a_regulation_showdown_removed_keeps_its_rules(out, tmp_path):
    before = _files(out)
    site = Site({}, lambda path: "export const Formats: F = [\n];\n" if path == FORMATS else None)
    assert not refresh(out, tmp_path / "raw", site).changed
    assert _files(out) == before


def test_a_regulation_without_a_rule_file_that_showdown_removed_is_reported(out, tmp_path):
    (tmp_path / "config" / "regulation_rules" / f"{M_B}.json").unlink()
    report = refresh(out, tmp_path / "raw", Site({}))
    assert not report.changed
    assert f"no rule file and no longer on Pokémon Showdown: {M_B}" in report.summary()


def test_a_regulation_without_replays_follows_its_rules_too(out, tmp_path):
    """#232: listed in calc_master.json from its rules, not in the manifest and without a team usage file."""
    (out / "team_usage" / f"{M_A}__all.json").unlink()
    refresh(out, tmp_path / "raw", _head(BAN))
    after = _entry(out)
    assert after["forms"] == set() and "garchomp" not in after["allowed_forms"] and "charizard" in after["allowed_forms"]


def test_a_first_rule_file_is_reported_without_adding_the_regulation_to_the_web(out, tmp_path):
    (tmp_path / "config" / "regulation_rules" / f"{M_B}.json").unlink()
    report = refresh(out, tmp_path / "raw", _head())
    assert "blazikenite" in load_rules(M_B, tmp_path / "config" / "regulation_rules").items
    assert [r["id"] for r in _json(out / "calc_master.json")["regulations"]] == [M_A]
    assert f"rule file written, no change in the dropdowns: {M_B}" in report.summary().splitlines()


M_D = ("export const Formats: import('../sim/dex-formats').FormatList = [",
       "export const Formats: import('../sim/dex-formats').FormatList = [\n"
       "\t{ name: \"[Gen 9 Champions] VGC 2026 Reg M-D\", mod: 'champions', ruleset: ['Flat Rules'] },\n"
       "\t{ name: \"[Gen 9 Champions] VGC 2026 Reg M-D (Bo3)\", mod: 'champions', ruleset: ['Flat Rules'] },\n"
       "\t{ name: \"[Gen 9 Champions] BSS Reg M-D\", mod: 'champions', ruleset: ['Flat Rules'] },\n"
       "\t{ name: \"[Gen 10] VGC 2027 Reg A\", mod: 'gen10', ruleset: ['Flat Rules'] },")


def test_an_unknown_format_is_proposed_as_an_inactive_registry_entry(out, tmp_path):
    path = tmp_path / "config" / "regulations.json"
    before, files = path.read_text(encoding="utf-8").splitlines(), _files(out)
    report = refresh(out, tmp_path / "raw", _head(M_D))
    registry = parse_registry(_json(path))
    new = registry.regulations[-1]
    assert (new.id, new.label, new.game.name, new.active) == (
        "gen9championsvgc2026regm-d", "Champions Reg M-D 2026", "Champions", False)
    assert new.replay_formats == ("gen9championsvgc2026regmd", "gen9championsvgc2026regmdbo3")
    assert (new.rules_format, new.usage_format) == ("[Gen 9 Champions] VGC 2026 Reg M-D", "gen9championsvgc2026regmd")
    assert not set(new.replay_formats) & set(registry.crawl_formats())
    after = path.read_text(encoding="utf-8").splitlines()
    assert len(after) == len(before) + 1 and [a for a in after if a.rstrip(",") not in {b.rstrip(",") for b in before}] == [
        "  " + json.dumps(_json(path)["regulations"][-1])]              # one new line, the others as they were
    assert {p for p, body in _files(out).items() if files[p] != body} == {"regulations.json"}
    assert report.changed and "gen9championsvgc2026regm-d" in report.pr_body() and "confirm" in report.pr_body()
    assert refresh(out, tmp_path / "raw", _head(M_D)).proposals.entries == []


def test_a_format_of_no_listed_game_is_named_not_added(out, tmp_path):
    report = refresh(out, tmp_path / "raw", _head(M_D))
    assert "[Gen 10] VGC 2027 Reg A" in report.summary()
    assert "gen10" not in (tmp_path / "config" / "regulations.json").read_text(encoding="utf-8")


def test_an_older_format_left_out_of_the_registry_is_not_proposed(out, tmp_path):
    """The excerpts hold Reg D 2023 and Reg I 2025, not in this registry; its newest season is 2026."""
    report = refresh(out, tmp_path / "raw", _head())
    assert not report.changed and "2023" not in report.summary() and "2025" not in report.summary()


def test_an_unknown_smogon_format_is_named_in_the_report(out, tmp_path):
    has = {f"gen9championsvgc2026reg{r}-1500.json": {} for r in ("me", "mebo3")} | {
        "gen9championsvgc2026regma-1760.json": {}, "gen9vgc2023regc-1500.json": {}, "gen9ou-1500.json": {}}
    report = refresh(out, tmp_path / "raw", _head(months={"2026-11": has}))
    assert [line for line in report.summary().splitlines() if line.startswith("unknown format")] == [
        "unknown format on Smogon, add it to regulations.json by hand: gen9championsvgc2026regme"]


def test_a_calc_master_of_another_schema_stops_before_any_request(out, tmp_path):
    _write_doc(out, {**_doc(), "schema_version": 7})
    before, site = _files(out), _head()
    with pytest.raises(RefreshError, match="calc_master"):
        refresh(out, tmp_path / "raw", site)
    assert site.calls == [] and _files(out) == before


def test_the_committed_rules_table_of_the_method_page_is_what_the_job_writes():
    data = entry_point.Path(__file__).resolve().parents[2] / "web" / "public" / "data"
    text = calc_master.rules_table(_json(data / "calc_master.json")["regulations"])
    assert calc_master.RULES_TABLE.read_text(encoding="utf-8") == text


def test_the_committed_regulations_are_what_the_committed_rules_give():
    """On the real files: rebuilding calc_master.json without the PokéAPI crawl gives what the local export wrote."""
    from python.analytics.calc_master import regulation_entries, seen_forms
    data = entry_point.Path(__file__).resolve().parents[2] / "web" / "public" / "data"
    doc = _json(data / "calc_master.json")
    regs = [{"id": r["id"], "label": r["label"], "poke_ids": seen_forms(data, r["id"])} for r in doc["regulations"]]
    assert regulation_entries(doc["forms"], doc["items"], regs, {r["id"]: load_rules(r["id"]) for r in regs}) == doc["regulations"]
