"""Export pre-computed aggregates as static JSON for the web app (ADR-013).

    python -m python.analytics.export_web --agg data/aggregates --out web/public/data

Reads pokemon_usage_stats (Parquet, in batches; CSV fallback in chunks) and regulation_totals, writes
    manifest.json                          schema version, snapshot date, regulations (with the dim_regulation label),
                                           bands, row counts, file sizes
    team_usage/<regulation>__<band>.json   form-level team usage of one regulation x rating band
    species_forms.json                     species <-> form mapping of every form in the team usage files, with its
                                           PokéAPI poke_id, typing and six base stats (--master CSVs, joined on poke_id)
    partners/<regulation>__<band>.json     per species: its most frequent team partners with lift (pokemon_partner_stats)
    matchups/<regulation>__<band>.json     per species: team-level matchups furthest below / above the log5 expectation
                                           (pokemon_matchup_stats)
    trend/<regulation>__<band>.json        upload months with player-battles, the `tail` flag and the band's baseline
                                           of that month, and per species its monthly team usage with win_rate_delta
                                           (pokemon_usage_monthly; 'unknown' month left out)
    tera/<regulation>__<band>.json         per species: Tera rate, win rate with / without Tera and each vs the band
                                           baseline, Tera type split (pokemon_tera_summary, pokemon_tera_types)
    (smogon_usage/<regulation>__<month>.json  written by python.analytics.refresh (#204); kept and listed in the manifest)
    recommendation/<regulation>__<band>.json  the component tables and weights of the hybrid scorer (#56,
                                           python.recommendation.scorer, run in the browser through Pyodide): usage
                                           members (form_basis rows of one species_id x poke_id added up, as the
                                           scorer does), the TOP_META species totals (meta opponents, hidden forms
                                           counted, as in the evaluator), lift pairs and matchups against the meta with n >= 100. The export
                                           fails when a regulation has no version group or no component rows.
                                           weights / weights_version: the frozen weights of --weights
                                           (python.recommendation.tuning, #55; 'placeholder' without the file),
                                           also in the manifest (recommendation_weights).
                                           sets (#58): per candidate species (key = species_id), its common set as
                                           observed usage, never a recommended set: Tera types (pokemon_tera_types,
                                           share of its Tera events), abilities and the TOP_MOVES most used moves
                                           (pokemon_set_stats, share of its sent-out appearances), each item n >= 100.
                                           Species level; {} when neither table was built. No held items (parsed
                                           since #67, not exported here), no EV / IV spreads (not in replays).
Partners, matchups, trend and Tera are species level (all forms together), as built by partner_stats / matchup_stats /
usage_trend / tera_stats; when those tables are absent their datasets are empty. Lift is co-occurrence, not synergy;
matchups are about teams containing the species, not about the species on the field. Tail months stay in the trend
files, flagged, for the UI to leave out of charts. Win rates with and without Tera are not comparable (survivorship).
Business rules are applied here so the browser only displays (docs/ai-onboarding/03-BUSINESS-RULES):
    population  completed VGC battles, unit = player-battle (inherited from pokemon_usage)
    BR-05       one row per form (poke_id x form_basis of pokemon_usage_stats), never merged: masked families
                never sent out are a '<species> (form unknown)' row, forms missing from the master data a
                species-level 'species_only' row; BR-06: 'observed' rows count only teams where the form was revealed
    BR-08       every band is its own file; 'all' comes from the 'all' rows of the input, never from a sum of bands
    BR-09       win_rate_delta = win rate - the band's own baseline (all species of that regulation x band, before the n filter);
                trend: the baseline of that regulation x month x band (usage_trend); Tera: the team usage baseline of the band
    BR-11       manifest regulations carry unrated_share: player-battles without a rating (in 'all', in no rating band)
    BR-10       rows (forms) with n < 100 player-battles are dropped; partner pairs with n < 100 teams and matchups
                with n < 100 battles likewise; trend points with n < 100 teams; Tera rows with < 100 sent-out
                appearances, a win rate with / without Tera on < 100 games (null), the type split on < 100 Tera events
Output columns are an allow-list; usernames, replay / battle ids and player-level columns are refused (ExportError).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from collections.abc import Callable
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

from python.analytics.dim_tables import parse_regulation
from python.analytics.pokemon_usage import wilson
from python.analytics.regulation_sources import UnmappedRegulationError, version_group
from python.analytics.smogon_usage import manifest_entries
from python.recommendation import scorer
from python.recommendation.tuning import PLACEHOLDER, WEIGHTS_FILE, load_weights

SCHEMA_VERSION = 9              # v9: smogon_usage dataset (#204, ADR-026); v8: common set info in the recommendation dataset (#58); v7: recommendation dataset (#56); v6: species_forms with poke_id, typing and base stats (#25); v5: baselines for trend + Tera, unrated share (BR-11); v4: trend + tera datasets (#14); v3: partners + matchups (#13); v2: one row per form (#24)
MIN_N = 100
KEYS = ["regulation", "rating_band", "species_id", "species", "poke_id", "form", "form_basis"]
NO_FORM = -1                     # poke_id of unobserved / species_only rows while grouping (NULL in the output)
COUNTS = ["appearances", "wins", "leads"]
ROW_COLUMNS = ["species_id", "species", "poke_id", "form", "form_basis", "label", "n", "usage_share", "win_rate", "win_ci_low", "win_ci_high",
               "win_rate_delta", "lead_rate"]
FILE_COLUMNS = ["regulation", "rating_band", "player_battles", "baseline_win_rate", "min_n", "rows"]
PAIR_KEYS = ["regulation", "rating_band", "species_a", "species_b", "species_a_id", "species_b_id"]
PARTNER_IN = PAIR_KEYS + ["teams_both", "share_of_a", "share_of_b", "lift", "win_rate", "win_ci_low", "win_ci_high",
                          "win_rate_delta"]
MATCHUP_IN = PAIR_KEYS + ["battles", "win_rate", "win_ci_low", "win_ci_high", "win_rate_delta", "expected_win_rate",
                          "win_rate_vs_expected", "z_vs_expected"]
PARTNER_COLUMNS = ["species_id", "species", "n", "share", "lift", "win_rate", "win_ci_low", "win_ci_high", "win_rate_delta"]
OPPONENT_COLUMNS = ["species_id", "species", "n", "win_rate", "win_ci_low", "win_ci_high", "win_rate_delta",
                    "expected_win_rate", "win_rate_vs_expected", "z_vs_expected"]
PAIR_FILE_COLUMNS = ["regulation", "rating_band", "min_n", "rows"]
MONTHLY_IN = ["regulation", "month", "rating_band", "species", "species_id", "appearances", "player_battles", "tail",
              "usage_share", "win_rate", "win_ci_low", "win_ci_high", "baseline_win_rate", "win_rate_delta"]
POINT_COLUMNS = ["month", "n", "usage_share", "win_rate", "win_ci_low", "win_ci_high", "win_rate_delta"]
MONTH_COLUMNS = ["month", "player_battles", "tail", "baseline_win_rate"]
TREND_FILE_COLUMNS = ["regulation", "rating_band", "min_n", "months", "rows"]
TERA_IN = ["regulation", "rating_band", "species", "species_id", "sent_out", "tera_events", "tera_rate",
           "tera_rate_ci_low", "tera_rate_ci_high", "win_rate_tera", "win_rate_no_tera"]
TERA_TYPES_IN = ["regulation", "rating_band", "species_id", "tera_type", "events", "type_share"]
TERA_COLUMNS = ["species_id", "species", "n", "tera_events", "tera_rate", "tera_rate_ci_low", "tera_rate_ci_high",
                "win_rate_tera", "win_rate_no_tera", "win_rate_tera_delta", "win_rate_no_tera_delta", "types"]
TERA_FILE_COLUMNS = ["regulation", "rating_band", "min_n", "baseline_win_rate", "rows"]
TERA_TYPE_COLUMNS = ["tera_type", "events", "type_share"]
STAT_COLUMNS = ["hp", "atk", "def", "spatk", "spdef", "spe"]
FORM_COLUMNS = ["species", "form", "poke_id", "type_1", "type_2", *STAT_COLUMNS]
MASTER_FILES = ("stats_raw.csv", "pokemon_type_raw.csv", "data_type.csv")   # crawl_data: pokemon_stats, data_pokemon, data_type
TOP_PARTNERS = 12              # most frequent partners kept per species
TOP_OPPONENTS = 8               # matchups kept per species at each end of z_vs_expected
FORBIDDEN = re.compile(r"user|replay|battle_id|player_side|^side$|^p[12]_|rating_before|nickname|pokemon_name", re.I)
REC_COMPONENTS = {"pokemon_partner_stats": ("teams_both", "lift"),
                  "pokemon_matchup_stats": ("battles", "win_rate_vs_expected")}
# Components the web façade scores (recommend_facade has no mechanics yet, so the gaps weight of #54 is not exported).
WEB_COMPONENTS = ("usage", "lift", "matchup")
REC_FILE_COLUMNS = ["regulation", "rating_band", "version_group", "player_battles", "min_n", "top_meta", "weights",
                    "weights_version", "species", "usage", "meta", "lift", "matchup", "sets"]
SET_IN = ["regulation", "rating_band", "species_id", "kind", "name", "n", "sent_out"]
SET_COLUMNS = ["sent_out", "tera_events", "tera_types", "abilities", "moves"]
SET_ITEM_COLUMNS = ["name", "n", "share"]
SET_LISTS = SET_COLUMNS[2:]     # the item lists of a set: tera_types, abilities, moves
TOP_MOVES = 8                   # moves kept per species in the set info
REC_KEYS = ["regulation", "rating_band", "species_id", "species", "poke_id"]
BAND_ORDER = ["all", "below_1200", "1200_1399", "1400_1499", "1500_plus", "unknown"]


class ExportError(RuntimeError):
    """The export refused to write (forbidden column, missing input)."""


def check_columns(columns, where: str) -> None:
    bad = [c for c in columns if FORBIDDEN.search(str(c))]
    if bad:
        raise ExportError(f"forbidden column(s) {bad} in {where}: personal / battle-level data is never exported")


def _usage_batches(agg: Path, batch_size: int):
    """Form-level partial sums of pokemon_usage_stats, one DataFrame per batch."""
    pq_path, csv_path = agg / "pokemon_usage_stats.parquet", agg / "pokemon_usage_stats.csv"
    if pq_path.exists():
        pf = pq.ParquetFile(pq_path)
        check_columns(pf.schema_arrow.names, pq_path.name)
        batches = (b.to_pandas() for b in pf.iter_batches(columns=KEYS + COUNTS, batch_size=batch_size))
    elif csv_path.exists():
        check_columns(pd.read_csv(csv_path, nrows=0).columns, csv_path.name)
        batches = pd.read_csv(csv_path, usecols=KEYS + COUNTS, chunksize=batch_size)
    else:
        raise ExportError(f"pokemon_usage_stats.parquet/.csv not found in {agg}")
    for df in batches:
        df = df.assign(regulation=df["regulation"].astype(str), rating_band=df["rating_band"].astype(str),
                       species=df["species"].astype(str), species_id=df["species_id"].astype("int64"),
                       poke_id=pd.to_numeric(df["poke_id"], errors="coerce").fillna(NO_FORM).astype("int64"),
                       form=df["form"].where(df["form"].notna(), "").astype(str),
                       form_basis=df["form_basis"].astype(str))
        yield df.groupby(KEYS, as_index=False)[COUNTS].sum()


def _totals(agg: Path) -> pd.DataFrame:
    totals = pd.read_csv(agg / "regulation_totals.csv")
    check_columns(totals.columns, "regulation_totals.csv")
    return totals.assign(regulation=totals["regulation"].astype(str), rating_band=totals["rating_band"].astype(str))


def team_usage(agg: Path, batch_size: int = 500_000) -> pd.DataFrame:
    """Form-level team usage per regulation x band with band baseline, delta and Wilson interval (n < 100 dropped)."""
    totals = _totals(agg)
    parts = list(_usage_batches(agg, batch_size))
    if not parts:
        raise ExportError("pokemon_usage_stats is empty")
    g = pd.concat(parts, ignore_index=True).groupby(KEYS, as_index=False)[COUNTS].sum()
    base = g.groupby(["regulation", "rating_band"])[["wins", "appearances"]].transform("sum")
    g["baseline_win_rate"] = base["wins"] / base["appearances"]          # BR-09: before the n filter
    g = g.merge(totals[["regulation", "rating_band", "player_battles"]], on=["regulation", "rating_band"], how="left")
    if g["player_battles"].isna().any():
        missing = g.loc[g["player_battles"].isna(), ["regulation", "rating_band"]].drop_duplicates().values.tolist()
        raise ExportError(f"regulation_totals has no row for {missing}")
    g = g[g["appearances"] >= MIN_N].copy()                               # BR-10
    g["n"] = g["appearances"].astype("int64")
    g["usage_share"] = g["appearances"] / g["player_battles"]
    g["win_rate"] = g["wins"] / g["appearances"]
    g["win_rate_delta"] = g["win_rate"] - g["baseline_win_rate"]
    g["win_ci_low"], g["win_ci_high"] = wilson(g["wins"], g["appearances"])
    g["lead_rate"] = g["leads"] / g["appearances"]
    g["label"] = [_label(*v) for v in g[["species", "poke_id", "form", "form_basis"]].itertuples(index=False)]
    dup = g[g.duplicated(["regulation", "rating_band", "label"], keep=False)]
    if len(dup):
        raise ExportError(f"rows share a label: {dup[['regulation', 'rating_band', 'label']].values.tolist()[:5]}")
    return g.sort_values(["regulation", "rating_band", "n", "label"], ascending=[True, True, False, True]).reset_index(drop=True)


def _batches(agg: Path, table: str, columns: list[str], batch_size: int):
    """Batches of the given columns of an aggregate table (Parquet, else CSV in chunks); None if the table was not built.
    Raises ExportError on a forbidden column or when a requested column is missing."""
    pq_path, csv_path = agg / f"{table}.parquet", agg / f"{table}.csv"
    if pq_path.exists():
        names = pq.ParquetFile(pq_path).schema_arrow.names
    elif csv_path.exists():
        names = list(pd.read_csv(csv_path, nrows=0).columns)
    else:
        return None
    path = pq_path if pq_path.exists() else csv_path
    check_columns(names, path.name)
    missing = [c for c in columns if c not in names]
    if missing:
        raise ExportError(f"{path.name} has no column(s) {missing}")
    if path is pq_path:
        return (b.to_pandas() for b in pq.ParquetFile(pq_path).iter_batches(columns=columns, batch_size=batch_size))
    return pd.read_csv(csv_path, usecols=columns, chunksize=batch_size)


def _pair_rows(agg: Path, table: str, columns: list[str], n_col: str, batch_size: int) -> pd.DataFrame | None:
    """Rows of an aggregate pair table with n >= MIN_N (BR-10), read in batches; None if the table was not built."""
    batches = _batches(agg, table, columns, batch_size)
    if batches is None:
        return None
    parts = [df[pd.to_numeric(df[n_col]) >= MIN_N] for df in batches]
    df = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=columns)
    df = df[columns].astype({c: str for c in ["regulation", "rating_band", "species_a", "species_b"]})
    return df.astype({"species_a_id": "int64", "species_b_id": "int64", n_col: "int64"})


def _owner_frame(t: pd.DataFrame, owner: str, other: str, extra: dict[str, str]) -> pd.DataFrame:
    """Rows of a pair table seen from `owner`: owner_id / owner, then the other species as species_id / species."""
    cols = {"regulation": t["regulation"], "rating_band": t["rating_band"],
            "owner_id": t[f"species_{owner}_id"], "owner": t[f"species_{owner}"],
            "species_id": t[f"species_{other}_id"], "species": t[f"species_{other}"]}
    return pd.DataFrame({**cols, **{new: t[old] for new, old in extra.items()}})


def partner_lists(agg: Path, batch_size: int = 500_000) -> pd.DataFrame | None:
    """Each species' TOP_PARTNERS most frequent partners (n = teams with both, n >= 100) per regulation x band.
    A pair A-B is listed under A with share P(B | A) and under B with share P(A | B); lift and win rate are shared."""
    t = _pair_rows(agg, "pokemon_partner_stats", PARTNER_IN, "teams_both", batch_size)
    if t is None:
        return None
    same = {c: c for c in ["lift", "win_rate", "win_ci_low", "win_ci_high", "win_rate_delta"]}
    d = pd.concat([_owner_frame(t, "a", "b", {"n": "teams_both", "share": "share_of_a", **same}),
                   _owner_frame(t, "b", "a", {"n": "teams_both", "share": "share_of_b", **same})], ignore_index=True)
    d = d.sort_values(["regulation", "rating_band", "owner", "n", "species"], ascending=[True, True, True, False, True])
    return d.groupby(["regulation", "rating_band", "owner_id"], sort=False).head(TOP_PARTNERS).reset_index(drop=True)


def matchup_lists(agg: Path, batch_size: int = 500_000) -> pd.DataFrame | None:
    """Each species' team-level matchups (n = battles, n >= 100) per regulation x band: the TOP_OPPONENTS lowest and
    TOP_OPPONENTS highest z_vs_expected (win rate against the log5 expectation), lowest first."""
    t = _pair_rows(agg, "pokemon_matchup_stats", MATCHUP_IN, "battles", batch_size)
    if t is None:
        return None
    d = _owner_frame(t, "a", "b", {"n": "battles", **{c: c for c in OPPONENT_COLUMNS[3:]}})
    d = d.sort_values(["regulation", "rating_band", "owner", "z_vs_expected", "species"])
    g = d.groupby(["regulation", "rating_band", "owner_id"], sort=False)
    keep = pd.concat([g.head(TOP_OPPONENTS), g.tail(TOP_OPPONENTS)])
    return d.loc[d.index.isin(keep.index)].reset_index(drop=True)


def trend_series(agg: Path, batch_size: int = 500_000) -> tuple[pd.DataFrame, pd.DataFrame] | None:
    """Monthly team usage (pokemon_usage_monthly) per regulation x band: (months, points). months lists every upload
    month with its player-battles and `tail` flag (before the n filter); points are species-months with n >= MIN_N
    teams (BR-10). The 'unknown' month (no upload time) is not a month and is left out. None if the table was not built."""
    try:
        batches = _batches(agg, "pokemon_usage_monthly", MONTHLY_IN, batch_size)
    except ExportError as e:
        if "has no column" in str(e):   # built before rating bands / monthly baselines
            raise ExportError(f"{e}: pokemon_usage_monthly is out of date, rerun python -m python.analytics.usage_trend")
        raise
    if batches is None:
        return None
    month_parts, point_parts = [], []
    for df in batches:
        df = df[df["month"].astype(str) != "unknown"].astype({"regulation": str, "month": str, "rating_band": str,
                                                               "species": str})
        month_parts.append(df[["regulation", "rating_band", "month", "player_battles", "tail", "baseline_win_rate"]]
                           .drop_duplicates(["regulation", "rating_band", "month"]))
        point_parts.append(df[pd.to_numeric(df["appearances"]) >= MIN_N])
    if not month_parts:                                   # table built but empty
        return None
    months = pd.concat(month_parts, ignore_index=True).drop_duplicates(["regulation", "rating_band", "month"])
    months = months.astype({"player_battles": "int64", "baseline_win_rate": float})
    months = months.assign(tail=months["tail"].astype(str).str.lower() == "true")
    points = pd.concat(point_parts, ignore_index=True).rename(columns={"appearances": "n"})
    points = points.astype({"species_id": "int64", "n": "int64"})
    return (months.sort_values(["regulation", "rating_band", "month"]).reset_index(drop=True),
            points.sort_values(["regulation", "rating_band", "species", "month"]).reset_index(drop=True))


def _write_trend_files(out: Path, trend: tuple[pd.DataFrame, pd.DataFrame] | None) -> list[dict]:
    files = []
    if trend is None:
        return files
    months, points = trend
    floats = POINT_COLUMNS[2:]
    for (reg, band), m in months.groupby(["regulation", "rating_band"], sort=False):
        p = points[(points["regulation"] == reg) & (points["rating_band"] == band)].copy()
        check_columns(p.columns, "trend rows")
        p[floats] = p[floats].astype(float).round(5)
        rows = [{"species_id": int(sid), "species": str(sp),
                 "points": [{"month": str(r.month), "n": int(r.n), **{c: float(getattr(r, c)) for c in floats}}
                            for r in g[POINT_COLUMNS].itertuples(index=False)]}
                for (sid, sp), g in p.groupby(["species_id", "species"], sort=False)]
        rows.sort(key=lambda r: (r["species"], r["species_id"]))
        payload = {"regulation": reg, "rating_band": band, "min_n": MIN_N,
                   "months": [{"month": str(r.month), "player_battles": int(r.player_battles), "tail": bool(r.tail),
                               "baseline_win_rate": round(float(r.baseline_win_rate), 5)}
                              for r in m.itertuples(index=False)],
                   "rows": rows}
        if list(payload) != TREND_FILE_COLUMNS or any(list(q) != POINT_COLUMNS for r in rows for q in r["points"]) \
                or any(list(x) != MONTH_COLUMNS for x in payload["months"]):
            raise ExportError("trend file keys are not the allow-list")
        rel = f"trend/{reg}__{band}.json"
        files.append({"regulation": reg, "rating_band": band, "path": rel, "rows": len(rows),
                      "bytes": _write_json(out / rel, payload)})
    files.sort(key=lambda f: (f["regulation"], _band_key(f["rating_band"])))
    return files


def tera_tables(agg: Path, batch_size: int = 500_000) -> tuple[pd.DataFrame, pd.DataFrame] | None:
    """(summary, types) of pokemon_tera_summary / pokemon_tera_types per regulation x band. Species rows need n >= MIN_N
    sent-out appearances (the Tera rate's denominator, BR-10); a win rate with / without Tera is NaN when its own number
    of games is below MIN_N, and the type split is kept only for species with >= MIN_N Tera events.
    None if the summary was not built."""
    batches = _batches(agg, "pokemon_tera_summary", TERA_IN, batch_size)
    if batches is None:
        return None
    parts = [df[pd.to_numeric(df["sent_out"]) >= MIN_N] for df in batches]
    if not parts:                                         # table built but empty
        return None
    s = pd.concat(parts, ignore_index=True).astype({"regulation": str, "rating_band": str, "species": str,
                                                    "species_id": "int64", "sent_out": "int64", "tera_events": "int64"})
    s["win_rate_tera"] = s["win_rate_tera"].astype(float).where(s["tera_events"] >= MIN_N)
    s["win_rate_no_tera"] = s["win_rate_no_tera"].astype(float).where(s["sent_out"] - s["tera_events"] >= MIN_N)
    keys = ["regulation", "rating_band", "species_id"]
    t_batches = _batches(agg, "pokemon_tera_types", TERA_TYPES_IN, batch_size)
    t_parts = list(t_batches) if t_batches is not None else []
    t = pd.concat(t_parts, ignore_index=True) if t_parts else pd.DataFrame(columns=TERA_TYPES_IN)
    t = t.astype({"regulation": str, "rating_band": str, "species_id": "int64", "tera_type": str, "events": "int64"})
    t = t.merge(s.loc[s["tera_events"] >= MIN_N, keys], on=keys)
    return (s.sort_values(["regulation", "rating_band", "species"]).reset_index(drop=True),
            t.sort_values(keys + ["events", "tera_type"], ascending=[True, True, True, False, True]).reset_index(drop=True))


def _write_tera_files(out: Path, tera: tuple[pd.DataFrame, pd.DataFrame] | None,
                      baselines: dict[tuple[str, str], float]) -> list[dict]:
    """Tera files; win rates with / without Tera are each compared with the team usage baseline of the band (BR-09).
    A hidden win rate (null) has a null delta; a band without a team usage baseline has null baseline and deltas."""
    files = []
    if tera is None:
        return files
    summary, types = tera
    check_columns(list(summary.columns) + list(types.columns), "tera rows")
    rates = ["tera_rate", "tera_rate_ci_low", "tera_rate_ci_high", "win_rate_tera", "win_rate_no_tera",
             "win_rate_tera_delta", "win_rate_no_tera_delta"]
    for (reg, band), s in summary.groupby(["regulation", "rating_band"], sort=False):
        base = baselines.get((reg, band))
        nan = float("nan")
        s = s.assign(win_rate_tera_delta=s["win_rate_tera"] - base if base is not None else nan,
                     win_rate_no_tera_delta=s["win_rate_no_tera"] - base if base is not None else nan)
        t = types[(types["regulation"] == reg) & (types["rating_band"] == band)]
        split = {sid: [{"tera_type": str(r.tera_type), "events": int(r.events), "type_share": round(float(r.type_share), 5)}
                       for r in g.itertuples(index=False)] for sid, g in t.groupby("species_id", sort=False)}
        rows = [{"species_id": int(r.species_id), "species": str(r.species), "n": int(r.sent_out),
                 "tera_events": int(r.tera_events),
                 **{c: None if pd.isna(getattr(r, c)) else round(float(getattr(r, c)), 5) for c in rates},
                 "types": split.get(int(r.species_id), [])} for r in s.itertuples(index=False)]
        payload = {"regulation": reg, "rating_band": band, "min_n": MIN_N,
                   "baseline_win_rate": None if base is None else round(float(base), 5), "rows": rows}
        if list(payload) != TERA_FILE_COLUMNS or any(list(r) != TERA_COLUMNS for r in rows) \
                or any(list(x) != TERA_TYPE_COLUMNS for r in rows for x in r["types"]):
            raise ExportError("tera file keys are not the allow-list")
        rel = f"tera/{reg}__{band}.json"
        files.append({"regulation": reg, "rating_band": band, "path": rel, "rows": len(rows),
                      "bytes": _write_json(out / rel, payload)})
    files.sort(key=lambda f: (f["regulation"], _band_key(f["rating_band"])))
    return files


def _pair_payload(reg: str, band: str, g: pd.DataFrame, columns: list[str], key: str) -> dict:
    check_columns(g.columns, f"{key} rows")
    g = g.copy()
    floats = columns[columns.index("n") + 1:]
    g[floats] = g[floats].astype(float).round(5)
    rows = []
    for (owner_id, owner), h in g.groupby(["owner_id", "owner"], sort=False):
        items = [{"species_id": int(r.species_id), "species": str(r.species), "n": int(r.n),
                  **{c: float(getattr(r, c)) for c in floats}} for r in h[columns].itertuples(index=False)]
        rows.append({"species_id": int(owner_id), "species": str(owner), key: items})
    rows.sort(key=lambda r: (r["species"], r["species_id"]))
    payload = {"regulation": reg, "rating_band": band, "min_n": MIN_N, "rows": rows}
    if list(payload) != PAIR_FILE_COLUMNS or any(list(i) != columns for r in rows for i in r[key]):
        raise ExportError(f"{key} file keys are not the allow-list")
    return payload


def _write_pair_files(out: Path, dataset: str, d: pd.DataFrame | None, columns: list[str], key: str) -> list[dict]:
    files = []
    if d is None:
        return files
    for (reg, band), g in d.groupby(["regulation", "rating_band"], sort=False):
        rel = f"{dataset}/{reg}__{band}.json"
        payload = _pair_payload(reg, band, g, columns, key)
        size = _write_json(out / rel, payload)
        files.append({"regulation": reg, "rating_band": band, "path": rel, "rows": len(payload["rows"]), "bytes": size})
    files.sort(key=lambda f: (f["regulation"], _band_key(f["rating_band"])))
    return files


def _component_rows(agg: Path, table: str, batch_size: int) -> tuple[pd.DataFrame, set[str]] | None:
    """(pairs with n >= MIN_N, every regulation with a row before the n filter) of a component table; None if absent."""
    n_col, value = REC_COMPONENTS[table]
    columns = PAIR_KEYS + [n_col, value]
    batches = _batches(agg, table, columns, batch_size)
    if batches is None:
        return None
    seen, parts = set(), []
    for df in batches:
        seen |= set(df["regulation"].astype(str))
        parts.append(df[pd.to_numeric(df[n_col]) >= MIN_N])
    df = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=columns)
    df = df[columns].astype({"regulation": str, "rating_band": str, "species_a": str, "species_b": str,
                             "species_a_id": "int64", "species_b_id": "int64", n_col: "int64", value: float})
    return df, seen


def recommendation_tables(agg: Path, regulations, batch_size: int = 500_000) -> dict | None:
    """Inputs of the recommendation dataset: {"members", "forms", "lift", "matchup"}; None when neither component table
    was built (the dataset is then empty, like partners / matchups). Fails (ExportError) when only one was built, when
    a regulation has no game data source (version group, regulation_sources) or has no row in a component table
    (stale aggregates): a gap is never exported silently."""
    comps = {t: _component_rows(agg, t, batch_size) for t in REC_COMPONENTS}
    if all(c is None for c in comps.values()):
        return None
    for t, c in comps.items():
        if c is None:
            raise ExportError(f"{t} not found in {agg}: the recommendation dataset needs every component table")
    for reg in regulations:
        try:
            version_group(reg)
        except UnmappedRegulationError as e:
            raise ExportError(str(e)) from e
        for t, (_, seen) in comps.items():
            if reg not in seen:
                raise ExportError(f"{t} has no row for regulation {reg}: rebuild it before the export")
    parts, forms = [], {}
    for df in _usage_batches(agg, batch_size):
        parts.append(df.groupby(REC_KEYS, as_index=False)["appearances"].sum())
        forms.update({int(p): str(f) for p, f in zip(df["poke_id"], df["form"]) if p != NO_FORM and f})
    members = pd.concat(parts, ignore_index=True).groupby(REC_KEYS, as_index=False)["appearances"].sum()
    return {"members": members, "forms": forms, "lift": comps["pokemon_partner_stats"][0],
            "matchup": comps["pokemon_matchup_stats"][0]}


def _cell(df: pd.DataFrame, reg: str, band: str) -> pd.DataFrame:
    return df[(df["regulation"] == reg) & (df["rating_band"] == band)]


def recommendation_weights(path: Path | None) -> dict:
    """The hybrid weights the export writes: the frozen record of `path` (python.recommendation.tuning) or, without
    one, scorer.WEIGHTS as version 'placeholder'. `web` = the weights the page applies (no mechanics there: no gaps)."""
    if path is not None and Path(path).exists():
        r = load_weights(path)
        out = {"version": r["version"], "tuned_on": r["split"], "weights": dict(r["weights"])}
    else:
        out = {"version": PLACEHOLDER, "tuned_on": None, "weights": dict(scorer.WEIGHTS)}
    return {**out, "web": {k: out["weights"][k] for k in WEB_COMPONENTS}}


def recommendation_payload(reg: str, band: str, player_battles: int, rec: dict,
                           weights: dict | None = None,
                           set_info_of: Callable[[list[int]], dict] | None = None) -> dict | None:
    """The dataset of one regulation x band, columnar (the scorer reads column mappings); None without a candidate.
    usage: members with >= MIN_N appearances (the scorer's candidates), most used first. meta: the scorer.TOP_META
    most-used species with their totals, hidden forms counted, even a species below MIN_N: exactly what the scorer
    takes from the full usage table, so coverage and missing match the evaluator (a weight, never shown as a
    metric; no matchup pair against such a species can reach MIN_N battles). lift: pairs touching
    a candidate species; matchup: a candidate species against a meta species; both with n >= MIN_N.
    weights: recommendation_weights() (None: the placeholders). set_info_of: candidate species ids -> set_info of the cell (None: no set info, {})."""
    weights = recommendation_weights(None) if weights is None else weights
    m = _cell(rec["members"], reg, band)
    cand = m[m["appearances"] >= MIN_N].assign(unknown=lambda d: d["poke_id"] == NO_FORM)
    if cand.empty:
        return None
    cand = cand.sort_values(["appearances", "species_id", "unknown", "poke_id"], ascending=[False, True, True, True])
    totals = sorted(((int(a), int(s)) for s, a in m.groupby("species_id")["appearances"].sum().items()),
                    key=lambda t: (-t[0], t[1]))[:scorer.TOP_META]
    meta = [(s, a) for a, s in totals]
    cand_species, meta_species = set(cand["species_id"].astype(int)), {s for s, _ in meta}
    lift = _cell(rec["lift"], reg, band)
    lift = lift[lift["species_a_id"].isin(cand_species) | lift["species_b_id"].isin(cand_species)]
    lift = lift.sort_values(["species_a_id", "species_b_id"])
    mu = _cell(rec["matchup"], reg, band)
    mu = mu[mu["species_a_id"].isin(cand_species) & mu["species_b_id"].isin(meta_species)]
    mu = mu.sort_values(["species_a_id", "species_b_id"])
    check_columns(list(cand.columns) + list(lift.columns) + list(mu.columns), "recommendation rows")
    # species name -> id of every species the page can meet in this file (a team member is matched by species name)
    used = cand_species | meta_species
    species = {str(n): int(i) for n, i in zip(m["species"], m["species_id"]) if int(i) in used}
    for a, b, ia, ib in zip(lift["species_a"], lift["species_b"], lift["species_a_id"], lift["species_b_id"]):
        species.setdefault(str(a), int(ia))
        species.setdefault(str(b), int(ib))
    labels = [f"{sp} (form unknown)" if int(pid) == NO_FORM else _label(str(sp), int(pid), rec["forms"].get(int(pid), ""), "listed")
              for sp, pid in zip(cand["species"], cand["poke_id"])]
    ints = lambda col: [int(v) for v in col]
    floats = lambda col: [round(float(v), 5) for v in col]
    payload = {
        "regulation": reg, "rating_band": band, "version_group": version_group(reg), "player_battles": int(player_battles),
        "min_n": MIN_N, "top_meta": scorer.TOP_META, "weights": weights["web"],
        "weights_version": weights["version"],
        "species": dict(sorted(species.items())),
        "usage": {"species_id": ints(cand["species_id"]),
                  "poke_id": [None if int(v) == NO_FORM else int(v) for v in cand["poke_id"]],
                  "label": labels, "appearances": ints(cand["appearances"])},
        "meta": {"species_id": [s for s, _ in meta], "appearances": [a for _, a in meta]},
        "lift": {"species_a_id": ints(lift["species_a_id"]), "species_b_id": ints(lift["species_b_id"]),
                 "teams_both": ints(lift["teams_both"]), "lift": floats(lift["lift"])},
        "matchup": {"species_a_id": ints(mu["species_a_id"]), "species_b_id": ints(mu["species_b_id"]),
                    "battles": ints(mu["battles"]), "win_rate_vs_expected": floats(mu["win_rate_vs_expected"])},
        "sets": {} if set_info_of is None else set_info_of(sorted(cand_species)),
    }
    if list(payload) != REC_FILE_COLUMNS:
        raise ExportError("recommendation file keys are not the allow-list")
    return payload


def set_table(agg: Path, batch_size: int = 500_000) -> pd.DataFrame | None:
    """Rows of pokemon_set_stats (set_stats, #58) with n >= MIN_N (BR-10); None if the table was not built."""
    batches = _batches(agg, "pokemon_set_stats", SET_IN, batch_size)
    if batches is None:
        return None
    parts = [df[pd.to_numeric(df["n"]) >= MIN_N] for df in batches]
    df = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=SET_IN)
    return df[SET_IN].astype({"regulation": str, "rating_band": str, "species_id": "int64", "kind": str, "name": str,
                              "n": "int64", "sent_out": "int64"})


def set_info(sets: pd.DataFrame | None, tera: tuple[pd.DataFrame, pd.DataFrame] | None, reg: str, band: str,
             species_ids, items: bool = False) -> dict:
    """The common set of each species of `species_ids` in one regulation x band: {species_id (str): {sent_out,
    tera_events, tera_types, abilities, moves}}, items [{name, n, share}] most used first, each with n >= MIN_N;
    TOP_MOVES moves at most. Tera share = of the species' Tera events, ability / move share = of its sent-out
    appearances. A species with no item is left out. Observed usage, not a recommendation.
    items=True (#119, the duo type matchup; not the web export): also `items`, the held items (share of sent-out
    appearances), most used first."""
    columns = SET_COLUMNS + ["items"] if items else SET_COLUMNS
    lists = SET_LISTS + ["items"] if items else SET_LISTS
    wanted = {int(s) for s in species_ids}
    item = lambda name, n, total: {"name": str(name), "n": int(n), "share": round(float(n) / float(total), 5)}
    order = lambda d, col: d.sort_values([col, "name"], ascending=[False, True])
    out: dict[int, dict] = {}
    if tera is not None:
        summary, types = _cell(tera[0], reg, band), _cell(tera[1], reg, band)
        totals = {int(s): (int(so), int(te)) for s, so, te in zip(summary["species_id"], summary["sent_out"],
                                                                  summary["tera_events"]) if int(s) in wanted}
        types = types[types["events"] >= MIN_N].rename(columns={"tera_type": "name"})
        for sid, (so, te) in totals.items():
            g = order(types[types["species_id"] == sid], "events")
            out[sid] = {"sent_out": so, "tera_events": te, "abilities": [], "moves": [], "items": [],
                        "tera_types": [item(n, e, te) for n, e in zip(g["name"], g["events"])]}
    if sets is not None:
        c = _cell(sets, reg, band)
        for sid, g in c[c["species_id"].isin(wanted)].groupby("species_id"):
            rec = out.setdefault(int(sid), {"sent_out": None, "tera_events": None, "tera_types": [], "abilities": [],
                                            "moves": [], "items": []})
            rec["sent_out"] = int(g["sent_out"].iloc[0])
            kinds = (("ability", "abilities", None), ("move", "moves", TOP_MOVES)) + ((("item", "items", None),) if items else ())
            for kind, key, top in kinds:
                k = order(g[g["kind"] == kind], "n")
                k = k.head(top) if top else k
                rec[key] = [item(n, x, so) for n, x, so in zip(k["name"], k["n"], k["sent_out"])]
    result = {}
    for sid in sorted(out):
        rec = {c: out[sid][c] for c in columns}
        if any(rec[k] for k in lists):
            result[str(sid)] = rec
    if any(list(r) != columns or any(list(i) != SET_ITEM_COLUMNS for k in lists for i in r[k])
           for r in result.values()):
        raise ExportError("set info keys are not the allow-list")
    return result


def _write_recommendation_files(out: Path, rec: dict | None, usage: pd.DataFrame, weights: dict,
                                sets: pd.DataFrame | None = None,
                                tera: tuple[pd.DataFrame, pd.DataFrame] | None = None) -> list[dict]:
    files = []
    if rec is None:
        return files
    for (reg, band), g in usage.groupby(["regulation", "rating_band"], sort=False):
        payload = recommendation_payload(reg, band, int(g["player_battles"].iloc[0]), rec, weights,
                                         lambda ids: set_info(sets, tera, reg, band, ids))
        if payload is None:
            continue
        rel = f"recommendation/{reg}__{band}.json"
        files.append({"regulation": reg, "rating_band": band, "path": rel, "rows": len(payload["usage"]["species_id"]),
                      "bytes": _write_json(out / rel, payload)})
    files.sort(key=lambda f: (f["regulation"], _band_key(f["rating_band"])))
    return files


def has_master(master: Path | None) -> bool:
    return master is not None and all((Path(master) / f).exists() for f in MASTER_FILES)


def form_master(master: Path | None) -> pd.DataFrame | None:
    """PokéAPI typing and base stats per form, keyed by poke_id (the /pokemon id, >= 10001 for alternate forms):
    poke_id, type_1, type_2 (None for a monotype or a form without type rows), six base stats.
    None when `master` is None or lacks one of MASTER_FILES. Mechanics only (BR-16): nothing from Showdown."""
    if not has_master(master):
        return None
    frames = {}
    for name in MASTER_FILES:
        df = pd.read_csv(Path(master) / name)        # small master tables (~1.3k rows), not event data
        check_columns(df.columns, name)
        frames[name] = df
    stats = frames["stats_raw.csv"][["poke_id", *STAT_COLUMNS]]
    if stats.isna().any().any():
        raise ExportError(f"stats_raw.csv has missing values for poke_id {stats.loc[stats.isna().any(axis=1), 'poke_id'].tolist()[:5]}")
    stats = stats.astype("int64")
    if stats["poke_id"].duplicated().any():
        raise ExportError(f"stats_raw.csv repeats poke_id {stats.loc[stats['poke_id'].duplicated(), 'poke_id'].tolist()[:5]}")
    names = dict(zip(frames["data_type.csv"]["type_id"].astype("int64"), frames["data_type.csv"]["type"].astype(str)))
    types = frames["pokemon_type_raw.csv"].astype({"pokemon_id": "int64", "type_id": "int64", "slot": "int64"})
    types = types.assign(type=types["type_id"].map(names))
    if types["type"].isna().any():
        raise ExportError(f"pokemon_type_raw.csv has type_id(s) missing from data_type.csv: "
                          f"{sorted(types.loc[types['type'].isna(), 'type_id'].unique().tolist())}")
    for slot in (1, 2):
        s = types[types["slot"] == slot]
        if s["pokemon_id"].duplicated().any():
            raise ExportError(f"pokemon_type_raw.csv has two slot-{slot} types for one pokemon_id")
        stats = stats.merge(s[["pokemon_id", "type"]].rename(columns={"pokemon_id": "poke_id", "type": f"type_{slot}"}),
                            on="poke_id", how="left")
    return stats


def species_forms(usage: pd.DataFrame, master: pd.DataFrame | None) -> list[dict]:
    """One record per form exported in team_usage (rows with a poke_id), with its own typing and base stats joined on
    poke_id; unobserved / species_only rows are not forms and get nothing (BR-05). A form missing from the master data
    keeps null typing / stats: nothing is borrowed from another form of the species."""
    forms = usage.loc[usage["poke_id"] != NO_FORM, ["species", "form", "poke_id"]].drop_duplicates()
    if forms["poke_id"].duplicated().any():
        raise ExportError(f"a poke_id carries two forms: {forms[forms['poke_id'].duplicated(keep=False)].values.tolist()[:5]}")
    if master is not None:
        forms = forms.merge(master, on="poke_id", how="left")
    records = []
    for r in forms.sort_values(["species", "form"]).to_dict("records"):
        rec = {"species": str(r["species"]), "form": str(r["form"]), "poke_id": int(r["poke_id"])}
        for c in FORM_COLUMNS[3:]:
            v = r.get(c)
            rec[c] = None if v is None or pd.isna(v) else (str(v) if c.startswith("type") else int(v))
        records.append(rec)
    if any(list(rec) != FORM_COLUMNS for rec in records):
        raise ExportError("species_forms keys are not the allow-list")
    return records


def _label(species: str, poke_id: int, form: str, form_basis: str) -> str:
    """Display name of a row: the form ('calyrex-shadow' -> 'Calyrex-Shadow'), or the species with why it has no form.
    A form revealed in battle is a different population from the same form named at team preview (BR-06), e.g.
    'Zacian-Crowned' and 'Zacian-Crowned (seen in battle)': two rows, never summed, never the same label."""
    if poke_id != NO_FORM and form:
        name = "-".join(part.capitalize() for part in form.split("-"))
        return f"{name} (seen in battle)" if form_basis == "observed" else name
    return f"{species} (form unknown)" if form_basis == "unobserved" else f"{species} (form not in master data)"


def _records(df: pd.DataFrame) -> list[dict]:
    check_columns(df.columns, "team_usage rows")
    out = df[ROW_COLUMNS].copy()
    floats = ROW_COLUMNS[ROW_COLUMNS.index("n") + 1:]
    out[floats] = out[floats].astype(float).round(5)
    return [{"species_id": int(r.species_id), "species": str(r.species),
             "poke_id": None if int(r.poke_id) == NO_FORM else int(r.poke_id), "form": str(r.form) or None,
             "form_basis": str(r.form_basis), "label": str(r.label), "n": int(r.n),
             **{c: float(getattr(r, c)) for c in floats}} for r in out.itertuples(index=False)]


def _write_json(path: Path, obj) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    path.write_text(text, encoding="utf-8")
    return len(text.encode("utf-8"))


def _regulation_labels(agg: Path) -> dict[str, str]:
    """regulation -> display label from dim_regulation.csv (dim_tables); {} when it was not built, and the export then
    uses the same mapping (dim_tables.parse_regulation)."""
    path = agg / "dim_regulation.csv"
    if not path.exists():
        return {}
    dim = pd.read_csv(path, usecols=["regulation", "label"])
    check_columns(dim.columns, path.name)
    return {str(r): str(l) for r, l in zip(dim["regulation"], dim["label"]) if pd.notna(l)}


def _band_key(band: str) -> int:
    return BAND_ORDER.index(band) if band in BAND_ORDER else len(BAND_ORDER)


def export(agg: Path, out: Path, batch_size: int = 500_000, snapshot_date: str | None = None,
           master: Path | None = None, weights: Path | None = None) -> dict:
    """Write the web data files and manifest.json under `out`; returns the manifest. `master` = directory of the
    PokéAPI master CSVs (MASTER_FILES); without it the forms in species_forms.json have null typing and stats."""
    agg, out = Path(agg), Path(out)
    usage = team_usage(agg, batch_size)          # validates the inputs before anything is written or removed
    totals = _totals(agg)
    partners, matchups = partner_lists(agg, batch_size), matchup_lists(agg, batch_size)
    trend, tera = trend_series(agg, batch_size), tera_tables(agg, batch_size)
    mapping = species_forms(usage, form_master(master))
    rec = recommendation_tables(agg, sorted(usage["regulation"].unique()), batch_size)
    rec_weights = recommendation_weights(weights)
    sets = set_table(agg, batch_size)
    for dataset in ("team_usage", "partners", "matchups", "trend", "tera", "recommendation"):   # files of an earlier export would be deployed but unlisted
        for old in (out / dataset).glob("*.json"):
            old.unlink()
    files = []
    for (reg, band), g in usage.groupby(["regulation", "rating_band"], sort=False):
        payload = {"regulation": reg, "rating_band": band, "player_battles": int(g["player_battles"].iloc[0]),
                   "baseline_win_rate": round(float(g["baseline_win_rate"].iloc[0]), 5), "min_n": MIN_N,
                   "rows": _records(g)}
        if list(payload) != FILE_COLUMNS:
            raise ExportError(f"team_usage file keys {list(payload)} are not the allow-list {FILE_COLUMNS}")
        rel = f"team_usage/{reg}__{band}.json"
        size = _write_json(out / rel, payload)
        files.append({"regulation": reg, "rating_band": band, "path": rel, "rows": len(payload["rows"]), "bytes": size})
    files.sort(key=lambda f: (f["regulation"], _band_key(f["rating_band"])))
    forms_file = {"path": "species_forms.json", "rows": len(mapping), "bytes": _write_json(out / "species_forms.json", mapping)}
    baselines = {(str(r), str(b)): float(v) for (r, b), v in
                 usage.groupby(["regulation", "rating_band"])["baseline_win_rate"].first().items()}
    labels = _regulation_labels(agg)
    regs = []
    for reg in sorted(usage["regulation"].unique()):
        t = totals[(totals["regulation"] == reg) & (totals["rating_band"] == "all")]
        u = totals[(totals["regulation"] == reg) & (totals["rating_band"] == "unknown")]
        everyone = float(t["player_battles"].iloc[0]) if len(t) else 0.0
        regs.append({"id": reg, "label": labels.get(reg) or parse_regulation(reg)[3],
                     "battles": int(t["battles"].iloc[0]) if len(t) and pd.notna(t["battles"].iloc[0]) else None,
                     "player_battles": int(t["player_battles"].iloc[0]) if len(t) else None,
                     # BR-11: player-battles without rating_before (in 'all', in no rating band); None when not reported
                     "unrated_share": round(float(u["player_battles"].iloc[0]) / everyone, 5) if len(u) and everyone else None,
                     "bands": [f["rating_band"] for f in files if f["regulation"] == reg]})
    if snapshot_date is None:
        src = max((p.stat().st_mtime for p in agg.glob("pokemon_usage_stats.*")), default=None)
        snapshot_date = dt.date.fromtimestamp(src).isoformat() if src else dt.date.today().isoformat()
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "snapshot_date": snapshot_date,
        "min_n": MIN_N,
        "population": "completed VGC battles; unit = player-battle; one row per form (masked / unlisted forms at species level)",
        "totals": {"battles": sum(r["battles"] or 0 for r in regs),
                   "player_battles": sum(r["player_battles"] or 0 for r in regs)},
        "regulations": regs,
        "bands": sorted({f["rating_band"] for f in files}, key=_band_key),
        "datasets": {"team_usage": files, "species_forms": forms_file,
                     "partners": _write_pair_files(out, "partners", partners, PARTNER_COLUMNS, "partners"),
                     "matchups": _write_pair_files(out, "matchups", matchups, OPPONENT_COLUMNS, "opponents"),
                     "trend": _write_trend_files(out, trend), "tera": _write_tera_files(out, tera, baselines),
                     "recommendation": _write_recommendation_files(out, rec, usage, rec_weights, sets, tera),
                     "smogon_usage": manifest_entries(out)},
        "recommendation_weights": rec_weights,
    }
    _write_json(out / "manifest.json", manifest)
    return manifest


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--agg", type=Path, default=Path("data/aggregates"))
    ap.add_argument("--out", type=Path, default=Path("web/public/data"))
    ap.add_argument("--master", type=Path, default=Path("data/raw"),
                    help="directory of the PokéAPI master CSVs: " + ", ".join(MASTER_FILES))
    ap.add_argument("--snapshot-date", default=None, type=lambda v: dt.date.fromisoformat(v).isoformat(),
                    help="ISO date (YYYY-MM-DD) of the data snapshot (default: aggregate file date)")
    ap.add_argument("--weights", type=Path, default=WEIGHTS_FILE,
                    help="frozen hybrid weights (python.recommendation.tuning); placeholders when the file is missing")
    args = ap.parse_args(argv)

    m = export(args.agg, args.out, snapshot_date=args.snapshot_date, master=args.master, weights=args.weights)
    files = m["datasets"]["team_usage"]
    on_disk = {f["path"]: (args.out / f["path"]).stat().st_size for f in files}
    print(f"schema v{m['schema_version']}, snapshot {m['snapshot_date']}, n >= {m['min_n']}")
    print(f"regulations ({len(m['regulations'])}): " + ", ".join(f"{r['label']} ({r['id']})" for r in m["regulations"]))
    print(f"bands ({len(m['bands'])}): " + ", ".join(m["bands"]))
    print("BR-11 unrated share (no rating, in no rating band): " + ", ".join(
        f"{r['id']} {'n/a' if r['unrated_share'] is None else f'{100 * r['unrated_share']:.1f}%'}" for r in m["regulations"]))
    print(f"totals: {m['totals']['battles']:,} battles, {m['totals']['player_battles']:,} player-battles")
    print(f"team_usage: {len(files)} files, {sum(f['rows'] for f in files):,} rows, "
          f"{sum(on_disk.values()) / 1024:,.1f} KiB, largest {max(on_disk.values(), default=0) / 1024:,.1f} KiB")
    for f in files:
        print(f"  {f['path']}: {f['rows']} rows, {f['bytes']:,} B")
    basis = {}
    for f in files:
        for r in json.loads((args.out / f["path"]).read_text(encoding="utf-8"))["rows"]:
            basis[r["form_basis"]] = basis.get(r["form_basis"], 0) + 1
    sf = m["datasets"]["species_forms"]
    print("rows per form_basis: " + ", ".join(f"{k} {v:,}" for k, v in sorted(basis.items())))
    print(f"species_forms.json: {sf['rows']} forms, {sf['bytes']:,} B")
    forms = json.loads((args.out / sf["path"]).read_text(encoding="utf-8"))
    no_type = [f["form"] for f in forms if f["type_1"] is None]
    no_stats = [f["form"] for f in forms if f["hp"] is None]
    print(f"  checks: every form has a poke_id: {all(f['poke_id'] is not None for f in forms)}; "
          f"forms without typing: {len(no_type)} {no_type[:10]}; without base stats: {len(no_stats)} {no_stats[:10]}; "
          f"alternate forms (poke_id >= 10001): {sum(f['poke_id'] >= 10001 for f in forms)}"
          + ("" if has_master(args.master) else f" (master CSVs not found in {args.master})"))
    for ds, key, job in (("partners", "partners", "partner_stats"), ("matchups", "opponents", "matchup_stats"),
                         ("trend", "points", "usage_trend"), ("tera", None, "tera_stats")):
        fs = m["datasets"][ds]
        rows = [r for f in fs for r in json.loads((args.out / f["path"]).read_text(encoding="utf-8"))["rows"]]
        items = rows if key is None else [i for r in rows for i in r[key]]
        key = key or "species rows"
        print(f"{ds}: {len(fs)} files, {sum(f['rows'] for f in fs):,} species rows, "
              f"{sum(f['bytes'] for f in fs) / 1024:,.1f} KiB, largest {max((f['bytes'] for f in fs), default=0) / 1024:,.1f} KiB"
              + ("" if fs else f" (table not found in --agg: run {job})"))
        print(f"  checks: {len(items):,} {key}, every n >= {MIN_N}: {all(i['n'] >= MIN_N for i in items)}; "
              f"one file per regulation x band: {len({(f['regulation'], f['rating_band']) for f in fs}) == len(fs)}")
    rec = m["datasets"]["recommendation"]
    cands = [a for f in rec for a in json.loads((args.out / f["path"]).read_text(encoding="utf-8"))["usage"]["appearances"]]
    print(f"recommendation: {len(rec)} files, {len(cands):,} candidates, {sum(f['bytes'] for f in rec) / 1024:,.1f} KiB, "
          f"largest {max((f['bytes'] for f in rec), default=0) / 1024:,.1f} KiB"
          + ("" if rec else " (pokemon_partner_stats / pokemon_matchup_stats not found in --agg)"))
    print(f"  checks: every candidate n >= {MIN_N}: {all(a >= MIN_N for a in cands)}; "
          f"one file per regulation x band: {len({(f['regulation'], f['rating_band']) for f in rec}) == len(rec)}")
    with_sets = [r for f in rec for r in json.loads((args.out / f["path"]).read_text(encoding="utf-8"))["sets"].values()]
    print(f"  set info (#58): {len(with_sets):,} species with a common set; every item n >= {MIN_N}: "
          f"{all(i['n'] >= MIN_N for r in with_sets for k in SET_LISTS for i in r[k])}; at most {TOP_MOVES} moves: "
          f"{all(len(r['moves']) <= TOP_MOVES for r in with_sets)}"
          + ("" if (args.agg / "pokemon_set_stats.parquet").exists() or (args.agg / "pokemon_set_stats.csv").exists()
             else " (pokemon_set_stats not found in --agg: run set_stats)"))
    rw = m["recommendation_weights"]
    print(f"  weights: version {rw['version']} ({'tuned on ' + rw['tuned_on'] if rw['tuned_on'] else 'placeholders, '
          'not tuned: run python.recommendation.evaluation --split validation --tune'}); applied on the page {rw['web']}")
    tails = {}
    for f in m["datasets"]["trend"]:
        for mo in json.loads((args.out / f["path"]).read_text(encoding="utf-8"))["months"]:
            tails.setdefault((f["regulation"], mo["month"]), set()).add(mo["tail"])
    print(f"  trend: {sum(True in v for v in tails.values())} tail regulation-months; "
          f"tail identical in every band: {all(len(v) == 1 for v in tails.values())}")
    print(f"checks: manifest sizes match files: {all(on_disk[f['path']] == f['bytes'] for f in files)}; "
          f"every file < 100 MB: {all(v < 100 * 2**20 for v in on_disk.values())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
