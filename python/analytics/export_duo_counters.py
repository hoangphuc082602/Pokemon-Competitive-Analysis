"""Export the duo counter dataset for the web app (#69 step 4c, ADR-013): pre-computed, the page only displays.

    python -m python.analytics.export_duo_counters --agg data/aggregates --out web/public/data

Run after export_web and calc_master (the type term reads calc_master.json; without it every type value is null).
Writes
    duo_counters/<regulation>__<band>.json  the top-20 opposing on-field duos of the regulation x band (duo_battles
                                            >= 100, most frequent first) and, per duo, its counters ranked by
                                            python.recommendation.duo_scorer with the frozen weights of
                                            duo_weights.json (placeholders without the file):
                                              counters   every form with a Showdown row in the band chain (chosen band ->
                                                         1400_plus for a high band -> all, never summed), best first,
                                                         with the band used, n, win rate, log5 expectation and deviation;
                                                         pool = the form is a candidate (usage n >= 100 in the band); the
                                                         others are listed for the team page (a saved member is a
                                                         candidate too) and never shown in the top list
                                              type_only  the best pool forms without Showdown data, by type value alone,
                                                         enough to fill the top TOP_K (flagged on the page, never 0),
                                                         with the form's Tera type (its species' most used, all
                                                         players, tera_n events; or the one the game fixes, tera_n
                                                         null) and the type value with it (#104; null without one:
                                                         shown, never ranked)
    duo_counters/index.json                 the files, weights version and the evaluation verdict
Inputs: duo_matchup_stats.parquet (duo_stats --matchups, every battle; ~30k rows, read whole), pokemon_usage_stats
(candidates, read in batches), pokemon_set_stats and pokemon_tera_summary / pokemon_tera_types (common sets
and Tera types for the type term, band 'all').
Business rules: rows with n < 100 are not in duo_matchup_stats (BR-10); bands are never summed (BR-08); forms are
never merged (BR-05). An association from observed battles plus a mechanics heuristic: not proof of a counter. The
evaluation on the test split (documents/duo_counter_evaluation.md) loses to popularity and the hybrid, so the page
labels it as information, not a validated recommendation.
"""
from __future__ import annotations

import argparse
import json
from collections.abc import Mapping, Sequence
from pathlib import Path

import pandas as pd

from python.analytics.export_web import (NO_FORM, ExportError, _band_key, _label, _usage_batches, _write_json,
                                         check_columns)
from python.recommendation.duo_evaluation import (WEIGHTS_FILE, TypeValues, candidates_of, common_sets, duo_rows,
                                                  load_duo_weights, top_duos)
from python.recommendation.duo_scorer import WEIGHTS, rank_counters
from python.recommendation.team_gaps import Mechanics

TOP_K = 5
DATASET = "duo_counters"
MATCHUP_IN = ["regulation", "rating_band", "species", "form", "species_id", "poke_id", "duo_a", "duo_a_form", "duo_a_id",
              "duo_a_poke_id", "duo_b", "duo_b_form", "duo_b_id", "duo_b_poke_id", "battles", "win_rate",
              "expected_win_rate", "win_rate_vs_expected", "duo_battles"]
FILE_COLUMNS = ["regulation", "rating_band", "min_n", "top_k", "weights", "weights_version", "species", "duos"]
DUO_COLUMNS = ["a", "b", "duo_battles", "counters", "type_only"]
FORM_COLUMNS = ["species_id", "poke_id", "label"]
COUNTER_COLUMNS = FORM_COLUMNS + ["pool", "band", "n", "win_rate", "expected_win_rate", "win_rate_vs_expected", "score",
                                  "type_value"]
TYPE_ONLY_COLUMNS = FORM_COLUMNS + ["type_value", "tera_type", "tera_n", "type_value_tera"]
VERDICT = ("Evaluated on held-out weeks (Hit@5 / MRR, documents/duo_counter_evaluation.md): below the popularity and "
           "hybrid baselines in every regulation. Information, not a validated recommendation.")
MIN_N = 100


def _member(sid, pid) -> tuple:
    return int(sid), (None if pd.isna(pid) or int(pid) == NO_FORM else int(pid))


def _name(species: str, pid, form) -> str:
    if pid is None:
        return f"{species} (form unknown)"
    return _label(str(species), int(pid), "" if form is None or pd.isna(form) else str(form), "listed")


def read_matchups(agg: Path) -> pd.DataFrame | None:
    path = Path(agg) / "duo_matchup_stats.parquet"
    if not path.exists():
        return None
    t = pd.read_parquet(path, columns=MATCHUP_IN)          # small aggregate (one row per form x duo x band, n >= 100)
    check_columns(t.columns, path.name)
    if (t["battles"] < MIN_N).any():
        raise ExportError(f"{path.name} has rows with n < {MIN_N}: rebuild it with duo_stats --matchups")
    return t.astype({"regulation": str, "rating_band": str})


def usage_pool(agg: Path, batch_size: int = 500_000) -> tuple[dict, dict, dict]:
    """(regulation, band) -> candidate forms (usage n >= 100, most used first), member -> label, species -> id."""
    parts, labels, species = [], {}, {}
    for df in _usage_batches(Path(agg), batch_size):
        parts.append(df.groupby(["regulation", "rating_band", "species_id", "poke_id"], as_index=False)["appearances"].sum())
        for sp, sid, pid, form in zip(df["species"], df["species_id"], df["poke_id"], df["form"]):
            m = _member(sid, pid)
            labels.setdefault(m, _name(sp, m[1], form))
            species.setdefault(str(sp), m[0])
    if not parts:
        raise ExportError("pokemon_usage_stats is empty")
    u = pd.concat(parts, ignore_index=True)
    u["poke_id"] = u["poke_id"].astype("Int64").mask(u["poke_id"] == NO_FORM)
    return candidates_of(u, MIN_N), labels, species


def matchup_labels(t: pd.DataFrame) -> tuple[dict, dict]:
    """member -> label and species name -> species_id of every form in the matchup table (candidates and duo members)."""
    labels, species = {}, {}
    for p in ("", "duo_a", "duo_b"):
        sp, form = (p or "species"), (f"{p}_form" if p else "form")
        sid, pid = (f"{p}_id" if p else "species_id"), (f"{p}_poke_id" if p else "poke_id")
        for s, f, i, k in zip(t[sp], t[form], t[sid], t[pid]):
            m = _member(i, k)
            labels.setdefault(m, _name(s, m[1], f))
            species.setdefault(str(s), int(i))
    return labels, species


def duo_payload(band: str, duo: tuple, duo_battles: int, rows: Mapping, detail: Mapping,
                pool: Sequence, types: Mapping, weights: Mapping, labels: Mapping, k: int = TOP_K,
                teras: Mapping | None = None) -> dict:
    """One duo of a file. rows: band -> member -> (battles, deviation) of this duo (duo_rows); detail: (band, member)
    -> (win_rate, expected_win_rate); pool: the band's candidates in usage order; types: member -> type value; teras:
    member -> (Tera type, type value with the candidate Terastallized, Tera events n or None when the game fixes the
    type) (#104, shown beside the base value, never ranked)."""
    teras = teras or {}
    in_pool = set(pool)
    extra = sorted({m for b in rows.values() for m in b} - in_pool, key=lambda m: (m[0], m[1] is None, m[1] or 0))
    form = lambda m: {"species_id": m[0], "poke_id": m[1], "label": labels.get(m, f"#{m[0]}")}
    rnd = lambda v: None if v is None else round(float(v), 5)
    counters, type_only = [], []
    for c in rank_counters(list(pool) + extra, rows, types, band, weights):
        if c.showdown is not None:
            wr, exp = detail[(c.showdown.band, c.member)]
            counters.append({**form(c.member), "pool": c.member in in_pool, "band": c.showdown.band,
                             "n": c.showdown.battles, "win_rate": rnd(wr), "expected_win_rate": rnd(exp),
                             "win_rate_vs_expected": rnd(c.showdown.deviation), "score": rnd(c.score),
                             "type_value": rnd(c.type_value)})
        elif c.member in in_pool and len(type_only) < max(0, k - sum(x["pool"] for x in counters)):
            tera_type, tera_value, tera_n = teras.get(c.member, (None, None, None))
            type_only.append({**form(c.member), "type_value": rnd(c.type_value), "tera_type": tera_type,
                              "tera_n": tera_n, "type_value_tera": rnd(tera_value)})
    out = {"a": form(duo[0]), "b": form(duo[1]), "duo_battles": int(duo_battles), "counters": counters,
           "type_only": type_only}
    if list(out) != DUO_COLUMNS or any(list(r) != COUNTER_COLUMNS for r in counters) or \
            any(list(r) != TYPE_ONLY_COLUMNS for r in type_only):
        raise ExportError("duo counter keys are not the allow-list")
    return out


def _weights(path: Path | None) -> tuple[dict, str]:
    if path is not None and Path(path).exists():
        rec = load_duo_weights(path)
        return dict(rec["weights"]), str(rec["version"])
    return dict(WEIGHTS), "placeholder"


def export(agg: Path, out: Path, calc_master: Path | None, weights_path: Path | None = WEIGHTS_FILE,
           batch_size: int = 500_000) -> dict:
    agg, out = Path(agg), Path(out)
    table = read_matchups(agg)
    if table is None:
        raise ExportError(f"duo_matchup_stats.parquet not found in {agg}: run python.analytics.duo_stats --matchups")
    weights, version = _weights(weights_path)
    pool, labels, species = usage_pool(agg, batch_size)
    mlabels, mspecies = matchup_labels(table)
    labels, species = {**mlabels, **labels}, {**mspecies, **species}
    regs = sorted(table["regulation"].unique())
    if calc_master is not None and Path(calc_master).exists():
        types = TypeValues(Mechanics(json.loads(Path(calc_master).read_text(encoding="utf-8"))), common_sets(agg, regs))
    else:
        print(f"note: no calculator master data ({calc_master}): every type value is null")
        types = None
    rows = duo_rows(table)
    detail: dict = {}                                    # (regulation, a, b) -> (band, member) -> (win rate, expectation)
    for r in table.itertuples(index=False):
        detail.setdefault((r.regulation, _member(r.duo_a_id, r.duo_a_poke_id), _member(r.duo_b_id, r.duo_b_poke_id)),
                          {})[(r.rating_band, _member(r.species_id, r.poke_id))] = (r.win_rate, r.expected_win_rate)
    battles = {(r.regulation, r.rating_band, _member(r.duo_a_id, r.duo_a_poke_id), _member(r.duo_b_id, r.duo_b_poke_id)):
               int(r.duo_battles) for r in table.itertuples(index=False)}
    for old in (out / DATASET).glob("*.json"):           # files of an earlier export would be deployed but unlisted
        old.unlink()
    files = []
    for (reg, band), duos in sorted(top_duos(table).items(), key=lambda kv: (kv[0][0], _band_key(kv[0][1]))):
        cands = pool.get((reg, band), [])
        payload_duos = []
        for duo in duos:
            r = rows.get((reg, *duo), {})
            members = list(cands) + sorted({m for b in r.values() for m in b} - set(cands), key=str)
            tv = {} if types is None else types.of(reg, duo, members)
            tera = {} if types is None else types.tera(reg, duo, cands)
            payload_duos.append(duo_payload(band, duo, battles[(reg, band, *duo)], r, detail.get((reg, *duo), {}),
                                            cands, tv, weights, labels, teras=tera))
        used = {m["species_id"] for d in payload_duos for m in [d["a"], d["b"], *d["counters"], *d["type_only"]]}
        payload = {"regulation": reg, "rating_band": band, "min_n": MIN_N, "top_k": TOP_K, "weights": weights,
                   "weights_version": version, "species": {n: i for n, i in sorted(species.items()) if i in used},
                   "duos": payload_duos}
        if list(payload) != FILE_COLUMNS:
            raise ExportError("duo counter file keys are not the allow-list")
        rel = f"{DATASET}/{reg}__{band}.json"
        files.append({"regulation": reg, "rating_band": band, "path": rel, "duos": len(payload_duos),
                      "bytes": _write_json(out / rel, payload)})
    index = {"weights": weights, "weights_version": version, "verdict": VERDICT, "files": files}
    _write_json(out / DATASET / "index.json", index)
    return index


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--agg", type=Path, default=Path("data/aggregates"))
    ap.add_argument("--out", type=Path, default=Path("web/public/data"))
    ap.add_argument("--calc-master", type=Path, default=Path("web/public/data/calc_master.json"))
    ap.add_argument("--weights", type=Path, default=WEIGHTS_FILE)
    args = ap.parse_args(argv)
    idx = export(args.agg, args.out, args.calc_master, args.weights)
    fs = idx["files"]
    print(f"duo_counters: {len(fs)} files, {sum(f['duos'] for f in fs)} duos, {sum(f['bytes'] for f in fs) / 1024:,.1f} KiB, "
          f"largest {max((f['bytes'] for f in fs), default=0) / 1024:,.1f} KiB; weights {idx['weights_version']} {idx['weights']}")
    short, n_ok = [], True
    for f in fs:
        d = json.loads((args.out / f["path"]).read_text(encoding="utf-8"))["duos"]
        short.append((f["regulation"], f["rating_band"], sum(sum(c["pool"] for c in x["counters"]) < TOP_K for x in d)))
        n_ok &= all(c["n"] >= MIN_N for x in d for c in x["counters"])
    print(f"  checks: every counter n >= {MIN_N}: {n_ok}; duos with < {TOP_K} pool counters with Showdown data "
          "(type-only fill), per file: " + (", ".join(f"{r} {b} {s}" for r, b, s in short if s) or "none"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
