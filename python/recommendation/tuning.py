"""Grid search of the hybrid weights on the validation split (#55); the chosen weights are frozen in a versioned file.

Protocol (ADR in docs/ai-onboarding/10-ARCHITECTURE-DECISIONS.md): the train weeks build the components
(python.recommendation.evaluation), the validation weeks choose the weights, the test weeks are scored once with the
frozen weights. tune() reads the rows of `teams` whose split is "validation" and nothing else, so no weight is ever
chosen on a test team.

Grid: GRID, every combination of the four component weights. The usage weight is fixed at 1: the score is linear,
so multiplying every weight by the same positive number ranks the same, and the other weights are relative to usage.
Objective: MRR of the leave-one-out queries (python.recommendation.evaluation.leave_one_out) of the validation teams
in band 'all' (each team once; the band rows repeat the same teams), pooled over the regulations: a mean over queries,
never an average of per-regulation figures. At most `max_teams` validation teams per regulation are used (a seeded
sample, so the largest regulation does not decide alone and the search stays bounded); ties: higher Hit@k, then the
first combination in grid order (smaller weights first). The ranks are exactly those of the hybrid scorer
(python.recommendation.scorer.component_values), computed for every combination at once.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import itertools
import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from python.recommendation.scorer import COMPONENTS, ComponentTables, component_values

GRID = {"usage": (1.0,),
        "lift": (0.0, 0.003, 0.01, 0.03, 0.1, 0.3),
        "matchup": (0.0, 0.3, 1.0, 3.0, 10.0),
        "gaps": (0.0, 0.01, 0.03, 0.1, 0.3)}
TUNE_SPLIT, TUNE_BAND = "validation", "all"
MAX_TEAMS = 3000          # validation teams per regulation in the search (seeded sample)
SEED = 0
WEIGHTS_FILE = Path(__file__).with_name("hybrid_weights.json")
WEIGHTS_FILE_VERSION = 1
PLACEHOLDER = "placeholder"   # weights_version of the untuned scorer.WEIGHTS (export without a weights file)


def weights_label(version: str | None) -> str:
    """How the hybrid's weights were chosen, for the reports."""
    if version is None or version == PLACEHOLDER:
        return "placeholder weights, not tuned"
    return f"weights frozen after a grid search on the validation split (version {version})"


def weight_grid(grid: Mapping = GRID) -> list[dict]:
    """Every combination of the grid, in order (the last component varies fastest)."""
    return [dict(zip(COMPONENTS, w)) for w in itertools.product(*(grid[c] for c in COMPONENTS))]


def query_ranks(values: list, hidden: tuple, weights: np.ndarray) -> np.ndarray:
    """Rank of `hidden` (1-based, NaN = not ranked) for each weight column (weights: 4 x G, COMPONENTS order) among
    component_values() rows, as python.recommendation.evaluation._rank finds it in rank()'s order: a known form needs
    the exact member, a form-unknown hidden member is found by the first candidate of its species."""
    out = np.full(weights.shape[1], np.nan)
    if hidden[1] is None:
        h = [i for i, v in enumerate(values) if v[0][0] == hidden[0]]
    else:
        h = [i for i, v in enumerate(values) if v[0] == hidden]
    if not h:
        return out
    x = np.array([v[1:] for v in values], dtype=float)
    s = ((x[:, 0:1] * weights[0] + x[:, 1:2] * weights[1]) + x[:, 2:3] * weights[2]) + x[:, 3:4] * weights[3]
    sh = s[h]
    j = sh.argmax(axis=0)                                   # the first maximum: the earliest in tie order
    cols = np.arange(weights.shape[1])
    best, best_score = np.asarray(h)[j], sh[j, cols]
    pos = np.arange(len(values))[:, None]
    before = (s > best_score) | ((s == best_score) & (pos < best))
    return 1.0 + before.sum(axis=0)


@dataclass
class Tuning:
    weights: dict             # the chosen weights
    grid: pd.DataFrame        # one row per combination: weights, queries, teams, hit_at_k, mrr, rank (1 = chosen)
    teams: dict               # regulation -> validation teams searched
    k: int
    max_teams: int | None
    grid_spec: dict           # the grid searched (component -> values)
    seed: int


def tune(teams: pd.DataFrame, tables: ComponentTables, grid: Mapping = GRID, k: int = 10,
         max_teams: int | None = MAX_TEAMS, seed: int = SEED) -> Tuning:
    """Grid search on the validation teams (split == "validation"; no other row is read) in band 'all'."""
    from python.recommendation.evaluation import parse_members      # evaluation imports this module
    combos = weight_grid(grid)
    w = np.array([[c[name] for c in combos] for name in COMPONENTS], dtype=float)
    valid = teams.loc[teams["split"] == TUNE_SPLIT, ["regulation", "members"]]
    rr, hit, searched = np.zeros(len(combos)), np.zeros(len(combos)), {}
    queries = 0
    for reg, t in valid.groupby("regulation", sort=True):
        if max_teams is not None and len(t) > max_teams:
            t = t.sample(n=max_teams, random_state=seed)
        searched[reg] = len(t)
        for members in t["members"]:
            team = parse_members(members)
            for i, hidden in enumerate(team):
                context = team[:i] + team[i + 1:]
                r = query_ranks(component_values(context, reg, TUNE_BAND, tables=tables), hidden, w)
                ranked = ~np.isnan(r)
                rr[ranked] += 1.0 / r[ranked]
                hit += (r <= k)
                queries += 1
    if queries == 0:
        raise ValueError("no validation team to tune on: check the split fractions and the team table")
    g = pd.DataFrame(combos).assign(queries=queries, teams=sum(searched.values()),
                                    **{f"hit_at_{k}": hit / queries, "mrr": rr / queries})
    order = sorted(range(len(g)), key=lambda i: (-g["mrr"].iat[i], -g[f"hit_at_{k}"].iat[i], i))
    g["rank"] = 0
    g.loc[order, "rank"] = np.arange(1, len(g) + 1)
    return Tuning(dict(combos[order[0]]), g, searched, k, max_teams,
                  {c: tuple(grid[c]) for c in COMPONENTS}, seed)


# --- the frozen weights file ----------------------------------------------------------------------------------------
def weights_record(t: Tuning, *, train_frac: float, test_frac: float, mechanics_sha256: str | None) -> dict:
    """The frozen weights with how they were chosen; `version` = the first 12 hex digits of the SHA-256 of the
    record without `version` and `created`, so the same search gives the same version."""
    best = t.grid[t.grid["rank"] == 1].iloc[0]
    body = {"file_version": WEIGHTS_FILE_VERSION,
            "weights": {c: float(t.weights[c]) for c in COMPONENTS},
            "objective": f"MRR of the leave-one-out queries, band {TUNE_BAND}, pooled over the regulations",
            "split": TUNE_SPLIT, "k": t.k, "train_frac": train_frac, "test_frac": test_frac,
            "max_teams_per_regulation": t.max_teams, "seed": t.seed,
            "grid": {c: [float(v) for v in t.grid_spec[c]] for c in COMPONENTS},
            "validation": {"teams": {r: int(n) for r, n in sorted(t.teams.items())}, "queries": int(best["queries"]),
                           f"hit_at_{t.k}": round(float(best[f"hit_at_{t.k}"]), 6), "mrr": round(float(best["mrr"]), 6)},
            "mechanics_sha256": mechanics_sha256}
    version = hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()[:12]
    return {"version": version, "created": dt.date.today().isoformat(), **body}


def write_weights(path: Path, record: dict) -> None:
    Path(path).write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


def load_weights(path: Path) -> dict:
    """The frozen weights record; raises when it is not one (missing version or component weights)."""
    rec = json.loads(Path(path).read_text(encoding="utf-8"))
    weights = rec.get("weights") if isinstance(rec, dict) else None
    if (not isinstance(rec, dict) or rec.get("file_version") != WEIGHTS_FILE_VERSION or not rec.get("version")
            or not isinstance(weights, dict) or set(weights) != set(COMPONENTS)):
        raise ValueError(f"{path} is not a hybrid weights file (version {WEIGHTS_FILE_VERSION}, weights of "
                         f"{', '.join(COMPONENTS)}): run python.recommendation.evaluation --split validation --tune")
    return rec
