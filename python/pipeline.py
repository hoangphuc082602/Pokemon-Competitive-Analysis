"""The local replay pipeline as one resumable command (#206, ADR-026):
crawl -> parse -> MySQL -> aggregates -> web export, one step at a time, for the regulations of regulations.json.

Run from the repository root:
    python -m python.pipeline --output-dir data/output --dry-run    # every step, its state and why it would run
    python -m python.pipeline --output-dir data/output              # first run
    python -m python.pipeline --output-dir data/output --resume     # skip the finished steps

When a step is finished:
    crawl:<format>  its replays are in a file of data/vgc_data (crawled here or obtained otherwise). One step per replay
                    format of an active regulation; --formats limits them. To fetch newer replays of a crawled format,
                    delete its data/vgc_data/<format>.parquet: the crawl continues from data/battle_logs/<format>.
    parse           the runner marked every source file <output-dir>/parts/<file>/_DONE and merged the parts after that.
                    Keep parts/: without it every file is parsed again.
    the others      data/pipeline/<step>/_DONE exists, written after the step succeeded, and still describes the command
                    and the files the step read and wrote. A changed or missing file makes the step and those that read
                    its output run again. A change of code does not: delete the step's marker folder.
The name map reads the Pokémon master data from MySQL even with --skip-mysql. Not part of it: the PokéAPI crawls, rule
files, Smogon data (python.analytics.refresh), eda_report and the recommender evaluations.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Callable, NamedTuple

import pyarrow as pa
import pyarrow.parquet as pq

from parser.runner import TABLE_COLUMNS, part_done
from python.analytics.calc_master import RULES_TABLE
from python.analytics.regulation_registry import REGISTRY, REGISTRY_PATH, Registry
from python.analytics.regulation_sources import LEARNSETS_DIR, RULES_DIR
from python.data_quality.pokemon_name_mapping import DEFAULT_NON_CANONICAL, DEFAULT_OVERRIDES
from python.recommendation.duo_evaluation import WEIGHTS_FILE as DUO_WEIGHTS
from python.recommendation.tuning import WEIGHTS_FILE as HYBRID_WEIGHTS

SOURCE = Path("data/vgc_data")
CRAWL_LOGS = Path("data/battle_logs")
MAP = Path("data/mapping/pokemon_name_map.csv")
AGG = Path("data/aggregates")
MASTER = Path("data/raw")
WEB = Path("web/public/data")
STATE = Path("data/pipeline")

Execute = Callable[[list[str]], int]        # [module, *arguments] -> exit code


class Step(NamedTuple):
    name: str
    command: tuple[str, ...]                # module and the arguments that decide its result
    inputs: tuple[Path, ...]
    outputs: tuple[Path, ...]
    tuning: tuple[str, ...] = ()            # arguments that change speed or memory only
    to_mysql: bool = False                  # also writes MySQL tables
    pending: Callable[[], str | None] | None = None     # why it has to run, for a step with no marker of its own


# ---------------------------------------------------------------- state
@lru_cache(maxsize=None)
def _formats_in(path: Path, size: int, mtime_ns: int) -> frozenset[str]:
    if "formatid" not in pq.read_schema(path).names:
        return frozenset()
    return frozenset(pq.read_table(path, columns=["formatid"], read_dictionary=["formatid"])["formatid"].unique().to_pylist())


def _crawl_pending(fmt: str) -> str | None:
    for path in SOURCE.glob("*.parquet"):
        stat = path.stat()
        if fmt in _formats_in(path, stat.st_size, stat.st_mtime_ns):
            return None
    return f"no replays of it in {SOURCE.as_posix()}"


def _is_merged(path: Path, after_ns: int) -> bool:
    """Whether `path` is a complete Parquet file written after the last part was finished."""
    try:
        pq.read_metadata(path)
    except (OSError, pa.ArrowInvalid):
        return False
    return path.stat().st_mtime_ns >= after_ns


def _parse_pending(output_dir: Path) -> str | None:
    sources = list(SOURCE.glob("*.parquet"))
    if not sources:
        return f"no source files in {SOURCE.as_posix()}"
    parts = [output_dir / "parts" / s.stem for s in sources]
    done = sum(part_done(p, s) for p, s in zip(parts, sources))
    if done < len(parts):
        return f"{done} of {len(parts)} source files parsed"
    last = max((p / "_DONE").stat().st_mtime_ns for p in parts)
    tables = [t for t in TABLE_COLUMNS if any((p / f"{t}.parquet").exists() for p in parts)]
    if not all(_is_merged(output_dir / f"{t}.parquet", last) for t in tables):
        return "parsed parts not merged"
    return None


def _signature(paths: tuple[Path, ...]) -> dict[str, list[int] | None]:
    return {p.as_posix(): [p.stat().st_size, p.stat().st_mtime_ns] if p.exists() else None for p in paths}


def _marker(step: Step) -> Path:
    return STATE / step.name / "_DONE"


def reason_to_run(step: Step, mysql: bool) -> str | None:
    """Why `step` has to run, or None when it is finished."""
    if step.pending:
        return step.pending()
    try:
        marker = json.loads(_marker(step).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return "not run yet"
    if marker["command"] != list(step.command):
        return "last run had other arguments"
    if step.to_mysql and mysql and not marker["mysql"]:
        return "MySQL tables not written"
    for what, paths in (("input", step.inputs), ("output", step.outputs)):
        now = _signature(paths)
        changed = [p for p in now if now[p] != marker[what].get(p)]
        if changed or len(now) != len(marker[what]):
            return f"{what} changed: {', '.join(changed[:3]) or 'fewer files'}"
    return None


def _write_marker(step: Step, mysql: bool, inputs: dict) -> None:
    path = _marker(step)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"finished": datetime.now().isoformat(timespec="seconds"), "command": step.command,
                               "mysql": mysql, "input": inputs, "output": _signature(step.outputs)}, indent=1),
                   encoding="utf-8")
    os.replace(tmp, path)


# ---------------------------------------------------------------- steps
def build_steps(output_dir: Path, formats: list[str], mysql: bool, workers: int, chunk_rows: int) -> list[Step]:
    """Every step in the order it runs; a step only reads what earlier steps (or the inputs outside the pipeline) wrote."""
    out = str(output_dir)
    tables = tuple(output_dir / f"{t}.parquet" for t in TABLE_COLUMNS)
    usage, sets = AGG / "pokemon_usage_stats.parquet", AGG / "pokemon_set_stats.parquet"
    tera = (AGG / "pokemon_tera_summary.parquet", AGG / "pokemon_tera_types.parquet")
    matchups = AGG / "duo_matchup_stats.parquet"
    calc, species = WEB / "calc_master.json", WEB / "species_forms.json"
    master = tuple(sorted(MASTER.glob("*.csv")))

    def aggregate(name: str, module: str, outputs: tuple[Path, ...], *, args: tuple[str, ...] = (),
                  reads: tuple[Path, ...] = (), to_mysql: bool = False) -> Step:
        return Step(name, (module, "--output-dir", out, "--map", str(MAP), "--out", str(AGG), *args),
                    (*tables, MAP, *reads), outputs, to_mysql=to_mysql)

    crawls = [Step(f"crawl:{f}", ("python.crawl_data.data_vgc", "--formats", f, "--all-replays", "--logs", str(CRAWL_LOGS),
                                  "--out", str(SOURCE)),
                   (), (SOURCE / f"{f}.parquet",), ("--num_workers", "4"), pending=lambda f=f: _crawl_pending(f))
              for f in formats]
    parse = Step("parse", ("parser.runner", "--data-dir", str(SOURCE), "--out-dir", out, "--id-col", "id", "--resume"),
                 tuple(o for c in crawls for o in c.outputs), tables,
                 ("--workers", str(workers), "--chunk-rows", str(chunk_rows)), pending=lambda: _parse_pending(output_dir))
    load = Step("mysql", ("python.database.to_sql", "--output-dir", out, "--resume"), tables, ())
    return [
        *crawls, parse, *([load] if mysql else []),
        Step("name-map", ("python.data_quality.pokemon_name_mapping", "--team-slot", str(output_dir / "battle_team_slot.parquet"),
                          "--species-dir", out, "--out-dir", str(MAP.parent)),
             (*tables, DEFAULT_OVERRIDES, DEFAULT_NON_CANONICAL, MASTER / "stats_raw.csv"), (MAP,), to_mysql=True),
        aggregate("pokemon_usage", "python.analytics.pokemon_usage", (usage, AGG / "regulation_totals.csv"), to_mysql=True),
        aggregate("tera_stats", "python.analytics.tera_stats", tera, args=("--usage", str(usage)), reads=(usage,), to_mysql=True),
        aggregate("set_stats", "python.analytics.set_stats", (sets,), args=("--usage", str(usage)), reads=(usage,)),
        aggregate("partner_stats", "python.analytics.partner_stats", (AGG / "pokemon_partner_stats.parquet",), to_mysql=True),
        aggregate("usage_trend", "python.analytics.usage_trend",
                  (AGG / "pokemon_usage_monthly.parquet", AGG / "regulation_monthly_totals.csv"), to_mysql=True),
        aggregate("matchup_stats", "python.analytics.matchup_stats", (AGG / "pokemon_matchup_stats.parquet",), to_mysql=True),
        aggregate("duo_stats", "python.analytics.duo_stats", (AGG / "duo_turn_counts.parquet",)),
        aggregate("duo_matchups", "python.analytics.duo_stats", (matchups,), args=("--matchups",)),
        aggregate("usage_component", "python.recommendation.components", (AGG / "recommendation_usage_component.parquet",)),
        aggregate("dim_tables", "python.analytics.dim_tables",
                  tuple(AGG / f"dim_{d}.csv" for d in ("regulation", "rating_band", "month", "species")), to_mysql=True),
        Step("export_web", ("python.analytics.export_web", "--agg", str(AGG), "--out", str(WEB), "--master", str(MASTER)),
             (usage, *tera, sets, AGG / "regulation_totals.csv", AGG / "regulation_monthly_totals.csv", AGG / "dim_regulation.csv",
              *(AGG / f"{t}.parquet" for t in ("pokemon_partner_stats", "pokemon_usage_monthly", "pokemon_matchup_stats",
                                               "recommendation_usage_component")), HYBRID_WEIGHTS, *master), (species,)),
        Step("calc_master", ("python.analytics.calc_master", "--master", str(MASTER), "--data", str(WEB), "--out", str(calc),
                             "--rules-table", str(RULES_TABLE)),
             (species, REGISTRY_PATH, *sorted(RULES_DIR.glob("*.json")),
              *sorted(LEARNSETS_DIR.glob("*.json")), *master), (calc,)),
        Step("duo_counters", ("python.analytics.export_duo_counters", "--agg", str(AGG), "--out", str(WEB),
                              "--calc-master", str(calc)),
             (matchups, sets, *tera, calc, DUO_WEIGHTS), (WEB / "duo_counters" / "index.json",)),
    ]


def plan(steps: list[Step], mysql: bool) -> list[tuple[Step, str | None]]:
    """(step, why it would run or None), counting on the steps before it: what reads a file about to be rewritten runs too."""
    rows, rewritten = [], {}
    for step in steps:
        reason = reason_to_run(step, mysql)
        upstream = next((rewritten[p] for p in step.inputs if p in rewritten), None)
        if reason is None and upstream:
            reason = f"after {upstream}"
        if reason:
            rewritten.update(dict.fromkeys(step.outputs, step.name))
        rows.append((step, reason))
    return rows


# ---------------------------------------------------------------- CLI
def run_module(command: list[str]) -> int:
    """`python -m <module> <arguments>` in its own process, so its memory is free again before the next step."""
    env = {"OPENBLAS_NUM_THREADS": "1", **os.environ}
    return subprocess.run([sys.executable, "-m", *command], env=env).returncode


def main(argv=None, execute: Execute = run_module, registry: Registry = REGISTRY) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--output-dir", type=Path, required=True, help="parser output the MySQL load and the aggregates read")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="print the steps and their state, run nothing")
    mode.add_argument("--resume", action="store_true", help="continue: skip the finished steps")
    ap.add_argument("--formats", nargs="*", metavar="FORMAT", choices=registry.crawl_formats(),
                    help="crawl only these replay formats of the active regulations (none given: no crawl)")
    ap.add_argument("--skip-mysql", action="store_true", help="leave out the MySQL load and the aggregate tables in MySQL")
    ap.add_argument("--workers", type=int, default=3, help="parser processes")
    ap.add_argument("--chunk-rows", type=int, default=10_000, help="logs the parser reads into memory at a time")
    args = ap.parse_args(argv)
    mysql = not args.skip_mysql
    formats = registry.crawl_formats() if args.formats is None else args.formats
    steps = build_steps(args.output_dir, formats, mysql, args.workers, args.chunk_rows)

    if args.dry_run:
        rows = plan(steps, mysql)
        width = max(len(s.name) for s in steps)
        for step, reason in rows:
            print(f"RUN   {step.name:<{width}}  {reason}" if reason else f"DONE  {step.name}")
        print(f"{sum(r is not None for _, r in rows)} of {len(rows)} steps to run. Dry run: nothing executed.")
        return 0

    parts = args.output_dir / "parts"
    if not args.resume and (any(STATE.glob("*/_DONE")) or (parts.is_dir() and any(parts.iterdir()))):
        print("ERROR results of an earlier run exist: --dry-run shows them, --resume continues from them", file=sys.stderr)
        return 1
    for i, step in enumerate(steps, start=1):
        reason = reason_to_run(step, mysql)
        if reason is None:
            print(f"[{i}/{len(steps)}] {step.name}: done, skipped", flush=True)
            continue
        command = [*step.command, *step.tuning, *(["--to-mysql"] if step.to_mysql and mysql else [])]
        print(f"[{i}/{len(steps)}] {step.name} ({reason}): python -m {subprocess.list2cmdline(command)}", flush=True)
        inputs = _signature(step.inputs)
        code = execute(command)
        problem = f"exit code {code}" if code else None
        if not problem and step.pending:
            problem = step.pending()
        elif not problem:
            missing = [p.as_posix() for p in step.outputs if not p.exists()]
            problem = f"did not write {', '.join(missing)}" if missing else None
        if problem:
            print(f"ERROR {step.name}: {problem}. Later steps not run; fix it and continue with --resume", file=sys.stderr)
            return code or 1
        if not step.pending:
            _write_marker(step, mysql, inputs)
    print("Pipeline finished.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
