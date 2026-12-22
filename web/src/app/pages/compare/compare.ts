// Team comparison (#178): picking each team (a saved team or a share link) exactly as the team builder opens it, and the
// side-by-side rows the page derives from the two engine summaries. Pure: no DOM, no Pyodide. Read-only: nothing here
// writes to the saved teams.
import { displayName, type CalcMaster } from "../../../calc";
import { decodeTeam, TeamLinkError, type SavedTeam, type Team } from "../../../team";
import { roleLabel, type Role, type TeamSummary } from "../../../team-analysis";
import { emptyState, LINK_PREFIX, openTeam, teamOf } from "../team/team-state";

export type Slot = { status: "none" } | { status: "error"; message: string } | { status: "ready"; team: Team; source: string; notes: string[] };

export const NO_TEAM: Slot = { status: "none" };

/** The team as the team builder would analyse it after opening it (same repairs, each one noted). */
function opened(master: CalcMaster, team: Team, source: string): Slot {
  const { state, notes } = openTeam(master, emptyState(master), team, null);
  return { status: "ready", team: teamOf(master, state), source, notes };
}

export function fromSaved(master: CalcMaster, saved: SavedTeam[], id: string): Slot {
  const team = saved.find((t) => t.id === id);
  return team ? opened(master, team, `Saved team “${team.name || "unnamed"}”`) : NO_TEAM;
}

/** A share link as copied from the team builder (whole URL, "#team=…" or the code alone). */
export function fromLink(master: CalcMaster, text: string): Slot {
  const link = text.trim();
  if (!link) return { status: "error", message: "Paste a team link first." };
  const at = link.indexOf(LINK_PREFIX);
  try {
    return opened(master, decodeTeam(at >= 0 ? link.slice(at + LINK_PREFIX.length) : link), "Team from a share link");
  } catch (e) {
    if (!(e instanceof TeamLinkError)) throw e;
    return { status: "error", message: `The team link could not be opened: ${e.message}` };
  }
}

/** The reason the comparison cannot run yet, or null. */
export function notReady(a: Slot, b: Slot): string | null {
  const empty = (s: Slot) => s.status === "ready" && s.team.members.length === 0;
  if (a.status !== "ready" && b.status !== "ready") return "Pick two teams to compare.";
  if (a.status !== "ready" || b.status !== "ready") return "Pick the second team to compare.";
  if (empty(a) || empty(b)) return "An empty team has nothing to compare: pick a team with at least one Pokémon.";
  return null;
}

export type ContrastRow = [label: string, a: string, b: string];

/** Calculated properties of each team, side by side: no winner, no probability. */
export function contrast(a: TeamSummary, b: TeamSummary): ContrastRow[] {
  const speeds = (s: TeamSummary) => s.speed_tiers.map((t) => t.speed);
  const roles = (s: TeamSummary) => (Object.entries(s.roles) as [Role, number][]).map(([r, n]) => `${roleLabel(r)} ${n}`).join(", ") || "—";
  const weak3 = (s: TeamSummary) => s.type_table.filter((r) => r.weak >= 3).map((r) => displayName(r.type)).join(", ") || "none";
  const both = (f: (s: TeamSummary) => string): [string, string] => [f(a), f(b)];
  return [
    ["Pokémon", ...both((s) => String(s.members.length))],
    ["Fastest level-50 Speed", ...both((s) => String(Math.max(...speeds(s))))],
    ["Slowest level-50 Speed", ...both((s) => String(Math.min(...speeds(s))))],
    ["Roles", ...both(roles)],
    ["Attacking types 3+ members are weak to", ...both(weak3)],
    ["Synergy score", ...both((s) => String(s.synergy_score))],
  ];
}
