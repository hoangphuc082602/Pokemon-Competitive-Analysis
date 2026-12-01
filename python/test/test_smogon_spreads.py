"""#101 (ADR-020): common spreads from Smogon usage statistics. Seams: smogon_spreads.spread_payload (pure) and
smogon_spreads.fetch_chaos (download with an injected opener, cached)."""
import json

import pytest

from python.analytics.smogon_spreads import (ATTRIBUTION, SCOPE, SpreadError, fetch_chaos, invariants, parse_spread,
                                             spread_payload, write_payloads)

REG_G = "gen9vgc2024regg"
MC = "gen9championsvgc2026regmc"


def _chaos(data, battles=1000, cutoff=1760, metagame=REG_G):
    return {"info": {"metagame": metagame, "cutoff": cutoff, "number of battles": battles}, "data": data}


def _mon(raw, spreads):
    return {"Raw count": raw, "Spreads": spreads, "Moves": {}, "Items": {}}


def _one(chaos, fmt=REG_G, month="2025-01", **kw):
    return spread_payload([(fmt, month, chaos)], **kw)


def test_parse_spread_reads_nature_and_six_values():
    assert parse_spread("Timid:4/0/0/252/0/252", "ev") == {
        "nature": "timid", "hp": 4, "atk": 0, "def": 0, "spa": 252, "spd": 0, "spe": 252}


@pytest.mark.parametrize("key, unit", [
    ("Timid:4/0/0/253/0/252", "ev"),          # a stat above 252
    ("Bold:252/0/252/0/252/0", "ev"),         # total above 510
    ("Adamant:2/33/0/0/0/31", "sp"),          # a stat above 32
    ("Adamant:32/32/2/1/0/0", "sp"),          # total above 66
    ("Adamant:2/32/0/0/32", "sp"),            # five values
    ("2/32/0/0/0/32", "sp"),                  # no nature
])
def test_parse_spread_refuses_values_outside_the_unit(key, unit):
    with pytest.raises(SpreadError):
        parse_spread(key, unit)


def test_payload_keeps_top_n_with_shares_renormalised_over_the_species():
    chaos = _chaos({"Flutter Mane": _mon(500, {"Timid:4/0/0/252/0/252": 30.0, "Modest:4/0/0/252/0/252": 15.0,
                                                 "Timid:244/0/132/4/4/124": 5.0})})   # weights sum to 50, not 100
    mon = _one(chaos, top_n=2)["species"]["Flutter Mane"]
    assert [s["nature"] for s in mon["spreads"]] == ["timid", "modest"]
    assert [s["share"] for s in mon["spreads"]] == [0.6, 0.3]
    assert mon["other_share"] == pytest.approx(0.1)
    assert mon["raw_count"] == 500


def test_payload_hides_species_below_the_minimum_raw_count():
    chaos = _chaos({"A": _mon(100, {"Hardy:0/0/0/0/0/0": 1.0}), "B": _mon(99, {"Hardy:0/0/0/0/0/0": 1.0})})
    assert list(_one(chaos)["species"]) == ["A"]


def test_payload_names_its_source_regulation_and_unit():
    chaos = _chaos({"Sneasler": _mon(200, {"Adamant:2/32/0/0/0/32": 5.0})}, metagame=MC)
    p = _one(chaos, fmt=MC, month="2026-10")
    assert p["regulation"] == "gen9championsvgc2026regm-c" and p["unit"] == "sp"
    assert p["formats"] == [MC] and p["cutoff"] == 1760
    assert p["months"] == [{"format": MC, "month": "2026-10", "battles": 1000,
                            "url": "https://www.smogon.com/stats/2026-10/chaos/gen9championsvgc2026regmc-1760.json"}]
    assert p["battles"] == 1000 and p["min_raw_count"] == 100
    assert ATTRIBUTION in p["source"] and "not affiliated" in p["disclaimer"]


def test_months_and_format_ids_of_one_regulation_add_up_as_counts():
    # The second month is larger: adding counts weighs it more; an average of the monthly shares would not.
    may = _chaos({"A": _mon(60, {"Timid:0/0/0/0/0/0": 9.0, "Bold:0/0/0/0/0/0": 1.0})}, battles=10)
    jan = _chaos({"A": _mon(60, {"Bold:0/0/0/0/0/0": 30.0})}, battles=30, metagame="gen9vgc2025regg")
    p = spread_payload([(REG_G, "2025-05", may), ("gen9vgc2025regg", "2025-01", jan)])
    assert p["regulation"] == REG_G
    assert p["formats"] == ["gen9vgc2024regg", "gen9vgc2025regg"]
    assert [m["month"] for m in p["months"]] == ["2025-01", "2025-05"]
    assert p["battles"] == 40
    mon = p["species"]["A"]                                  # Raw count 60 + 60 >= 100: kept only once added up
    assert mon["raw_count"] == 120
    assert [(s["nature"], s["share"]) for s in mon["spreads"]] == [("bold", 0.775), ("timid", 0.225)]


def test_sources_of_different_regulations_or_a_repeated_month_are_refused():
    with pytest.raises(SpreadError, match="different regulations"):
        spread_payload([(REG_G, "2025-01", _chaos({})), (MC, "2026-10", _chaos({}, metagame=MC))])
    with pytest.raises(SpreadError, match="twice"):
        spread_payload([(REG_G, "2025-01", _chaos({})), (REG_G, "2025-01", _chaos({}))])
    with pytest.raises(SpreadError, match="no source"):
        spread_payload([])


def test_payload_refuses_a_file_of_another_format_or_cutoff():
    with pytest.raises(SpreadError, match="cutoff"):
        _one(_chaos({}, cutoff=0))
    with pytest.raises(SpreadError, match="metagame"):
        _one(_chaos({}), fmt=MC, month="2026-10")


def test_payload_refuses_an_unmapped_format():
    with pytest.raises(SpreadError, match="format"):
        _one(_chaos({}, metagame="gen9ou"), fmt="gen9ou", month="2026-10")


def test_ties_keep_a_stable_order():
    chaos = _chaos({"A": _mon(300, {"Modest:0/0/0/0/0/0": 1.0, "Bold:0/0/0/0/0/0": 1.0})})
    assert [s["nature"] for s in _one(chaos)["species"]["A"]["spreads"]] == ["bold", "modest"]


def test_scope_is_m_c_and_every_reg_g_month_without_repeats():
    assert len(set(SCOPE)) == len(SCOPE)
    regulations = {fmt for fmt, _ in SCOPE}
    assert regulations == {MC, "gen9vgc2024regg", "gen9vgc2025regg"}


def test_fetch_downloads_once_then_reads_the_cache(tmp_path):
    calls = []
    body = json.dumps(_chaos({})).encode()

    def opener(url):
        calls.append(url)
        return body

    first = fetch_chaos(REG_G, "2025-01", 1760, tmp_path, opener=opener)
    second = fetch_chaos(REG_G, "2025-01", 1760, tmp_path, opener=opener)
    assert first == second == _chaos({})
    assert calls == ["https://www.smogon.com/stats/2025-01/chaos/gen9vgc2024regg-1760.json"]
    assert (tmp_path / "2025-01" / "gen9vgc2024regg-1760.json").exists()


def test_a_failed_download_leaves_no_cache_file(tmp_path):
    def opener(url):
        raise OSError("network down")

    with pytest.raises(OSError):
        fetch_chaos(REG_G, "2025-01", 1760, tmp_path, opener=opener)
    assert not any(tmp_path.rglob("*.json"))


def test_write_payloads_writes_one_file_per_regulation_and_an_index(tmp_path):
    p = _one(_chaos({"A": _mon(300, {"Modest:0/0/0/0/0/0": 1.0})}))
    write_payloads(tmp_path, [p])
    assert json.loads((tmp_path / "spreads" / "gen9vgc2024regg.json").read_text(encoding="utf-8")) == p
    index = json.loads((tmp_path / "spreads" / "index.json").read_text(encoding="utf-8"))
    assert index["files"] == [{"regulation": REG_G, "file": "spreads/gen9vgc2024regg.json", "formats": [REG_G],
                               "months": ["2025-01"], "cutoff": 1760, "unit": "ev", "battles": 1000, "species": 1}]


def test_index_keeps_the_entries_of_an_earlier_run_and_carries_the_attribution(tmp_path):
    write_payloads(tmp_path, [_one(_chaos({"A": _mon(300, {"Modest:0/0/0/0/0/0": 1.0})}))])
    write_payloads(tmp_path, [_one(_chaos({}, metagame=MC), fmt=MC, month="2026-10")])
    index = json.loads((tmp_path / "spreads" / "index.json").read_text(encoding="utf-8"))
    assert [e["regulation"] for e in index["files"]] == ["gen9championsvgc2026regm-c", "gen9vgc2024regg"]
    assert ATTRIBUTION in index["source"] and "not affiliated" in index["disclaimer"]


def test_invariants_hold_on_a_payload_with_rounded_shares():
    chaos = _chaos({"A": _mon(300, {"Modest:0/0/0/0/0/0": 1.0, "Bold:0/0/0/0/0/0": 1.0, "Calm:0/0/0/0/0/0": 1.0})})
    assert invariants(_one(chaos, top_n=2)) == {"shares_in_0_1": True, "top_plus_other_is_1": True}
