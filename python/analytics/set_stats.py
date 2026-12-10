"""Common set aggregate (#58): pokemon_set_stats, the abilities, moves and items revealed by each species (definitions: Metrics.md).

    python -m python.analytics.set_stats --output-dir data/output

Population: the same completed VGC battles as pokemon_usage. An ability (battle_ability), a move (battle_move) or a held
item (battle_item, #119: revealed, consumed or removed; an item GAINED in battle by Trick / Bestow is not its own) is
attributed to the player who owns the Pokemon (username) and counted once per player-battle, species and name. The
denominator is the species' sent-out appearances (data/aggregates/pokemon_usage_stats.parquet): an ability or move can
only be revealed on the field. Species level (all forms together), read by `species`, never by nickname.

pokemon_set_stats  regulation x rating_band x species x kind ('ability' | 'move' | 'item') x name: n, sent_out, share = n / sent_out
Observed usage, not a recommended set. Limits: only what was revealed (a move never used, an ability that never
announced itself are not seen); the parser keeps no '[from]' tag, so an ability copied by Trace and a move called by
another move (Metronome, Dancer...) count for the Pokemon that showed them. An item is seen only when it shows (Frisk,
Air Balloon on switch-in, a berry eaten, Knock Off...): a Utility Umbrella or a Choice item rarely is; an item Tricked
away before it showed is not seen. A parse without battle_item builds no item rows. EV / IV spreads (not in replays) are
not available. Tera types: pokemon_tera_types (tera_stats).
Illusion (Zorua, Zoroark): the parser re-attributes a disguised stint to the Pokemon revealed by '|replace|' (#84); a
disguise that never breaks stays recorded as the impersonated Pokemon. Needs Parquet parsed after #84.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from python.analytics.batches import battle_chunks
from python.analytics.pokemon_usage import load_scope, rating_band, species_labels

SOURCES = {"ability": ("battle_ability.parquet", "ability_name"), "move": ("battle_move.parquet", "move_name"),
           "item": ("battle_item.parquet", "item_name")}
OPTIONAL = {"item"}                        # #119: older parses may lack battle_item
NOT_OWN = {"item": ("event_type", {"GAINED"})}   # events that do not show the Pokemon's own set
NOT_IN_A_SET = {"move": {"Struggle"}}      # used when nothing else can be: never part of a set
KEYS = ["regulation", "rating_band", "species_id", "kind", "name"]
COLUMNS = ["regulation", "rating_band", "species_id", "species", "kind", "name", "n", "sent_out", "share"]


def set_events(path: Path, kind: str, value_col: str, scope: pd.DataFrame, name_map: pd.DataFrame):
    """(n per regulation / own rating band / species / name, unmapped species events, events of no player of the battle).
    Read in whole battles (battle_chunks), so a player's repeated use of a move is deduplicated even across row groups."""
    index = pd.Index(scope.index.astype(str))
    regs = scope["regulation"].astype(object).to_numpy()
    p1_rating, p2_rating = scope["p1_rating"].to_numpy(), scope["p2_rating"].to_numpy()
    p1_user, p2_user = scope["p1_user"].to_numpy(object), scope["p2_user"].to_numpy(object)
    species_of = name_map.drop_duplicates("showdown_name").set_index("showdown_name")["species_id"].to_dict()
    skip = NOT_IN_A_SET.get(kind, set())
    not_own = NOT_OWN.get(kind)

    parts, unmapped, unattributed = [], 0, 0
    for df in battle_chunks(path, ["battle_id", "username", "species", value_col] + ([not_own[0]] if not_own else [])):
        if not_own:
            df = df[~df[not_own[0]].astype(object).isin(list(not_own[1]))]
        pos = index.get_indexer(df["battle_id"].astype(str))
        keep = pos >= 0
        df, pos = df[keep].reset_index(drop=True), pos[keep]
        if df.empty:
            continue
        user = df["username"].astype(object).where(df["username"].notna(), "").to_numpy()
        is_p1, is_p2 = user == p1_user[pos], user == p2_user[pos]
        ok = is_p1 | is_p2
        unattributed += int((~ok).sum())
        df, pos, is_p1 = df[ok].reset_index(drop=True), pos[ok], is_p1[ok]
        species_id = df["species"].astype(object).map(species_of)
        unmapped += int(species_id.isna().sum())
        name = df[value_col].astype(object).to_numpy()
        part = pd.DataFrame({"pos": pos, "p1": is_p1, "species_id": species_id.to_numpy(), "name": name})
        part = part[part["species_id"].notna() & pd.notna(name) & ~np.isin(name.astype(str), list(skip))]
        part = part.drop_duplicates(["pos", "p1", "species_id", "name"])            # once per player-battle
        rows, side = part["pos"].to_numpy(), part["p1"].to_numpy()
        parts.append(pd.DataFrame({
            "regulation": regs[rows], "rating_band": rating_band(np.where(side, p1_rating[rows], p2_rating[rows])),
            "species_id": part["species_id"].astype("int64").to_numpy(), "kind": kind,
            "name": part["name"].astype(str).to_numpy(), "n": 1}).groupby(KEYS, as_index=False)["n"].sum())
    events = pd.concat(parts, ignore_index=True).groupby(KEYS, as_index=False)["n"].sum() if parts \
        else pd.DataFrame(columns=KEYS + ["n"])
    return events, unmapped, unattributed


def build_set_table(out_dir: Path, usage: pd.DataFrame, name_map: pd.DataFrame):
    """(pokemon_set_stats, unmapped species events, unattributed events, events without a denominator), both kinds
    together. The last = player-battle events of a species with no sent-out row in the usage table (dropped)."""
    scope = load_scope(out_dir)
    parts, unmapped, unattributed = [], 0, 0
    for kind, (file, col) in SOURCES.items():
        if kind in OPTIONAL and not (out_dir / file).exists():
            print(f"note: no {file} in {out_dir}: no {kind} rows")
            continue
        events, u, a = set_events(out_dir / file, kind, col, scope, name_map)
        parts.append(events)
        unmapped, unattributed = unmapped + u, unattributed + a
    events = pd.concat(parts, ignore_index=True).astype({"species_id": "int64", "n": "int64"})
    # 'all' = every player of the regulation: the bands (with 'unknown') partition the players, so counts add up
    every = events.groupby(["regulation", "species_id", "kind", "name"], as_index=False)["n"].sum()
    events = pd.concat([every.assign(rating_band="all"), events], ignore_index=True)

    keys = ["regulation", "rating_band", "species_id"]
    denom = usage.assign(species_id=usage["species_id"].astype("int64")).groupby(keys, as_index=False)["sent_out"].sum()
    table = events.merge(denom, on=keys, how="left", indicator=True)
    lost = table["_merge"] == "left_only"         # a species never sent out in the usage table has no denominator
    no_denominator = int(table.loc[lost & (table["rating_band"] != "all"), "n"].sum())
    table = table[~lost].astype({"sent_out": "int64"})
    table["share"] = table["n"] / table["sent_out"].where(table["sent_out"] > 0)
    table["species"] = table["species_id"].map(species_labels(name_map))
    table = table.sort_values(["regulation", "rating_band", "species_id", "kind", "n", "name"],
                              ascending=[True, True, True, True, False, True])
    return table[COLUMNS].reset_index(drop=True), unmapped, unattributed, no_denominator


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--output-dir", type=Path, default=Path("data/output"))
    ap.add_argument("--usage", type=Path, default=Path("data/aggregates/pokemon_usage_stats.parquet"))
    ap.add_argument("--map", type=Path, default=Path("data/mapping/pokemon_name_map.csv"))
    ap.add_argument("--out", type=Path, default=Path("data/aggregates"))
    args = ap.parse_args(argv)

    name_map = pd.read_csv(args.map, dtype={"showdown_name": str})
    usage = pd.read_parquet(args.usage, columns=["regulation", "rating_band", "species_id", "sent_out"])
    table, unmapped, unattributed, no_denominator = build_set_table(args.output_dir, usage, name_map)
    args.out.mkdir(parents=True, exist_ok=True)
    table.to_parquet(args.out / "pokemon_set_stats.parquet", index=False)
    table.to_csv(args.out / "pokemon_set_stats.csv", index=False)

    print(f"{len(table):,} rows; {unmapped:,} events with an unmapped species, {unattributed:,} not attributable to a "
          f"player, {no_denominator:,} of a species with no sent-out row in the usage table (all excluded)")
    for kind in SOURCES:
        k = table[table["kind"] == kind]
        print(f"{kind}: {len(k):,} rows, {k['name'].nunique():,} names, rows with n >= 100: {int((k['n'] >= 100).sum()):,}")
    over = table[table["n"] > table["sent_out"]]
    print(f"checks: rows where n exceeds sent-out appearances: {len(over):,} (expect 0); "
          f"bands: {sorted(table['rating_band'].unique())}")
    if len(over):
        print(over.groupby("species")["n"].size().sort_values(ascending=False).head(10).to_string())
    a = table[(table["rating_band"] == "all") & (table["kind"] == "move")]
    if len(a):
        reg = a.groupby("regulation")["n"].sum().idxmax()
        top = a[a["regulation"] == reg].sort_values("sent_out", ascending=False)
        sid = top["species_id"].iloc[0]
        print(f"\nTop 8 moves of the most sent-out species in {reg}, band 'all':")
        moves = top[top["species_id"] == sid].sort_values(["n", "name"], ascending=[False, True]).head(8)
        print(moves[["species", "name", "n", "sent_out", "share"]].to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
