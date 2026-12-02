"""On-field duos: two Pokémon of one side on the field at the same time (#69; definitions: Metrics.md).

    python -m python.analytics.duo_stats --output-dir data/output

Population: completed VGC battles (same scope as pokemon_usage). Unit: the player-battle. Form level (forms have
their own types and stats, never merged): battle_field_state holds the active Pokémon of each slot at the start of
every turn, by nickname; the nickname is mapped to its battle form through the same player's battle_leads /
battle_switch rows. Battle form = the last form with a poke_id it showed (leads first, then switches by turn), so an
in-battle form change keeps the form it fought in (Palafin -> Palafin-Hero, Terapagos -> Terapagos-Terastal); a name
without a form (masked 'Urshifu-*', unlisted 'Ogerpon-Wellspring-Tera') counts only when no form was seen, and then
as the species only (poke_id NULL). A Pokémon that fainted on turn t is not on the field in later snapshots (the
parser keeps a fainted Pokémon in its slot when no replacement is left).

Output grain: regulation x rating_band x form a < form b x turns_together (species_*_id, poke_*_id), with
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
SPECIES_ONLY = 1_000_000   # form code of a Pokémon whose form is unknown: SPECIES_ONLY + species_id (poke_ids are below)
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


def form_code(species_id, poke_id) -> np.ndarray:
    """One int per Pokémon: its poke_id, or SPECIES_ONLY + species_id when the form is unknown."""
    sid, pid = pd.Series(species_id, dtype="float64"), pd.Series(poke_id, dtype="float64")
    return np.where(pid.notna(), pid.fillna(0), SPECIES_ONLY + sid.fillna(0)).astype(np.int64)


def decode_forms(code: pd.Series, name_map: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """(species_id, poke_id) of form codes; poke_id is <NA> for a species-only code."""
    m = name_map.dropna(subset=["poke_id", "species_id"])
    species_of_form = dict(zip(m["poke_id"].astype(int), m["species_id"].astype(int)))
    code = pd.Series(code, dtype="int64").reset_index(drop=True)
    only = code >= SPECIES_ONLY
    species = code.where(only, code.map(species_of_form)).where(~only, code - SPECIES_ONLY)
    return species.astype("Int64"), code.where(~only).astype("Int64")


_NO_FORM = np.iinfo(np.int32).max      # kmin of a row without a known form (kmax: -1)
_COMPACT_ROWS = 5_000_000              # per-key rows kept before the parts are folded together (flat memory)
_GROWTH = 1.5                          # fold again when the rows reach this multiple of the last folded size
_FOLD_COLS = {"key": np.uint64, "smin": np.int16, "smax": np.int16, "kmin": np.int32, "kmax": np.int32, "rank": np.int64}


def _rank(known: np.ndarray, turn: np.ndarray, code: np.ndarray) -> np.ndarray:
    """Which name of a key wins, as one int64: a known form beats any name without one, then the later turn (leads
    = -1), then the higher form code; the code is the low 32 bits."""
    return ((known.astype(np.int64) << 20) + (turn.astype(np.int64) + 1)) << 32 | code.astype(np.int64)


def _fold(d: dict) -> dict:
    """One row per key (numpy columns of _FOLD_COLS): species min / max (two differ = ambiguous), known form codes
    min / max (two differ = an in-battle form change), and the highest rank. Associative, so it is applied per batch
    and again on the concatenated results; columns are gathered one at a time to keep the peak low."""
    if len(d["key"]) == 0:
        return d
    idx = np.argsort(d["key"], kind="stable")
    key = d.pop("key")[idx]
    starts = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
    out = {"key": key[starts]}
    del key
    for c, f in (("smin", np.minimum), ("smax", np.maximum), ("kmin", np.minimum), ("kmax", np.maximum),
                 ("rank", np.maximum)):
        out[c] = f.reduceat(d.pop(c)[idx], starts)
    return out


def _concat(parts: list) -> dict:
    """Concatenates the parts column by column, freeing each part's column as it goes."""
    return {c: np.concatenate([p.pop(c) for p in parts]) for c in _FOLD_COLS}


class _Folder:
    """Per-batch folded parts, folded together when their rows reach _GROWTH x the last folded size (at least
    _COMPACT_ROWS): bounded memory, and each row is re-folded O(log) times, not once per batch."""

    def __init__(self):
        self.parts, self.rows, self.limit = [], 0, _COMPACT_ROWS

    def add(self, part: dict) -> None:
        self.parts.append(part)
        self.rows += len(part["key"])
        if self.rows >= self.limit and len(self.parts) > 1:
            parts, self.parts = self.parts, []
            self.parts = [_fold(_concat(parts))]
            self.rows = len(self.parts[0]["key"])
            self.limit = max(_COMPACT_ROWS, int(_GROWTH * self.rows))

    def result(self) -> dict:
        if not self.parts:
            return {c: np.array([], dtype=t) for c, t in _FOLD_COLS.items()}
        parts, self.parts = self.parts, []
        return _fold(_concat(parts))


def nickname_forms(out_dir: Path, name_map: pd.DataFrame, battle_ids: pa.Array, user_team: pd.DataFrame):
    """(key index, form codes, checks): the battle form of each (team, nickname) seen in leads or switches (module
    docstring). A key seen with two species is ambiguous and left out. Folded per batch into one small row per key."""
    m = name_map.dropna(subset=["species_id"]).drop_duplicates("showdown_name").set_index("showdown_name")
    species_of, form_of = m["species_id"].to_dict(), m["poke_id"].dropna().to_dict()
    folder, unmapped = _Folder(), 0
    for table in ("battle_leads", "battle_switch"):
        cols = ["battle_id", "username", "pokemon_name", "species"] + (["turn_no"] if table == "battle_switch" else [])
        for df in _stream(out_dir / f"{table}.parquet", cols, battle_ids):
            df = _team_of(df, user_team)
            sid, pid = df["species"].map(species_of), df["species"].map(form_of)
            unmapped += int(sid.isna().sum())
            ok = sid.notna().to_numpy()
            turn = df["turn_no"].astype("float64").fillna(0).to_numpy() if "turn_no" in df else np.full(len(df), -1.0)
            known = pid.notna().to_numpy()[ok]
            code = form_code(sid[ok], pid[ok]).astype(np.int32)
            s16 = sid[ok].astype(int).to_numpy().astype(np.int16)
            folder.add(_fold({
                "key": _key(df["team"].to_numpy()[ok], df["pokemon_name"].to_numpy()[ok]), "smin": s16, "smax": s16,
                "kmin": np.where(known, code, _NO_FORM).astype(np.int32), "kmax": np.where(known, code, -1).astype(np.int32),
                "rank": _rank(known, turn[ok], code)}))
    names = folder.result()
    ambiguous = names["smin"] != names["smax"]
    changes = int(((names["kmin"] != names["kmax"]) & (names["kmax"] >= 0) & ~ambiguous).sum())
    code = (names["rank"][~ambiguous] & 0xFFFFFFFF).astype(np.int64)
    return pd.Index(names["key"][~ambiguous]), code, {
        "species_not_in_map": unmapped, "ambiguous_nicknames": int(ambiguous.sum()), "in_battle_form_changes": changes}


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
    """The in-scope battles (team = 2 x battle position + side, p1 = 0) and their on-field forms per turn start."""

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
        self.names, self.name_form, self.checks = nickname_forms(out_dir, name_map, battle_ids, user_team)
        self.fainted, self.faint_turn = faint_turns(out_dir, battle_ids, user_team)
        self.checks.update(slots=0, unresolved_slots=0, player_battles=self.n_teams)

    def _resolve(self, team, nickname, turn):
        """Form code of each slot, -1 when empty, unknown or fainted before this turn."""
        k = _key(team, nickname)
        i = self.names.get_indexer(k)
        sid = np.where(i >= 0, self.name_form[np.maximum(i, 0)], -1) if len(self.name_form) else np.full(len(k), -1)
        j = self.fainted.get_indexer(k)
        gone = (j >= 0) & (turn > (self.faint_turn[np.maximum(j, 0)] if len(self.faint_turn) else 0))
        filled = pd.Series(nickname, dtype=object).fillna("").to_numpy() != ""
        self.checks["slots"] += int(filled.sum())
        self.checks["unresolved_slots"] += int((filled & (i < 0)).sum())
        return np.where(filled & ~gone, sid, -1)

    def chunks(self):
        """One frame per chunk of whole battles: team, turn, left, right (form code, -1 = nobody)."""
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
    counts = _with_all(_sum(out, KEYS), KEYS).reset_index(drop=True)
    (sa, pa_), (sb, pb) = decode_forms(counts["a"], name_map), decode_forms(counts["b"], name_map)
    table = pd.DataFrame({
        "regulation": field.regs[counts["reg"].to_numpy().astype(int)] if len(counts) else [],
        "rating_band": _band_name(counts["band"]),
        "species_a_id": sa, "poke_a_id": pa_, "species_b_id": sb, "poke_b_id": pb,
        "turns_together": counts["turns"].astype(int),
        "battles": counts["battles"].astype(int), "wins": counts["wins"].astype(int)})
    table = table.assign(_a=counts["a"], _b=counts["b"]).sort_values(
        ["regulation", "rating_band", "_a", "_b", "turns_together"]).drop(columns=["_a", "_b"]).reset_index(drop=True)
    table.attrs["checks"] = field.checks
    return table


DUO_FORM_COLS = ["species_a_id", "poke_a_id", "species_b_id", "poke_b_id", "duo_a_id", "duo_a_poke_id", "duo_b_id", "duo_b_poke_id"]
FACED_KEYS = ["reg", "band", "c", "a", "b"]
DUO_KEYS = ["reg", "band", "a", "b"]
CAND_KEYS = ["reg", "band", "c"]


def _on_field(frame: pd.DataFrame) -> pd.DataFrame:
    """team, turn, c: the forms of each team on the field at each turn start."""
    on = pd.concat([frame[["team", "turn", side]].rename(columns={side: "c"}) for side in ("left", "right")])
    return on[on["c"] >= 0].drop_duplicates()


def _faced(on: pd.DataFrame, pairs: pd.DataFrame, min_turns: int) -> pd.DataFrame:
    """team, c, a, b: c (of `team`) on the field at >= min_turns turn starts at which the opposing duo (a, b) was."""
    m = on.assign(opp=on["team"].to_numpy() ^ 1).merge(pairs.rename(columns={"team": "opp"}), on=["opp", "turn"])
    f = m.groupby(["team", "c", "a", "b"], as_index=False).size()
    return f[f["size"] >= min_turns][["team", "c", "a", "b"]]


def faced_events(out_dir: Path, name_map: pd.DataFrame, battle_ids, duos: dict, min_turns: int = MIN_TURNS) -> pd.DataFrame:
    """The duo counter's evaluation queries (#69 step 4b): one row per winning player-battle x form c x opposing duo
    (a, b) of `duos[regulation]` that c faced (>= min_turns turn starts, as in duo_matchup_table), for the battles of
    `battle_ids`. duos: regulation -> iterable of ((species_id, poke_id), (species_id, poke_id)), poke_id None = species
    only. Columns: battle_id, side, c_species_id, c_poke_id, a_species_id, a_poke_id, b_species_id, b_poke_id (a < b in
    form-code order)."""
    field = _Field(out_dir, name_map, battle_ids)
    reg_code = {r: i for i, r in enumerate(field.regs)}
    wanted = []
    for reg, pairs_of in duos.items():
        for (sa, pa_), (sb, pb) in pairs_of:
            ca, cb = (int(form_code([s], [p])[0]) for s, p in ((sa, pa_), (sb, pb)))
            if reg in reg_code:
                wanted.append((reg_code[reg], min(ca, cb), max(ca, cb)))
    wanted = pd.DataFrame(wanted, columns=["reg", "a", "b"]).drop_duplicates()
    parts = []
    for frame in field.chunks():
        f = field.tag(_faced(_on_field(frame), _duo_turns(frame), min_turns))
        parts.append(f[f["won"] == 1].merge(wanted, on=["reg", "a", "b"])[["team", "c", "a", "b"]])
    ev = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=["team", "c", "a", "b"], dtype="int64")
    team = ev["team"].to_numpy().astype(int)
    out = pd.DataFrame({"battle_id": field.index.to_numpy()[team // 2].astype(str),
                        "side": np.where(team % 2 == 0, "p1", "p2")})
    for code in ("c", "a", "b"):
        out[f"{code}_species_id"], out[f"{code}_poke_id"] = decode_forms(ev[code].reset_index(drop=True), name_map)
    out.attrs["checks"] = field.checks
    return out


def duo_matchup_table(out_dir: Path, name_map: pd.DataFrame, min_turns: int = MIN_TURNS, min_support: int = 100, *,
                      battle_ids=None) -> pd.DataFrame:
    """Candidate form x opposing on-field duo of forms (#69, definitions: Metrics.md; forms as in the module docstring).

    Observation: a player-battle in which c was on the field at >= min_turns turn starts while the opposing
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
        pairs, on = _duo_turns(frame), _on_field(frame)
        stayed = on.groupby(["team", "c"], as_index=False).size()
        cands.append(_count(field.tag(stayed[stayed["size"] >= min_turns][["team", "c"]]), CAND_KEYS))
        together = pairs.groupby(["team", "a", "b"], as_index=False).size()
        duos.append(_count(field.tag(together[together["size"] >= min_turns][["team", "a", "b"]]), DUO_KEYS))
        faced.append(_count(field.tag(_faced(on, pairs, min_turns)), FACED_KEYS))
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

    faced = faced.reset_index(drop=True)
    labels = species_labels(name_map)
    slugs = name_map.dropna(subset=["poke_id"]).drop_duplicates("poke_id")
    slugs = dict(zip(slugs["poke_id"].astype(int), slugs["pokemon"].astype(str)))
    cols = {}
    for code, name in (("c", "species"), ("a", "duo_a"), ("b", "duo_b")):
        sid, pid = decode_forms(faced[code], name_map)
        ids = ("species_id", "poke_id") if code == "c" else (f"{name}_id", f"{name}_poke_id")
        form = "form" if code == "c" else f"{name}_form"
        cols.update({name: sid.map(labels), form: pid.map(lambda v: slugs.get(int(v)) if pd.notna(v) else None),
                     ids[0]: sid, ids[1]: pid})
    order = ["species", "form", "duo_a", "duo_a_form", "duo_b", "duo_b_form",
             "species_id", "poke_id", "duo_a_id", "duo_a_poke_id", "duo_b_id", "duo_b_poke_id"]
    out = pd.DataFrame({
        "regulation": field.regs[faced["reg"].to_numpy().astype(int)] if len(faced) else [],
        "rating_band": _band_name(faced["band"]),
        **{k: cols[k] for k in order},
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
            pairs = t[t["turns_together"] >= T].groupby(DUO_FORM_COLS[:4], dropna=False)["battles"].sum()
            row[f"duos_n{min_n}_T{T}"] = int((pairs >= min_n).sum())
        rows.append(row)
    return pd.DataFrame(rows)


def matchup_report(table: pd.DataFrame, min_n: int = 100, k: int = TOP_DUOS, shown: int = 5) -> pd.DataFrame:
    """Per regulation x band: rows, duos and candidates; the K duos (the k most frequent with duo_battles >= min_n)
    and how many of them have >= `shown` candidate rows."""
    rows = []
    for (reg, band), t in table.groupby(["regulation", "rating_band"]):
        per_duo = t.groupby(DUO_FORM_COLS[4:], dropna=False).agg(duo_battles=("duo_battles", "first"), candidates=("species_id", "size"))
        top = per_duo[per_duo["duo_battles"] >= min_n].sort_values("duo_battles", ascending=False).head(k)
        rows.append({"regulation": reg, "rating_band": band, "rows": len(t), "duos": len(per_duo),
                     "candidates": len(t[["species_id", "poke_id"]].drop_duplicates()), f"top{k}_duos": len(top),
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
            same = lambda c: t[c].astype("float64").fillna(-1) == (-1 if pd.isna(top[c]) else float(top[c]))
            duo = t[same("duo_a_id") & same("duo_a_poke_id") & same("duo_b_id") & same("duo_b_poke_id")]
            print(f"\nHighest win rate vs expected against the most frequent duo of {reg} (band all): "
                  f"{top['duo_a_form'] or top['duo_a']} + {top['duo_b_form'] or top['duo_b']} (n = {int(top['duo_battles']):,} player-battles; an association, "
                  f"not proof of a counter):")
            cols = ["species", "form", "battles", "win_rate", "expected_win_rate", "win_rate_vs_expected", "z_vs_expected"]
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
          f"ambiguous (team, nickname) keys {c['ambiguous_nicknames']:,}; in-battle form changes {c['in_battle_form_changes']:,}")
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
