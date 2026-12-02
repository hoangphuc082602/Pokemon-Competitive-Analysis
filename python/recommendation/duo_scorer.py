"""Duo counter (#69 step 4a): ranks the candidate forms against one opposing on-field duo (definitions: Metrics.md).

Pure (no pandas, no I/O), like python.recommendation.duo_type, so it runs in pytest, in the evaluator and in Pyodide.

Inputs, for one duo of one regulation:
    candidates   members (species_id, poke_id; poke_id None = species only), in tie order (most used first): the forms
                 of the usage component of the regulation x band (n >= 100), plus the saved team's members
    rows         band -> member -> (battles, win_rate_vs_expected) of duo_matchup_stats for this duo (rows with
                 n >= 100 only, as the table holds them)
    type_values  member -> duo_type value in [-1, 1], None when the form is not in the master data

Showdown term: the first band of band_chain(band) that has a row for the member (the chosen band, then the pooled
high band 1400_plus for a high band, then 'all'); its deviation from the log5 expectation is shrunk towards 0 by n:
    shrunk = win_rate_vs_expected x battles / (battles + shrink_n)

Ranking, two groups (#69, decided 2026-12-02):
    1. candidates with a Showdown term, by  shrunk + w_type x type value   (type value None counts 0)
    2. the others, by type value alone (None last): flagged as having no Showdown data, never shown as 0
Ties keep the candidate order. The weights (w_type, shrink_n) are placeholders until tuned on the validation split
(step 4b). An association from observed battles plus a heuristic from the mechanics: not proof of a counter.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

HIGH_BANDS, HIGH_BAND = ("1400_1499", "1500_plus"), "1400_plus"   # as in python.analytics.duo_stats
WEIGHTS = {"type": 0.05, "shrink_n": 100.0}                       # placeholders (step 4b tunes them)

Member = tuple


@dataclass(frozen=True)
class Showdown:
    band: str                  # the population the row comes from (chosen band, 1400_plus or all)
    battles: int               # n: player-battles in which the candidate faced the duo
    deviation: float           # win_rate_vs_expected
    shrunk: float              # deviation x battles / (battles + shrink_n)


@dataclass(frozen=True)
class Counter:
    member: Member
    score: float | None        # group 1: shrunk + w_type x type; group 2: the type value (None when unknown)
    showdown: Showdown | None  # None: no Showdown data in any band of the chain (group 2)
    type_value: float | None


def band_chain(band: str) -> tuple:
    """Bands read in order for the Showdown term. Bands are never summed: the first one with a row is used."""
    if band == "all":
        return ("all",)
    if band in HIGH_BANDS:
        return (band, HIGH_BAND, "all")
    return (band, "all")


def showdown_term(rows: Mapping, member: Member, band: str, *, shrink_n: float) -> Showdown | None:
    """The member's row in the first band of the chain, shrunk; None when no band has one."""
    for b in band_chain(band):
        row = rows.get(b, {}).get(member)
        if row is not None:
            n, dev = int(row[0]), float(row[1])
            return Showdown(b, n, dev, dev * n / (n + shrink_n))
    return None


def _checked(weights: Mapping) -> tuple[float, float]:
    if set(weights) != set(WEIGHTS):
        raise ValueError(f"weights need exactly {sorted(WEIGHTS)}; got {sorted(weights)}")
    w_type, shrink_n = float(weights["type"]), float(weights["shrink_n"])
    if w_type < 0 or shrink_n < 0:
        raise ValueError(f"weights must be >= 0; got type {w_type}, shrink_n {shrink_n}")
    return w_type, shrink_n


def rank_counters(candidates: Sequence[Member], rows: Mapping, type_values: Mapping, band: str,
                  weights: Mapping = WEIGHTS) -> list[Counter]:
    """Every candidate, best first (see the module docstring)."""
    w_type, shrink_n = _checked(weights)
    with_data, type_only = [], []
    for m in candidates:
        t = type_values.get(m)
        s = showdown_term(rows, m, band, shrink_n=shrink_n)
        if s is None:
            type_only.append(Counter(m, t, None, t))
        else:
            with_data.append(Counter(m, s.shrunk + w_type * (t or 0.0), s, t))
    with_data.sort(key=lambda c: -c.score)                                     # stable: ties keep candidate order
    type_only.sort(key=lambda c: (c.score is None, -(c.score or 0.0)))
    return with_data + type_only
