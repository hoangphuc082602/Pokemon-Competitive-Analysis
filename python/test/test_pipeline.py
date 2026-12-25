"""Local pipeline command (#206): the step plan from fake completion markers, and what a run executes."""
import importlib.util
import json
import os
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from python import pipeline
from python.analytics.regulation_registry import REGISTRY

OUT = Path("data/out")
AGG = Path("data/aggregates")
AGGREGATES = ["name-map", "pokemon_usage", "tera_stats", "set_stats", "partner_stats", "usage_trend", "matchup_stats",
              "duo_stats", "duo_matchups", "usage_component", "dim_tables"]
EXPORTS = ["export_web", "calc_master", "duo_counters"]
CRAWLS = ["crawl:gen9vgc2024regf", "crawl:gen9vgc2024regfbo3"]
STEPS = [*CRAWLS, "parse", "mysql", *AGGREGATES, *EXPORTS]
# What each script writes (its own `main`), so the fake run leaves the same files behind.
WRITES = {
    "python.data_quality.pokemon_name_mapping": ["data/mapping/pokemon_name_map.csv"],
    "python.analytics.pokemon_usage": [AGG / "pokemon_usage_stats.parquet", AGG / "regulation_totals.csv"],
    "python.analytics.tera_stats": [AGG / "pokemon_tera_summary.parquet", AGG / "pokemon_tera_types.parquet"],
    "python.analytics.set_stats": [AGG / "pokemon_set_stats.parquet"],
    "python.analytics.partner_stats": [AGG / "pokemon_partner_stats.parquet"],
    "python.analytics.usage_trend": [AGG / "pokemon_usage_monthly.parquet", AGG / "regulation_monthly_totals.csv"],
    "python.analytics.matchup_stats": [AGG / "pokemon_matchup_stats.parquet"],
    "python.recommendation.components": [AGG / "recommendation_usage_component.parquet"],
    "python.analytics.dim_tables": [AGG / f"dim_{d}.csv" for d in ("regulation", "rating_band", "month", "species")],
    "python.analytics.export_web": ["web/public/data/species_forms.json"],
    "python.analytics.calc_master": ["web/public/data/calc_master.json"],
    "python.analytics.export_duo_counters": ["web/public/data/duo_counters/index.json"],
}


def _touch(path, text="x"):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _source(name, *formats):
    path = Path("data/vgc_data") / f"{name}.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.table({"id": [f"{f}-1" for f in formats], "formatid": list(formats)}), path)


def _part(name, done=True):
    part = OUT / "parts" / name
    part.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.table({"battle_id": [name]}), part / "battle.parquet")
    if done:
        _touch(part / "_DONE")


def _merge():
    pq.write_table(pa.table({"battle_id": ["merged"]}), OUT / "battle.parquet")


class Fake:
    """Stands in for running a step's command: records it and writes the files the real script would."""

    def __init__(self):
        self.commands, self.fail, self.write = [], None, True

    @property
    def modules(self):
        return [c[0].rsplit(".", 1)[-1] for c in self.commands]

    def __call__(self, command):
        self.commands.append(command)
        module = command[0]
        if self.fail == module:
            return 3
        if not self.write:
            return 0
        if module == "python.crawl_data.data_vgc":
            fmt = command[command.index("--formats") + 1]
            _source(fmt, fmt)
        elif module == "parser.runner":
            for src in Path("data/vgc_data").glob("*.parquet"):     # as --resume: finished parts are kept
                done = OUT / "parts" / src.stem / "_DONE"
                if not done.exists() or done.stat().st_mtime_ns < src.stat().st_mtime_ns:
                    _part(src.stem)
            _merge()
        elif module == "python.analytics.duo_stats":
            _touch(AGG / ("duo_matchup_stats.parquet" if "--matchups" in command else "duo_turn_counts.parquet"))
        for path in WRITES.get(module, []):
            _touch(path)
        return 0


@pytest.fixture
def run(tmp_path, monkeypatch):
    """run(*options) -> exit code, in an empty project folder with a registry of one active regulation."""
    monkeypatch.chdir(tmp_path)
    active = next(r for r in REGISTRY.regulations if r.id == "gen9vgc2024regf")
    inactive = REGISTRY.regulations[-1]._replace(active=False)
    registry = REGISTRY._replace(regulations=(active, inactive))
    fake = Fake()

    def call(*options, registry=registry):
        return pipeline.main(["--output-dir", str(OUT), *options], execute=fake, registry=registry)

    call.fake, call.registry = fake, registry
    return call


def _plan(capsys):
    """{step: (state, reason)} of the printed plan, in order."""
    rows = [line.split(None, 2) for line in capsys.readouterr().out.splitlines() if line.startswith(("DONE", "RUN"))]
    return {r[1]: (r[0], r[2] if len(r) > 2 else "") for r in rows}


def _states(plan):
    return {name: state for name, (state, _) in plan.items()}


def test_dry_run_lists_every_step_in_order_and_runs_nothing(run, capsys):
    assert run("--dry-run") == 0
    plan = _plan(capsys)
    assert list(plan) == STEPS                      # the inactive regulation is not crawled
    assert set(_states(plan).values()) == {"RUN"}
    assert run.fake.commands == [] and not Path("data").exists()


def test_dry_run_reads_the_parser_markers(run, capsys):
    _source("Gen 9 VGC 2024_part1", "gen9vgc2024regf")
    _source("Gen 9 VGC 2024_part2", "gen9vgc2024regf", "gen9vgc2024regfbo3")
    _part("Gen 9 VGC 2024_part1")
    _part("Gen 9 VGC 2024_part2", done=False)
    run("--dry-run")
    plan = _plan(capsys)
    assert [plan[c][0] for c in CRAWLS] == ["DONE", "DONE"]      # their replays are in the source files
    assert plan["parse"] == ("RUN", "1 of 2 source files parsed")

    _part("Gen 9 VGC 2024_part2")
    run("--dry-run")
    assert _plan(capsys)["parse"] == ("RUN", "parsed parts not merged")

    (OUT / "battle.parquet").write_bytes(b"PAR1 cut off")        # interrupted while merging
    run("--dry-run")
    assert _plan(capsys)["parse"] == ("RUN", "parsed parts not merged")

    _merge()
    run("--dry-run")
    assert _plan(capsys)["parse"][0] == "DONE"

    os.utime(OUT / "battle.parquet", (0, 0))                     # merged before the last part was parsed
    run("--dry-run")
    assert _plan(capsys)["parse"] == ("RUN", "parsed parts not merged")


def test_a_full_run_executes_the_steps_in_order_then_everything_is_done(run, capsys):
    assert run() == 0
    assert run.fake.modules == ["data_vgc", "data_vgc", "runner", "to_sql", "pokemon_name_mapping", "pokemon_usage",
                                "tera_stats", "set_stats", "partner_stats", "usage_trend", "matchup_stats", "duo_stats",
                                "duo_stats", "components", "dim_tables", "export_web", "calc_master",
                                "export_duo_counters"]
    capsys.readouterr()
    run("--dry-run")
    assert _states(_plan(capsys)) == dict.fromkeys(STEPS, "DONE")
    run.fake.commands.clear()
    assert run("--resume") == 0 and run.fake.commands == []


def test_a_failed_step_stops_the_run_and_resume_continues_there(run):
    run.fake.fail = "python.analytics.partner_stats"
    assert run() == 3
    assert run.fake.modules[-1] == "partner_stats"
    run.fake.fail = None
    run.fake.commands.clear()
    assert run("--resume") == 0
    assert run.fake.modules[0] == "partner_stats" and run.fake.modules[-1] == "export_duo_counters"


def test_a_step_that_writes_nothing_is_not_marked_done(run, capsys):
    run.fake.write = False
    assert run() == 1
    assert run.fake.modules == ["data_vgc"]
    assert "crawl:gen9vgc2024regf" in capsys.readouterr().err


def test_a_run_over_earlier_results_needs_resume(run, capsys):
    assert run() == 0
    run.fake.commands.clear()
    assert run() == 1
    assert "--resume" in capsys.readouterr().err and run.fake.commands == []


def test_new_replays_send_everything_after_them_through_again(run, capsys):
    run()
    capsys.readouterr()
    activated = run.registry.regulations[1]._replace(active=True)
    registry = run.registry._replace(regulations=(run.registry.regulations[0], activated))
    run("--dry-run", registry=registry)
    states = _states(_plan(capsys))
    new = [f"crawl:{f}" for f in activated.replay_formats]
    assert [s for s in states if states[s] == "DONE"] == CRAWLS
    assert list(states)[2:4] == new
    run.fake.commands.clear()
    assert run("--resume", registry=registry) == 0
    assert run.fake.modules[:4] == ["data_vgc", "data_vgc", "runner", "to_sql"] and len(run.fake.commands) == len(STEPS)


def test_replays_crawled_again_are_parsed_again(run, capsys):
    run()
    Path("data/vgc_data/gen9vgc2024regf.parquet").unlink()       # how a crawled format is refreshed
    run.fake.commands.clear()
    assert run("--resume") == 0
    assert run.fake.modules[:3] == ["data_vgc", "runner", "to_sql"] and run.fake.modules[-1] == "export_duo_counters"


def test_only_the_steps_that_read_a_changed_file_run_again(run, capsys):
    run()
    (AGG / "duo_matchup_stats.parquet").unlink()
    capsys.readouterr()
    run("--dry-run")
    states = _states(_plan(capsys))
    assert [s for s in states if states[s] == "RUN"] == ["duo_matchups", "duo_counters"]


def test_a_new_pokeapi_crawl_exports_the_web_data_again(run, capsys):
    run()
    _touch("data/raw/pokemon_type_raw.csv")
    capsys.readouterr()
    run("--dry-run")
    states = _states(_plan(capsys))
    assert [s for s in states if states[s] == "RUN"] == EXPORTS


def test_results_of_another_output_dir_do_not_count(run, capsys):
    run()
    capsys.readouterr()
    pipeline.main(["--output-dir", "data/other", "--dry-run"], execute=run.fake, registry=run.registry)
    states = _states(_plan(capsys))
    assert states["parse"] == states["pokemon_usage"] == states["export_web"] == "RUN"


def test_skip_mysql_leaves_the_load_out_and_a_later_run_with_mysql_writes_the_tables(run, capsys):
    assert run("--skip-mysql") == 0
    assert "to_sql" not in run.fake.modules and not any("--to-mysql" in c for c in run.fake.commands)
    capsys.readouterr()
    run("--dry-run")
    states = _states(_plan(capsys))
    assert states["mysql"] == states["name-map"] == states["pokemon_usage"] == "RUN" and states["parse"] == "DONE"

    assert run("--resume") == 0
    assert any(c[0].endswith("pokemon_usage") and "--to-mysql" in c for c in run.fake.commands)
    capsys.readouterr()
    run("--dry-run", "--skip-mysql")
    assert set(_states(_plan(capsys)).values()) == {"DONE"}


def test_formats_limits_the_crawl_to_active_formats(run, capsys):
    run("--dry-run", "--formats", "gen9vgc2024regfbo3")
    assert [s for s in _plan(capsys) if s.startswith("crawl:")] == ["crawl:gen9vgc2024regfbo3"]
    run("--dry-run", "--formats")
    assert not [s for s in _plan(capsys) if s.startswith("crawl:")]
    with pytest.raises(SystemExit):
        run("--dry-run", "--formats", run.registry.regulations[1].replay_formats[0])


def test_worker_count_does_not_invalidate_a_finished_step(run, capsys):
    run("--workers", "1")
    capsys.readouterr()
    run("--dry-run", "--workers", "4")
    assert set(_states(_plan(capsys)).values()) == {"DONE"}


def test_a_step_last_run_with_other_arguments_runs_again(run, capsys):
    run()
    path = Path("data/pipeline/partner_stats/_DONE")
    marker = json.loads(path.read_text(encoding="utf-8"))
    marker["command"] += ["--min-support", "50"]
    path.write_text(json.dumps(marker), encoding="utf-8")
    capsys.readouterr()
    run("--dry-run")
    assert _plan(capsys)["partner_stats"] == ("RUN", "last run had other arguments")


def test_every_option_passed_to_a_step_exists_in_its_script(run):
    run()
    for module, *args in run.fake.commands:
        source = Path(importlib.util.find_spec(module).origin).read_text(encoding="utf-8")
        assert not [a for a in args if a.startswith("--") and f'"{a}"' not in source], module


def test_markers_are_json_named_done(run):
    run()
    marker = json.loads(Path("data/pipeline/pokemon_usage/_DONE").read_text(encoding="utf-8"))
    assert marker["command"][0] == "python.analytics.pokemon_usage" and marker["finished"]
