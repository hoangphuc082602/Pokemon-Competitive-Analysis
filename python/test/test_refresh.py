"""#204, #208 (ADR-026): Smogon usage through the data-update entry point. Seam: refresh.refresh with a fake fetcher and a
synthetic `chaos` file; asserted on the written files, the manifest and the change report."""
import copy
import json
from urllib.error import HTTPError

import pytest

from python.analytics import refresh as entry_point
from python.analytics.export_web import SCHEMA_VERSION
from python.analytics.refresh import RefreshError
from python.analytics.regulation_registry import REGISTRY, REGISTRY_PATH
from python.analytics.regulation_updates import HEAD_URL
from python.analytics.smogon_spreads import BASE_URL, SpreadError
from python.analytics.smogon_usage import invariants, names_from_master

MC = "gen9championsvgc2026regm-c"
FMT = "gen9championsvgc2026regmc"
FILE = f"smogon_usage/{MC}__2026-11.json"
MANIFEST = {"schema_version": 8, "snapshot_date": "2026-10-14", "min_n": 100, "regulations": [{"id": "r"}],
            "datasets": {"team_usage": [{"regulation": "r"}]}, "recommendation_weights": {"version": "v"}}
CALC = {"schema_version": 8, "regulations": [], "forms": [], "items": []}
HEAD = "a" * 40


def write_config(folder, ids):
    """The committed files refresh updates (python/analytics), with only the regulations `ids`."""
    data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    rows = [r for r in data["regulations"] if r["id"] in ids]
    (folder / "regulation_rules").mkdir(parents=True, exist_ok=True)
    (folder / "regulations.json").write_text(json.dumps({**{k: v for k, v in data.items() if k != "regulations"},
        "evaluation_headline": rows[0]["id"], "regulations": []}, indent=1).replace(
        '"regulations": []', '"regulations": [\n  ' + ",\n  ".join(json.dumps(r) for r in rows) + "\n ]"), encoding="utf-8")
    (folder / "regulation_flags.json").write_text("{}\n", encoding="utf-8")
    return folder


def refresh(out, raw, site):
    return entry_point.refresh(out, raw, site, out.parent / "config", out.parent / "rules.json")


def _mon(raw, usage, items, moves):
    return {"Raw count": raw, "usage": usage, "Items": items, "Moves": moves, "Abilities": {"x": sum(items.values())}}


def _chaos(cutoff=1500, metagame=FMT, data=None):
    return {"info": {"metagame": metagame, "cutoff": cutoff, "number of battles": 5000}, "data": data or {
        "Garchomp": _mon(400, 0.25, {"focussash": 30.0, "nothing": 10.0},
                         {"earthquake": 40.0, "protect": 20.0, "dragonclaw": 40.0, "rockslide": 39.0, "": 21.0}),
        "Sneasler": _mon(100, 0.5, {"whiteherb": 8.0, "brandnewitem": 2.0}, {"fakeout": 10.0}),
        "Pachirisu": _mon(99, 0.9, {"sitrusberry": 1.0}, {"followme": 1.0})}}


class Site:
    """A fake smogon.com/stats (months -> the chaos files it publishes) and Pokémon Showdown repository (`showdown`: path
    -> text or None; no format unless given); records every request."""

    def __init__(self, months, showdown=lambda path: "export const Formats: F = [\n];\n"):
        self.months, self.showdown, self.calls = months, showdown, []

    def __call__(self, url):
        self.calls.append(url)
        if url == HEAD_URL:
            return json.dumps({"sha": HEAD}).encode()
        if f"/{HEAD}/" in url:
            text = self.showdown(url.split(f"/{HEAD}/")[1])
            if text is None:
                raise HTTPError(url, 404, "Not Found", None, None)
            return text.encode()
        path = url.removeprefix(BASE_URL).strip("/")
        if not path:
            return "".join(f'<a href="{m}/">{m}/</a>' for m in ["2014-11", "2026-01-H1", *self.months]).encode()
        month, _, name = path.split("/") if path.count("/") == 2 else (*path.split("/"), "")
        if not name:
            return "".join(f'<a href="{n}">{n}</a>' for n in self.months[month]).encode()
        return json.dumps(self.months[month][name]).encode()

    @property
    def downloads(self):
        return [u for u in self.calls if u.endswith(".json")]


def _site(**months):
    return Site(months or {"2026-11": {f"{FMT}-1500.json": _chaos()}})


def _published(*months):
    return _site(**{m: {f"{FMT}-1500.json": _chaos()} for m in months})


@pytest.fixture
def out(tmp_path):
    (tmp_path / "web").mkdir()
    (tmp_path / "web" / "manifest.json").write_text(json.dumps(MANIFEST), encoding="utf-8")
    (tmp_path / "web" / "calc_master.json").write_text(json.dumps(CALC), encoding="utf-8")
    write_config(tmp_path / "config", [MC])
    return tmp_path / "web"


def _json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _snapshot(out):
    return {str(p.relative_to(out)): p.read_bytes() for p in out.rglob("*") if p.is_file()}


def test_every_published_month_is_written_as_its_own_file_and_reported(out, tmp_path):
    report = refresh(out, tmp_path / "raw", _published("2026-10", "2026-11"))
    assert report.new_months == [(MC, "2026-10"), (MC, "2026-11")]
    assert sorted(p.name for p in (out / "smogon_usage").iterdir()) == [f"{MC}__2026-10.json", f"{MC}__2026-11.json"]


def test_a_month_file_names_its_source(out, tmp_path):
    refresh(out, tmp_path / "raw", _site())
    f = _json(out / FILE)
    assert (f["regulation"], f["label"], f["month"], f["format"]) == (MC, "Champions Reg M-C 2026", "2026-11", FMT)
    assert (f["cutoff"], f["battles"], f["min_raw_count"]) == (1500, 5000, 100)
    assert f["url"] == f"https://www.smogon.com/stats/2026-11/chaos/{FMT}-1500.json"
    assert "Smogon" in f["source"] and "not affiliated" in f["disclaimer"]


def test_rows_are_ordered_by_usage_and_hide_raw_counts_below_100(out, tmp_path):
    refresh(out, tmp_path / "raw", _site())
    assert [(r["name"], r["raw_count"], r["usage"]) for r in _json(out / FILE)["rows"]] == [
        ("Sneasler", 100, 0.5), ("Garchomp", 400, 0.25)]


def test_item_and_move_shares_are_of_the_species_weight_not_of_all_its_moves(out, tmp_path):
    refresh(out, tmp_path / "raw", _site())
    mon = _json(out / FILE)["rows"][1]
    assert mon["items"] == [{"id": "focussash", "name": "focus-sash", "share": 0.75},
                            {"id": "nothing", "name": None, "share": 0.25}]
    # 40 of the 40 weighted Garchomp carry Earthquake: 100%, although it is a quarter of the move slots
    assert [(m["id"], m["name"], m["share"]) for m in mon["moves"]] == [
        ("dragonclaw", "dragon-claw", 1.0), ("earthquake", "earthquake", 1.0), ("rockslide", "rock-slide", 0.975),
        ("protect", "protect", 0.5)]                                   # the empty slot is not a move


def test_an_item_without_a_name_is_flagged_not_guessed(out, tmp_path):
    report = refresh(out, tmp_path / "raw", _site())
    assert report.unnamed == ["brandnewitem"]
    assert _json(out / FILE)["rows"][0]["items"][1] == {"id": "brandnewitem", "name": None, "share": 0.2}
    assert "brandnewitem" in report.summary() and "2026-11" in report.summary()


def test_the_manifest_lists_the_month_and_keeps_everything_else(out, tmp_path):
    refresh(out, tmp_path / "raw", _site())
    m = _json(out / "manifest.json")
    assert m["schema_version"] == SCHEMA_VERSION == 9
    assert m["datasets"].pop("smogon_usage") == [{"regulation": MC, "label": "Champions Reg M-C 2026", "month": "2026-11",
                                                 "path": FILE, "rows": 2, "bytes": (out / FILE).stat().st_size}]
    assert {**m, "schema_version": 8} == MANIFEST


def test_a_second_run_downloads_nothing_and_changes_no_file(out, tmp_path):
    months = ("2026-08", "2026-10", "2026-11")
    refresh(out, tmp_path / "raw", _published(*months))
    before, site = _snapshot(out), _published(*months)
    report = refresh(out, tmp_path / "other_raw", site)               # no raw cache, as in CI
    assert report.new_months == [] and not report.changed
    assert site.downloads == [] and _snapshot(out) == before


def test_a_new_month_is_added_beside_the_earlier_one_never_combined(out, tmp_path):
    refresh(out, tmp_path / "raw", _published("2026-10"))
    october = (out / f"smogon_usage/{MC}__2026-10.json").read_bytes()
    report = refresh(out, tmp_path / "raw", _published("2026-10", "2026-11"))
    assert report.new_months == [(MC, "2026-11")]
    assert (out / f"smogon_usage/{MC}__2026-10.json").read_bytes() == october
    assert [f["month"] for f in _json(out / "manifest.json")["datasets"]["smogon_usage"]] == ["2026-10", "2026-11"]
    assert _json(out / FILE)["battles"] == 5000


def test_only_a_month_with_the_ladder_format_at_1500_is_read(out, tmp_path):
    site = _site(**{"2026-10": {f"{FMT}-1500.json": _chaos()},
                    "2026-11": {f"{FMT}-1760.json": {}, f"{FMT}bo3-1500.json": {}}})
    assert refresh(out, tmp_path / "raw", site).new_months == [(MC, "2026-10")]


def test_a_format_smogon_does_not_publish_is_reported_not_an_error(out, tmp_path):
    report = refresh(out, tmp_path / "raw", _site(**{"2026-11": {}}))
    assert (report.new_months, report.not_published) == ([], [MC])
    assert MC in report.summary()
    assert not (out / "smogon_usage").exists()


def test_a_month_without_the_format_between_two_published_ones_is_reported_not_an_error(out, tmp_path):
    has = {f"{FMT}-1500.json": _chaos()}
    site = _site(**{"2026-07": {}, "2026-08": has, "2026-09": {}, "2026-10": has, "2026-11": {}})
    report = refresh(out, tmp_path / "raw", site)
    assert report.new_months == [(MC, "2026-08"), (MC, "2026-10")]
    assert report.gaps == {MC: ["2026-09"]}                             # not before it started or after it ended
    assert f"{MC}: 2026-09" in report.summary()


def test_a_month_folder_without_statistics_yet_is_not_an_error(out, tmp_path):
    site = _published("2026-10", "2026-11")

    def fetcher(url):
        if url == f"{BASE_URL}/2026-11/chaos/":
            raise HTTPError(url, 404, "Not Found", None, None)
        return site(url)
    report = refresh(out, tmp_path / "raw", fetcher)
    assert (report.new_months, report.no_statistics) == ([(MC, "2026-10")], ["2026-11"])
    assert "no statistics on Smogon yet: 2026-11" in report.summary()


def test_another_http_error_stops_the_run_instead_of_hiding_a_month(out, tmp_path):
    before, site = _snapshot(out), _published("2026-10", "2026-11")

    def fetcher(url):
        if url == f"{BASE_URL}/2026-11/chaos/":
            raise HTTPError(url, 503, "Unavailable", None, None)
        return site(url)
    with pytest.raises(HTTPError):
        refresh(out, tmp_path / "raw", fetcher)
    assert _snapshot(out) == before


def test_a_stopped_backfill_does_not_fetch_its_downloads_again(out, tmp_path):
    first = _site(**{"2026-10": {f"{FMT}-1500.json": _chaos()}, "2026-11": {f"{FMT}-1500.json": _chaos(cutoff=1760)}})
    with pytest.raises(SpreadError):
        refresh(out, tmp_path / "raw", first)
    site = _published("2026-10", "2026-11")
    assert len(refresh(out, tmp_path / "raw", site).new_months) == 2
    assert [u.split("/")[-3] for u in site.downloads] == ["2026-11"]


def test_every_regulation_of_the_registry_gets_the_months_of_its_own_format(out, tmp_path):
    published = {f"{r.usage_format}-1500.json": _chaos(metagame=r.usage_format) for r in REGISTRY.regulations}
    write_config(tmp_path / "config", [r.id for r in REGISTRY.regulations])
    report = refresh(out, tmp_path / "raw", _site(**{"2023-06": published}))
    assert report.new_months == [("gen9vgc2023regd", "2023-06")] + [      # Smogon calls its format "...regulationd"
        (r.id, "2023-06") for r in REGISTRY.regulations if "2024" in r.id]
    assert sorted(report.not_published) == sorted(r.id for r in REGISTRY.regulations if "2025" in r.id or "2026" in r.id)


@pytest.mark.parametrize("wrong", [{"cutoff": 1760}, {"metagame": "gen9ou"}])
def test_a_file_of_another_cutoff_or_format_writes_nothing(out, tmp_path, wrong):
    before = _snapshot(out)
    with pytest.raises(SpreadError):
        refresh(out, tmp_path / "raw", _site(**{"2026-11": {f"{FMT}-1500.json": _chaos(**wrong)}}))
    assert _snapshot(out) == before


@pytest.mark.parametrize("manifest", [None, {**MANIFEST, "schema_version": 7}])
def test_without_a_manifest_it_can_extend_it_stops_before_any_request(out, tmp_path, manifest):
    (out / "manifest.json").unlink()
    if manifest:
        (out / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    site = _site()
    with pytest.raises(RefreshError, match="export_web"):
        refresh(out, tmp_path / "raw", site)
    assert site.calls == []


def test_only_regulations_with_a_usage_format_are_read(out, tmp_path):
    path = tmp_path / "config" / "regulations.json"
    data = _json(path)
    for r in data["regulations"]:
        r.pop("usage_format", None)
    path.write_text(json.dumps(data), encoding="utf-8")
    site = _site()
    assert not refresh(out, tmp_path / "raw", site).new_months
    assert site.downloads == []


def test_invariants_name_what_does_not_hold(out, tmp_path):
    refresh(out, tmp_path / "raw", _site())
    good = _json(out / FILE)
    assert all(invariants(good).values())
    bad = copy.deepcopy(good)
    bad["rows"][0]["raw_count"] = 99
    bad["rows"][1]["items"][0]["share"] = 1.2
    assert [k for k, ok in invariants(bad).items() if not ok] == ["raw_count_at_least_100", "shares_in_0_1", "items_at_most_1"]


def test_names_map_the_showdown_id_to_the_pokeapi_name(tmp_path):
    (tmp_path / "item_raw.csv").write_text("item_id,item_name,effect\n1,focus-sash,\"Holds on, once.\"\n", encoding="utf-8")
    (tmp_path / "stats_raw.csv").write_text("poke_id,pokemon\n122,mr-mime\n", encoding="utf-8")
    (tmp_path / "move_raw.csv").write_text("move_id,move_name\n1,u-turn\n2,will-o-wisp\n", encoding="utf-8")
    assert names_from_master(tmp_path) == {"items": {"focussash": "focus-sash"},
                                           "moves": {"uturn": "u-turn", "willowisp": "will-o-wisp"},
                                           "pokemon": {"mrmime": "mr-mime"}}


def test_a_regulation_can_start_in_the_december_before_its_season(out, tmp_path):    # Reg G 2025: played from 2024-12
    site = _published("2025-12")
    assert refresh(out, tmp_path / "raw", site).new_months == [(MC, "2025-12")]


def test_a_month_written_by_an_interrupted_run_is_still_reported_as_new(out, tmp_path):
    manifest = (out / "manifest.json").read_bytes()
    refresh(out, tmp_path / "raw", _site())
    (out / "manifest.json").write_bytes(manifest)                       # stopped before the manifest was written
    report = refresh(out, tmp_path / "raw", _site())
    assert report.new_months == [(MC, "2026-11")] and report.unnamed == ["brandnewitem"]
    assert [f["month"] for f in _json(out / "manifest.json")["datasets"]["smogon_usage"]] == ["2026-11"]


def test_a_wrong_download_is_not_cached_so_the_next_run_recovers(out, tmp_path):
    with pytest.raises(SpreadError):
        refresh(out, tmp_path / "raw", _site(**{"2026-11": {f"{FMT}-1500.json": _chaos(cutoff=1760)}}))
    assert refresh(out, tmp_path / "raw", _site()).new_months == [(MC, "2026-11")]


def test_a_file_that_breaks_an_invariant_is_not_published(out, tmp_path):
    before = _snapshot(out)
    chaos = _chaos(data={"Garchomp": _mon(400, 1.5, {"focussash": 1.0}, {"protect": 1.0})})
    with pytest.raises(RefreshError, match="shares_in_0_1"):
        refresh(out, tmp_path / "raw", _site(**{"2026-11": {f"{FMT}-1500.json": chaos}}))
    assert _snapshot(out) == before


def test_a_stopped_write_leaves_no_half_file(out, tmp_path, monkeypatch):
    def stop(self, target):
        raise KeyboardInterrupt
    monkeypatch.setattr("pathlib.Path.replace", stop)
    raw = tmp_path / "raw" / "2026-11"                                  # cached: only the publishing write can stop
    raw.mkdir(parents=True)
    (raw / f"{FMT}-1500.json").write_text(json.dumps(_chaos()), encoding="utf-8")
    with pytest.raises(KeyboardInterrupt):
        refresh(out, tmp_path / "raw", _site())
    assert not (out / FILE).exists() and _json(out / "manifest.json") == MANIFEST


def test_a_wrong_file_already_in_the_cache_is_refused(out, tmp_path):
    raw = tmp_path / "raw" / "2026-11"
    raw.mkdir(parents=True)
    (raw / f"{FMT}-1500.json").write_text(json.dumps(_chaos(cutoff=1760)), encoding="utf-8")
    with pytest.raises(SpreadError, match="cutoff"):
        refresh(out, tmp_path / "raw", _site())
    assert not (out / "smogon_usage").exists()


def _run(out, tmp_path, site):
    """The command as the data-update job runs it (#205); returns the PR body it wrote, or None."""
    body = tmp_path / "pr_body.md"
    assert entry_point.main(["--out", str(out), "--raw", str(tmp_path / "raw"), "--pr-body", str(body),
                             "--config", str(tmp_path / "config"),
                             "--rules-table", str(tmp_path / "rules.json")], site) == 0
    return body.read_text(encoding="utf-8") if body.exists() else None


def test_the_command_writes_the_change_report_as_a_pr_body(out, tmp_path):
    lines = _run(out, tmp_path, _site()).splitlines()
    assert f"- new Smogon usage month: {MC} 2026-11" in lines
    assert "- needs local PokéAPI refresh (item / move ids without a name): brandnewitem" in lines


def test_the_command_writes_no_pr_body_when_nothing_is_new(out, tmp_path):
    _run(out, tmp_path, _site())
    (tmp_path / "pr_body.md").unlink()
    assert _run(out, tmp_path, _site()) is None
