"""On-field duos: two species of one side on the field at the same time (#69; definitions: Metrics.md).

    python -m python.analytics.duo_stats --output-dir data/output

Population: completed VGC battles (same scope as pokemon_usage). Unit: the player-battle. Species level (all
forms of a species together). battle_field_state holds the active Pokémon of each slot at the start of every
turn, by nickname; the nickname is mapped to its species through the same player's battle_leads / battle_switch
rows. A Pokémon that fainted on turn t is not on the field in later snapshots (the parser keeps a fainted
Pokémon in its slot when no replacement is left).

Output grain: regulation x rating_band x species_a_id < species_b_id x turns_together, with
    battles = player-battles in which the pair was on the field together for exactly that many turns
    wins    = those player-battles that the side won
turns_together is capped at MAX_TURNS (MAX_TURNS means 'MAX_TURNS or more'). The duo count of a minimum number
of turns T is the sum of battles over turns_together >= T. Each side counts in its own rating band; 'all' is
added. Turns are never a unit of count: they only filter incidental pairs.
--matchups builds the candidate x opposing duo table instead (duo_matchup_table, duo_matchup_stats.parquet).
The written duo_turn_counts table is a raw intermediate (every n, so that any T can be derived); it is never displayed as is:
duos with n < 100 are hidden downstream.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from python.analytics.batches import battle_chunks
from python.analytics.partner_stats import BAND_CODES, BAND_NAMES
from python.analytics.pokemon_usage import load_scope, rating_band, restrict_scope, species_labels, wilson

MAX_TURNS = 20
MIN_TURNS = 2          # T: a duo shares >= 2 turn starts; a candidate faces it at >= 2 turn starts (#69, from real data)
HIGH_BANDS, HIGH_BAND = ("1400_1499", "1500_plus"), "1400_plus"   # pooled high band of the duo matchup (#69)
TOP_DUOS = 20          # K: the most frequent duos of a regulation x band (fewer when fewer have n >= 100)
KEYS = ["reg", "band", "a", "b", "turns"]
FIELD_COLS = ["battle_id", "turn_no", "p1_left", "p1_right", "p2_left", "p2_right"]
_MIX = np.uint64(0x9E3779B97F4A7C15)


def _key(team: np.ndarray, nickname) -> np.ndarray:
    """One uint64 per (team, nickname): the nickname hash mixed with the team number."""
    nick = pd.util.hash_array(pd.Series(nickname, dtype=object).fillna("").astype(str).to_numpy(dtype=object))
    return (team.astype(np.uint64) * _MIX) ^ nick


def _stream(path: Path, columns: list[str], battle_ids: pa.Array, batch_size: int = 1_000_000):
    """In-scope rows of an event table, batch by batch (flat memory), as pandas with object strings."""
    for batch in pq.ParquetFile(path).iter_batches(columns=columns, batch_size=batch_size):
        sel = batch.filter(pc.is_in(pc.cast(batch.column("battle_id"), pa.string()), value_set=battle_ids))
        if sel.num_rows:
            df = sel.to_pandas()
            yield df.assign(**{c: df[c].astype(object) for c in df.columns if c != "turn_no"})


def _team_of(df: pd.DataFrame, user_team: pd.DataFrame) -> pd.DataFrame:
    return df.merge(user_team, on=["battle_id", "username"], how="inner")


def nickname_species(out_dir: Path, species_of: dict, battle_ids: pa.Array, user_team: pd.DataFrame):
    """(key index, species ids, checks): species of each (team, nickname) seen in leads or switches.
    A key seen with two species is ambiguous and left out."""
    parts, unmapped = [], 0
    for table in ("battle_leads", "battle_switch"):
        for df in _stream(out_dir / f"{table}.parquet", ["battle_id", "username", "pokemon_name", "species"], battle_ids):
            df = _team_of(df, user_team)
            sid = df["species"].map(species_of)
            unmapped += int(sid.isna().sum())
            ok = sid.notna().to_numpy()
            parts.append(pd.DataFrame({"key": _key(df["team"].to_numpy()[ok], df["pokemon_name"].to_numpy()[ok]),
                                       "sid": sid[ok].astype(int).to_numpy()}).drop_duplicates())
    names = pd.concat(parts, ignore_index=True).drop_duplicates() if parts else pd.DataFrame({"key": [], "sid": []})
    dup = names["key"].duplicated(keep=False)
    names = names[~dup]
    return pd.Index(names["key"].to_numpy()), names["sid"].to_numpy(), {
        "species_not_in_map": unmapped, "ambiguous_nicknames": int(dup.sum())}


def faint_turns(out_dir: Path, battle_ids: pa.Array, user_team: pd.DataFrame):
    """(key index, first faint turn) of each (team, nickname) that fainted."""
    parts = []
    for df in _stream(out_dir / "battle_faint.parquet", ["battle_id", "turn_no", "username", "pokemon_name"], battle_ids):
        df = _team_of(df, user_team)
        parts.append(pd.DataFrame({"key": _key(df["team"].to_numpy(), df["pokemon_name"].to_numpy()),
                                   "turn": df["turn_no"].astype(float).to_numpy()}))
    if not parts:
        return pd.Index(np.array([], dtype=np.uint64)), np.array([])
    f = pd.concat(parts, ignore_index=True).groupby("key")["turn"].min()
    return pd.Index(f.index.to_numpy()), f.to_numpy()


class _Field:
    """The in-scope battles (team = 2 x battle position + side, p1 = 0) and their on-field species per turn start."""

    def __init__(self, out_dir: Path, name_map: pd.DataFrame, battle_ids=None):
        scope = restrict_scope(load_scope(out_dir), battle_ids, out_dir)
        self.out_dir, self.n_teams = out_dir, 2 * len(scope)
        self.index = pd.Index(scope.index.astype(str))
        reg_cat = scope["regulation"].astype("category")
        self.regs = reg_cat.cat.categories.to_numpy()
        p1_win = scope["p1_win"].to_numpy().astype(bool)
        self.team_reg = np.repeat(reg_cat.cat.codes.to_numpy(), 2)
        self.team_won = np.column_stack([p1_win, ~p1_win]).ravel().astype(int)
        self.team_band = np.column_stack([[BAND_CODES[b] for b in rating_band(scope["p1_rating"])],
                                          [BAND_CODES[b] for b in rating_band(scope["p2_rating"])]]).ravel()
        pos = np.arange(len(scope))
        user_team = pd.DataFrame({
            "battle_id": np.concatenate([self.index.to_numpy(), self.index.to_numpy()]).astype(object),
            "username": np.concatenate([scope["p1_user"].to_numpy(), scope["p2_user"].to_numpy()]).astype(object),
            "team": np.concatenate([pos * 2, pos * 2 + 1])}).dropna()
        user_team = user_team.drop_duplicates(["battle_id", "username"], keep=False)   # same name on both sides: side unknown
        battle_ids = pa.array(self.index.to_numpy().astype(object), type=pa.string())
        species_of = name_map.dropna(subset=["species_id"]).drop_duplicates("showdown_name").set_index("showdown_name")["species_id"].to_dict()
        self.names, self.name_sid, self.checks = nickname_species(out_dir, species_of, battle_ids, user_team)
        self.fainted, self.faint_turn = faint_turns(out_dir, battle_ids, user_team)
        self.checks.update(slots=0, unresolved_slots=0, player_battles=self.n_teams)

    def _resolve(self, team, nickname, turn):
        """Species id of each slot, -1 when empty, unknown or fainted before this turn."""
        k = _key(team, nickname)
        i = self.names.get_indexer(k)
        sid = np.where(i >= 0, self.name_sid[np.maximum(i, 0)], -1) if len(self.name_sid) else np.full(len(k), -1)
        j = self.fainted.get_indexer(k)
        gone = (j >= 0) & (turn > (self.faint_turn[np.maximum(j, 0)] if len(self.faint_turn) else 0))
        filled = pd.Series(nickname, dtype=object).fillna("").to_numpy() != ""
        self.checks["slots"] += int(filled.sum())
        self.checks["unresolved_slots"] += int((filled & (i < 0)).sum())
        return np.where(filled & ~gone, sid, -1)

    def chunks(self):
        """One frame per chunk of whole battles: team, turn, left, right (species id, -1 = nobody)."""
        for df in battle_chunks(self.out_dir / "battle_field_state.parquet", FIELD_COLS):
            p = self.index.get_indexer(df["battle_id"].astype(str))
            df, p = df[p >= 0], p[p >= 0]
            if len(df) == 0:
                continue
            turn = df["turn_no"].astype(float).to_numpy()
            yield pd.concat([pd.DataFrame({
                "team": p * 2 + offset, "turn": turn,
                "left": self._resolve(p * 2 + offset, df[f"{side}_left"].astype(object).to_numpy(), turn),
                "right": self._resolve(p * 2 + offset, df[f"{side}_right"].astype(object).to_numpy(), turn)})
                for side, offset in (("p1", 0), ("p2", 1))], ignore_index=True)

    def tag(self, df: pd.DataFrame) -> pd.DataFrame:
        """Adds the regulation, the team's own rating band and whether the team won."""
        tm = df["team"].to_numpy()
        return df.assign(reg=self.team_reg[tm], band=self.team_band[tm], won=self.team_won[tm])


def _duo_turns(frame: pd.DataFrame) -> pd.DataFrame:
    """team, turn, a < b: the pairs on the field together at each turn start."""
    ok = ((frame["left"] >= 0) & (frame["right"] >= 0) & (frame["left"] != frame["right"])).to_numpy()
    l, r = frame["left"].to_numpy()[ok], frame["right"].to_numpy()[ok]
    return pd.DataFrame({"team": frame["team"].to_numpy()[ok], "turn": frame["turn"].to_numpy()[ok],
                         "a": np.minimum(l, r), "b": np.maximum(l, r)}).drop_duplicates()


def _sum(parts: list, keys: list[str]) -> pd.DataFrame:
    return pd.concat(parts).groupby(keys, as_index=False).sum() if parts else pd.DataFrame(columns=keys + ["battles", "wins"])


def _count(df: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    return df.groupby(keys, as_index=False).agg(battles=("won", "size"), wins=("won", "sum"))


def _with_all(df: pd.DataFrame, keys: list[str], high: bool = False) -> pd.DataFrame:
    """Adds band 'all' (-1) = the sum over the bands; with high, also HIGH_BAND (-2) = 1400_1499 + 1500_plus
    (two disjoint bands: each player-battle once)."""
    rest = [k for k in keys if k != "band"]
    parts = [df.groupby(rest, as_index=False)[["battles", "wins"]].sum().assign(band=-1)]
    if high:
        hi = df[df["band"].isin([BAND_CODES[b] for b in HIGH_BANDS])]
        parts.append(hi.groupby(rest, as_index=False)[["battles", "wins"]].sum().assign(band=-2))
    return pd.concat(parts + [df], ignore_index=True)


def _band_name(band: pd.Series) -> pd.Series:
    return band.map(lambda c: "all" if c == -1 else HIGH_BAND if c == -2 else BAND_NAMES[c])


def duo_counts(out_dir: Path, name_map: pd.DataFrame) -> pd.DataFrame:
    """Duo counts per regulation x band x species pair x turns together (see the module docstring).
    table.attrs['checks'] holds the data-quality counts printed by the CLI."""
    field, out = _Field(out_dir, name_map), []
    field.checks["player_battles_with_duo"] = 0
    for frame in field.chunks():
        g = _duo_turns(frame).groupby(["team", "a", "b"], as_index=False).size().rename(columns={"size": "turns"})
        g["turns"] = g["turns"].clip(upper=MAX_TURNS)
        field.checks["player_battles_with_duo"] += int(g["team"].nunique())     # chunks hold whole battles
        out.append(_count(field.tag(g), KEYS))
        if len(out) >= 200:                       # keep memory flat
            out[:] = [_sum(out, KEYS)]
    counts = _with_all(_sum(out, KEYS), KEYS)
    table = pd.DataFrame({
        "regulation": field.regs[counts["reg"].to_numpy().astype(int)] if len(counts) else [],
        "rating_band": _band_name(counts["band"]),
        "species_a_id": counts["a"].astype(int), "species_b_id": counts["b"].astype(int),
        "turns_together": counts["turns"].astype(int),
        "battles": counts["battles"].astype(int), "wins": counts["wins"].astype(int)})
    table = table.sort_values(["regulation", "rating_band", "species_a_id", "species_b_id", "turns_together"]).reset_index(drop=True)
    table.attrs["checks"] = field.checks
    return table


FACED_KEYS = ["reg", "band", "c", "a", "b"]
DUO_KEYS = ["reg", "band", "a", "b"]
CAND_KEYS = ["reg", "band", "c"]


def duo_matchup_table(out_dir: Path, name_map: pd.DataFrame, min_turns: int = MIN_TURNS, min_support: int = 100, *,
                      battle_ids=None) -> pd.DataFrame:
    """Candidate species x opposing on-field duo (#69, definitions: Metrics.md).

    Observation: a player-battle in which species c was on the field at >= min_turns turn starts while the opposing
    duo (a, b) was on the field together; `wins` = c's side won. In c's player's rating band, plus 'all' and
    '1400_plus' (1400_1499 + 1500_plus pooled: the high-level population when each high band alone is too sparse).
    `species_win_rate`: player-battles in which c was on the field at >= min_turns turn starts, same regulation and
    band (the same survival condition as the observation, or every row would look better than expected).
    `duo_battles`: player-battles of this band's players in which (a, b) was a duo (>= min_turns together): the
    frequency that picks the K duos. `duo_win_rate`: the duo's win rate, same regulation, every band (as the
    opponent rate of the matchup table). `expected_win_rate` is their log5 combination; rows with
    battles < min_support are dropped. battle_ids: optional subset (e.g. a train split) for every count and rate."""
    field = _Field(out_dir, name_map, battle_ids)
    faced, cands, duos = [], [], []
    for frame in field.chunks():
        pairs = _duo_turns(frame)
        on = pd.concat([frame[["team", "turn", side]].rename(columns={side: "c"}) for side in ("left", "right")])
        on = on[on["c"] >= 0].drop_duplicates()
        stayed = on.groupby(["team", "c"], as_index=False).size()
        cands.append(_count(field.tag(stayed[stayed["size"] >= min_turns][["team", "c"]]), CAND_KEYS))
        together = pairs.groupby(["team", "a", "b"], as_index=False).size()
        duos.append(_count(field.tag(together[together["size"] >= min_turns][["team", "a", "b"]]), DUO_KEYS))
        m = on.assign(opp=on["team"].to_numpy() ^ 1).merge(
            pairs.rename(columns={"team": "opp"}), on=["opp", "turn"])
        f = m.groupby(["team", "c", "a", "b"], as_index=False).size()
        faced.append(_count(field.tag(f[f["size"] >= min_turns][["team", "c", "a", "b"]]), FACED_KEYS))
        if len(faced) >= 100:                     # keep memory flat
            faced[:], cands[:], duos[:] = [_sum(faced, FACED_KEYS)], [_sum(cands, CAND_KEYS)], [_sum(duos, DUO_KEYS)]

    faced = _with_all(_sum(faced, FACED_KEYS), FACED_KEYS, high=True)
    faced = faced[faced["battles"] >= min_support]
    cands = _with_all(_sum(cands, CAND_KEYS), CAND_KEYS, high=True)
    duos = _with_all(_sum(duos, DUO_KEYS), DUO_KEYS, high=True)
    duo_all = duos[duos["band"] == -1].drop(columns="band").rename(columns={"battles": "d_n", "wins": "d_w"})
    faced = faced.merge(cands.rename(columns={"battles": "c_n", "wins": "c_w"}), on=CAND_KEYS)
    faced = faced.merge(duos.rename(columns={"battles": "duo_n", "wins": "duo_w"}), on=DUO_KEYS, how="left").fillna({"duo_n": 0, "duo_w": 0})
    faced = faced.merge(duo_all, on=["reg", "a", "b"])

    labels = species_labels(name_map)
    out = pd.DataFrame({
        "regulation": field.regs[faced["reg"].to_numpy().astype(int)] if len(faced) else [],
        "rating_band": _band_name(faced["band"]),
        "species": faced["c"].map(labels), "duo_a": faced["a"].map(labels), "duo_b": faced["b"].map(labels),
        "species_id": faced["c"].astype(int), "duo_a_id": faced["a"].astype(int), "duo_b_id": faced["b"].astype(int),
        "battles": faced["battles"].astype(int), "wins": faced["wins"].astype(int)})
    out["win_rate"] = out["wins"] / out["battles"]
    out["win_ci_low"], out["win_ci_high"] = wilson(out["wins"], out["battles"])
    out["species_win_rate"] = (faced["c_w"] / faced["c_n"]).to_numpy()
    out["duo_battles"] = faced["duo_n"].astype(int).to_numpy()          # duo frequency among this band's players (for K)
    out["duo_win_rate"] = (faced["d_w"] / faced["d_n"]).to_numpy()
    p_cand, p_duo = out["species_win_rate"].clip(0.01, 0.99), out["duo_win_rate"].clip(0.01, 0.99)
    out["expected_win_rate"] = p_cand * (1 - p_duo) / (p_cand * (1 - p_duo) + p_duo * (1 - p_cand))   # log5
    out["win_rate_vs_expected"] = out["win_rate"] - out["expected_win_rate"]
    out["z_vs_expected"] = out["win_rate_vs_expected"] / np.sqrt(out["expected_win_rate"] * (1 - out["expected_win_rate"]) / out["battles"])
    out = out.sort_values(["regulation", "rating_band", "battles"], ascending=[True, True, False]).reset_index(drop=True)
    out.attrs["checks"] = field.checks
    return out


def report(table: pd.DataFrame, min_n: int = 100, turns=(1, 2, 3, 4, 5, 6)) -> pd.DataFrame:
    """Per regulation x band: duos with n >= min_n for each minimum T, and the distribution of turns together."""
    rows = []
    for (reg, band), t in table.groupby(["regulation", "rating_band"]):
        w = t.groupby("turns_together")["battles"].sum().sort_index()
        cum = w.cumsum() / w.sum()
        row = {"regulation": reg, "rating_band": band, "duo_battles": int(w.sum()),
               "turns_p25": int(cum.index[np.searchsorted(cum.to_numpy(), 0.25)]),
               "turns_median": int(cum.index[np.searchsorted(cum.to_numpy(), 0.5)]),
               "turns_p75": int(cum.index[np.searchsorted(cum.to_numpy(), 0.75)]),
               "turns_p90": int(cum.index[np.searchsorted(cum.to_numpy(), 0.9)]),
               "share_1_turn_%": round(100 * w.get(1, 0) / w.sum(), 1)}
        for T in turns:
            pairs = t[t["turns_together"] >= T].groupby(["species_a_id", "species_b_id"])["battles"].sum()
            row[f"duos_n{min_n}_T{T}"] = int((pairs >= min_n).sum())
        rows.append(row)
    return pd.DataFrame(rows)


def matchup_report(table: pd.DataFrame, min_n: int = 100, k: int = TOP_DUOS, shown: int = 5) -> pd.DataFrame:
    """Per regulation x band: rows, duos and candidates; the K duos (the k most frequent with duo_battles >= min_n)
    and how many of them have >= `shown` candidate rows."""
    rows = []
    for (reg, band), t in table.groupby(["regulation", "rating_band"]):
        per_duo = t.groupby(["duo_a_id", "duo_b_id"]).agg(duo_battles=("duo_battles", "first"), candidates=("species_id", "size"))
        top = per_duo[per_duo["duo_battles"] >= min_n].sort_values("duo_battles", ascending=False).head(k)
        rows.append({"regulation": reg, "rating_band": band, "rows": len(t), "duos": len(per_duo),
                     "candidates": t["species_id"].nunique(), f"top{k}_duos": len(top),
                     f"top{k}_with_{shown}_candidates": int((top["candidates"] >= shown).sum())})
    return pd.DataFrame(rows)


def _print_matchups(table: pd.DataFrame, args) -> int:
    path = args.out / "duo_matchup_stats.parquet"
    table.to_parquet(path, index=False)
    c = table.attrs["checks"]
    print(f"{len(table):,} candidate x duo rows (n >= {args.min_n}, T = {MIN_TURNS}) -> {path}")
    print(f"checks: {c['player_battles']:,} player-battles in scope; unresolved field slots {c['unresolved_slots']:,} "
          f"of {c['slots']:,}")
    with pd.option_context("display.width", 200, "display.max_columns", 20, "display.max_rows", 500):
        print(matchup_report(table, args.min_n).to_string(index=False))
        every = table[table["rating_band"] == "all"]
        if len(every):
            reg = every["regulation"].max()
            t = every[every["regulation"] == reg]
            top = t.sort_values("duo_battles", ascending=False).iloc[0]
            duo = t[(t["duo_a_id"] == top["duo_a_id"]) & (t["duo_b_id"] == top["duo_b_id"])]
            print(f"\nHighest win rate vs expected against the most frequent duo of {reg} (band all): "
                  f"{top['duo_a']} + {top['duo_b']} (n = {int(top['duo_battles']):,} player-battles; an association, "
                  f"not proof of a counter):")
            cols = ["species", "battles", "win_rate", "expected_win_rate", "win_rate_vs_expected", "z_vs_expected"]
            print(duo.sort_values("win_rate_vs_expected", ascending=False).head(5)[cols].round(3).to_string(index=False))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--output-dir", type=Path, default=Path("data/output"))
    ap.add_argument("--map", type=Path, default=Path("data/mapping/pokemon_name_map.csv"))
    ap.add_argument("--out", type=Path, default=Path("data/aggregates"))
    ap.add_argument("--min-n", type=int, default=100)
    ap.add_argument("--matchups", action="store_true",
                    help=f"build the candidate x opposing duo table instead (T = {MIN_TURNS}, K = {TOP_DUOS})")
    args = ap.parse_args(argv)

    name_map = pd.read_csv(args.map, dtype={"showdown_name": str})
    args.out.mkdir(parents=True, exist_ok=True)
    if args.matchups:
        return _print_matchups(duo_matchup_table(args.output_dir, name_map, min_support=args.min_n), args)
    table = duo_counts(args.output_dir, name_map)
    table.to_parquet(args.out / "duo_turn_counts.parquet", index=False)
    c = table.attrs["checks"]
    print(f"{len(table):,} rows -> {args.out / 'duo_turn_counts.parquet'}")
    print(f"checks: {c['player_battles']:,} player-battles in scope; field slots {c['slots']:,}, "
          f"unresolved {c['unresolved_slots']:,} ({100 * c['unresolved_slots'] / max(c['slots'], 1):.2f}%); "
          f"lead/switch rows with species not in the map {c['species_not_in_map']:,}; "
          f"ambiguous (team, nickname) keys {c['ambiguous_nicknames']:,}")
    every = table[table["rating_band"] == "all"]["battles"].sum()
    print(f"checks: player-battles with at least one duo {c['player_battles_with_duo']:,} "
          f"({100 * c['player_battles_with_duo'] / max(c['player_battles'], 1):.1f}%, expect ~100%); "
          f"duos per such player-battle {every / max(c['player_battles_with_duo'], 1):.2f} (expect 1 to ~6)")
    with pd.option_context("display.width", 200, "display.max_columns", 20, "display.max_rows", 500):
        print(f"\nDuos with n >= {args.min_n} player-battles by minimum turns together T, and turns together "
              f"(player-battle weighted):")
        print(report(table, args.min_n).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
