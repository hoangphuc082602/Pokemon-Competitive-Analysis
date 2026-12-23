// Runs the project's Python damage engine in the browser with Pyodide (ADR-014, #16). Imported only by the calc page
// and the team page (team analysis #19 and recommendations #56, loaded on request), so no other page downloads Pyodide. The engine source files are bundled as text (?raw) straight from python/ —
// one source of truth, tested by pytest — and written into Pyodide's file system before the façade is imported.
import pkgInit from "../../python/__init__.py?raw";
import calcInit from "../../python/calculations/__init__.py?raw";
import baseDamage from "../../python/calculations/base_damage.py?raw";
import calcFacade from "../../python/calculations/calc_facade.py?raw";
import damageCalc from "../../python/calculations/damage_calc_v2.py?raw";
import battleStats from "../../python/calculations/get_battle_stats.py?raw";
import moveFlags from "../../python/calculations/move_flags.py?raw";
import roleLabel from "../../python/calculations/role_label.py?raw";
import speedCalc from "../../python/calculations/speed_calc.py?raw";
import stabModifier from "../../python/calculations/stab_modifier.py?raw";
import statsCalc from "../../python/calculations/stats_calc.py?raw";
import teamSynergy from "../../python/calculations/team_synergy.py?raw";
import typeCalc from "../../python/calculations/type_calc.py?raw";
import recInit from "../../python/recommendation/__init__.py?raw";
import recFacade from "../../python/recommendation/recommend_facade.py?raw";
import scorer from "../../python/recommendation/scorer.py?raw";
import teamGaps from "../../python/recommendation/team_gaps.py?raw";
import type { CalcResult } from "./calc";
import type { Candidate, RecommendRequest, SwapRequest, SwapResult } from "./recommend";
import type { TeamSummary } from "./team-analysis";

export const PYODIDE_VERSION = "0.26.4";   // Python 3.12, as CI
export const PYODIDE_URL = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;

/** Every module the façade imports, transitively (pytest checks this list against the façade's imports). */
export const ENGINE_FILES: Record<string, string> = {
  "python/__init__.py": pkgInit,
  "python/calculations/__init__.py": calcInit,
  "python/calculations/base_damage.py": baseDamage,
  "python/calculations/calc_facade.py": calcFacade,
  "python/calculations/damage_calc_v2.py": damageCalc,
  "python/calculations/get_battle_stats.py": battleStats,
  "python/calculations/move_flags.py": moveFlags,
  "python/calculations/role_label.py": roleLabel,
  "python/calculations/speed_calc.py": speedCalc,
  "python/calculations/stab_modifier.py": stabModifier,
  "python/calculations/stats_calc.py": statsCalc,
  "python/calculations/team_synergy.py": teamSynergy,
  "python/calculations/type_calc.py": typeCalc,
  "python/recommendation/__init__.py": recInit,
  "python/recommendation/recommend_facade.py": recFacade,
  "python/recommendation/scorer.py": scorer,
  "python/recommendation/team_gaps.py": teamGaps,
};

const HOME = "/home/pyodide";

interface PyodideLike {
  FS: { mkdirTree(path: string): void; writeFile(path: string, data: string): void };
  runPython(code: string): unknown;
  globals: { get(name: string): (arg: string) => string };
}

export interface Engine {
  calculate(request: unknown): CalcResult;
  /** calc_facade.team_summary (#19). */
  teamSummary(request: unknown): TeamSummary;
  /** recommend_facade.load_dataset_json (#56): index one recommendation file (its JSON text). */
  loadRecommendation(fileJson: string): void;
  /** recommend_facade.recommend_json (#56): the hybrid scorer's candidates, best first. */
  recommend(request: RecommendRequest): Candidate[];
  /** recommend_facade.suggest_swaps_json (#57): member swaps of a full team. */
  suggestSwaps(request: SwapRequest): SwapResult;
  /** Seconds from the start of the download to the façade being importable. */
  seconds: number;
  /** Bytes transferred for Pyodide's own files (0 when the browser does not report it, e.g. from cache). */
  bytes: number;
}

/** "Traceback ... ValueError: EVs total 516 > 508" -> "EVs total 516 > 508". */
export function pythonErrorMessage(e: unknown): string {
  const text = e instanceof Error ? e.message : String(e);
  const last = text.trim().split("\n").pop() ?? text;
  return last.replace(/^\w+(Error|Exception): /, "");
}

let pending: Promise<{ engine: Engine; py: PyodideLike }> | null = null;

export function loadEngine(): Promise<Engine> {
  return loadPython().then(({ engine }) => engine);
}

/** A page's own façade (#177): writes `files` into the engine's Python once it is loaded, imports `name` (a JSON string ->
 * JSON string function) from `module`. The files are fetched with the page only, not by every engine page. */
export async function engineFunction(files: Record<string, string>, module: string, name: string):
    Promise<{ call: (arg: string) => string; seconds: number; bytes: number }> {
  const { engine, py } = await loadPython();
  writeFiles(py, files);
  py.runPython(`from ${module} import ${name}`);
  return { call: py.globals.get(name), seconds: engine.seconds, bytes: engine.bytes };
}

function writeFiles(py: PyodideLike, files: Record<string, string>) {
  for (const [path, source] of Object.entries(files)) {
    py.FS.mkdirTree(`${HOME}/${path.slice(0, path.lastIndexOf("/"))}`);
    py.FS.writeFile(`${HOME}/${path}`, source);
  }
}

function loadPython(): Promise<{ engine: Engine; py: PyodideLike }> {
  pending ??= (async () => {
    const t0 = performance.now();
    const mod = (await import(/* @vite-ignore */ `${PYODIDE_URL}pyodide.mjs`)) as {
      loadPyodide(opts: { indexURL: string }): Promise<PyodideLike>;
    };
    const py = await mod.loadPyodide({ indexURL: PYODIDE_URL });
    writeFiles(py, ENGINE_FILES);
    py.runPython(`import sys\nsys.path.insert(0, "${HOME}")\nfrom python.calculations.calc_facade import calculate_json, team_summary_json\nfrom python.recommendation.recommend_facade import load_dataset_json, recommend_json, suggest_swaps_json`);
    const calculateJson = py.globals.get("calculate_json");
    const teamSummaryJson = py.globals.get("team_summary_json");
    const loadDatasetJson = py.globals.get("load_dataset_json");
    const recommendJson = py.globals.get("recommend_json");
    const suggestSwapsJson = py.globals.get("suggest_swaps_json");
    const bytes = performance.getEntriesByType("resource")
      .filter((e) => e.name.startsWith(PYODIDE_URL))
      .reduce((t, e) => t + ((e as PerformanceResourceTiming).transferSize || 0), 0);
    const engine: Engine = {
      calculate: (request: unknown) => JSON.parse(calculateJson(JSON.stringify(request))) as CalcResult,
      teamSummary: (request: unknown) => JSON.parse(teamSummaryJson(JSON.stringify(request))) as TeamSummary,
      loadRecommendation: (fileJson: string) => { loadDatasetJson(fileJson); },
      recommend: (request: RecommendRequest) =>
        (JSON.parse(recommendJson(JSON.stringify(request))) as { candidates: Candidate[] }).candidates,
      suggestSwaps: (request: SwapRequest) => JSON.parse(suggestSwapsJson(JSON.stringify(request))) as SwapResult,
      seconds: (performance.now() - t0) / 1000,
      bytes,
    };
    return { engine, py };
  })();
  pending.catch(() => { pending = null; });   // a failed load can be retried
  return pending;
}
