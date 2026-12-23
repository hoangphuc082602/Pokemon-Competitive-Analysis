// The Speed analyzer's façade (#177, ADR-025): python/calculations/speed_facade.py, written into the shared engine only by
// speed.html, so the other engine pages do not download it. Every module it needs beyond ENGINE_FILES is listed here
// (pytest checks the list against its imports).
import speedFacade from "../../python/calculations/speed_facade.py?raw";
import { engineFunction } from "./engine";
import type { SpeedRequest, SpeedResult } from "./speed";

export const SPEED_ENGINE_FILES: Record<string, string> = {
  "python/calculations/speed_facade.py": speedFacade,
};

export interface SpeedEngine {
  /** speed_facade.speed_compare (#177). */
  speedCompare(request: SpeedRequest): SpeedResult;
  seconds: number;
  bytes: number;
}

export async function loadSpeedEngine(): Promise<SpeedEngine> {
  const { call, seconds, bytes } = await engineFunction(SPEED_ENGINE_FILES, "python.calculations.speed_facade", "speed_compare_json");
  return { speedCompare: (request) => JSON.parse(call(JSON.stringify(request))) as SpeedResult, seconds, bytes };
}
