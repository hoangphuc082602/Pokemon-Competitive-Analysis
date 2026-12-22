// Speed analyzer (#177): the request sent to the Python façade's speed_compare (python/calculations/speed_facade.py) and
// its response, and the tallies the page shows. Pure: no DOM, no Pyodide. Every Speed comes from the engine.
import { calcScope, displayName, facadeSide, type CalcMaster, type CalcRegulation, type SideInput } from "./calc";

export type Verdict = "faster" | "tie" | "slower";

export interface SpeedRequest {
  subject: ReturnType<typeof facadeSide> & { name: string; item: string };
  others: { name: string; base_spe: number }[];
}

export interface SpeedResult {
  speed: number;
  spreads: { id: string; label: string }[];
  others: { name: string; base_spe: number; speeds: number[]; verdicts: Verdict[] }[];
}

/** The Pokémon of a regulation the subject is compared with: the forms the calc lists (Megas included), by name. */
export function regulationOthers(master: CalcMaster, reg: CalcRegulation): { poke_id: number; name: string; base_spe: number }[] {
  const ids = new Set(calcScope(reg));
  return master.forms.filter((f) => ids.has(f.poke_id))
    .map((f) => ({ poke_id: f.poke_id, name: displayName(f.form), base_spe: f.base_stats.spe }))
    .sort((a, b) => a.name.localeCompare(b.name));
}

export function buildSpeedRequest(master: CalcMaster, side: SideInput, item: string, reg: CalcRegulation): SpeedRequest {
  return { subject: { name: displayName(side.form.form), item, ...facadeSide(master, side) },
    others: regulationOthers(master, reg).map(({ name, base_spe }) => ({ name, base_spe })) };
}

/** How many of the others the subject outspeeds, ties with and is outsped by, under each spread. */
export function tally(result: SpeedResult): Record<Verdict, number>[] {
  return result.spreads.map((_, i) => {
    const out: Record<Verdict, number> = { faster: 0, tie: 0, slower: 0 };
    for (const o of result.others) out[o.verdicts[i]] += 1;
    return out;
  });
}

export const VERDICT_LABEL: Record<Verdict, string> = { faster: "outspeeds", tie: "speed tie", slower: "outsped" };
