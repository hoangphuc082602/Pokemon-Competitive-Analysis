"""Seam 1: aggregate directory in -> static web data out (python.analytics.export_web)."""
import json

import pandas as pd
import pytest

from python.analytics.export_web import ExportError, export

REG = "gen9vgc2024regg"


def _write(tmp_path, extra_cols=None, extra_rows=()):
    """Synthetic aggregates as written by pokemon_usage (form grain, 'all' band rows included).
    The export reads aggregates, not event tables, so this mirrors test_pokemon_usage._write at the next layer:
    counts chosen so that 'all' differs from the sum of bands and n crosses the threshold."""
    agg = tmp_path / "agg"
    agg.mkdir()
    rows = [  # band, species, species_id, poke_id, form, form_basis, appearances, wins, leads
        ("all", "Urshifu", 892, 10191, "urshifu-rapid-strike", "observed", 150, 90, 60),
        ("all", "Urshifu", 892, None, None, "unobserved", 120, 50, 0),     # masked, never sent out: own row
        ("all", "Incineroar", 727, 727, "incineroar", "listed", 300, 150, 150),
        ("all", "Calyrex", 898, 10193, "calyrex-shadow", "listed", 200, 120, 50),
        ("all", "Calyrex", 898, 10194, "calyrex-ice", "listed", 99, 60, 0),  # species 299, this form < 100
        ("all", "Arceus", 493, None, None, "species_only", 100, 50, 0),     # e.g. Arceus-Fire: not in master data
        ("all", "Rare", 1, 1, "rare", "listed", 99, 99, 0),                 # n < 100: hidden, but in the baseline
        ("1500_plus", "Incineroar", 727, 727, "incineroar", "listed", 120, 72, 60),
        ("1500_plus", "Urshifu", 892, 10191, "urshifu-rapid-strike", "observed", 100, 40, 10),
        ("1500_plus", "Rare", 1, 1, "rare", "listed", 20, 0, 0),
        # 'all' deliberately differs from the sum of bands: the export must take 'all' rows as given
        *extra_rows,
    ]
    df = pd.DataFrame(rows, columns=["rating_band", "species", "species_id", "poke_id", "form", "form_basis",
                                     "appearances", "wins", "leads"])
    df["regulation"] = REG
    df["sent_out"] = df["appearances"]
    df["player_battles"] = df["rating_band"].map({"all": 1000, "1500_plus": 400})
    for col, val in (extra_cols or {}).items():
        df[col] = val
    df.to_parquet(agg / "pokemon_usage_stats.parquet", index=False)
    pd.DataFrame({"regulation": [REG, REG], "rating_band": ["all", "1500_plus"],
                  "battles": [500, None], "player_battles": [1000, 400]}).to_csv(agg / "regulation_totals.csv", index=False)
    return agg


@pytest.fixture
def exported(tmp_path):
    out = tmp_path / "web"
    manifest = export(_write(tmp_path), out, batch_size=2)     # tiny batches: exercises the streaming path
    return out, manifest


def _file(out, manifest, band):
    entry = next(f for f in manifest["datasets"]["team_usage"] if f["rating_band"] == band)
    return entry, json.loads((out / entry["path"]).read_text(encoding="utf-8"))


def _rows(out, manifest, band):
    return {r["label"]: r for r in _file(out, manifest, band)[1]["rows"]}


def test_forms_below_100_player_battles_are_not_exported(exported):
    rows = _rows(*exported, "all")
    assert set(rows) == {"Urshifu-Rapid-Strike (seen in battle)", "Urshifu (form unknown)", "Incineroar", "Calyrex-Shadow",
                         "Arceus (form not in master data)"}                  # Calyrex-Ice 99 < 100 though species 299
    assert all(r["n"] >= 100 for r in rows.values())


def test_a_masked_family_never_sent_out_is_its_own_row_and_never_guessed(exported):
    rows = _rows(*exported, "all")
    unknown = rows["Urshifu (form unknown)"]
    assert (unknown["species"], unknown["poke_id"], unknown["form"], unknown["form_basis"]) == \
           ("Urshifu", None, None, "unobserved")
    assert (unknown["n"], rows["Urshifu-Rapid-Strike (seen in battle)"]["n"]) == (120, 150)   # unobserved share 120 / 270
    assert rows["Urshifu-Rapid-Strike (seen in battle)"]["form_basis"] == "observed"


def test_a_form_missing_from_the_master_data_stays_at_species_level(exported):
    arceus = _rows(*exported, "all")["Arceus (form not in master data)"]
    assert (arceus["species_id"], arceus["poke_id"], arceus["form"], arceus["form_basis"], arceus["n"]) == \
           (493, None, None, "species_only", 100)


def test_listed_forms_of_one_species_are_separate_rows(exported):
    shadow = _rows(*exported, "all")["Calyrex-Shadow"]
    assert (shadow["species"], shadow["form"], shadow["poke_id"], shadow["form_basis"]) == \
           ("Calyrex", "calyrex-shadow", 10193, "listed")
    assert (shadow["n"], shadow["win_rate"], shadow["lead_rate"]) == (200, 0.6, 0.25)   # not the species total 299


def test_win_rate_delta_is_against_the_bands_own_baseline(exported):
    out, manifest = exported
    _, top = _file(out, manifest, "1500_plus")
    assert top["baseline_win_rate"] == pytest.approx(112 / 240, abs=1e-5)  # all species of the band, Rare included
    inc = _rows(out, manifest, "1500_plus")["Incineroar"]
    assert inc["win_rate_delta"] == pytest.approx(0.6 - 112 / 240, abs=1e-5)
    _, all_ = _file(out, manifest, "all")
    assert all_["baseline_win_rate"] == pytest.approx(619 / 1068, abs=1e-5)  # every form row, hidden ones included
    assert _rows(out, manifest, "all")["Incineroar"]["win_rate_delta"] == pytest.approx(0.5 - 619 / 1068, abs=1e-5)


def test_rows_carry_n_and_a_wilson_interval(exported):
    inc = _rows(*exported, "all")["Incineroar"]
    assert inc["win_ci_low"] < 0.5 < inc["win_ci_high"]
    assert inc["win_ci_low"] == pytest.approx(0.4436, abs=1e-3)           # Wilson 150/300
    assert inc["lead_rate"] == 0.5 and inc["usage_share"] == 0.3


def test_all_band_is_its_own_file_taken_as_given_never_a_sum_of_bands(exported):
    out, manifest = exported
    assert {f["rating_band"] for f in manifest["datasets"]["team_usage"]} == {"all", "1500_plus"}
    assert _rows(out, manifest, "all")["Incineroar"]["n"] == 300           # bands would sum to 120
    assert _file(out, manifest, "all")[1]["player_battles"] == 1000


@pytest.mark.parametrize("col", ["username", "battle_id", "replay_id", "p1_user"])
def test_a_forbidden_input_column_makes_the_export_fail_without_writing(tmp_path, col):
    agg, out = _write(tmp_path, {col: "x"}), tmp_path / "web"
    with pytest.raises(ExportError, match=col):
        export(agg, out)
    assert not out.exists()


def test_exported_files_hold_only_allow_listed_keys(exported):
    out, manifest = exported
    for f in manifest["datasets"]["team_usage"]:
        data = json.loads((out / f["path"]).read_text(encoding="utf-8"))
        assert list(data) == ["regulation", "rating_band", "player_battles", "baseline_win_rate", "min_n", "rows"]
        for r in data["rows"]:
            assert list(r) == ["species_id", "species", "poke_id", "form", "form_basis", "label", "n", "usage_share", "win_rate", "win_ci_low", "win_ci_high",
                               "win_rate_delta", "lead_rate"]


def test_manifest_counts_and_sizes_match_the_files(exported):
    out, manifest = exported
    assert manifest["schema_version"] == 9 and manifest["min_n"] == 100
    on_disk = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert on_disk == manifest
    for f in manifest["datasets"]["team_usage"]:
        path = out / f["path"]
        assert f["bytes"] == path.stat().st_size
        assert f["rows"] == len(json.loads(path.read_text(encoding="utf-8"))["rows"])
    assert manifest["regulations"] == [{"id": REG, "label": "Reg G 2024", "battles": 500, "player_battles": 1000, "unrated_share": None,
                                       "bands": ["all", "1500_plus"]}]
    assert manifest["bands"] == ["all", "1500_plus"] and manifest["totals"] == {"battles": 500, "player_battles": 1000}


def test_csv_aggregates_give_the_same_export(tmp_path):
    agg = _write(tmp_path)
    pd.read_parquet(agg / "pokemon_usage_stats.parquet").to_csv(agg / "pokemon_usage_stats.csv", index=False)
    a = export(agg, tmp_path / "a", snapshot_date="2026-01-01")
    (agg / "pokemon_usage_stats.parquet").unlink()
    b = export(agg, tmp_path / "b", snapshot_date="2026-01-01", batch_size=3)
    assert a == b
    assert (tmp_path / "a" / a["datasets"]["team_usage"][0]["path"]).read_text() == \
           (tmp_path / "b" / b["datasets"]["team_usage"][0]["path"]).read_text()


def test_files_of_an_earlier_export_are_removed(tmp_path):
    out = tmp_path / "web"
    stale = out / "team_usage" / "gen9vgc2023regd__all.json"
    stale.parent.mkdir(parents=True)
    stale.write_text("{}", encoding="utf-8")
    manifest = export(_write(tmp_path), out)
    assert not stale.exists()
    assert sorted(p.name for p in (out / "team_usage").iterdir()) == \
           sorted(f["path"].split("/")[1] for f in manifest["datasets"]["team_usage"])


def _write_master(tmp_path, types=None):
    """Synthetic PokéAPI master CSVs as written by crawl_data (data_pokemon_stats, data_pokemon, data_type).
    Two forms per species with different typing and stats, so a join on species_id instead of poke_id is caught."""
    master = tmp_path / "raw"
    master.mkdir()
    stats = [  # poke_id, pokemon, species_id, hp, atk, def, spatk, spdef, spe
        (727, "incineroar", 727, 95, 115, 90, 80, 90, 60),
        (892, "urshifu-single-strike", 892, 100, 130, 100, 63, 60, 97),
        (10191, "urshifu-rapid-strike", 892, 100, 130, 100, 63, 60, 97),
        (898, "calyrex", 898, 100, 80, 80, 80, 80, 80),
        (10193, "calyrex-shadow", 898, 100, 85, 80, 165, 100, 150),
        (10194, "calyrex-ice", 898, 100, 165, 150, 85, 130, 50),
    ]
    pd.DataFrame(stats, columns=["poke_id", "pokemon", "species_id", "hp", "atk", "def", "spatk", "spdef", "spe"]) \
        .to_csv(master / "stats_raw.csv", index=False)
    if types is None:
        types = [(727, 10, 1), (727, 17, 2), (892, 2, 1), (892, 17, 2), (10191, 2, 1), (10191, 11, 2),
                 (898, 14, 1), (898, 12, 2), (10193, 14, 1), (10193, 8, 2), (10194, 14, 1), (10194, 15, 2)]
    pd.DataFrame(types, columns=["pokemon_id", "type_id", "slot"]).to_csv(master / "pokemon_type_raw.csv", index=False)
    pd.DataFrame({"type_id": [2, 8, 10, 11, 12, 14, 15, 17],
                  "type": ["fighting", "ghost", "fire", "water", "grass", "psychic", "ice", "dark"]}) \
        .to_csv(master / "data_type.csv", index=False)
    return master


def _forms(out, manifest):
    entry = manifest["datasets"]["species_forms"]
    return entry, json.loads((out / entry["path"]).read_text(encoding="utf-8"))


def test_species_form_mapping_lists_each_exported_form_once_with_its_own_typing_and_stats(tmp_path):
    out = tmp_path / "web"
    manifest = export(_write(tmp_path), out, master=_write_master(tmp_path))
    entry, data = _forms(out, manifest)
    assert data == [                                         # Calyrex-Ice is in no exported file; masked rows are not forms
        {"species": "Calyrex", "form": "calyrex-shadow", "poke_id": 10193, "type_1": "psychic", "type_2": "ghost",
         "hp": 100, "atk": 85, "def": 80, "spatk": 165, "spdef": 100, "spe": 150},
        {"species": "Incineroar", "form": "incineroar", "poke_id": 727, "type_1": "fire", "type_2": "dark",
         "hp": 95, "atk": 115, "def": 90, "spatk": 80, "spdef": 90, "spe": 60},
        {"species": "Urshifu", "form": "urshifu-rapid-strike", "poke_id": 10191, "type_1": "fighting",  # in two bands,
         "type_2": "water", "hp": 100, "atk": 130, "def": 100, "spatk": 63, "spdef": 60, "spe": 97}]   # listed once
    assert (entry["rows"], entry["bytes"]) == (3, (out / entry["path"]).stat().st_size)


def test_two_forms_of_one_species_get_two_rows_with_their_own_typing_and_stats(tmp_path):
    ice = [("all", "Calyrex", 898, 10194, "calyrex-ice", "listed", 100, 60, 0)]
    out = tmp_path / "web"
    _, data = _forms(out, export(_write(tmp_path, extra_rows=ice), out, master=_write_master(tmp_path)))
    calyrex = {r["form"]: (r["type_2"], r["atk"], r["spatk"], r["spe"]) for r in data if r["species"] == "Calyrex"}
    assert calyrex == {"calyrex-shadow": ("ghost", 85, 165, 150), "calyrex-ice": ("ice", 165, 85, 50)}


def test_a_stats_row_with_a_missing_value_makes_the_export_fail(tmp_path):
    master = _write_master(tmp_path)
    stats = pd.read_csv(master / "stats_raw.csv")
    stats.loc[0, "spe"] = None
    stats.to_csv(master / "stats_raw.csv", index=False)
    with pytest.raises(ExportError, match="stats_raw.csv"):
        export(_write(tmp_path), tmp_path / "web", master=master)


def test_a_form_missing_from_the_type_master_gets_no_guessed_typing(tmp_path):
    """BR-05: nothing is borrowed from another form of the species; a monotype form has type_2 null."""
    types = [(10191, 2, 1), (892, 2, 1), (892, 17, 2), (10193, 14, 1)]   # Incineroar has no type row
    out = tmp_path / "web"
    _, data = _forms(out, export(_write(tmp_path), out, master=_write_master(tmp_path, types)))
    by_form = {r["form"]: r for r in data}
    assert (by_form["incineroar"]["type_1"], by_form["incineroar"]["type_2"], by_form["incineroar"]["hp"]) == (None, None, 95)
    assert (by_form["urshifu-rapid-strike"]["type_1"], by_form["urshifu-rapid-strike"]["type_2"]) == ("fighting", None)
    assert (by_form["calyrex-shadow"]["type_1"], by_form["calyrex-shadow"]["type_2"]) == ("psychic", None)


def test_without_master_data_the_forms_have_null_typing_and_stats(exported):
    _, data = _forms(*exported)
    assert [r["form"] for r in data] == ["calyrex-shadow", "incineroar", "urshifu-rapid-strike"]
    assert all(r[c] is None for r in data for c in ("type_1", "type_2", "hp", "atk", "def", "spatk", "spdef", "spe"))


def test_a_forbidden_column_in_the_master_data_makes_the_export_fail(tmp_path):
    master = _write_master(tmp_path)
    pd.read_csv(master / "stats_raw.csv").assign(username="x").to_csv(master / "stats_raw.csv", index=False)
    with pytest.raises(ExportError, match="forbidden"):
        export(_write(tmp_path), tmp_path / "web", master=master)


def test_a_form_both_listed_and_revealed_in_battle_keeps_two_distinguishable_rows(tmp_path):
    """Zacian-Crowned is named at team preview by some teams and masked ('Zacian-*') then revealed for others:
    two populations (BR-06), never summed, and the two rows must not share a label."""
    zacian = [("all", "Zacian", 888, 10188, "zacian-crowned", "listed", 100, 50, 0),
              ("all", "Zacian", 888, 10188, "zacian-crowned", "observed", 150, 90, 0)]
    out = tmp_path / "web"
    manifest = export(_write(tmp_path, extra_rows=zacian), out)
    rows = _file(out, manifest, "all")[1]["rows"]
    zac = {r["label"]: (r["form_basis"], r["n"]) for r in rows if r["species"] == "Zacian"}
    assert zac == {"Zacian-Crowned": ("listed", 100), "Zacian-Crowned (seen in battle)": ("observed", 150)}


# --- partners and matchups (#13): species level, one file per regulation x band ----------------------------------

PARTNER_COLS = ["regulation", "rating_band", "species_a", "species_b", "species_a_id", "species_b_id", "teams_both",
                "teams_a", "teams_b", "teams_total", "wins_both", "share_of_a", "share_of_b", "lift", "win_rate",
                "win_ci_low", "win_ci_high", "band_win_rate", "win_rate_delta"]
MATCHUP_COLS = ["regulation", "rating_band", "species_a", "species_b", "species_a_id", "species_b_id", "battles", "wins",
                "teams_a", "win_rate", "win_ci_low", "win_ci_high", "a_win_rate", "win_rate_delta", "b_win_rate",
                "expected_win_rate", "win_rate_vs_expected", "z_vs_expected"]


def _write_pairs(agg, partner_rows=None, matchup_rows=None):
    """Synthetic pokemon_partner_stats / pokemon_matchup_stats as written by partner_stats / matchup_stats
    (species level, 'all' rows given, not a sum of bands). Derived columns are literal worked values."""
    partners = partner_rows if partner_rows is not None else [
        # band, a, b, a_id, b_id, teams_both, teams_a, teams_b, teams_total, wins_both, share_a, share_b, lift, wr, lo, hi, band_wr, delta
        ("all", "Incineroar", "Urshifu", 727, 892, 150, 300, 270, 1000, 90, 0.5, 0.55556, 1.85185, 0.6, 0.52, 0.68, 0.55, 0.05),
        ("all", "Calyrex", "Incineroar", 898, 727, 99, 299, 300, 1000, 60, 0.33, 0.33, 1.1, 0.61, 0.5, 0.7, 0.55, 0.06),
        ("all", "Calyrex", "Urshifu", 898, 892, 120, 299, 270, 1000, 50, 0.40134, 0.44444, 1.48637, 0.41667, 0.33, 0.5, 0.55, -0.13333),
        ("1500_plus", "Incineroar", "Urshifu", 727, 892, 100, 120, 100, 400, 45, 0.83333, 1.0, 3.33333, 0.45, 0.36, 0.55, 0.47, -0.02),
    ]
    matchups = matchup_rows if matchup_rows is not None else [
        # band, a, b, a_id, b_id, battles, wins, teams_a, wr, lo, hi, a_wr, delta, b_wr, expected, vs_expected, z
        ("all", "Incineroar", "Urshifu", 727, 892, 200, 90, 300, 0.45, 0.38, 0.52, 0.5, -0.05, 0.6, 0.4, 0.05, 1.44),
        ("all", "Urshifu", "Incineroar", 892, 727, 200, 110, 270, 0.55, 0.48, 0.62, 0.6, -0.05, 0.5, 0.6, -0.05, -1.44),
        ("all", "Incineroar", "Calyrex", 727, 898, 99, 40, 300, 0.40404, 0.31, 0.5, 0.5, -0.09596, 0.6, 0.4, 0.00404, 0.08),
        ("1500_plus", "Incineroar", "Urshifu", 727, 892, 100, 60, 120, 0.6, 0.5, 0.69, 0.6, 0.0, 0.6, 0.5, 0.1, 2.0),
    ]
    p = pd.DataFrame(partners, columns=PARTNER_COLS[1:]).assign(regulation=REG)[PARTNER_COLS]
    m = pd.DataFrame(matchups, columns=MATCHUP_COLS[1:]).assign(regulation=REG)[MATCHUP_COLS]
    p.to_parquet(agg / "pokemon_partner_stats.parquet", index=False)
    m.to_parquet(agg / "pokemon_matchup_stats.parquet", index=False)
    return agg


@pytest.fixture
def exported_pairs(tmp_path):
    out = tmp_path / "web"
    manifest = export(_write_pairs(_write(tmp_path)), out, batch_size=2)
    return out, manifest


def _pair_file(out, manifest, dataset, band):
    entry = next(f for f in manifest["datasets"][dataset] if f["rating_band"] == band)
    return json.loads((out / entry["path"]).read_text(encoding="utf-8"))


def _partners(out, manifest, band, species):
    rows = {r["species"]: r for r in _pair_file(out, manifest, "partners", band)["rows"]}
    return {p["species"]: p for p in rows[species]["partners"]} if species in rows else {}


def test_partner_pairs_below_100_teams_are_not_exported(exported_pairs):
    inc = _partners(*exported_pairs, "all", "Incineroar")
    assert set(inc) == {"Urshifu"}                                        # Calyrex: 99 teams < 100
    assert all(p["n"] >= 100 for p in inc.values())


def test_each_pair_is_listed_under_both_species_with_its_own_share(exported_pairs):
    inc, urs = _partners(*exported_pairs, "all", "Incineroar"), _partners(*exported_pairs, "all", "Urshifu")
    assert (inc["Urshifu"]["n"], inc["Urshifu"]["share"]) == (150, 0.5)          # P(Urshifu | Incineroar)
    assert (urs["Incineroar"]["n"], urs["Incineroar"]["share"]) == (150, 0.55556)   # P(Incineroar | Urshifu)
    assert inc["Urshifu"]["lift"] == urs["Incineroar"]["lift"] == 1.85185
    assert set(urs) == {"Incineroar", "Calyrex"}


def test_partner_bands_are_separate_files_and_all_is_taken_as_given(exported_pairs):
    out, manifest = exported_pairs
    assert [(f["rating_band"], f["path"]) for f in manifest["datasets"]["partners"]] == \
           [("all", f"partners/{REG}__all.json"), ("1500_plus", f"partners/{REG}__1500_plus.json")]
    assert _partners(out, manifest, "all", "Incineroar")["Urshifu"]["n"] == 150         # not 150 + 100
    top = _partners(out, manifest, "1500_plus", "Incineroar")["Urshifu"]
    assert (top["n"], top["share"], top["win_rate_delta"]) == (100, 0.83333, -0.02)


def _opponents(out, manifest, band, species):
    rows = {r["species"]: r for r in _pair_file(out, manifest, "matchups", band)["rows"]}
    return rows[species]["opponents"] if species in rows else []


def test_matchups_below_100_battles_are_dropped_and_carry_the_log5_expectation(exported_pairs):
    inc = _opponents(*exported_pairs, "all", "Incineroar")
    assert [o["species"] for o in inc] == ["Urshifu"]                     # vs Calyrex: 99 battles
    assert {k: inc[0][k] for k in ("n", "win_rate", "expected_win_rate", "win_rate_vs_expected", "z_vs_expected")} == \
           {"n": 200, "win_rate": 0.45, "expected_win_rate": 0.4, "win_rate_vs_expected": 0.05, "z_vs_expected": 1.44}
    assert _opponents(*exported_pairs, "1500_plus", "Incineroar")[0]["n"] == 100      # band kept separate


def test_matchups_keep_the_ends_of_the_expectation_gap_lowest_first(tmp_path, monkeypatch):
    monkeypatch.setattr("python.analytics.export_web.TOP_OPPONENTS", 2)
    rows = [("all", "Incineroar", f"S{z}", 727, 1000 + z, 300, 150, 300, 0.5, 0.44, 0.56, 0.5, 0.0, 0.5, 0.5, 0.0, float(z))
            for z in (0, -3, 2, 1, -1)]
    out = tmp_path / "web"
    manifest = export(_write_pairs(_write(tmp_path), matchup_rows=rows), out)
    assert [o["species"] for o in _opponents(out, manifest, "all", "Incineroar")] == ["S-3", "S-1", "S1", "S2"]


def test_partners_keep_the_most_frequent(tmp_path, monkeypatch):
    monkeypatch.setattr("python.analytics.export_web.TOP_PARTNERS", 2)
    rows = [("all", "Incineroar", f"P{n}", 727, n, n, 300, 300, 1000, n // 2, 0.5, 0.5, 1.0, 0.5, 0.4, 0.6, 0.5, 0.0)
            for n in (100, 300, 200)]
    out = tmp_path / "web"
    manifest = export(_write_pairs(_write(tmp_path), partner_rows=rows), out)
    assert list(_partners(out, manifest, "all", "Incineroar")) == ["P300", "P200"]


def test_partner_and_matchup_files_hold_only_allow_listed_keys(exported_pairs):
    out, manifest = exported_pairs
    for dataset, key, cols in (
            ("partners", "partners", ["species_id", "species", "n", "share", "lift", "win_rate", "win_ci_low",
                                      "win_ci_high", "win_rate_delta"]),
            ("matchups", "opponents", ["species_id", "species", "n", "win_rate", "win_ci_low", "win_ci_high",
                                       "win_rate_delta", "expected_win_rate", "win_rate_vs_expected", "z_vs_expected"])):
        for f in manifest["datasets"][dataset]:
            data = json.loads((out / f["path"]).read_text(encoding="utf-8"))
            assert list(data) == ["regulation", "rating_band", "min_n", "rows"]
            assert f["rows"] == len(data["rows"]) and f["bytes"] == (out / f["path"]).stat().st_size
            for r in data["rows"]:
                assert list(r) == ["species_id", "species", key]
                assert all(list(i) == cols for i in r[key])


@pytest.mark.parametrize("table", ["pokemon_partner_stats", "pokemon_matchup_stats"])
def test_a_forbidden_column_in_a_pair_table_makes_the_export_fail_without_writing(tmp_path, table):
    agg, out = _write_pairs(_write(tmp_path)), tmp_path / "web"
    df = pd.read_parquet(agg / f"{table}.parquet").assign(username="x")
    df.to_parquet(agg / f"{table}.parquet", index=False)
    with pytest.raises(ExportError, match="username"):
        export(agg, out)
    assert not out.exists()


def test_missing_pair_tables_give_empty_datasets_and_remove_stale_files(tmp_path):
    out = tmp_path / "web"
    stale = out / "partners" / f"{REG}__all.json"
    stale.parent.mkdir(parents=True)
    stale.write_text("{}", encoding="utf-8")
    manifest = export(_write(tmp_path), out)
    assert (manifest["datasets"]["partners"], manifest["datasets"]["matchups"]) == ([], [])
    assert not stale.exists()


def test_csv_pair_tables_give_the_same_export(tmp_path):
    agg = _write_pairs(_write(tmp_path))
    a = export(agg, tmp_path / "a", snapshot_date="2026-01-01")
    for t in ("pokemon_partner_stats", "pokemon_matchup_stats"):
        pd.read_parquet(agg / f"{t}.parquet").to_csv(agg / f"{t}.csv", index=False)
        (agg / f"{t}.parquet").unlink()
    b = export(agg, tmp_path / "b", snapshot_date="2026-01-01", batch_size=1)
    assert a == b
    for f in a["datasets"]["partners"] + a["datasets"]["matchups"]:
        assert (tmp_path / "a" / f["path"]).read_text() == (tmp_path / "b" / f["path"]).read_text()


MONTHLY_COLS = ["regulation", "month", "rating_band", "species", "species_id", "appearances", "wins", "sent_out",
                "player_battles", "tail", "usage_share", "win_rate", "win_ci_low", "win_ci_high", "baseline_win_rate",
                "win_rate_delta", "sent_out_rate"]
MONTH_BASELINE = {("2024-01", "all"): 0.5, ("2024-02", "all"): 0.52, ("2024-03", "all"): 0.5, ("unknown", "all"): 0.5,
                  ("2024-01", "1500_plus"): 0.55}


def _write_monthly(agg, rows=None):
    """Synthetic pokemon_usage_monthly as written by usage_trend (species level, 'all' rows given, tail per month)."""
    rows = rows if rows is not None else [
        # month, band, species, species_id, appearances, wins, player_battles, tail, ci_low, ci_high
        ("2024-01", "all", "Incineroar", 727, 400, 200, 1000, False, 0.45, 0.55),
        ("2024-01", "all", "Urshifu", 892, 99, 50, 1000, False, 0.4, 0.6),         # n < 100: point dropped
        ("2024-02", "all", "Incineroar", 727, 300, 180, 800, False, 0.54, 0.65),
        ("2024-02", "all", "Urshifu", 892, 200, 90, 800, False, 0.38, 0.52),
        ("2024-03", "all", "Incineroar", 727, 100, 40, 40, True, 0.31, 0.5),          # tail month: kept and flagged
        ("unknown", "all", "Incineroar", 727, 150, 75, 200, False, 0.42, 0.58),       # no upload time: not a month
        ("2024-01", "1500_plus", "Incineroar", 727, 120, 72, 300, False, 0.51, 0.68),
        ("2024-01", "1500_plus", "Urshifu", 892, 50, 20, 300, False, 0.28, 0.54),
    ]
    df = pd.DataFrame(rows, columns=["month", "rating_band", "species", "species_id", "appearances", "wins",
                                     "player_battles", "tail", "win_ci_low", "win_ci_high"]).assign(regulation=REG)
    df["sent_out"] = df["appearances"]
    df["usage_share"] = df["appearances"] / df["player_battles"]
    df["win_rate"] = df["wins"] / df["appearances"]
    df["baseline_win_rate"] = [MONTH_BASELINE[k] for k in zip(df["month"], df["rating_band"])]
    df["win_rate_delta"] = df["win_rate"] - df["baseline_win_rate"]
    df["sent_out_rate"] = 1.0
    df[MONTHLY_COLS].to_parquet(agg / "pokemon_usage_monthly.parquet", index=False)
    return agg


@pytest.fixture
def exported_trend(tmp_path):
    out = tmp_path / "web"
    manifest = export(_write_monthly(_write(tmp_path)), out, batch_size=2)
    return out, manifest


def _trend_file(out, manifest, band):
    entry = next(f for f in manifest["datasets"]["trend"] if f["rating_band"] == band)
    return json.loads((out / entry["path"]).read_text(encoding="utf-8"))


def _points(data, species):
    rows = {r["species"]: r for r in data["rows"]}
    return {p["month"]: p for p in rows[species]["points"]} if species in rows else {}


def test_trend_months_are_listed_with_their_tail_flag_and_unknown_month_dropped(exported_trend):
    data = _trend_file(*exported_trend, "all")
    assert data["months"] == [{"month": "2024-01", "player_battles": 1000, "tail": False, "baseline_win_rate": 0.5},
                              {"month": "2024-02", "player_battles": 800, "tail": False, "baseline_win_rate": 0.52},
                              {"month": "2024-03", "player_battles": 40, "tail": True, "baseline_win_rate": 0.5}]
    assert set(_points(data, "Incineroar")) == {"2024-01", "2024-02", "2024-03"}      # tail point kept in the export


def test_trend_points_below_100_teams_are_dropped(exported_trend):
    data = _trend_file(*exported_trend, "all")
    assert set(_points(data, "Urshifu")) == {"2024-02"}                                # 2024-01: 99 teams
    p = _points(data, "Urshifu")["2024-02"]
    assert (p["n"], p["usage_share"], p["win_rate"], p["win_ci_low"], p["win_ci_high"]) == (200, 0.25, 0.45, 0.38, 0.52)


def test_trend_points_are_compared_with_the_bands_baseline_of_that_month(exported_trend):
    out, manifest = exported_trend
    assert _points(_trend_file(out, manifest, "all"), "Urshifu")["2024-02"]["win_rate_delta"] == -0.07    # 45% vs 52%
    top = _trend_file(out, manifest, "1500_plus")
    assert top["months"][0]["baseline_win_rate"] == 0.55
    assert _points(top, "Incineroar")["2024-01"]["win_rate_delta"] == 0.05                           # 60% vs 55%


def test_a_monthly_table_without_a_baseline_is_refused(tmp_path):
    agg = _write_monthly(_write(tmp_path))
    df = pd.read_parquet(agg / "pokemon_usage_monthly.parquet")
    df.drop(columns=["baseline_win_rate", "win_rate_delta"]).to_parquet(agg / "pokemon_usage_monthly.parquet", index=False)
    with pytest.raises(ExportError, match="usage_trend"):
        export(agg, tmp_path / "web")


def test_trend_bands_are_separate_files_and_all_is_taken_as_given(exported_trend):
    out, manifest = exported_trend
    assert [(f["rating_band"], f["path"]) for f in manifest["datasets"]["trend"]] == \
           [("all", f"trend/{REG}__all.json"), ("1500_plus", f"trend/{REG}__1500_plus.json")]
    top = _trend_file(out, manifest, "1500_plus")
    assert top["months"] == [{"month": "2024-01", "player_battles": 300, "tail": False, "baseline_win_rate": 0.55}]
    assert _points(top, "Incineroar")["2024-01"]["n"] == 120 and _points(top, "Urshifu") == {}
    assert _points(_trend_file(out, manifest, "all"), "Incineroar")["2024-01"]["n"] == 400    # not 400 + 120


def test_trend_files_hold_only_allow_listed_keys(exported_trend):
    out, manifest = exported_trend
    for f in manifest["datasets"]["trend"]:
        data = json.loads((out / f["path"]).read_text(encoding="utf-8"))
        assert list(data) == ["regulation", "rating_band", "min_n", "months", "rows"]
        assert f["rows"] == len(data["rows"]) and f["bytes"] == (out / f["path"]).stat().st_size
        for r in data["rows"]:
            assert list(r) == ["species_id", "species", "points"]
            assert all(list(p) == ["month", "n", "usage_share", "win_rate", "win_ci_low", "win_ci_high", "win_rate_delta"]
                       for p in r["points"])
        assert all(list(m) == ["month", "player_battles", "tail", "baseline_win_rate"] for m in data["months"])


def test_a_monthly_table_without_rating_band_is_refused(tmp_path):
    agg = _write_monthly(_write(tmp_path))
    df = pd.read_parquet(agg / "pokemon_usage_monthly.parquet")
    df[df["rating_band"] == "all"].drop(columns="rating_band").to_parquet(agg / "pokemon_usage_monthly.parquet", index=False)
    with pytest.raises(ExportError, match="usage_trend"):
        export(agg, tmp_path / "web")


def test_a_missing_monthly_table_gives_an_empty_trend_dataset(tmp_path):
    assert export(_write(tmp_path), tmp_path / "web")["datasets"]["trend"] == []


TERA_SUMMARY_COLS = ["regulation", "rating_band", "species", "species_id", "sent_out", "sent_out_wins", "tera_events",
                     "tera_wins", "tera_rate", "tera_rate_ci_low", "tera_rate_ci_high", "win_rate_tera", "win_rate_no_tera"]
TERA_TYPE_COLS = ["regulation", "species_id", "species", "tera_type", "events", "wins", "rating_band", "tera_events",
                  "tera_wins", "type_share"]


def _write_tera(agg, summary_rows=None):
    """Synthetic pokemon_tera_summary / pokemon_tera_types as written by tera_stats ('all' rows given)."""
    summary = summary_rows if summary_rows is not None else [
        # band, species, id, sent_out, sent_out_wins, tera_events, tera_wins, rate, lo, hi, win_tera, win_no_tera
        ("all", "Incineroar", 727, 400, 200, 150, 90, 0.375, 0.33, 0.42, 0.6, 0.44),
        ("all", "Urshifu", 892, 250, 120, 60, 30, 0.24, 0.19, 0.3, 0.5, 0.47368),          # 60 Tera: win rate hidden
        ("all", "Rare", 1, 99, 50, 99, 50, 1.0, 0.96, 1.0, 0.50505, None),                 # sent out 99 < 100
        ("all", "Calyrex", 898, 150, 80, 0, 0, 0.0, 0.0, 0.02, None, 0.53333),             # never Terastallized
        ("1500_plus", "Incineroar", 727, 120, 60, 100, 55, 0.83333, 0.75, 0.89, 0.55, 0.25),
    ]
    s = pd.DataFrame(summary, columns=["rating_band", "species", "species_id", "sent_out", "sent_out_wins", "tera_events",
                                       "tera_wins", "tera_rate", "tera_rate_ci_low", "tera_rate_ci_high",
                                       "win_rate_tera", "win_rate_no_tera"]).assign(regulation=REG)
    types = [  # band, species, id, type, events, tera_events, share
        ("all", "Incineroar", 727, "Ghost", 120, 150, 0.8), ("all", "Incineroar", 727, "Grass", 30, 150, 0.2),
        ("all", "Urshifu", 892, "Water", 60, 60, 1.0),
        ("1500_plus", "Incineroar", 727, "Ghost", 100, 100, 1.0),
    ]
    t = pd.DataFrame(types, columns=["rating_band", "species", "species_id", "tera_type", "events", "tera_events",
                                     "type_share"]).assign(regulation=REG, wins=1, tera_wins=1)
    s[TERA_SUMMARY_COLS].to_parquet(agg / "pokemon_tera_summary.parquet", index=False)
    t[TERA_TYPE_COLS].to_parquet(agg / "pokemon_tera_types.parquet", index=False)
    return agg


@pytest.fixture
def exported_tera(tmp_path):
    out = tmp_path / "web"
    manifest = export(_write_tera(_write(tmp_path)), out, batch_size=2)
    return out, manifest


def _tera(out, manifest, band):
    entry = next(f for f in manifest["datasets"]["tera"] if f["rating_band"] == band)
    return {r["species"]: r for r in json.loads((out / entry["path"]).read_text(encoding="utf-8"))["rows"]}


def test_tera_rows_below_100_sent_out_are_dropped(exported_tera):
    assert set(_tera(*exported_tera, "all")) == {"Incineroar", "Urshifu", "Calyrex"}     # Rare: 99 sent out


def test_tera_rate_and_types_of_a_species(exported_tera):
    inc = _tera(*exported_tera, "all")["Incineroar"]
    assert {k: inc[k] for k in ("n", "tera_events", "tera_rate", "tera_rate_ci_low", "tera_rate_ci_high")} == \
           {"n": 400, "tera_events": 150, "tera_rate": 0.375, "tera_rate_ci_low": 0.33, "tera_rate_ci_high": 0.42}
    assert inc["types"] == [{"tera_type": "Ghost", "events": 120, "type_share": 0.8},
                            {"tera_type": "Grass", "events": 30, "type_share": 0.2}]       # most used first


def test_tera_win_rates_are_compared_with_the_band_baseline(exported_tera):
    out, manifest = exported_tera
    # band baseline = the team usage baseline of that regulation x band (BR-09): all 619 / 1068, 1500_plus 112 / 240
    files = {f["rating_band"]: json.loads((out / f["path"]).read_text(encoding="utf-8")) for f in manifest["datasets"]["tera"]}
    assert (files["all"]["baseline_win_rate"], files["1500_plus"]["baseline_win_rate"]) == (0.57959, 0.46667)
    inc = _tera(out, manifest, "1500_plus")["Incineroar"]
    assert (inc["win_rate_tera_delta"], inc["win_rate_no_tera_delta"]) == (0.08333, None)   # 55% vs 46.7%; hidden stays hidden
    urs = _tera(out, manifest, "all")["Urshifu"]
    assert (urs["win_rate_tera_delta"], urs["win_rate_no_tera_delta"]) == (None, -0.10591)


def test_tera_win_rates_and_types_with_fewer_than_100_games_are_hidden(exported_tera):
    rows = _tera(*exported_tera, "all")
    urs, cal = rows["Urshifu"], rows["Calyrex"]
    assert (urs["win_rate_tera"], urs["win_rate_no_tera"], urs["types"]) == (None, 0.47368, [])   # 60 Tera games
    assert (cal["tera_events"], cal["win_rate_tera"], cal["win_rate_no_tera"]) == (0, None, 0.53333)
    inc = _tera(*exported_tera, "1500_plus")["Incineroar"]
    assert (inc["win_rate_tera"], inc["win_rate_no_tera"]) == (0.55, None)                 # 20 games without Tera


def test_tera_bands_are_separate_files(exported_tera):
    out, manifest = exported_tera
    assert [(f["rating_band"], f["path"]) for f in manifest["datasets"]["tera"]] == \
           [("all", f"tera/{REG}__all.json"), ("1500_plus", f"tera/{REG}__1500_plus.json")]
    assert _tera(out, manifest, "1500_plus")["Incineroar"]["types"] == [{"tera_type": "Ghost", "events": 100, "type_share": 1.0}]


def test_tera_files_hold_only_allow_listed_keys(exported_tera):
    out, manifest = exported_tera
    for f in manifest["datasets"]["tera"]:
        data = json.loads((out / f["path"]).read_text(encoding="utf-8"))
        assert list(data) == ["regulation", "rating_band", "min_n", "baseline_win_rate", "rows"]
        assert f["rows"] == len(data["rows"]) and f["bytes"] == (out / f["path"]).stat().st_size
        for r in data["rows"]:
            assert list(r) == ["species_id", "species", "n", "tera_events", "tera_rate", "tera_rate_ci_low",
                               "tera_rate_ci_high", "win_rate_tera", "win_rate_no_tera", "win_rate_tera_delta",
                               "win_rate_no_tera_delta", "types"]
            assert all(list(t) == ["tera_type", "events", "type_share"] for t in r["types"])


@pytest.mark.parametrize("table", ["pokemon_tera_summary", "pokemon_tera_types"])
def test_a_forbidden_column_in_a_tera_table_makes_the_export_fail_without_writing(tmp_path, table):
    agg, out = _write_tera(_write(tmp_path)), tmp_path / "web"
    pd.read_parquet(agg / f"{table}.parquet").assign(battle_id="b1").to_parquet(agg / f"{table}.parquet", index=False)
    with pytest.raises(ExportError, match="battle_id"):
        export(agg, out)
    assert not out.exists()


def test_missing_tera_and_trend_tables_remove_stale_files(tmp_path):
    out = tmp_path / "web"
    for d in ("tera", "trend"):
        (out / d).mkdir(parents=True)
        (out / d / f"{REG}__all.json").write_text("{}", encoding="utf-8")
    manifest = export(_write(tmp_path), out)
    assert manifest["datasets"]["tera"] == [] and manifest["schema_version"] == 9
    assert not any((out / d / f"{REG}__all.json").exists() for d in ("tera", "trend"))


def test_empty_trend_and_tera_tables_give_empty_datasets(tmp_path):
    agg = _write_tera(_write_monthly(_write(tmp_path)))
    for t in ("pokemon_usage_monthly", "pokemon_tera_summary", "pokemon_tera_types"):
        df = pd.read_parquet(agg / f"{t}.parquet")
        df.iloc[:0].to_parquet(agg / f"{t}.parquet", index=False)
    datasets = export(agg, tmp_path / "web")["datasets"]
    assert (datasets["trend"], datasets["tera"]) == ([], [])


def test_an_empty_tera_types_table_gives_species_without_a_type_split(tmp_path):
    agg = _write_tera(_write(tmp_path))
    pd.read_parquet(agg / "pokemon_tera_types.parquet").iloc[:0].to_parquet(agg / "pokemon_tera_types.parquet", index=False)
    out = tmp_path / "web"
    assert _tera(out, export(agg, out), "all")["Incineroar"]["types"] == []


def test_a_snapshot_date_that_is_not_iso_is_refused(tmp_path):
    from python.analytics.export_web import main
    with pytest.raises(SystemExit):
        main(["--agg", str(_write(tmp_path)), "--out", str(tmp_path / "web"), "--snapshot-date", "11/23/2026"])
    assert not (tmp_path / "web").exists()


def test_manifest_reports_the_unrated_share_excluded_from_rating_bands(tmp_path):
    # BR-11: player-battles without rating_before are in 'all' (and the 'unknown' band) but in no rating band
    agg = _write(tmp_path)
    pd.DataFrame({"regulation": [REG] * 3, "rating_band": ["all", "1500_plus", "unknown"], "battles": [500, None, None],
                  "player_battles": [1000, 400, 125]}).to_csv(agg / "regulation_totals.csv", index=False)
    assert export(agg, tmp_path / "web")["regulations"][0]["unrated_share"] == 0.125
    pd.DataFrame({"regulation": [REG] * 2, "rating_band": ["all", "1500_plus"], "battles": [500, None],
                  "player_battles": [1000, 400]}).to_csv(agg / "regulation_totals.csv", index=False)
    assert export(agg, tmp_path / "web2")["regulations"][0]["unrated_share"] is None      # not reported, not guessed


def test_regulations_carry_the_dim_regulation_label(tmp_path):
    agg = _write(tmp_path)
    pd.DataFrame({"regulation": [REG], "sort_order": [1], "label": ["Reg G (test label)"]}).to_csv(
        agg / "dim_regulation.csv", index=False)
    assert export(agg, tmp_path / "web")["regulations"][0]["label"] == "Reg G (test label)"


def test_without_dim_regulation_the_label_follows_the_same_mapping(tmp_path):
    assert export(_write(tmp_path), tmp_path / "web")["regulations"][0]["label"] == "Reg G 2024"


# ---- Recommendation dataset (#56): component tables + weights per regulation x band, for the scorer in Pyodide ----

def _recommendation(out, manifest, band):
    entry = next(f for f in manifest["datasets"]["recommendation"] if f["rating_band"] == band)
    return entry, json.loads((out / entry["path"]).read_text(encoding="utf-8"))


def test_export_writes_the_recommendation_dataset_and_its_manifest_entry(exported_pairs):
    from python.recommendation.scorer import TOP_META, WEIGHTS
    out, manifest = exported_pairs
    assert [(f["rating_band"], f["path"]) for f in manifest["datasets"]["recommendation"]] == \
           [("all", f"recommendation/{REG}__all.json"), ("1500_plus", f"recommendation/{REG}__1500_plus.json")]
    entry, data = _recommendation(out, manifest, "all")
    assert list(data) == ["regulation", "rating_band", "version_group", "player_battles", "min_n", "top_meta", "weights",
                          "weights_version", "species", "usage", "meta", "lift", "matchup", "sets"]
    assert (data["regulation"], data["rating_band"], data["version_group"], data["player_battles"], data["min_n"]) == \
           (REG, "all", "scarlet-violet", 1000, 100)
    # the web façade has no mechanics yet (#54): the gaps weight is not exported; no weights file: placeholders
    assert data["weights"] == {k: WEIGHTS[k] for k in ("usage", "lift", "matchup")} and data["top_meta"] == TOP_META
    assert data["weights_version"] == "placeholder" and manifest["recommendation_weights"]["tuned_on"] is None
    assert entry["rows"] == len(data["usage"]["species_id"]) and entry["bytes"] == (out / entry["path"]).stat().st_size


def test_the_frozen_weights_and_their_version_are_written_with_the_data(tmp_path):
    rec = {"version": "0123456789ab", "created": "2026-11-29", "file_version": 1, "split": "validation",
           "weights": {"usage": 1.0, "lift": 0.03, "matchup": 3.0, "gaps": 0.1}}
    path = tmp_path / "hybrid_weights.json"
    path.write_text(json.dumps(rec), encoding="utf-8")
    out = tmp_path / "web"
    agg = _write_pairs(_write(tmp_path))
    manifest = export(agg, out, weights=path)
    for band in ("all", "1500_plus"):
        _, data = _recommendation(out, manifest, band)
        assert data["weights"] == {"usage": 1.0, "lift": 0.03, "matchup": 3.0} and data["weights_version"] == rec["version"]
    assert manifest["recommendation_weights"] == {"version": rec["version"], "tuned_on": "validation",
                                                  "weights": rec["weights"],
                                                  "web": {"usage": 1.0, "lift": 0.03, "matchup": 3.0}}
    path.write_text(json.dumps({**rec, "weights": {"usage": 1.0}}), encoding="utf-8")
    with pytest.raises(ValueError, match="not a hybrid weights file"):
        export(agg, tmp_path / "web2", weights=path)


def test_recommendation_members_add_up_their_form_basis_rows_and_hide_n_below_100(exported_pairs):
    _, data = _recommendation(*exported_pairs, "all")
    u = data["usage"]
    assert list(u) == ["species_id", "poke_id", "label", "appearances"]
    members = {(s, p): (label, a) for s, p, label, a in zip(*u.values())}
    assert members == {(727, 727): ("Incineroar", 300), (898, 10193): ("Calyrex-Shadow", 200),
                       (892, 10191): ("Urshifu-Rapid-Strike", 150), (892, None): ("Urshifu (form unknown)", 120),
                       (493, None): ("Arceus (form unknown)", 100)}            # Calyrex-Ice 99, Rare 99: hidden
    assert u["appearances"] == sorted(u["appearances"], reverse=True)


def test_recommendation_meta_is_species_totals_with_hidden_forms_counted(exported_pairs):
    _, data = _recommendation(*exported_pairs, "all")
    assert dict(zip(data["meta"]["species_id"], data["meta"]["appearances"])) == \
           {727: 300, 898: 299, 892: 270, 493: 100, 1: 99}            # Calyrex-Ice counted; Rare kept: as the evaluator
    assert data["species"] == {"Arceus": 493, "Calyrex": 898, "Incineroar": 727, "Rare": 1, "Urshifu": 892}


def test_recommendation_pairs_below_100_are_not_exported(exported_pairs):
    _, data = _recommendation(*exported_pairs, "all")
    lift = list(zip(*data["lift"].values()))
    assert list(data["lift"]) == ["species_a_id", "species_b_id", "teams_both", "lift"]
    assert sorted(lift) == [(727, 892, 150, 1.85185), (898, 892, 120, 1.48637)]       # Calyrex-Incineroar: 99 teams
    assert list(data["matchup"]) == ["species_a_id", "species_b_id", "battles", "win_rate_vs_expected"]
    assert sorted(zip(*data["matchup"].values())) == [(727, 892, 200, 0.05), (892, 727, 200, -0.05)]   # vs Calyrex: 99
    _, top = _recommendation(*exported_pairs, "1500_plus")
    assert list(zip(*top["lift"].values())) == [(727, 892, 100, 3.33333)]              # band kept separate


def test_the_exported_dataset_scores_like_the_scorer_on_the_full_tables(exported_pairs, tmp_path):
    from python.recommendation import recommend_facade
    from python.recommendation.scorer import ComponentTables, recommend
    out, manifest = exported_pairs
    agg = tmp_path / "agg"
    u = pd.read_parquet(agg / "pokemon_usage_stats.parquet")
    tables = ComponentTables(u, pd.read_parquet(agg / "pokemon_partner_stats.parquet"),
                             pd.read_parquet(agg / "pokemon_matchup_stats.parquet"))
    _, data = _recommendation(out, manifest, "all")
    recommend_facade.load_dataset_json(json.dumps(data))
    for team in ([], [(727, 727)], [(892, None)]):
        got = json.loads(recommend_facade.recommend_json(json.dumps({"regulation": REG, "rating_band": "all",
                                                                     "team": team, "k": None})))["candidates"]
        want = recommend(team, REG, "all", k=None, tables=tables)
        assert [(c["species_id"], c["poke_id"]) for c in got] == [(c.species_id, c.poke_id) for c in want]
        assert [c["score"] for c in got] == pytest.approx([c.score for c in want], abs=1e-4)
        assert [(c["matchup"]["coverage"], c["matchup"]["missing"]) for c in got] ==                [(pytest.approx(c.matchup.coverage), c.matchup.missing) for c in want]


def _relabel(agg, regulation):
    """Every aggregate table of _write / _write_pairs moved to another regulation id."""
    for t in ("pokemon_usage_stats", "pokemon_partner_stats", "pokemon_matchup_stats"):
        pd.read_parquet(agg / f"{t}.parquet").assign(regulation=regulation).to_parquet(agg / f"{t}.parquet", index=False)
    totals = pd.read_csv(agg / "regulation_totals.csv").assign(regulation=regulation)
    totals.to_csv(agg / "regulation_totals.csv", index=False)


def test_an_unmapped_regulation_fails_the_export_without_writing(tmp_path):
    agg, out = _write_pairs(_write(tmp_path)), tmp_path / "web"
    _relabel(agg, "gen8vgc2022regz")                                           # no learnset version group
    with pytest.raises(ExportError, match="gen8vgc2022regz.*version group"):
        export(agg, out)
    assert not out.exists()


@pytest.mark.parametrize("table", ["pokemon_partner_stats", "pokemon_matchup_stats"])
def test_a_regulation_without_component_rows_fails_the_export(tmp_path, table):
    agg, out = _write_pairs(_write(tmp_path)), tmp_path / "web"
    pd.read_parquet(agg / f"{table}.parquet").assign(regulation="gen9vgc2023regd").to_parquet(
        agg / f"{table}.parquet", index=False)                                 # stale: built before REG was parsed
    with pytest.raises(ExportError, match=f"{table}.*{REG}"):
        export(agg, out)
    assert not out.exists()


def test_one_missing_component_table_fails_and_both_missing_give_an_empty_dataset(tmp_path):
    agg = _write_pairs(_write(tmp_path))
    (agg / "pokemon_matchup_stats.parquet").unlink()
    with pytest.raises(ExportError, match="pokemon_matchup_stats"):
        export(agg, tmp_path / "web")
    (agg / "pokemon_partner_stats.parquet").unlink()
    out = tmp_path / "web2"
    stale = out / "recommendation" / f"{REG}__all.json"
    stale.parent.mkdir(parents=True)
    stale.write_text("{}", encoding="utf-8")
    assert export(agg, out)["datasets"]["recommendation"] == []
    assert not stale.exists()


# ---- Common set info (#58): Tera types, abilities, top 8 moves with n, per candidate species --------------------------

SET_COLS = ["regulation", "rating_band", "species_id", "species", "kind", "name", "n", "sent_out", "share"]


def _write_sets(agg):
    """Synthetic pokemon_set_stats as written by set_stats (species level, 'all' rows given)."""
    rows = [  # band, species_id, species, kind, name, n, sent_out
        ("all", 727, "Incineroar", "ability", "Intimidate", 380, 400),
        ("all", 727, "Incineroar", "ability", "Blaze", 99, 400),                   # n < 100: hidden
        *[("all", 727, "Incineroar", "move", f"Move {i}", 390 - 10 * i, 400) for i in range(9)],   # 9 moves >= 100
        ("all", 727, "Incineroar", "move", "Rare Move", 99, 400),
        ("all", 892, "Urshifu", "move", "Close Combat", 200, 250),
        ("all", 1, "Rare", "move", "Tackle", 120, 150),                            # not a candidate: not exported
        ("1500_plus", 727, "Incineroar", "move", "Fake Out", 110, 120),
    ]
    df = pd.DataFrame(rows, columns=["rating_band", "species_id", "species", "kind", "name", "n", "sent_out"])
    df = df.assign(regulation=REG, share=df["n"] / df["sent_out"])[SET_COLS]
    df.to_parquet(agg / "pokemon_set_stats.parquet", index=False)
    return agg


@pytest.fixture
def exported_sets(tmp_path):
    out = tmp_path / "web"
    manifest = export(_write_sets(_write_tera(_write_pairs(_write(tmp_path)))), out, batch_size=2)
    return out, manifest


def test_set_info_lists_tera_types_abilities_and_top_8_moves_with_n_at_least_100(exported_sets):
    _, data = _recommendation(*exported_sets, "all")
    inc = data["sets"]["727"]
    assert list(inc) == ["sent_out", "tera_events", "tera_types", "abilities", "moves"]
    assert (inc["sent_out"], inc["tera_events"]) == (400, 150)
    assert inc["tera_types"] == [{"name": "Ghost", "n": 120, "share": 0.8}]          # Grass: 30 Tera events, hidden
    assert inc["abilities"] == [{"name": "Intimidate", "n": 380, "share": 0.95}]     # Blaze: 99, hidden
    assert [(m["name"], m["n"]) for m in inc["moves"]] == [(f"Move {i}", 390 - 10 * i) for i in range(8)]
    assert inc["moves"][0]["share"] == 0.975


def test_set_info_covers_candidate_species_only_and_keeps_bands_apart(exported_sets):
    _, data = _recommendation(*exported_sets, "all")
    assert sorted(data["sets"]) == ["727", "892"]              # Rare: not a candidate; Calyrex, Arceus: no set data
    assert data["sets"]["892"] == {"sent_out": 250, "tera_events": 60, "tera_types": [], "abilities": [],
                                   "moves": [{"name": "Close Combat", "n": 200, "share": 0.8}]}
    _, top = _recommendation(*exported_sets, "1500_plus")
    assert top["sets"]["727"]["moves"] == [{"name": "Fake Out", "n": 110, "share": 0.91667}]
    assert top["sets"]["727"]["tera_types"] == [{"name": "Ghost", "n": 100, "share": 1.0}]


def test_without_set_and_tera_tables_the_set_info_is_empty(exported_pairs):
    _, data = _recommendation(*exported_pairs, "all")
    assert data["sets"] == {}


def test_a_forbidden_column_in_the_set_table_makes_the_export_fail(tmp_path):
    agg = _write_sets(_write_pairs(_write(tmp_path)))
    pd.read_parquet(agg / "pokemon_set_stats.parquet").assign(username="x").to_parquet(
        agg / "pokemon_set_stats.parquet", index=False)
    with pytest.raises(ExportError, match="forbidden"):
        export(agg, tmp_path / "web")


def test_set_info_keeps_illusion_species():
    """Zorua / Zoroark have set info since the parser re-attributes the disguised stint (#84)."""
    from python.analytics.export_web import set_info
    summary = pd.DataFrame([(REG, "all", 571, 300, 200), (REG, "all", 727, 400, 150)],
                           columns=["regulation", "rating_band", "species_id", "sent_out", "tera_events"])
    types = pd.DataFrame([(REG, "all", 571, "Normal", 150), (REG, "all", 727, "Ghost", 120)],
                         columns=["regulation", "rating_band", "species_id", "tera_type", "events"])
    assert sorted(set_info(None, (summary, types), REG, "all", [571, 727])) == ["571", "727"]


def test_set_info_gives_items_only_when_asked():
    """#119: pokemon_set_stats item rows reach the duo type matchup (items=True), not the web export (#124)."""
    from python.analytics.export_web import set_info
    sets = pd.DataFrame([(REG, "all", 727, "move", "Fake Out", 300, 400), (REG, "all", 727, "item", "Sitrus Berry", 200, 400),
                         (REG, "all", 727, "item", "Safety Goggles", 120, 400)],
                        columns=["regulation", "rating_band", "species_id", "kind", "name", "n", "sent_out"])
    web = set_info(sets, None, REG, "all", [727])["727"]
    assert "items" not in web and web["moves"] == [{"name": "Fake Out", "n": 300, "share": 0.75}]
    duo = set_info(sets, None, REG, "all", [727], items=True)["727"]
    assert duo["items"] == [{"name": "Sitrus Berry", "n": 200, "share": 0.5}, {"name": "Safety Goggles", "n": 120, "share": 0.3}]


def test_an_export_keeps_the_smogon_usage_files_and_lists_them(tmp_path):      # #204: written by refresh, not by the export
    out, path = tmp_path / "web", tmp_path / "web" / "smogon_usage" / f"{REG}__2026-11.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"regulation": REG, "label": "Reg G 2024", "month": "2026-11", "rows": [{}]}), encoding="utf-8")
    manifest = export(_write(tmp_path), out)
    assert manifest["datasets"]["smogon_usage"] == [{"regulation": REG, "label": "Reg G 2024", "month": "2026-11",
                                                     "path": f"smogon_usage/{REG}__2026-11.json", "rows": 1,
                                                     "bytes": path.stat().st_size}]
