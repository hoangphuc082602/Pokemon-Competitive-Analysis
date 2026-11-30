"""Hybrid scorer v1 of the v2.0 recommender (#46, #53): recommend(team, regulation, band, k).

Pure: it reads the component tables passed in (ComponentTables) and does no I/O and no pandas, so the same
code runs in pytest, in the evaluator and later in Pyodide. A table is any column mapping (a DataFrame or a
dict of lists, e.g. from JSON). A member is (species_id, poke_id), poke_id None when the form is unknown.

Candidates: the species/forms of the usage component in the regulation and band with n >= MIN_N
appearances (BR-10), minus every species already on the team (species clause). A candidate never comes from
another regulation or from the lift / matchup tables alone. Score = sum of the weighted components; each
component is returned with its `n`, and the weighted contributions add up to the score:

1. usage   = appearances / player-battles of the cell (form level).
2. lift    = sum over the chosen members' species of (lift - 1) with the candidate's species, pairs on at
             least MIN_N teams only (species level). A pair below that, or never seen, adds 0 (no evidence of
             co-occurrence beyond chance). Lift is co-occurrence, not synergy.
3. matchup = mean of win_rate_vs_expected (win rate of the candidate's teams against teams with the
             opponent, minus the log5 expectation; python.analytics.matchup_stats) over the TOP_META most-used
             species of the cell (the candidate's own species left out), weighted by their usage share, pairs
             on at least MIN_N battles only. A missing pair is listed in `missing` and left out of the mean,
             never counted as 0; coverage = usage weight of the pairs present / weight of every opponent, and
             low_coverage flags coverage < MIN_MATCHUP_COVERAGE. With no pair at all, value is None and the
             contribution 0. Team-level and correlational: not proof of a counter.
4. gaps    = role gap and type-weakness cover in [0, 1] (python.recommendation.team_gaps, #54): rule-based, from
             the mechanics (calc_master.json passed as ComponentTables(mechanics=...)) and the learnsets of the
             regulation's version group; no `n` (no Showdown statistic). Without mechanics, Candidate.gaps is
             None and the contribution 0; a weights mapping without "gaps" gives it weight 0.

WEIGHTS are placeholders: the evaluated weights are chosen on the validation split and frozen in hybrid_weights.json
(python.recommendation.tuning, #55); component_values() gives the unweighted values the grid search scores.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import NamedTuple

from python.recommendation.team_gaps import GapCover, Mechanics, TeamGaps

MIN_N = 100
TOP_META = 20
MIN_MATCHUP_COVERAGE = 0.5
WEIGHTS = MappingProxyType({"usage": 1.0, "lift": 0.1, "matchup": 1.0, "gaps": 0.05})   # placeholders, not tuned; read-only
COMPONENTS = ("usage", "lift", "matchup", "gaps")
SWAP_THRESHOLD = 0.05     # score gain a member swap must exceed (#57); a placeholder, not tuned
GAPS_CACHE = 4096         # distinct team gaps of a cell whose candidate values are kept


@dataclass(frozen=True)
class Usage:
    share: float
    appearances: int
    n: int                    # player-battles of the regulation and band


@dataclass(frozen=True)
class PairLift:
    species_id: int           # the chosen member's species
    lift: float
    n: int                    # teams with both


@dataclass(frozen=True)
class Lift:
    value: float
    pairs: list = field(default_factory=list)          # PairLift of the supported pairs


@dataclass(frozen=True)
class PairMatchup:
    species_id: int           # the opponent's species
    vs_expected: float        # win rate minus the log5 expectation
    n: int                    # battles
    weight: float             # the opponent's usage share


@dataclass(frozen=True)
class Matchup:
    value: float | None
    coverage: float
    low_coverage: bool
    pairs: list = field(default_factory=list)          # PairMatchup of the pairs present
    missing: list = field(default_factory=list)        # opponent species without a supported pair


@dataclass(frozen=True)
class Candidate:
    species_id: int
    poke_id: int | None
    score: float
    contributions: dict       # component -> weighted value; they add up to the score
    usage: Usage
    lift: Lift
    matchup: Matchup
    gaps: GapCover | None = None                       # None without mechanics


def _opt_int(v):
    """int, or None for None / NaN / pd.NA (no pandas import)."""
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


class _Cell:
    """The candidates and the team-independent component values of one regulation x band."""

    def __init__(self, usage_rows: dict, n: int, top_meta: int, species_totals: dict | None = None):
        self.n = n
        # (member, appearances) most used first; ties by species_id, poke_id (unknown form last)
        order = sorted(usage_rows.items(), key=lambda kv: (-kv[1], kv[0][0], kv[0][1] is None, kv[0][1] or 0))
        self.candidates = [(m, a) for m, a in order if a >= MIN_N]
        species: dict = {}
        if species_totals is not None:
            species = species_totals
        else:
            for (s, _), a in usage_rows.items():
                species[s] = species.get(s, 0) + a
        top = sorted(species.items(), key=lambda kv: (-kv[1], kv[0]))[:top_meta]
        self.meta = {s: a / n for s, a in top}              # opponent species -> usage share (weight)
        self.lift: dict = {}                                 # species -> {species: (lift, teams_both)}
        self.matchup: dict = {}                              # candidate species -> {opponent: (vs_expected, battles)}
        self._matchups: dict = {}
        self._base: dict = {}
        self._gaps: dict = {}                                # (TeamGaps.key, weight) -> {member: weighted value}

    def gaps_of(self, gaps: TeamGaps, weight: float) -> dict:
        """Weighted gaps value of every candidate, computed once per distinct team gaps (TeamGaps.key)."""
        key = (gaps.key, weight)
        if key not in self._gaps:
            if len(self._gaps) >= GAPS_CACHE:
                self._gaps.clear()
            self._gaps[key] = {m: weight * (gaps.cover_of(*m).value or 0.0) for m, _ in self.candidates}
        return self._gaps[key]

    def base(self, weights) -> list:
        """[(member, appearances, weighted usage, weighted matchup)] of the candidates: the team-independent
        part of the score, computed once per weights."""
        key = (weights["usage"], weights["matchup"])
        if key not in self._base:
            self._base[key] = [(m, a, weights["usage"] * (a / self.n),
                                weights["matchup"] * (self.matchup_of(m[0]).value or 0.0))
                               for m, a in self.candidates]
        return self._base[key]

    def matchup_of(self, species_id: int) -> Matchup:
        if species_id not in self._matchups:
            rows = self.matchup.get(species_id, {})
            opponents = [(o, w) for o, w in self.meta.items() if o != species_id]
            pairs = [PairMatchup(o, rows[o][0], rows[o][1], w) for o, w in opponents if o in rows]
            total, present = sum(w for _, w in opponents), sum(p.weight for p in pairs)
            value = sum(p.weight * p.vs_expected for p in pairs) / present if present > 0 else None
            coverage = present / total if total > 0 else 0.0
            self._matchups[species_id] = Matchup(value, coverage, coverage < MIN_MATCHUP_COVERAGE, pairs,
                                                 [o for o, _ in opponents if o not in rows])
        return self._matchups[species_id]


class ComponentTables:
    """The component tables of every regulation x band, indexed once.

    usage:   regulation, rating_band, species_id, poke_id, appearances, player_battles (the usage component;
             rows of one member with several form_basis are added up)
    lift:    regulation, rating_band, species_a_id, species_b_id, teams_both, lift (pairs, either order)
    matchup: regulation, rating_band, species_a_id, species_b_id, battles, win_rate_vs_expected (ordered
             pairs, a = the candidate's team; only rows against a top_meta opponent are kept)
    meta:    optional regulation, rating_band, species_id, appearances: the species totals the opponents are
             taken from (the top_meta most used of each cell) instead of the usage rows. The web export passes
             them because it drops usage members below MIN_N (BR-10) while the species totals still count them.
    mechanics: optional calculator master data (calc_master.json as a dict) of the gaps component.
    """

    def __init__(self, usage, lift, matchup, *, top_meta: int = TOP_META, meta=None, mechanics=None):
        self.mechanics = None if mechanics is None else Mechanics(mechanics)
        rows: dict = {}
        n: dict = {}
        for reg, band, s, p, a, pb in zip(usage["regulation"], usage["rating_band"], usage["species_id"],
                                          usage["poke_id"], usage["appearances"], usage["player_battles"]):
            cell = rows.setdefault((reg, band), {})
            m = (int(s), _opt_int(p))
            cell[m] = cell.get(m, 0) + int(a)
            n[(reg, band)] = int(pb)
        totals: dict | None = None
        if meta is not None:
            totals = {key: {} for key in rows}
            for reg, band, s, a in zip(meta["regulation"], meta["rating_band"], meta["species_id"], meta["appearances"]):
                if (reg, band) in totals:
                    totals[(reg, band)][int(s)] = totals[(reg, band)].get(int(s), 0) + int(a)
        self.cells = {key: _Cell(r, n[key], top_meta, None if totals is None else totals[key])
                      for key, r in rows.items()}
        for reg, band, a, b, teams, value in zip(lift["regulation"], lift["rating_band"], lift["species_a_id"],
                                                 lift["species_b_id"], lift["teams_both"], lift["lift"]):
            cell = self.cells.get((reg, band))
            if cell is None or int(teams) < MIN_N:
                continue
            cell.lift.setdefault(int(a), {})[int(b)] = (float(value), int(teams))
            cell.lift.setdefault(int(b), {})[int(a)] = (float(value), int(teams))
        for reg, band, a, b, battles, vs in zip(matchup["regulation"], matchup["rating_band"], matchup["species_a_id"],
                                                matchup["species_b_id"], matchup["battles"], matchup["win_rate_vs_expected"]):
            cell = self.cells.get((reg, band))
            if cell is None or int(battles) < MIN_N or int(b) not in cell.meta:
                continue
            cell.matchup.setdefault(int(a), {})[int(b)] = (float(vs), int(battles))


def _lift_sums(cell: _Cell, taken: set) -> dict:
    total: dict = {}
    for s in taken:
        for cand, (value, _) in cell.lift.get(s, {}).items():
            total[cand] = total.get(cand, 0.0) + (value - 1.0)
    return total


def _contributions(usage: float, lift: float, matchup: float | None, gaps: float | None, weights) -> dict:
    return {"usage": weights["usage"] * usage, "lift": weights["lift"] * lift,
            "matchup": weights["matchup"] * (matchup if matchup is not None else 0.0),
            "gaps": weights.get("gaps", 0.0) * (gaps if gaps is not None else 0.0)}


class _Scored(NamedTuple):
    cell: _Cell | None
    taken: set                # species already on the team
    gaps: TeamGaps | None     # None without mechanics
    rows: list                # [(score, member, appearances, lift sum)] best first


def rank(team, regulation: str, band: str, *, tables: ComponentTables, weights=WEIGHTS) -> list:
    """Every candidate member, best first (the fast path the evaluator uses; same order as recommend)."""
    return [m for _, m, _, _ in _scored(team, regulation, band, tables, weights).rows]


def _scored(team, regulation, band, tables, weights) -> _Scored:
    """Rows best first; ties by usage, species_id, poke_id with the unknown form last."""
    cell = tables.cells.get((regulation, band))
    if cell is None:
        return _Scored(None, set(), None, [])
    taken = {int(m[0]) for m in team}
    lifts = _lift_sums(cell, taken)
    gaps = None if tables.mechanics is None else TeamGaps(tables.mechanics, [(int(s), p) for s, p in team], regulation)
    w_gaps = weights.get("gaps", 0.0)
    gap_values = cell.gaps_of(gaps, w_gaps) if gaps is not None and w_gaps else {}
    scored, w_lift = [], weights["lift"]
    for m, a, usage, matchup in cell.base(weights):
        if m[0] in taken:
            continue
        lift = lifts.get(m[0], 0.0)
        scored.append((usage + w_lift * lift + matchup + gap_values.get(m, 0.0), m, a, lift))   # = sum of _contributions
    scored.sort(key=lambda r: (-r[0], -r[2], r[1][0], r[1][1] is None, r[1][1] or 0))
    return _Scored(cell, taken, gaps, scored)


def component_values(team, regulation: str, band: str, *, tables: ComponentTables) -> list:
    """[(member, usage, lift, matchup, gaps)] of every candidate rank() orders for this team, unweighted (matchup and
    gaps 0.0 when None, gaps 0.0 without mechanics), in its tie order (appearances first, then species_id, poke_id
    with the unknown form last). For any weights w, rank() sorts them by
    ((w_usage x usage + w_lift x lift) + w_matchup x matchup) + w_gaps x gaps, the same float operations in the same
    order, ties kept in this order: the grid search (python.recommendation.tuning) scores many weights at once."""
    cell = tables.cells.get((regulation, band))
    if cell is None:
        return []
    taken = {int(m[0]) for m in team}
    lifts = _lift_sums(cell, taken)
    gaps = None if tables.mechanics is None else TeamGaps(tables.mechanics, [(int(s), p) for s, p in team], regulation)
    gap_values = cell.gaps_of(gaps, 1.0) if gaps is not None else {}
    return [(m, a / cell.n, lifts.get(m[0], 0.0), cell.matchup_of(m[0]).value or 0.0, gap_values.get(m, 0.0))
            for m, a in cell.candidates if m[0] not in taken]


def recommend(team, regulation: str, band: str, k: int | None = 10, *, tables: ComponentTables,
              weights=WEIGHTS) -> list:
    """The k best candidates (all when k is None) with their per-component scores and n. An unknown
    regulation or band gives []."""
    s = _scored(team, regulation, band, tables, weights)
    return [_candidate(s, row, weights) for row in (s.rows if k is None else s.rows[:k])]


def _candidate(s: _Scored, row, weights) -> Candidate:
    _, m, a, lift = row
    cell = s.cell
    pairs = [PairLift(t, *cell.lift[m[0]][t]) for t in sorted(s.taken) if t in cell.lift.get(m[0], {})]
    matchup = cell.matchup_of(m[0])
    cover = None if s.gaps is None else s.gaps.cover_of(*m)
    contributions = _contributions(a / cell.n, lift, matchup.value, None if cover is None else cover.value, weights)
    return Candidate(m[0], m[1], sum(contributions.values()), contributions,
                     Usage(a / cell.n, a, cell.n), Lift(lift, pairs), matchup, cover)


@dataclass(frozen=True)
class Swap:
    member_out: Candidate     # the member, scored as a completion of the other members
    candidate_in: Candidate   # the best other candidate for the same slot
    gain: float               # candidate_in.score - member_out.score (> the threshold)


def suggest_swaps(team, regulation: str, band: str, threshold: float = SWAP_THRESHOLD, *, tables: ComponentTables,
                  weights=WEIGHTS) -> list:
    """Swaps worth suggesting, largest gain first (#57). For each member m: drop m, rank the completions of the other
    members (recommend's candidates and order, so the species clause holds against them), and compare m's own score
    there with the best candidate other than m; a swap only when the gain is > threshold. A member that is not a
    candidate of the cell (n < MIN_N appearances, unknown in the cell, or its species twice on the team) has no
    score and is never swapped out: unscored_members() lists them. No separate metric: the completion it reuses
    is the one the leave-one-out evaluation measures."""
    out = []
    for i, m in enumerate(team):
        member = (int(m[0]), _opt_int(m[1]))
        s = _scored(team[:i] + team[i + 1:], regulation, band, tables, weights)
        own = next((r for r in s.rows if r[1] == member), None)
        best = next((r for r in s.rows if r[1] != member), None)
        if own is None or best is None or best[0] - own[0] <= threshold:
            continue
        a, b = _candidate(s, own, weights), _candidate(s, best, weights)
        out.append(Swap(a, b, b.score - a.score))
    out.sort(key=lambda w: -w.gain)
    return out


def unscored_members(team, regulation: str, band: str, *, tables: ComponentTables) -> list:
    """Members suggest_swaps never swaps out: not a candidate of the cell (n < MIN_N appearances or unknown in it), or
    their species is on the team twice (the species clause leaves them no slot)."""
    cell = tables.cells.get((regulation, band))
    known = set() if cell is None else {m for m, _ in cell.candidates}
    members = [(int(s), _opt_int(p)) for s, p in team]
    species = [m[0] for m in members]
    return [m for m in members if m not in known or species.count(m[0]) > 1]
