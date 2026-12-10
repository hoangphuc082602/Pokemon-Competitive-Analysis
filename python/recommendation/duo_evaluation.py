"""Evaluator of the duo counter (#69 step 4b): temporal hold-out, scored at the duo level only (decision D8).

Population: completed VGC battles with an upload time (python.recommendation.evaluation.split_battles), the same
temporal split by UTC week (train / validation / test) and the same team dedup (a player's identical teams are one
team, kept at its earliest battle: Bo3 games and team reuse are not independent).

1. Train weeks only: the duo matchup table (python.analytics.duo_stats.duo_matchup_table, T = 2, n >= 100), the top
   K = 20 duos of each regulation x band (the most frequent duos fielded by that band's players, duo_battles >= 100),
   and the usage component (candidates: forms with n >= 100 in the cell, most used first).
2. Queries, in the kept player-battles of the scored split that the side WON: each opposing on-field duo X that a
   form t of the winning side faced (>= T turn starts, duo_stats.faced_events), for the band 'all' and for the
   player's own band, when X is one of that cell's train top-K duos. The target is t; the context is the rest of the
   winning team (candidates of a species already on it are removed, as in the #51 leave-one-out).
3. Scorers, each ranking every candidate: duo (python.recommendation.duo_scorer, Showdown term + type matchup),
   type (type matchup only), popularity (usage order), hybrid (#46, python.recommendation.scorer with the frozen
   hybrid weights; duo-agnostic, given the context team). Hit@5 and MRR per regulation x band (the player's own band;
   'all' scored separately), with the number of player-battles and queries; a cell under min_test player-battles is
   skipped. Correlational: a form that faced X and won is not proof that it counters X.
4. Weights (w_type, shrink_n): grid search on the validation queries in band 'all', pooled over the regulations (MRR,
   a mean over queries, never an average of per-regulation figures; ties: Hit@5, then the first combination), at
   most max_teams validation player-battles per regulation (seeded sample); frozen in duo_weights.json, then the
   test split is scored once with them.

The common sets that give the opponents' and candidates' moves (#58, pokemon_set_stats, band 'all') are counted on
every battle, not on the train weeks only: they feed only the type matchup (moves never filter a Showdown rate).

    python -m python.recommendation.duo_evaluation --output-dir data/output_v21 --split validation --tune
    python -m python.recommendation.duo_evaluation --output-dir data/output_v21 --split test \
        --report documents/duo_counter_evaluation.md
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import itertools
import json
from collections.abc import Mapping, Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from python.analytics.duo_stats import HIGH_BAND, TOP_DUOS, duo_matchup_table, faced_events
from python.recommendation.duo_scorer import WEIGHTS
from python.recommendation.duo_type import duo_type_matchup, fighter_from_set
from python.recommendation.evaluation import (LIFT_COLUMNS, MATCHUP_COLUMNS, _cached, _rank, hybrid_scorer, lift_component,
                                              load_teams, matchup_component, metrics, parse_members, split_battles,
                                              team_results)
from python.recommendation.components import usage_component
from python.recommendation.team_gaps import Mechanics
from python.recommendation.tuning import WEIGHTS_FILE as HYBRID_WEIGHTS_FILE, load_weights

K = 5
MIN_N = 100
SCORERS = ("duo", "type", "popularity", "hybrid")
GRID = {"type": (0.0, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5), "shrink_n": (0.0, 50.0, 100.0, 200.0, 500.0, 1000.0, 2000.0, 5000.0, 10000.0)}
TUNE_SPLIT, TUNE_BAND = "validation", "all"
MAX_TEAMS = 3000
SEED = 0
WEIGHTS_FILE = Path(__file__).with_name("duo_weights.json")
WEIGHTS_FILE_VERSION = 1
CACHE_VERSION = 1
QUERY_COLUMNS = ["split", "regulation", "rating_band", "team", "members", "t_sid", "t_pid", "a_sid", "a_pid", "b_sid", "b_pid"]


def _member(sid, pid) -> tuple:
    return int(sid), (None if pd.isna(pid) else int(pid))


# --- train tables ---------------------------------------------------------------------------------------------------
def top_duos(table: pd.DataFrame, k: int = TOP_DUOS, min_n: int = MIN_N) -> dict:
    """(regulation, band) -> the k most frequent duos (a, b) of that band's players (duo_battles >= min_n), most
    frequent first; the pooled 1400_plus band is not a query band and is left out."""
    t = table[(table["rating_band"] != HIGH_BAND) & (table["duo_battles"] >= min_n)]
    cols = ["regulation", "rating_band", "duo_a_id", "duo_a_poke_id", "duo_b_id", "duo_b_poke_id", "duo_battles"]
    d = t[cols].drop_duplicates(cols[:-1]).assign(_pa=t["duo_a_poke_id"].astype("Float64").fillna(-1),
                                                   _pb=t["duo_b_poke_id"].astype("Float64").fillna(-1))
    d = d.sort_values(["regulation", "rating_band", "duo_battles", "duo_a_id", "_pa", "duo_b_id", "_pb"],
                      ascending=[True, True, False, True, True, True, True])
    out = {}
    for (reg, band), g in d.groupby(["regulation", "rating_band"], sort=False):
        out[(reg, band)] = [(_member(a, pa), _member(b, pb)) for a, pa, b, pb in
                            zip(g["duo_a_id"], g["duo_a_poke_id"], g["duo_b_id"], g["duo_b_poke_id"])][:k]
    return out


def duo_rows(table: pd.DataFrame) -> dict:
    """(regulation, a, b) -> band -> candidate -> (battles, win_rate_vs_expected): the input of duo_scorer."""
    out: dict = {}
    for r in table.itertuples(index=False):
        key = (r.regulation, _member(r.duo_a_id, r.duo_a_poke_id), _member(r.duo_b_id, r.duo_b_poke_id))
        out.setdefault(key, {}).setdefault(r.rating_band, {})[_member(r.species_id, r.poke_id)] = (
            int(r.battles), float(r.win_rate_vs_expected))
    return out


def candidates_of(component: pd.DataFrame, min_n: int = MIN_N) -> dict:
    """(regulation, band) -> forms of the usage component with appearances >= min_n, most used first (ties by
    species_id, then poke_id with the unknown form last)."""
    c = component.assign(pid=component["poke_id"].astype("Float64"))
    g = c.groupby(["regulation", "rating_band", "species_id", "pid"], dropna=False)["appearances"].sum().reset_index()
    g = g[g["appearances"] >= min_n].sort_values(["regulation", "rating_band", "appearances", "species_id", "pid"],
                                                 ascending=[True, True, False, True, True], na_position="last")
    return {(reg, band): [_member(s, p) for s, p in zip(cell["species_id"], cell["pid"])]
            for (reg, band), cell in g.groupby(["regulation", "rating_band"], sort=False)}


class TypeValues:
    """duo_type values of candidates against a duo, the fighters built once per regulation x form from the common
    sets (sets: regulation -> species_id -> {abilities, moves})."""

    def __init__(self, mechanics: Mechanics, sets: Mapping):
        self.mechanics, self.sets, self._fighters, self._values = mechanics, sets, {}, {}

    def fighter(self, reg: str, m: tuple):
        key = (reg, m)
        if key not in self._fighters:
            try:
                group = self.mechanics.group_of(reg)
            except (KeyError, ValueError):
                group = None
            self._fighters[key] = fighter_from_set(self.mechanics, m[0], m[1], self.sets.get(reg, {}).get(m[0]), group)
        return self._fighters[key]

    def of(self, reg: str, duo: tuple, candidates: Sequence) -> dict:
        out = {}
        pair = [self.fighter(reg, duo[0]), self.fighter(reg, duo[1])]
        for m in candidates:
            key = (reg, duo, m)
            if key not in self._values:
                self._values[key] = duo_type_matchup(self.mechanics, self.fighter(reg, m), pair).value
            out[m] = self._values[key]
        return out

    def tera(self, reg: str, duo: tuple, candidates: Sequence) -> dict:
        """member -> (Tera type, duo_type value with the candidate Terastallized, Tera events behind the type or None
        when the game fixes it), for the candidates with a Tera type (#104); the ranking keeps the base values (of)."""
        out = {}
        pair = [self.fighter(reg, duo[0]), self.fighter(reg, duo[1])]
        for m in candidates:
            f = self.fighter(reg, m)
            if f.tera:
                r = duo_type_matchup(self.mechanics, f, pair, tera=True)
                if r.tera is not None and r.value is not None:
                    out[m] = (r.tera, r.value, f.tera_n)
        return out


# --- queries --------------------------------------------------------------------------------------------------------
def build_queries(events: pd.DataFrame, teams: pd.DataFrame, won: pd.Series, top: Mapping, split: str) -> pd.DataFrame:
    """QUERY_COLUMNS: one row per winning kept team of `split` x faced duo x band ('all', the player's own band) whose
    duo is in that cell's top duos. events: faced_events of the split's battles; won: team_results of `teams`."""
    t = teams[(teams["split"] == split) & won.reindex(teams.index).fillna(False).astype(bool)]
    t = t.reset_index().rename(columns={"index": "team"})
    ev = events.assign(battle_id=events["battle_id"].astype(str)).merge(
        t[["battle_id", "side", "team", "regulation", "rating_band", "members"]].assign(
            battle_id=t["battle_id"].astype(str)), on=["battle_id", "side"])
    rows = []
    for r in ev.itertuples(index=False):
        duo = (_member(r.a_species_id, r.a_poke_id), _member(r.b_species_id, r.b_poke_id))
        for band in dict.fromkeys(("all", r.rating_band)):
            if duo in top.get((r.regulation, band), ()):
                tgt = _member(r.c_species_id, r.c_poke_id)
                rows.append((split, r.regulation, band, int(r.team), r.members, tgt[0], tgt[1],
                             duo[0][0], duo[0][1], duo[1][0], duo[1][1]))
    q = pd.DataFrame(rows, columns=QUERY_COLUMNS)
    for c in ("t_pid", "a_pid", "b_pid"):
        q[c] = q[c].astype("Int64")
    return q


def _context(members: str, target: tuple) -> tuple:
    """The winning team without the target's species (one Pokémon per species: species clause)."""
    return tuple(m for m in parse_members(members) if m[0] != target[0])


# --- ranking every grid combination at once -------------------------------------------------------------------------
class Cell:
    """The candidates of one regulation x band x duo as arrays, in candidate order."""

    def __init__(self, candidates: Sequence, rows: Mapping, types: Mapping, band: str):
        from python.recommendation.duo_scorer import band_chain
        self.members = list(candidates)
        self.species = np.array([m[0] for m in self.members], dtype=np.int64)
        n, dev, has = np.zeros(len(self.members)), np.zeros(len(self.members)), np.zeros(len(self.members), dtype=bool)
        chain = band_chain(band)
        for i, m in enumerate(self.members):
            for b in chain:
                row = rows.get(b, {}).get(m)
                if row is not None:
                    n[i], dev[i], has[i] = row[0], row[1], True
                    break
        typ = np.array([np.nan if types.get(m) is None else types[m] for m in self.members], dtype=float)
        self.n, self.dev, self.has, self.typ = n, dev, has, typ
        self.group = np.where(has, 0, np.where(np.isnan(typ), 2, 1))

    def ranks(self, target: tuple, context: Sequence, w_type: np.ndarray, shrink_n: np.ndarray) -> np.ndarray:
        """Rank of `target` (1-based; NaN = not a candidate) for each (w_type, shrink_n) column, in the order of
        duo_scorer.rank_counters once candidates of a context species are removed; a species-only target is found
        by the best-ranked candidate of its species (evaluation._rank)."""
        out = np.full(len(w_type), np.nan)
        keep = ~np.isin(self.species, [m[0] for m in context])
        if target[1] is None:
            h = np.flatnonzero(keep & (self.species == target[0]))
        else:
            h = np.array([i for i, m in enumerate(self.members) if m == target and keep[i]], dtype=int)
        if len(h) == 0:
            return out
        typ0 = np.nan_to_num(self.typ, nan=0.0)[:, None]
        with np.errstate(invalid="ignore", divide="ignore"):          # n = 0 rows have no Showdown term (group 1 or 2)
            score1 = self.dev[:, None] * self.n[:, None] / (self.n[:, None] + shrink_n[None, :]) + w_type[None, :] * typ0
        s = np.where(self.group[:, None] == 0, score1, np.nan_to_num(self.typ, nan=0.0)[:, None])
        g, pos = self.group[:, None], np.arange(len(self.members))[:, None]
        best = np.full(len(w_type), np.inf)
        for j in h:
            before = keep[:, None] & ((g < g[j]) | ((g == g[j]) & (s > s[j])) | ((g == g[j]) & (s == s[j]) & (pos < j)))
            best = np.minimum(best, 1.0 + before.sum(axis=0))
        return best


class Scoring:
    """The train tables of one run, and the cells built on demand."""

    def __init__(self, candidates: Mapping, rows: Mapping, types: TypeValues):
        self.candidates, self.rows, self.types, self._cells = candidates, rows, types, {}

    def cell(self, reg: str, band: str, duo: tuple) -> Cell | None:
        key = (reg, band, duo)
        if key not in self._cells:
            cands = self.candidates.get((reg, band))
            self._cells[key] = None if not cands else Cell(
                cands, self.rows.get((reg, *duo), {}), self.types.of(reg, duo, cands), band)
        return self._cells[key]


def _queries(q: pd.DataFrame):
    for r in q.itertuples(index=False):
        target = _member(r.t_sid, r.t_pid)
        yield r, target, (_member(r.a_sid, r.a_pid), _member(r.b_sid, r.b_pid)), _context(r.members, target)


def query_ranks(q: pd.DataFrame, scoring: Scoring, scorers: Sequence[str], weights: Mapping = WEIGHTS,
                hybrid=None) -> pd.DataFrame:
    """One row per scorer x query: scorer, regulation, rating_band, team, rank (NaN = not ranked)."""
    w, k = np.array([float(weights["type"])]), np.array([float(weights["shrink_n"])])
    zero = np.array([0.0])
    hybrid_cache: dict = {}
    variants: dict = {}
    rows = []
    for r, target, duo, context in _queries(q):
        cell = scoring.cell(r.regulation, r.rating_band, duo)
        for name in scorers:
            if name == "hybrid":
                key = (r.regulation, r.rating_band, context)
                if key not in hybrid_cache:
                    hybrid_cache[key] = hybrid(context, r.regulation, r.rating_band)
                rank = _rank(hybrid_cache[key], target, context)
                rank = np.nan if rank is None else float(rank)
            elif cell is None:
                rank = np.nan
            elif name == "duo":
                rank = cell.ranks(target, context, w, k)[0]
            else:                                       # type: no Showdown term; popularity: candidate order
                key = (id(cell), name)
                if key not in variants:
                    variants[key] = _type_only(cell) if name == "type" else _popularity(cell)
                rank = variants[key].ranks(target, context, zero, zero)[0]
            rows.append((name, r.regulation, r.rating_band, r.team, rank))
    return pd.DataFrame(rows, columns=["scorer", "regulation", "rating_band", "team", "rank"])


def _type_only(cell: Cell) -> Cell:
    c = object.__new__(Cell)
    c.__dict__.update(cell.__dict__, has=np.zeros_like(cell.has), group=np.where(np.isnan(cell.typ), 2, 1))
    return c


def _popularity(cell: Cell) -> Cell:
    c = object.__new__(Cell)
    c.__dict__.update(cell.__dict__, has=np.zeros_like(cell.has), typ=np.zeros_like(cell.typ),
                      group=np.ones_like(cell.group))
    return c


def report(ranks: pd.DataFrame, k: int = K, min_test: int = 100) -> pd.DataFrame:
    """evaluation.metrics per scorer (test_teams = winning player-battles with a query)."""
    parts = [metrics(r, k, min_test).assign(scorer=name) for name, r in ranks.groupby("scorer", sort=False)]
    m = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
    return m[["scorer"] + [c for c in m.columns if c != "scorer"]] if len(m) else m


# --- tuning ---------------------------------------------------------------------------------------------------------
def weight_grid(grid: Mapping = GRID) -> list[dict]:
    return [{"type": float(a), "shrink_n": float(b)} for a, b in itertools.product(grid["type"], grid["shrink_n"])]


def tune(q: pd.DataFrame, scoring: Scoring, grid: Mapping = GRID, k: int = K, max_teams: int | None = MAX_TEAMS,
         seed: int = SEED) -> tuple[dict, pd.DataFrame, dict]:
    """(chosen weights, grid table, searched player-battles per regulation) from the validation queries in band 'all'
    (no other row is read)."""
    combos = weight_grid(grid)
    w = np.array([c["type"] for c in combos])
    s = np.array([c["shrink_n"] for c in combos])
    v = q[(q["split"] == TUNE_SPLIT) & (q["rating_band"] == TUNE_BAND)]
    rr, hit, n, searched = np.zeros(len(combos)), np.zeros(len(combos)), 0, {}
    for reg, g in v.groupby("regulation", sort=True):
        teams = pd.Series(g["team"].unique())
        if max_teams is not None and len(teams) > max_teams:
            teams = teams.sample(n=max_teams, random_state=seed)
        g = g[g["team"].isin(set(teams))]
        searched[reg] = int(g["team"].nunique())
        for r, target, duo, context in _queries(g):
            cell = scoring.cell(reg, TUNE_BAND, duo)
            n += 1
            if cell is None:
                continue
            ranks = cell.ranks(target, context, w, s)
            ok = ~np.isnan(ranks)
            rr[ok] += 1.0 / ranks[ok]
            hit += ranks <= k
    if n == 0:
        raise ValueError("no validation query to tune on: check the split fractions and the events")
    table = pd.DataFrame(combos).assign(queries=n, **{f"hit_at_{k}": hit / n, "mrr": rr / n})
    order = sorted(range(len(table)), key=lambda i: (-table["mrr"].iat[i], -table[f"hit_at_{k}"].iat[i], i))
    table["rank"] = 0
    table.loc[order, "rank"] = np.arange(1, len(table) + 1)
    return dict(combos[order[0]]), table, searched


def weights_record(weights: dict, table: pd.DataFrame, searched: dict, *, k: int, train_frac: float, test_frac: float,
                   max_teams: int | None, grid: Mapping = GRID, seed: int = SEED) -> dict:
    best = table[table["rank"] == 1].iloc[0]
    body = {"file_version": WEIGHTS_FILE_VERSION, "weights": {c: float(weights[c]) for c in WEIGHTS},
            "objective": f"MRR of the duo queries, band {TUNE_BAND}, pooled over the regulations",
            "split": TUNE_SPLIT, "k": k, "train_frac": train_frac, "test_frac": test_frac,
            "max_teams_per_regulation": max_teams, "seed": seed, "grid": {c: [float(x) for x in grid[c]] for c in grid},
            "validation": {"player_battles": dict(sorted(searched.items())), "queries": int(best["queries"]),
                           f"hit_at_{k}": round(float(best[f"hit_at_{k}"]), 6), "mrr": round(float(best["mrr"]), 6)}}
    version = hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()[:12]
    return {"version": version, "created": dt.date.today().isoformat(), **body}


def load_duo_weights(path: Path) -> dict:
    rec = json.loads(Path(path).read_text(encoding="utf-8"))
    if (not isinstance(rec, dict) or rec.get("file_version") != WEIGHTS_FILE_VERSION or not rec.get("version")
            or set(rec.get("weights", {})) != set(WEIGHTS)):
        raise ValueError(f"{path} is not a duo weights file: run --split validation --tune")
    return rec


# --- end to end -----------------------------------------------------------------------------------------------------
def common_sets(agg: Path, regulations: Sequence[str]) -> dict:
    """regulation -> species_id -> common set (#58, band 'all', Tera types included: #104, items: #119); {} when
    pokemon_set_stats was not built."""
    from python.analytics.export_web import set_info, set_table, tera_tables
    sets = set_table(agg)
    if sets is None:
        print(f"note: no pokemon_set_stats in {agg}: every Pokémon uses its types as STAB moves")
        return {}
    tera = tera_tables(agg)
    if tera is None:
        print(f"note: no pokemon_tera_summary in {agg}: no Tera type in the type matchup")
    out = {}
    for reg in regulations:
        ids = set(sets.loc[sets["regulation"] == reg, "species_id"])
        if tera is not None:
            ids |= set(tera[0].loc[tera[0]["regulation"] == reg, "species_id"])
        out[reg] = {int(s): v for s, v in set_info(sets, tera, reg, "all", ids, items=True).items()}
    return out


def _markdown(m: pd.DataFrame, k: int, label: str, split: str) -> str:
    lines = [f"# Duo counter evaluation (#69): {split} split", "",
             f"Queries: in the kept player-battles that the side won, each opposing on-field duo of the train top-{TOP_DUOS} "
             f"of the cell that a form t faced (>= 2 turn starts); the target is t. Hit@{k} and MRR per regulation x band "
             f"(the player's own band; 'all' separately). Duo scorer: {label}. Correlational: a form that faced a duo and "
             "won is not proof that it counters it.", "",
             f"| scorer | regulation | band | player-battles | queries | Hit@{k} | MRR |", "|---|---|---|---|---|---|---|"]
    for r in m[~m["skipped"]].itertuples(index=False):
        lines.append(f"| {r.scorer} | {r.regulation} | {r.rating_band} | {r.test_teams:,} | {r.queries:,} | "
                     f"{getattr(r, f'hit_at_{k}'):.3f} | {r.mrr:.3f} |")
    skipped = m[m["skipped"]]
    if len(skipped):
        lines += ["", f"Skipped cells (fewer player-battles than the minimum): {len(skipped)}."]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Evaluation of the duo counter (#69 step 4b): Hit@5 / MRR at the duo level.")
    ap.add_argument("--output-dir", type=Path, default=Path("data/output"))
    ap.add_argument("--map", type=Path, default=Path("data/mapping/pokemon_name_map.csv"))
    ap.add_argument("--agg", type=Path, default=Path("data/aggregates"), help="aggregates with pokemon_set_stats (#58)")
    ap.add_argument("--calc-master", type=Path, default=Path("web/public/data/calc_master.json"))
    ap.add_argument("--work", type=Path, default=Path("data/aggregates/duo_evaluation"))
    ap.add_argument("--train-frac", type=float, default=0.7)
    ap.add_argument("--test-frac", type=float, default=0.15)
    ap.add_argument("--split", default="test", choices=["validation", "test"])
    ap.add_argument("--scorers", nargs="+", default=list(SCORERS), choices=list(SCORERS))
    ap.add_argument("--min-test", type=int, default=100, help="minimum player-battles of a regulation x band cell")
    ap.add_argument("--tune", action="store_true", help="grid search of the duo weights (needs --split validation)")
    ap.add_argument("--tune-max-teams", type=int, default=MAX_TEAMS)
    ap.add_argument("--weights", type=Path, default=WEIGHTS_FILE, help="frozen duo weights: written by --tune, read otherwise")
    ap.add_argument("--hybrid-weights", type=Path, default=HYBRID_WEIGHTS_FILE)
    ap.add_argument("--report", type=Path, help="also write the Markdown report there")
    ap.add_argument("--fresh", action="store_true", help="drop the cache of --work and start again")
    args = ap.parse_args(argv)
    if args.tune and args.split != "validation":
        ap.error("--tune needs --split validation")
    if not args.calc_master.exists():
        raise SystemExit(f"{args.calc_master} not found: run python.analytics.calc_master (or pass --calc-master)")
    raw = json.loads(args.calc_master.read_bytes())

    work = args.work
    work.mkdir(parents=True, exist_ok=True)
    params = {"cache": CACHE_VERSION, "train_frac": args.train_frac, "test_frac": args.test_frac,
              "output_dir": str(args.output_dir.resolve()), "map": str(args.map.resolve())}
    stamp = work / "params.json"
    if args.fresh:
        for f in work.glob("*.parquet"):
            f.unlink()
        stamp.unlink(missing_ok=True)
    if stamp.exists() and json.loads(stamp.read_text(encoding="utf-8")) != params:
        raise SystemExit(f"{work} holds a run with {stamp.read_text(encoding='utf-8')}; pass --fresh or another --work")
    stamp.write_text(json.dumps(params), encoding="utf-8")

    name_map = pd.read_csv(args.map, dtype={"showdown_name": str})
    out = args.output_dir
    battles = split_battles(out, args.train_frac, args.test_frac)
    train_ids = battles.index[battles["split"] == "train"]
    split_ids = battles.index[battles["split"] == args.split]
    teams = _cached(work / "teams.parquet", "kept teams", lambda: load_teams(out, name_map, battles))
    won = team_results(teams, battles)
    battles = battles[["split"]]                                                    # memory: the rest is no longer needed
    component = _cached(work / "train_usage_component.parquet", "train usage component",
                        lambda: usage_component(out, name_map, battle_ids=train_ids))
    table = _cached(work / "train_duo_matchups.parquet", "train duo matchups",
                    lambda: duo_matchup_table(out, name_map, battle_ids=train_ids))
    top = top_duos(table)
    by_reg: dict = {}
    for (reg, _), duos in top.items():
        by_reg.setdefault(reg, set()).update(duos)
    events = _cached(work / f"events_{args.split}.parquet", f"{args.split} faced events",
                     lambda: faced_events(out, name_map, split_ids, by_reg))
    q = build_queries(events, teams, won, top, args.split)
    print(f"{len(q):,} queries ({q['team'].nunique():,} winning player-battles) in the {args.split} split")

    scoring = Scoring(candidates_of(component), duo_rows(table),
                      TypeValues(Mechanics(raw), common_sets(args.agg, sorted(component["regulation"].unique()))))
    if args.tune:
        weights, grid, searched = tune(q, scoring, max_teams=args.tune_max_teams)
        grid.to_csv(work / "tuning_grid.csv", index=False)
        rec = weights_record(weights, grid, searched, k=K, train_frac=args.train_frac, test_frac=args.test_frac,
                             max_teams=args.tune_max_teams)
        args.weights.write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
        print(f"weights {weights} (version {rec['version']}) -> {args.weights}")
        print(grid.sort_values("rank").head(10).to_string(index=False))
    if args.weights.exists():
        rec = load_duo_weights(args.weights)
        if (rec["train_frac"], rec["test_frac"]) != (args.train_frac, args.test_frac):
            raise SystemExit(f"{args.weights} was tuned on another split: tune again (--split validation --tune)")
        weights, label = rec["weights"], f"weights frozen after a grid search on the validation split (version {rec['version']})"
    elif args.split == "test":
        raise SystemExit(f"{args.weights} not found: tune first (--split validation --tune)")
    else:
        weights, label = dict(WEIGHTS), "placeholder weights, not tuned"

    hybrid = None
    if "hybrid" in args.scorers:
        pairs = _cached(work / "train_lift_pairs.parquet", "train lift pairs",
                        lambda: lift_component(out, name_map, train_ids))
        matchups = _cached(work / "train_matchup_pairs.parquet", "train matchup pairs",
                           lambda: matchup_component(out, name_map, train_ids))
        hybrid = hybrid_scorer(component, pairs[LIFT_COLUMNS], matchups[MATCHUP_COLUMNS],
                               load_weights(args.hybrid_weights)["weights"], mechanics=raw)
    ranks = query_ranks(q, scoring, args.scorers, weights, hybrid)
    m = report(ranks, K, args.min_test)
    m.to_csv(work / f"duo_evaluation_{args.split}.csv", index=False)
    text = _markdown(m, K, label, args.split)
    (work / f"duo_evaluation_{args.split}.md").write_text(text, encoding="utf-8")
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text, encoding="utf-8")
    shown = m[(~m["skipped"]) & (m["rating_band"] == "all")]
    print(shown[["scorer", "regulation", "test_teams", "queries", f"hit_at_{K}", "mrr"]].to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
