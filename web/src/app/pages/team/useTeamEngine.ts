// One Python engine load for the whole team page (#169, UX-06): the analysis and the suggestions share it. Pyodide is
// downloaded only after the visitor asks, and only once (engine.ts keeps the promise); a failed load can be retried.
import { useEffect, useState } from "react";
import type { Engine } from "../../../engine";

/** What the team page uses of the engine; tests pass a recorded one. */
export type TeamEngine = Pick<Engine, "teamSummary" | "loadRecommendation" | "recommend" | "suggestSwaps" | "seconds" | "bytes">;

export type EngineLoad = { status: "idle" } | { status: "loading" } | { status: "error"; message: string } | { status: "ready"; engine: TeamEngine };

export function useTeamEngine(loadArg: () => Promise<TeamEngine>): { load: EngineLoad; start: () => void } {
  const [loadEngine] = useState(() => loadArg);
  const [load, setLoad] = useState<EngineLoad>({ status: "idle" });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (attempt === 0) return;
    let live = true;
    loadEngine().then((engine) => { if (live) setLoad({ status: "ready", engine }); })
      .catch((e: unknown) => { if (live) setLoad({ status: "error", message: e instanceof Error ? e.message : String(e) }); });
    return () => { live = false; };
  }, [loadEngine, attempt]);
  const start = () => {
    if (load.status === "loading" || load.status === "ready") return;
    setLoad({ status: "loading" });
    setAttempt((n) => n + 1);
  };
  return { load, start };
}

/** The value, once it has not changed for `ms` (the analysis and the ranking follow edits without running on each key). */
export function useDebounced<T>(value: T, ms: number): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), ms);
    return () => clearTimeout(timer);
  }, [value, ms]);
  return settled;
}
