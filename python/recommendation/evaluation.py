"""Evaluator of the v2.0 recommender (#51, #52, #53): temporal split, team dedup, leave-one-out Hit@k / MRR of
the baseline scorers (popularity, lift, Word2Vec) and the hybrid v1, side by side.

Population: completed VGC battles (python.analytics.pokemon_usage.load_scope) with an upload time; unit =
player-battle, one team per player-battle.

1. Temporal split, within each regulation, by UTC week (Monday start): weeks in time order go to train
   while the battles of the earlier weeks are < train_frac of the regulation, to test once they are
   >= 1 - test_frac, to validation in between. A week is never split, so a battle is in one split only.
2. Dedup: a player's (Showdown user id, per regulation) identical teams (same team-preview names) are one
   team, kept at its earliest battle; the later copies, in any split, are dropped (Bo3 games and team reuse
   are not independent).
3. Every scorer is trained on the train weeks only: the usage, lift and matchup components from every
   battle of those weeks, the Word2Vec corpus from the kept (deduplicated) train teams.
4. Leave-one-out on the test (or validation) teams: each member is hidden in turn, the scorer ranks
   candidates from the other members, candidates of a species already on the team are removed; the rank
   of the hidden member is kept (none when it is not ranked; a member of unknown form is matched on its
   species). Teams with 2-5 mapped members are scored too (the CLI prints the share with 6).
5. Hit@k and MRR per regulation x rating band (the player's own band; 'all' is scored separately), with
   the test size; cells under `min_test` test teams are listed as skipped with their size.

A member is (species_id, poke_id), poke_id None when the form is unknown (masked and never sent out, or
not in the master data): forms are kept apart, only the way the form is known (form_basis) is merged.
A scorer is any callable (team members, regulation, rating band) -> candidates, best first. Baselines:
popularity (usage in the cell), lift (species-level lift with the chosen members, pairs with n < 100 never
contribute), Word2Vec (similarity to the chosen members, one model per regulation). Hybrid v1:
python.recommendation.scorer (usage + lift + meta matchup + gaps), the same code as recommend();
the gaps component (#54) reads the calculator master data (--calc-master, calc_master.json).
6. Weights (#55): chosen on the validation split by grid search (--split validation --tune, python.recommendation.tuning),
   frozen in --weights (hybrid_weights.json, versioned); the test split is then scored once with them. A test run
   without that file refuses the hybrid unless --placeholder-weights is passed (the report then says so).
7. Secondary, correlational: win rate of the player-battles whose hidden member the hybrid ranks in its top k (the
   team played the suggested completion) against the band baseline (suggested_win_rates).

    python -m python.recommendation.evaluation --split validation --tune --work data/aggregates/evaluation
    python -m python.recommendation.evaluation --split test --work data/aggregates/evaluation \
        --report documents/recommendation_evaluation.md
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter, OrderedDict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from python.analytics.batches import battle_chunks
from python.analytics.matchup_stats import build_matchup_table
from python.analytics.partner_stats import build_partner_table
from python.analytics.pokemon_usage import form_keys, load_scope, rating_band
from python.analytics.regulation_registry import REGISTRY
from python.recommendation.components import usage_component
from python.recommendation.scorer import MIN_MATCHUP_COVERAGE, MIN_N, TOP_META, WEIGHTS, ComponentTables, rank
from python.recommendation.tuning import (MAX_TEAMS, WEIGHTS_FILE, load_weights, tune, weights_label, weights_record,
                                          write_weights)

HEADLINE = REGISTRY.evaluation_headline   # Champions Reg M-A: the headline of the report (#46)

MIN_PAIR_N = 100              # a pair seen on fewer teams never contributes (hide n < 100)
LIFT_COLUMNS = ["regulation", "rating_band", "species_a_id", "species_b_id", "teams_both", "lift"]
MATCHUP_COLUMNS = ["regulation", "rating_band", "species_a_id", "species_b_id", "battles", "win_rate_vs_expected"]
Member = tuple
Scorer = Callable[[Sequence[Member], str, str], Sequence[Member]]
WEEK = 7 * 86400
MONDAY = 3 * 86400            # 1970-01-01 was a Thursday
SPLITS = ("train", "validation", "test")
SCORERS = ("popularity", "lift", "word2vec", "hybrid")
CACHE_VERSION = 2       # 2: teams keep the train members (Word2Vec corpus), lift pairs and ranks per scorer
TEAM_COLUMNS = ["battle_id", "side", "regulation", "rating_band", "player", "week", "split", "team_key", "members"]


# --- split and teams -------------------------------------------------------------------------------------------
def split_battles(out_dir: Path, train_frac: float = 0.7, test_frac: float = 0.15) -> pd.DataFrame:
    """In-scope battles with an upload time, index battle_id (str): regulation, time, week, split, and
    p1/p2 rating and user (from load_scope)."""
    if not (0 < train_frac and 0 < test_frac and train_frac + test_frac <= 1):
        raise ValueError(f"need 0 < train_frac, 0 < test_frac, train_frac + test_frac <= 1; got {train_frac}, {test_frac}")
    scope = load_scope(out_dir)
    scope.index = scope.index.astype(str)
    t = pq.read_table(out_dir / "battle.parquet", columns=["battle_id", "upload_time"]).to_pandas()
    t = t.assign(battle_id=t["battle_id"].astype(str)).drop_duplicates("battle_id").set_index("battle_id")["upload_time"]
    scope["time"] = pd.to_numeric(t.reindex(scope.index), errors="coerce").astype(float).to_numpy()
    scope = scope[scope["time"].notna()].copy()
    scope["week"] = np.floor((scope["time"] + MONDAY) / WEEK).astype(int)
    per_week = scope.groupby(["regulation", "week"]).size().rename("battles").reset_index()
    per_week = per_week.sort_values(["regulation", "week"])
    total = per_week.groupby("regulation")["battles"].transform("sum")
    before = (per_week.groupby("regulation")["battles"].cumsum() - per_week["battles"]) / total
    eps = 1e-12
    per_week["split"] = np.where(before < train_frac - eps, "train",
                                 np.where(before >= 1 - test_frac - eps, "test", "validation"))
    scope = scope.join(per_week.set_index(["regulation", "week"])["split"], on=["regulation", "week"])
    return scope


def showdown_id(names) -> pd.Series:
    """Showdown user ids: lower case, letters and digits only ('Carol' and 'carol' are one user); None if empty."""
    uid = pd.Series(names, dtype=object).str.lower().str.replace(r"[^a-z0-9]", "", regex=True)
    return uid.where(uid.notna() & (uid != ""), None)


def load_teams(out_dir: Path, name_map: pd.DataFrame, battles: pd.DataFrame,
               keep_members: Iterable[str] = ("validation", "test")) -> pd.DataFrame:
    """One row per kept (deduplicated) player-battle with at least 2 mapped members (TEAM_COLUMNS).
    team_key = hash of the sorted team-preview names, mapped or not (the dedup identity); members = sorted
    'species_id:poke_id' tokens ('-' = form unknown), filled for the `keep_members` splits only (memory).
    Team slots are read in whole-battle chunks; slots whose name is not in the mapping are dropped."""
    index = pd.Index(battles.index)
    nm = name_map.drop_duplicates("showdown_name").set_index("showdown_name")
    species_of, poke_of = nm["species_id"].to_dict(), nm["poke_id"].to_dict()
    cols = ["battle_id", "player_side", "pokemon_name", "species_observed", "form_status"]
    path = out_dir / "battle_team_slot.parquet"
    missing = [c for c in cols if c not in pq.ParquetFile(path).schema_arrow.names]
    if missing:
        raise ValueError(f"{path} has no column(s) {', '.join(missing)}: a parse older than the form columns; "
                         "pass the --output-dir of a current parse")
    parts = []
    for df in battle_chunks(path, cols):
        pos = index.get_indexer(df["battle_id"].astype(str))
        df = df[pos >= 0].assign(pos=pos[pos >= 0]).reset_index(drop=True)
        if df.empty:
            continue
        sid, pid, _ = form_keys(df, species_of, poke_of)
        df = df.assign(sid=sid.to_numpy(), pid=pid.to_numpy(), name=df["pokemon_name"].astype(str))
        df = df.sort_values(["pos", "player_side", "name"])
        names = df.groupby(["pos", "player_side"], sort=False)["name"].agg(" ".join).rename("names")     # identity: every preview name
        mapped = df[df["sid"].notna()]
        pid_text = pd.Series(np.where(mapped["pid"].isna(), "-", mapped["pid"].fillna(0).astype(int).astype(str)),
                             index=mapped.index)
        mapped = mapped.assign(token=mapped["sid"].astype(int).astype(str) + ":" + pid_text)
        g = mapped.groupby(["pos", "player_side"], sort=False)
        part = pd.DataFrame({"members": g["token"].agg(" ".join), "size": g.size()}).join(names).reset_index()
        part = part[part["size"] >= 2]
        if part.empty:
            continue
        part["team_key"] = pd.util.hash_pandas_object(part["names"], index=False).to_numpy()
        part["split"] = battles["split"].to_numpy()[part["pos"].to_numpy()]
        part.loc[~part["split"].isin(list(keep_members)), "members"] = None
        parts.append(part[["pos", "player_side", "team_key", "split", "members"]])
    teams = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=["pos", "player_side", "team_key", "split", "members"])
    pos, is_p1 = teams["pos"].to_numpy(dtype=int), (teams["player_side"] == "p1").to_numpy()
    teams["battle_id"] = battles.index.to_numpy()[pos]
    teams["side"] = teams["player_side"]
    teams["regulation"] = battles["regulation"].to_numpy()[pos]
    teams["week"] = battles["week"].to_numpy()[pos]
    teams["time"] = battles["time"].to_numpy()[pos]
    teams["rating_band"] = rating_band(np.where(is_p1, battles["p1_rating"].to_numpy()[pos], battles["p2_rating"].to_numpy()[pos]))
    users = np.where(is_p1, battles["p1_user"].to_numpy()[pos], battles["p2_user"].to_numpy()[pos])
    teams["player"] = showdown_id(users).to_numpy()
    unknown = teams["player"].isna()                         # no user name: the player-battle is its own player
    teams.loc[unknown, "player"] = "?" + teams.loc[unknown, "battle_id"].astype(str) + "/" + teams.loc[unknown, "side"]
    teams = teams.sort_values(["time", "battle_id", "side"], kind="stable")
    teams = teams.drop_duplicates(["regulation", "player", "team_key"], keep="first")
    return teams[TEAM_COLUMNS].reset_index(drop=True)


def parse_members(members: str) -> tuple:
    """'727:727 892:-' -> ((727, 727), (892, None))."""
    out = []
    for tok in members.split():
        s, p = tok.split(":")
        out.append((int(s), None if p == "-" else int(p)))
    return tuple(out)


# --- scorers ---------------------------------------------------------------------------------------------------
def _members_by_usage(component: pd.DataFrame) -> dict:
    """(regulation, band) -> members of the usage component, most appearances first; ties by species_id then
    poke_id (unknown form last)."""
    c = component.assign(pid=component["poke_id"].astype("Float64"))
    g = c.groupby(["regulation", "rating_band", "species_id", "pid"], dropna=False)["appearances"].sum().reset_index()
    g = g.sort_values(["regulation", "rating_band", "appearances", "species_id", "pid"],
                      ascending=[True, True, False, True, True], na_position="last")
    return {(reg, band): [(int(s), None if pd.isna(p) else int(p)) for s, p in zip(cell["species_id"], cell["pid"])]
            for (reg, band), cell in g.groupby(["regulation", "rating_band"], sort=False)}


def popularity_scorer(component: pd.DataFrame) -> Scorer:
    """Ranks candidates by usage (appearances) in the regulation and band of the usage component, whatever
    the team; ties by species_id then poke_id (unknown form last). A cell absent from the component ranks
    nothing."""
    ranking = _members_by_usage(component)

    def scorer(team, regulation, band):
        return ranking.get((regulation, band), [])
    return scorer


def lift_component(out_dir: Path, name_map: pd.DataFrame, battle_ids: Iterable) -> pd.DataFrame:
    """Species-level partner lift (python.analytics.partner_stats, Metrics.md) of the given battles (the
    train split), pairs on at least MIN_PAIR_N teams only."""
    table, _ = build_partner_table(out_dir, name_map, min_support=MIN_PAIR_N, battle_ids=battle_ids)
    return table[LIFT_COLUMNS].reset_index(drop=True)


def _forms_by_usage(component: pd.DataFrame) -> dict:
    """(regulation, band) -> {species_id: [members of that species, most used first]}."""
    forms: dict = {}
    for cell, members in _members_by_usage(component).items():
        for m in members:
            forms.setdefault(cell, {}).setdefault(m[0], []).append(m)
    return forms


def lift_scorer(pairs: pd.DataFrame, component: pd.DataFrame) -> Scorer:
    """Ranks candidate species by the sum of their lift with the chosen members' species, in the regulation
    and band; pairs on fewer than MIN_PAIR_N teams never contribute, and a species without any such pair
    with the team is not ranked. Ties by species_id. Lift is species level: each species is expanded into
    its forms, most used first (usage component, same cell); a species absent from it is (species_id, None)."""
    p = pairs[pairs["teams_both"] >= MIN_PAIR_N]
    lifts: dict = {}
    for reg, band, a, b, lift in zip(p["regulation"], p["rating_band"], p["species_a_id"], p["species_b_id"], p["lift"]):
        cell = lifts.setdefault((reg, band), {})
        cell.setdefault(int(a), {})[int(b)] = float(lift)
        cell.setdefault(int(b), {})[int(a)] = float(lift)
    forms = _forms_by_usage(component)

    def scorer(team, regulation, band):
        cell, total = lifts.get((regulation, band), {}), {}
        taken = {m[0] for m in team}
        for s in taken:
            for cand, lift in cell.get(s, {}).items():
                if cand not in taken:
                    total[cand] = total.get(cand, 0.0) + lift
        cell_forms = forms.get((regulation, band), {})
        order = sorted(total, key=lambda s: (-total[s], s))
        return [m for s in order for m in cell_forms.get(s, [(s, None)])]
    return scorer


def matchup_component(out_dir: Path, name_map: pd.DataFrame, battle_ids: Iterable) -> pd.DataFrame:
    """Species-level team matchups (python.analytics.matchup_stats, Metrics.md) of the given battles (the
    train split), ordered pairs on at least MIN_PAIR_N battles only."""
    table = build_matchup_table(out_dir, name_map, min_support=MIN_PAIR_N, battle_ids=battle_ids)
    return table[MATCHUP_COLUMNS].reset_index(drop=True)


def hybrid_scorer(component: pd.DataFrame, pairs: pd.DataFrame, matchups: pd.DataFrame,
                  weights: dict = WEIGHTS, *, mechanics: dict | None = None) -> Scorer:
    """The hybrid (python.recommendation.scorer.rank: usage + lift + meta matchup, + gaps when the calculator
    master data `mechanics` is given) on the train components, in the order recommend() returns."""
    tables = ComponentTables(component, pairs, matchups, mechanics=mechanics)

    def scorer(team, regulation, band):
        return rank(team, regulation, band, tables=tables, weights=weights)
    return scorer


def _token(member: Member) -> str:
    return f"{member[0]}:{'-' if member[1] is None else member[1]}"


class TrainCorpus(Mapping):
    """regulation -> member-token lists of the kept (deduplicated) train teams, the Word2Vec corpus. The
    token lists of a regulation are built when it is read and not kept (memory: Python lists of every
    regulation at once do not fit a 16 GB machine); sizes() gives the team counts without building them."""

    def __init__(self, teams: pd.DataFrame):
        train = teams.loc[(teams["split"] == "train") & teams["members"].notna(), ["regulation", "members"]]
        self._rows = {reg: t["members"] for reg, t in train.groupby("regulation", sort=True)}

    def __getitem__(self, regulation):
        return self._rows[regulation].str.split().tolist()

    def __iter__(self):
        return iter(self._rows)

    def __len__(self):
        return len(self._rows)

    def sizes(self) -> dict:
        return {reg: len(m) for reg, m in self._rows.items()}


def train_corpus(teams: pd.DataFrame) -> TrainCorpus:
    """The Word2Vec corpus of the kept train teams, read one regulation at a time (TrainCorpus)."""
    return TrainCorpus(teams)


def word2vec_scorer(corpus: Mapping[str, Sequence[Sequence[str]]], *, cache_size: int = 4096, **train_kw) -> Scorer:
    """Ranks the vocabulary by cosine similarity to the mean of the chosen members' vectors (gensim
    most_similar), one Word2Vec model per regulation trained on `corpus[regulation]` (train teams, member
    tokens 'species_id:poke_id') with python.recommendation.word2vec_baseline.train_word2vec(**train_kw),
    lazily on the first query. The band is not used: one model serves every band. Candidates of a species on
    the team are removed; a team with no member in the vocabulary, a regulation without corpus, or a corpus
    with no token on min_count teams (default 100) ranks nothing. A baseline, not a validated recommender.

    Memory (a 16 GB machine): only the current regulation's model is kept (a regulation queried again after
    another is trained again, so query one regulation at a time), and at most `cache_size` rankings, least
    recently used dropped first; `scorer.cached()` gives the number held."""
    from python.recommendation.word2vec_baseline import train_word2vec

    min_count = train_kw.get("min_count", 100)
    current: dict = {"regulation": object(), "model": None, "members": {}}
    cache: OrderedDict = OrderedDict()

    def model_of(regulation):
        if current["regulation"] != regulation:
            current.update(regulation=regulation, model=None, members={})
            cache.clear()
            teams = corpus.get(regulation, [])
            counts = Counter(tok for team in teams for tok in team)
            if counts and max(counts.values()) >= min_count:
                model = train_word2vec(teams, **train_kw)
                current["model"] = model
                current["members"] = {tok: parse_members(tok)[0] for tok in model.wv.index_to_key}   # shared tuples
            del teams, counts
        return current["model"]

    def scorer(team, regulation, band):
        model = model_of(regulation)
        if model is None:
            return []
        members = current["members"]
        known = sorted({_token(m) for m in team} & members.keys())
        if not known:
            return []
        key = (tuple(known), frozenset(m[0] for m in team))
        if key in cache:
            cache.move_to_end(key)
            return cache[key]
        taken = key[1]
        similar = model.wv.most_similar(positive=known, topn=len(model.wv))
        ranked = [m for m in (members[tok] for tok, _ in similar) if m[0] not in taken]
        cache[key] = ranked
        if len(cache) > cache_size:
            cache.popitem(last=False)
        return ranked

    scorer.cached = lambda: len(cache)
    return scorer


# --- leave-one-out and metrics ---------------------------------------------------------------------------------
def _rank(ranked: Sequence[Member], hidden: Member, context: Sequence[Member]) -> int | None:
    """1-based rank of `hidden` once candidates of a species already on the team are removed. A hidden
    member of unknown form (poke_id None) is found by the first candidate of its species (species only);
    a known form needs the exact (species_id, poke_id)."""
    taken, rank, species_only = {m[0] for m in context}, 0, hidden[1] is None
    for cand in ranked:
        if cand[0] in taken:
            continue
        rank += 1
        if cand == hidden or (species_only and cand[0] == hidden[0]):
            return rank
    return None


def leave_one_out(teams: pd.DataFrame, scorer: Scorer) -> pd.DataFrame:
    """teams: columns regulation, rating_band (the player's own band), members (tuple of members).
    Each member is hidden in turn and ranked from the others, once with band 'all' and once with the
    team's own band. One row per query: regulation, rating_band, team (row label), hidden_species_id,
    hidden_poke_id, rank (NaN = not ranked)."""
    rows = []
    for team, reg, band, members in zip(teams.index, teams["regulation"], teams["rating_band"], teams["members"]):
        for b in ("all", band):
            for i, hidden in enumerate(members):
                context = members[:i] + members[i + 1:]
                rows.append((reg, b, team, hidden[0], hidden[1], _rank(scorer(context, reg, b), hidden, context)))
    out = pd.DataFrame(rows, columns=["regulation", "rating_band", "team", "hidden_species_id", "hidden_poke_id", "rank"])
    for c in ("hidden_species_id", "hidden_poke_id"):
        out[c] = out[c].astype("Int64")
    out["rank"] = out["rank"].astype("Float64")
    return out


def metrics(ranks: pd.DataFrame, k: int = 10, min_test: int = 100) -> pd.DataFrame:
    """Hit@k (share of queries ranked <= k) and MRR (mean reciprocal rank, 0 when not ranked) per regulation
    x rating band, with the test size (teams, queries). Cells with fewer than `min_test` test teams are kept
    as skipped rows with their size and no metric. 'all' is its own band, never a sum of the band rows."""
    r = ranks.assign(hit=(ranks["rank"] <= k).fillna(False).astype(float),
                     rr=(1 / ranks["rank"]).fillna(0.0).astype(float))
    m = (r.groupby(["regulation", "rating_band"])
         .agg(test_teams=("team", "nunique"), queries=("team", "size"), hit=("hit", "mean"), mrr=("rr", "mean"))
         .reset_index().rename(columns={"hit": f"hit_at_{k}"}))
    m["skipped"] = m["test_teams"] < min_test
    m.loc[m["skipped"], [f"hit_at_{k}", "mrr"]] = float("nan")
    return m


# --- end to end ------------------------------------------------------------------------------------------------
@dataclass
class Evaluation:
    metrics: pd.DataFrame      # per scorer x regulation x band: test size, Hit@k, MRR, train player-battles, skipped
    teams: pd.DataFrame        # kept teams of every split (TEAM_COLUMNS)
    component: pd.DataFrame    # usage component of the train weeks
    ranks: pd.DataFrame        # one row per scorer x leave-one-out query
    pairs: pd.DataFrame        # lift component of the train weeks (LIFT_COLUMNS; empty when neither lift nor hybrid)
    matchups: pd.DataFrame | None = None   # matchup component of the train weeks (MATCHUP_COLUMNS; empty without hybrid)


def evaluate_ranks(teams: pd.DataFrame, scorer: Scorer, split: str = "test") -> pd.DataFrame:
    """Leave-one-out on the kept teams of `split`, one regulation at a time."""
    parts = []
    sel = teams[teams["split"] == split]
    for _, t in sel.groupby("regulation", sort=True):
        parts.append(leave_one_out(t.assign(members=t["members"].map(parse_members)), scorer))
    return pd.concat(parts, ignore_index=True) if parts else leave_one_out(sel.iloc[:0], scorer)


def team_results(teams: pd.DataFrame, battles: pd.DataFrame) -> pd.Series:
    """Whether each kept team (row label of `teams`) won its player-battle (battles: split_battles, with p1_win)."""
    p1_win = battles["p1_win"].reindex(teams["battle_id"].astype(str))
    if p1_win.isna().any():
        raise ValueError(f"{int(p1_win.isna().sum())} team(s) whose battle is not in the split battles: the work dir "
                         "was built from another parse (pass --fresh)")
    p1_win = p1_win.astype(bool).to_numpy()
    return pd.Series(np.where(teams["side"].to_numpy() == "p1", p1_win, ~p1_win.astype(bool)).astype(bool),
                     index=teams.index)


def suggested_win_rates(ranks: pd.DataFrame, won: pd.Series, k: int = 10, min_n: int = MIN_PAIR_N) -> pd.DataFrame:
    """Secondary, correlational: per regulation x band, the win rate of the player-battles with a leave-one-out
    query whose hidden member the scorer ranks <= k (the team played a completion it suggests), of the others (a
    query not in the top k), and of every scored team (the band baseline), each counted once per player-battle (a
    team with both kinds of query is in both groups). ranks: leave-one-out rows of one scorer (`team` = row label
    of the teams table); won: team_results. A group under `min_n` player-battles has no win rate. Not a causal effect:
    popular teams win more or less for many reasons."""
    hit = (ranks["rank"] <= k).fillna(False).astype(bool).to_numpy()
    r = ranks[["regulation", "rating_band", "team"]].assign(hit=hit, won=won.reindex(ranks["team"]).to_numpy())
    cell = ["regulation", "rating_band"]

    def group(df, name):
        g = df.drop_duplicates(cell + ["team"]).groupby(cell)["won"].agg(["size", "mean"])
        return g.rename(columns={"size": f"{name}_player_battles", "mean": f"{name}_win_rate"})
    out = group(r, "test").join(group(r[r["hit"]], "suggested")).join(group(r[~r["hit"]], "other")).reset_index()
    for name in ("test", "suggested", "other"):
        n = out[f"{name}_player_battles"].fillna(0).astype(int)
        out[f"{name}_player_battles"] = n
        out.loc[n < min_n, f"{name}_win_rate"] = float("nan")
    for name in ("suggested", "other"):
        out[f"{name}_vs_baseline"] = out[f"{name}_win_rate"] - out["test_win_rate"]
    return out.rename(columns={"test_win_rate": "baseline_win_rate"})


def report(ranks: pd.DataFrame, component: pd.DataFrame, k: int = 10, min_test: int = 100) -> pd.DataFrame:
    """metrics() plus the `n` of the train component (player-battles of the regulation and band); a
    regulation of the train component without any test team is listed as skipped with size 0."""
    m = metrics(ranks, k, min_test)
    missing = sorted(set(component["regulation"]) - set(m["regulation"]))
    if missing:
        empty = pd.DataFrame({"regulation": missing, "rating_band": "all", "test_teams": 0, "queries": 0,
                              f"hit_at_{k}": float("nan"), "mrr": float("nan"), "skipped": True})
        m = pd.concat([m, empty], ignore_index=True).sort_values(["regulation", "rating_band"], ignore_index=True)
    n = component.groupby(["regulation", "rating_band"])["player_battles"].first().rename("train_player_battles")
    return m.join(n, on=["regulation", "rating_band"])


def baseline_report(ranks: pd.DataFrame, component: pd.DataFrame, k: int = 10, min_test: int = 100) -> pd.DataFrame:
    """report() of each scorer (ranks has a `scorer` column), one row per scorer x regulation x band."""
    parts = [report(r, component, k, min_test).assign(scorer=name) for name, r in ranks.groupby("scorer", sort=False)]
    m = pd.concat(parts, ignore_index=True)
    return m[["scorer"] + [c for c in m.columns if c != "scorer"]]


def make_scorers(names: Sequence[str], component: pd.DataFrame, pairs: pd.DataFrame, teams: pd.DataFrame,
                 word2vec_kw: dict | None = None, matchups: pd.DataFrame | None = None,
                 mechanics: dict | None = None, weights: Mapping | None = None) -> dict:
    """name -> scorer, every one trained on the train split only: popularity, lift and hybrid from the train
    components, Word2Vec from the kept train teams (train_corpus). weights: the hybrid's (None: scorer.WEIGHTS)."""
    unknown = sorted(set(names) - set(SCORERS))
    if unknown:
        raise ValueError(f"unknown scorer(s) {', '.join(unknown)}; choose from {', '.join(SCORERS)}")
    build = {"popularity": lambda: popularity_scorer(component),
             "lift": lambda: lift_scorer(pairs, component),
             "word2vec": lambda: word2vec_scorer(train_corpus(teams), **(word2vec_kw or {})),
             "hybrid": lambda: hybrid_scorer(component, pairs, matchups if matchups is not None
                                             else pd.DataFrame(columns=MATCHUP_COLUMNS),
                                             WEIGHTS if weights is None else weights, mechanics=mechanics)}
    return {name: build[name]() for name in names}


def evaluate(out_dir: Path, name_map: pd.DataFrame, train_frac: float = 0.7, test_frac: float = 0.15,
             split: str = "test", k: int = 10, min_test: int = 100, scorers: Sequence[str] = SCORERS,
             word2vec_kw: dict | None = None, mechanics: dict | None = None,
             weights: Mapping | None = None) -> Evaluation:
    """The baselines and the hybrid, end to end, in memory (the CLI runs the same steps with a resumable work dir).
    mechanics: calc_master.json as a dict, for the hybrid's gaps component (None: the hybrid has no gaps);
    weights: the hybrid's (None: scorer.WEIGHTS)."""
    battles = split_battles(out_dir, train_frac, test_frac)
    teams = load_teams(out_dir, name_map, battles, keep_members=SPLITS)
    train_ids = battles.index[battles["split"] == "train"]
    component = usage_component(out_dir, name_map, battle_ids=train_ids)
    pairs = (lift_component(out_dir, name_map, train_ids) if {"lift", "hybrid"} & set(scorers)
             else pd.DataFrame(columns=LIFT_COLUMNS))
    matchups = (matchup_component(out_dir, name_map, train_ids) if "hybrid" in scorers
                else pd.DataFrame(columns=MATCHUP_COLUMNS))
    ranks = pd.concat([evaluate_ranks(teams, scorer, split).assign(scorer=name)
                       for name, scorer in make_scorers(scorers, component, pairs, teams, word2vec_kw, matchups,
                                                        mechanics, weights).items()],
                      ignore_index=True)
    return Evaluation(baseline_report(ranks, component, k, min_test), teams, component, ranks, pairs, matchups)


# --- CLI (resumable: every step is cached in --work and reused when the split parameters match) -----------------
def _pct(v) -> str:
    return "hidden (n < 100)" if pd.isna(v) else f"{v:.1%}"


def _pp(v) -> str:
    return "-" if pd.isna(v) else f"{100 * v:+.1f} pp"


def _markdown(m: pd.DataFrame, k: int, params: dict, corpus_teams: dict | None = None,
              weights: Mapping | None = None, weights_text: str = weights_label(None),
              suggested: pd.DataFrame | None = None, tuned_teams: Mapping | None = None) -> str:
    """tuned_teams: validation teams per regulation the frozen weights were searched on (the weights file's
    validation.teams); a regulation of the report without any is named as not tuned on. None: placeholders."""
    w = dict(WEIGHTS if weights is None else weights)
    names = list(dict.fromkeys(m["scorer"]))
    lines = [f"# Recommendation evaluation: baselines and hybrid (Hit@{k} / MRR, {params['split']} split)", "",
             "Population: completed VGC battles with an upload time; unit = player-battle; identical teams of one "
             "player (per regulation) count once, at their earliest battle. Temporal split by UTC week within each "
             f"regulation: train {params['train_frac']:.0%} / test {params['test_frac']:.0%} of the battles "
             f"(validation in between); evaluated split: {params['split']}. Leave-one-out: each member of a test "
             "team is hidden and ranked from the others; candidates already on the team are excluded. "
             "Every scorer is trained on the train weeks only. Popularity = usage in the same regulation and band. "
             f"Lift = sum of the species-level lift of the candidate with each chosen member, pairs on fewer than "
             f"{MIN_PAIR_N} teams ignored (lift is co-occurrence, not synergy). Word2Vec = cosine similarity to the "
             f"chosen members, one model per regulation (every band) trained on the kept train teams, tokens on fewer "
             f"than {params['w2v_min_count']} teams dropped (a baseline, not a validated recommender). Hybrid = "
             f"{w['usage']:g} x usage + {w['lift']:g} x sum of (lift - 1) with the chosen members + "
             f"{w['matchup']:g} x usage-weighted mean of the win rate against the log5 expectation versus the "
             f"{TOP_META} most-used species (pairs on fewer than {MIN_PAIR_N} battles left out, never counted as 0) + "
             f"{w.get('gaps', 0.0):g} x gaps (rule-based role gap and type-weakness cover from the PokeAPI mechanics "
             "and the learnsets of the regulation's version group, in [0, 1]; a heuristic, not a measured effect); "
             f"{weights_text}; candidates with fewer than {MIN_PAIR_N} appearances are not ranked. "
             "Rating band = "
             f"the player's own; 'all' is scored on its own, never summed from the bands. Cells with fewer than "
             f"{params['min_test']} test teams are skipped.", ""]
    wide = m.pivot_table(index=["regulation", "rating_band"], columns="scorer", values=[f"hit_at_{k}", "mrr"],
                         dropna=False, aggfunc="first")
    size = m.groupby(["regulation", "rating_band"])[["test_teams", "queries", "train_player_battles", "skipped"]].first()
    head = " | ".join(f"Hit@{k} {n} | MRR {n}" for n in names)

    def verdict(reg):
        if not ("hybrid" in names and "popularity" in names and (reg, "all") in size.index) or size.loc[(reg, "all"), "skipped"]:
            return None
        out = []
        for metric, label in ((f"hit_at_{k}", f"Hit@{k}"), ("mrr", "MRR")):
            h, p = wide.loc[(reg, "all"), (metric, "hybrid")], wide.loc[(reg, "all"), (metric, "popularity")]
            out.append(f"{'beats' if h > p else 'does not beat'} popularity on {label} ({h:.3f} vs {p:.3f})")
        return "Band all: the hybrid " + " and ".join(out) + "."
    regs = list(size.index.get_level_values("regulation").unique())
    untuned = [] if tuned_teams is None else [r for r in regs if not tuned_teams.get(r)]

    def untuned_note(reg):
        return (f"The weights were not tuned on {reg}: it has no validation team (no week falls in its validation "
                "share), so the weights chosen on the other regulations are applied unchanged.")
    if untuned:
        lines += [f"Not tuned on: {', '.join(untuned)} (no validation team); the frozen weights, chosen on the other "
                  "regulations, are applied there unchanged.", ""]
    if HEADLINE in regs:
        r = size.loc[(HEADLINE, "all")] if (HEADLINE, "all") in size.index else None
        lines += [f"## Headline: Champions Reg M-A ({HEADLINE}), band all", ""]
        if r is None or r["skipped"]:
            lines += [f"Skipped: {0 if r is None else int(r['test_teams']):,} {params['split']} teams "
                      f"(fewer than {params['min_test']}).", ""]
        else:
            lines += [f"{int(r['test_teams']):,} {params['split']} teams, {int(r['queries']):,} queries; "
                      + "; ".join(f"{n}: Hit@{k} {wide.loc[(HEADLINE, 'all'), (f'hit_at_{k}', n)]:.3f}, "
                                  f"MRR {wide.loc[(HEADLINE, 'all'), ('mrr', n)]:.3f}" for n in names) + ".", ""]
            v = verdict(HEADLINE)
            if v:
                lines += [v, ""]
        if HEADLINE in untuned:
            lines += [untuned_note(HEADLINE), ""]
    else:
        lines += [f"Headline regulation {HEADLINE} (Champions Reg M-A) is not in this data.", ""]
    for reg, cell in size.groupby(level="regulation", sort=True):
        lines += [f"## {reg}", ""]
        if "word2vec" in names and corpus_teams is not None:
            lines += [f"Word2Vec corpus: {corpus_teams.get(reg, 0):,} kept train teams (every band; the train "
                      "player-battles column is the n of popularity and lift).", ""]
        lines += [ f"| rating band | test teams | queries | train player-battles | {head} |",
                  "|---|---:|---:|---:|" + "---:|" * (2 * len(names))]
        for (_, band), r in cell.iterrows():
            values = []
            for n in names:
                hit, mrr = wide.loc[(reg, band), (f"hit_at_{k}", n)], wide.loc[(reg, band), ("mrr", n)]
                values += ["skipped", "skipped"] if r["skipped"] else [f"{hit:.3f}", f"{mrr:.3f}"]
            train_n = "-" if pd.isna(r["train_player_battles"]) else f"{int(r['train_player_battles']):,}"
            lines.append(f"| {band} | {int(r['test_teams']):,} | {int(r['queries']):,} | {train_n} | {' | '.join(values)} |")
        lines.append("")
        v = verdict(reg)
        if v:
            lines += [v, ""]
        if reg in untuned:
            lines += [untuned_note(reg), ""]
    if suggested is not None and len(suggested):
        lines += ["## Secondary (correlational): win rate of suggested completions", "",
                  f"Per regulation x band, the win rate of the {params['split']} player-battles with a leave-one-out "
                  f"query whose hidden member the hybrid ranks in its top {k} (the team played a completion the "
                  "hybrid suggests) and of the others, against the band baseline (win rate of every scored "
                  f"{params['split']} team of that regulation and band). Each kept (deduplicated) team counts once, at "
                  "its earliest battle: the later games of a Bo3 set and reused teams are left out, so this is not "
                  "the band baseline of every player-battle. A team with both kinds of query counts in "
                  "both groups; groups under 100 player-battles are hidden. Correlation, not causation: it does not "
                  "show that following a suggestion wins games.", "",
                  "| regulation | rating band | player-battles | baseline | suggested (n) | suggested vs baseline "
                  "| other (n) | other vs baseline |",
                  "|---|---|---:|---:|---:|---:|---:|---:|"]
        for _, r in suggested.sort_values(["regulation", "rating_band"]).iterrows():
            lines.append(f"| {r['regulation']} | {r['rating_band']} | {int(r['test_player_battles']):,} | "
                         f"{_pct(r['baseline_win_rate'])} | {_pct(r['suggested_win_rate'])} "
                         f"({int(r['suggested_player_battles']):,}) | {_pp(r['suggested_vs_baseline'])} | "
                         f"{_pct(r['other_win_rate'])} ({int(r['other_player_battles']):,}) | "
                         f"{_pp(r['other_vs_baseline'])} |")
        lines.append("")
    return "\n".join(lines)


def scorer_settings(name: str, mechanics_sha256: str | None = None, weights: Mapping | None = None) -> dict:
    """The settings a scorer's cached ranks depend on beyond params.json (the hybrid's weights and
    constants, which the tuning changes, and the calc_master.json content of its gaps component);
    {} for the baselines."""
    if name != "hybrid":
        return {}
    return {"weights": dict(WEIGHTS if weights is None else weights), "top_meta": TOP_META, "min_n": MIN_N,
            "min_coverage": MIN_MATCHUP_COVERAGE, "mechanics_sha256": mechanics_sha256}


def _stale_ranks_dropped(rank_dir: Path, settings: dict) -> None:
    """Drops the cached ranks of rank_dir when they were made with other scorer settings, then records them."""
    stamp = rank_dir / "settings.json"
    if stamp.exists() and json.loads(stamp.read_text(encoding="utf-8")) != settings:
        print(f"{rank_dir.name}: settings changed, ranks computed again")
        for f in rank_dir.glob("*.parquet"):
            f.unlink()
    stamp.write_text(json.dumps(settings), encoding="utf-8")


def _cached(path: Path, label: str, build: Callable[[], pd.DataFrame]) -> pd.DataFrame:
    if path.exists():
        print(f"reusing {label}: {path}")
        return pd.read_parquet(path)
    df = build()
    df.to_parquet(path, index=False)
    return df


def frozen_weights(path: Path, train_frac: float, test_frac: float, mechanics_sha256: str | None) -> dict:
    """The weights record of `path`, checked against this run: tuned on the same split fractions (else raises)."""
    rec = load_weights(path)
    if (rec.get("train_frac"), rec.get("test_frac")) != (train_frac, test_frac):
        raise SystemExit(f"{path} was tuned with train {rec.get('train_frac')} / test {rec.get('test_frac')}, this run "
                         f"splits {train_frac} / {test_frac}: tune again on this split (--split validation --tune)")
    if rec.get("mechanics_sha256") != mechanics_sha256:
        print(f"note: {path} was tuned with another calc_master.json (gaps component); its weights are used as frozen")
    return rec


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Evaluation of the baselines and the hybrid (#51-#55): Hit@k / MRR report.")
    ap.add_argument("--output-dir", type=Path, default=Path("data/output"))
    ap.add_argument("--map", type=Path, default=Path("data/mapping/pokemon_name_map.csv"))
    ap.add_argument("--work", type=Path, default=Path("data/aggregates/evaluation"),
                    help="cache of each step (teams, train components, ranks per scorer) and the report")
    ap.add_argument("--train-frac", type=float, default=0.7)
    ap.add_argument("--test-frac", type=float, default=0.15)
    ap.add_argument("--split", default="test", choices=["validation", "test"])
    ap.add_argument("--k", type=int, default=10)
    ap.add_argument("--min-test", type=int, default=100, help="minimum test teams of a regulation x band cell")
    ap.add_argument("--scorers", nargs="+", default=list(SCORERS), choices=list(SCORERS))
    ap.add_argument("--w2v-min-count", type=int, default=100, help="Word2Vec: drop tokens on fewer train teams")
    ap.add_argument("--calc-master", type=Path, default=Path("web/public/data/calc_master.json"),
                    help="calculator master data (python.analytics.calc_master) of the hybrid's gaps component")
    ap.add_argument("--weights", type=Path, default=WEIGHTS_FILE,
                    help="frozen hybrid weights (python.recommendation.tuning): written by --tune, read otherwise")
    ap.add_argument("--tune", action="store_true",
                    help="grid search of the hybrid weights on the validation split (needs --split validation); "
                         "writes --weights and tuning_grid.csv in --work")
    ap.add_argument("--tune-max-teams", type=int, default=MAX_TEAMS,
                    help="validation teams per regulation in the grid search (seeded sample)")
    ap.add_argument("--placeholder-weights", action="store_true",
                    help="score the hybrid with the untuned scorer.WEIGHTS, ignoring --weights (the report says so)")
    ap.add_argument("--report", type=Path, help="also write the Markdown report there (e.g. documents/...)")
    ap.add_argument("--fresh", action="store_true", help="drop the cache of --work and start again")
    args = ap.parse_args(argv)
    hybrid = "hybrid" in args.scorers
    if args.tune and (args.split != "validation" or not hybrid or args.placeholder_weights):
        ap.error("--tune needs --split validation, the hybrid scorer and no --placeholder-weights")
    mechanics, mechanics_sha256 = None, None
    if hybrid:
        if not args.calc_master.exists():
            raise SystemExit(f"{args.calc_master} not found: run python.analytics.calc_master (or pass --calc-master)")
        raw = args.calc_master.read_bytes()
        mechanics, mechanics_sha256 = json.loads(raw), hashlib.sha256(raw).hexdigest()
    if args.w2v_min_count < MIN_PAIR_N:
        ap.error(f"--w2v-min-count must be >= {MIN_PAIR_N} (a token seen on fewer teams is not supported)")
    weights, weights_text, tuned_teams = dict(WEIGHTS), weights_label(None), None
    if hybrid and not args.tune and not args.placeholder_weights:
        if args.weights.exists():
            rec = frozen_weights(args.weights, args.train_frac, args.test_frac, mechanics_sha256)
            weights = dict(rec["weights"])
            weights_text, tuned_teams = weights_label(rec["version"]), rec.get("validation", {}).get("teams", {})
        elif args.split == "test":
            raise SystemExit(f"{args.weights} not found: tune the hybrid first (--split validation --tune), or pass "
                             "--placeholder-weights to score it untuned")
        else:
            print(f"{args.weights} not found: the hybrid is scored with the placeholder weights")

    work = args.work
    params = {"cache": CACHE_VERSION, "train_frac": args.train_frac, "test_frac": args.test_frac,
              "output_dir": str(args.output_dir.resolve()), "map": str(args.map.resolve()),
              "w2v_min_count": args.w2v_min_count}
    stamp = work / "params.json"
    if args.fresh:
        for f in [stamp, work / "teams.parquet", work / "train_usage_component.parquet", work / "train_lift_pairs.parquet",
                  work / "train_matchup_pairs.parquet",
                  *work.glob("ranks_*/*.parquet"), *work.glob("ranks_*/*/*.parquet")]:
            f.unlink(missing_ok=True)
    if stamp.exists() and json.loads(stamp.read_text(encoding="utf-8")) != params:
        raise SystemExit(f"{work} holds a run with {stamp.read_text(encoding='utf-8')}; pass --fresh or another --work")
    work.mkdir(parents=True, exist_ok=True)
    stamp.write_text(json.dumps(params), encoding="utf-8")
    name_map = pd.read_csv(args.map, dtype={"showdown_name": str})

    battles = None

    def load_battles():
        nonlocal battles
        if battles is None:
            battles = split_battles(args.output_dir, args.train_frac, args.test_frac)
            print("Battles per regulation and split:")
            print(battles.groupby(["regulation", "split"]).size().unstack(fill_value=0).to_string())
        return battles

    def train_ids():
        b = load_battles()
        return b.index[b["split"] == "train"]

    def build_teams():
        load_battles()
        return load_teams(args.output_dir, name_map, battles, keep_members=SPLITS)

    teams = _cached(work / "teams.parquet", "teams", build_teams)
    component = _cached(work / "train_usage_component.parquet", "train usage component",
                        lambda: usage_component(args.output_dir, name_map, battle_ids=train_ids()))
    pairs = (_cached(work / "train_lift_pairs.parquet", "train lift pairs",
                     lambda: lift_component(args.output_dir, name_map, train_ids()))
             if {"lift", "hybrid"} & set(args.scorers) else pd.DataFrame(columns=LIFT_COLUMNS))
    matchups = (_cached(work / "train_matchup_pairs.parquet", "train matchup pairs",
                        lambda: matchup_component(args.output_dir, name_map, train_ids()))
                if hybrid else pd.DataFrame(columns=MATCHUP_COLUMNS))
    print("\nKept (deduplicated) teams per regulation and split:")
    print(teams.groupby(["regulation", "split"]).size().unstack(fill_value=0).to_string())
    print(f"train lift pairs (>= {MIN_PAIR_N} teams): {len(pairs):,}; train matchup pairs (>= {MIN_PAIR_N} battles): "
          f"{len(matchups):,}")

    if args.tune:                                            # reads the validation teams only
        tuning = tune(teams, ComponentTables(component, pairs, matchups, mechanics=mechanics), k=args.k,
                      max_teams=args.tune_max_teams)
        tuning.grid.sort_values("rank").to_csv(work / "tuning_grid.csv", index=False)
        rec = weights_record(tuning, train_frac=args.train_frac, test_frac=args.test_frac, mechanics_sha256=mechanics_sha256)
        write_weights(args.weights, rec)
        weights = dict(rec["weights"])
        weights_text, tuned_teams = weights_label(rec["version"]), rec["validation"]["teams"]
        print(f"\ngrid search: {len(tuning.grid)} weight sets on {rec['validation']['queries']:,} validation queries "
              f"({', '.join(f'{r} {n:,} teams' for r, n in sorted(tuning.teams.items()))}); chosen {weights} "
              f"(MRR {rec['validation']['mrr']:.4f}, Hit@{args.k} {rec['validation'][f'hit_at_{args.k}']:.4f}); "
              f"written to {args.weights} (version {rec['version']}); grid: {work / 'tuning_grid.csv'}")

    evaluated = teams.loc[teams["split"] == args.split, "members"]
    full = evaluated.str.split().str.len().eq(6).mean() if len(evaluated) else float("nan")
    print(f"\n{args.split} teams with 6 mapped members: {full:.1%} of {len(evaluated):,} (2-5 are scored too)")
    scorers = make_scorers(args.scorers, component, pairs, teams, {"min_count": args.w2v_min_count}, matchups,
                           mechanics, weights)
    parts = []
    for name, scorer in scorers.items():                     # Word2Vec trains a regulation only when its ranks are not cached
        rank_dir = work / f"ranks_{args.split}" / name
        rank_dir.mkdir(parents=True, exist_ok=True)
        _stale_ranks_dropped(rank_dir, scorer_settings(name, mechanics_sha256, weights))
        for reg, t in teams[teams["split"] == args.split].groupby("regulation", sort=True):
            path = rank_dir / f"{re.sub(r'[^A-Za-z0-9_-]', '_', reg)}.parquet"
            r = _cached(path, f"ranks {name} {reg}",
                        lambda: leave_one_out(t.assign(members=t["members"].map(parse_members)), scorer))
            parts.append(r.assign(scorer=name))
    ranks = (pd.concat(parts, ignore_index=True) if parts
             else pd.concat([leave_one_out(teams.iloc[:0], s).assign(scorer=n) for n, s in scorers.items()], ignore_index=True))
    m = baseline_report(ranks, component, args.k, args.min_test)
    m.to_csv(work / "evaluation_baselines.csv", index=False)
    suggested = None
    if hybrid and len(ranks):
        suggested = suggested_win_rates(ranks[ranks["scorer"] == "hybrid"], team_results(teams, load_battles()), args.k)
        suggested.to_csv(work / "evaluation_suggested_win_rates.csv", index=False)
    md = _markdown(m, args.k, {**params, "split": args.split, "min_test": args.min_test},
                   train_corpus(teams).sizes(), weights, weights_text, suggested, tuned_teams)
    (work / "evaluation_baselines.md").write_text(md, encoding="utf-8")
    if args.report is not None:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(md, encoding="utf-8")
    print(f"\n{m.to_string(index=False)}")
    if suggested is not None:
        print(f"\nsecondary (correlational), win rate of suggested completions:\n{suggested.to_string(index=False)}")
    ranked = ranks.groupby("scorer", sort=False)["rank"].apply(lambda r: f"{r.notna().mean():.1%}")
    print(f"\nqueries ranked (hidden member among the candidates) of {len(ranks) // max(len(scorers), 1):,}: "
          f"{', '.join(f'{n} {v}' for n, v in ranked.items())}; report: {args.report or work / 'evaluation_baselines.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
