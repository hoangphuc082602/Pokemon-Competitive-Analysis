"""Duo counter export (#69 step 4c): ranked counters per top duo, band chain, pool flag, type-only fill, allow-list."""
import json

import pandas as pd
import pytest

from python.analytics.export_duo_counters import TOP_K, export
from python.analytics.export_web import ExportError

REG = "gen9vgc2025regi"
D, E = (4, 4, "Dd", "dd"), (5, 5, "Ee", "ee")
A, B, C, F, G = (1, 1, "Aa", "aa"), (2, None, "Bb", None), (3, 30, "Cc", "cc-x"), (6, 6, "Ff", "ff"), (7, 7, "Gg", "gg")


def _usage(rows):
    return pd.DataFrame([{"regulation": REG, "rating_band": band, "species_id": m[0], "species": m[2], "poke_id": m[1],
                          "form": m[3], "form_basis": "listed" if m[1] else "unobserved", "appearances": n, "wins": n // 2,
                          "leads": 0} for band, m, n in rows]).astype({"poke_id": "Int64"})


def _matchups(rows):
    out = []
    for band, m, n, dev, duo_n in rows:
        out.append({"regulation": REG, "rating_band": band, "species": m[2], "form": m[3], "species_id": m[0],
                    "poke_id": m[1], "duo_a": D[2], "duo_a_form": D[3], "duo_a_id": D[0], "duo_a_poke_id": D[1],
                    "duo_b": E[2], "duo_b_form": E[3], "duo_b_id": E[0], "duo_b_poke_id": E[1], "battles": n,
                    "win_rate": 0.5 + dev, "expected_win_rate": 0.5, "win_rate_vs_expected": dev, "duo_battles": duo_n})
    return pd.DataFrame(out).astype({"poke_id": "Int64"})


def _write(tmp_path, matchups=None):
    agg = tmp_path / "agg"
    agg.mkdir()
    _usage([("all", A, 900), ("all", B, 500), ("all", C, 300), ("all", D, 1000), ("all", E, 1000), ("all", F, 50), ("all", G, 400),
            ("1500_plus", A, 200), ("1500_plus", C, 150)]).to_parquet(agg / "pokemon_usage_stats.parquet")
    (matchups if matchups is not None else _matchups([
        ("all", A, 300, -0.05, 2000), ("all", C, 200, 0.1, 2000), ("all", F, 150, 0.2, 2000),
        ("1500_plus", A, 120, 0.08, 400), ("1400_plus", C, 110, 0.02, 900)])).to_parquet(agg / "duo_matchup_stats.parquet")
    return agg


def _ids(rows):
    return [(r["species_id"], r["poke_id"]) for r in rows]


def test_counters_follow_the_band_chain_and_the_pool_and_type_only_fills_the_top(tmp_path):
    agg, out = _write(tmp_path), tmp_path / "web"
    (out / "duo_counters").mkdir(parents=True)
    (out / "duo_counters" / "stale.json").write_text("{}")
    idx = export(agg, out, calc_master=None, weights_path=tmp_path / "missing.json")
    assert idx["weights_version"] == "placeholder" and not (out / "duo_counters" / "stale.json").exists()
    assert [(f["rating_band"], f["duos"]) for f in idx["files"]] == [("all", 1), ("1500_plus", 1)]   # never 1400_plus

    every = json.loads((out / "duo_counters" / f"{REG}__all.json").read_text(encoding="utf-8"))
    duo = every["duos"][0]
    assert (duo["a"]["label"], duo["b"]["label"], duo["duo_battles"]) == ("Dd", "Ee", 2000)
    # shrunk = dev x n / (n + 100): F .12 (not a candidate: n 50 < 100), C .0667, A -.0375
    assert _ids(duo["counters"]) == [(6, 6), (3, 30), (1, 1)]
    assert [c["pool"] for c in duo["counters"]] == [False, True, True]
    assert duo["counters"][1]["score"] == pytest.approx(0.1 * 200 / 300, abs=1e-5)
    # 5 - 2 candidates with data: the next 3 candidates by type value (all null here: usage order, so G is left out;
    # mirrors included, as in the evaluator)
    assert _ids(duo["type_only"]) == [(4, 4), (5, 5), (2, None)] and duo["type_only"][2]["label"] == "Bb (form unknown)"
    assert every["top_k"] == TOP_K and set(every["species"]) == {"Aa", "Bb", "Cc", "Dd", "Ee", "Ff"}

    high = json.loads((out / "duo_counters" / f"{REG}__1500_plus.json").read_text(encoding="utf-8"))["duos"][0]
    assert [(c["species_id"], c["band"]) for c in high["counters"]] == [(6, "all"), (1, "1500_plus"), (3, "1400_plus")]
    assert high["type_only"] == []                      # B is not a candidate of 1500_plus


def test_rows_below_100_are_refused(tmp_path):
    agg = _write(tmp_path, _matchups([("all", A, 99, 0.1, 2000)]))
    with pytest.raises(ExportError):
        export(agg, tmp_path / "web", calc_master=None, weights_path=None)


def test_type_only_rows_carry_the_tera_type_and_its_value():
    """#104: ranked by the base type value; the Tera type (most used, species level) and the value with it are shown."""
    from python.analytics.export_duo_counters import TYPE_ONLY_COLUMNS, duo_payload
    from python.recommendation.duo_scorer import WEIGHTS
    pool = [(1, 1), (2, None), (3, 30)]
    duo = duo_payload("all", ((4, 4), (5, 5)), 2000, {}, {}, pool, {(1, 1): 0.25, (2, None): 0.5, (3, 30): -0.5},
                      WEIGHTS, {}, teras={(1, 1): ("grass", -0.25, 400), (3, 30): ("stellar", -0.5, None)})
    t = duo["type_only"]
    assert TYPE_ONLY_COLUMNS[-3:] == ["tera_type", "tera_n", "type_value_tera"] and all(list(r) == TYPE_ONLY_COLUMNS for r in t)
    assert [(r["species_id"], r["type_value"], r["tera_type"], r["tera_n"], r["type_value_tera"]) for r in t] == \
        [(2, 0.5, None, None, None), (1, 0.25, "grass", 400, -0.25), (3, -0.5, "stellar", None, -0.5)]
