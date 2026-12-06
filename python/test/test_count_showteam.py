"""count_showteam (#98): how many replays carry |showteam|, by tier, on synthetic logs / Parquet."""
import pandas as pd

from python.data_quality.count_showteam import broken_invariants, count, scan_log

OTS = """|player|p1|alice|1|1500
|player|p2|bob|2|1500
|tier|[Gen 9] VGC 2026 Reg I
|poke|p1|Incineroar, L50, M|
|poke|p1|Urshifu-*, L50, M|
|poke|p2|Amoonguss, L50, F|
|poke|p2|Ogerpon-Wellspring, L50, F|
|teampreview|4
|showteam|p1|Incineroar||RockyHelmet|Intimidate|FakeOut|||M|||50|,,,,,Bug]Urshifu-Rapid-Strike||ChoiceBand|UnseenFist|AquaJet|||M|||50|,,,,,Ghost
|showteam|p2|Shroom|Amoonguss|SitrusBerry|Regenerator|Spore|||F|||50|,,,,,Water]Ogerpon-Wellspring|||WaterAbsorb|IvyCudgel|||F|||50|,,,,,Water
|
|start
|switch|p1a: Incineroar|Incineroar, L50, M|100/100
|win|alice
"""

PLAIN = """|player|p1|carol|1|1500
|player|p2|dave|2|1500
|tier|[Gen 9] Doubles OU
|poke|p1|Amoonguss, F|
|poke|p2|Incineroar, M|
|
|start
|win|carol
"""


def test_open_team_sheet_log_counts_sides_members_empty_items_nicknames_and_preview_matches():
    tier, c = scan_log(OTS)
    assert tier == "[Gen 9] VGC 2026 Reg I"
    assert dict(c) == {
        "logs": 1, "with_showteam": 1, "both_sides": 1, "before_start": 1,
        "members": 4, "empty_item": 1, "nicknamed": 1, "unmatched_preview": 0, "malformed": 0,
    }


def test_declared_species_absent_from_the_team_preview_is_counted_unmatched():
    log = OTS.replace("Ogerpon-Wellspring|||WaterAbsorb", "Pelipper||DampRock|Drizzle")
    assert scan_log(log)[1]["unmatched_preview"] == 1


def test_showteam_after_start_is_not_counted_before_start():
    lines = OTS.split("\n")
    sheet = [l for l in lines if l.startswith("|showteam|")]
    rest = [l for l in lines if not l.startswith("|showteam|")]
    i = rest.index("|start") + 1
    log = "\n".join(rest[:i] + sheet + rest[i:])
    c = scan_log(log)[1]
    assert (c["with_showteam"], c["before_start"]) == (1, 0)


def test_log_without_showteam_counts_only_as_a_log():
    assert scan_log(PLAIN) == ("[Gen 9] Doubles OU", {"logs": 1})


def test_count_adds_up_logs_by_tier_over_every_parquet_file(tmp_path):
    pd.DataFrame({"id": ["a", "b"], "log": [OTS, PLAIN]}).to_parquet(tmp_path / "one.parquet")
    pd.DataFrame({"id": ["c"], "log": [OTS]}).to_parquet(tmp_path / "two.parquet")
    out = count(tmp_path)
    assert out["[Gen 9] VGC 2026 Reg I"]["logs"] == 2
    assert out["[Gen 9] VGC 2026 Reg I"]["members"] == 8
    assert dict(out["[Gen 9] Doubles OU"]) == {"logs": 1}


def test_a_truncated_showteam_line_is_counted_malformed_and_the_scan_goes_on():
    log = OTS.replace("|teampreview|4", "|teampreview|4\n|showteam|p1")
    c = scan_log(log)[1]
    assert (c["malformed"], c["with_showteam"], c["members"]) == (1, 1, 4)


def test_invariants_hold_on_counted_logs_and_name_a_sub_count_above_its_population(tmp_path):
    pd.DataFrame({"log": [OTS, PLAIN]}).to_parquet(tmp_path / "one.parquet")
    out = count(tmp_path)
    assert broken_invariants(out) == []
    out["[Gen 9] Doubles OU"]["both_sides"] = 1
    assert broken_invariants(out) == ["[Gen 9] Doubles OU: both_sides 1 > with_showteam 0"]
