// Team analysis in React (#169; v1.0 team-analysis-panel.ts, #19): speed tiers, roles, type weaknesses / resistances and
// the synergy score, all computed by the Python engine (calc_facade.team_summary). Same tables and notes as v1.0.
import { useId, useMemo } from "react";
import { displayName, type CalcMaster } from "../../../calc";
import { ScrollTable } from "../../../components/ui/ScrollTable";
import { StatusBlock } from "../../../components/ui/StatusBlock";
import { pythonErrorMessage } from "../../../engine";
import { teamError, type Team } from "../../../team";
import { buildTeamSummaryRequest, multiplierLabel, roleLabel, type Role, type TeamSummary } from "../../../team-analysis";
import type { TeamEngine } from "./useTeamEngine";

const note = "my-1.5 text-label text-muted";
const num = "text-right tabular-nums";

function Table({ label, head, numericFrom = 1, children }: { label: string; head: string[]; numericFrom?: number; children: React.ReactNode }) {
  return (
    <ScrollTable label={label}>
      <thead><tr>{head.map((h, i) => <th key={i} scope="col" className={i >= numericFrom ? num : undefined}>{h}</th>)}</tr></thead>
      <tbody>{children}</tbody>
    </ScrollTable>
  );
}

type Outcome = { summary: TeamSummary } | { message: string; tone: "empty" | "error" };

function analyse(master: CalcMaster, team: Team, engine: TeamEngine): Outcome {
  if (team.members.length === 0) return { message: "Add Pokémon to analyse the team.", tone: "empty" };
  const bad = teamError(team);
  if (bad) return { message: `Fix the team to analyse it: ${bad}`, tone: "error" };
  try {
    return { summary: engine.teamSummary(buildTeamSummaryRequest(master, team)) };
  } catch (e) {
    return { message: `The engine refused this team: ${pythonErrorMessage(e)}`, tone: "error" };
  }
}

export function TeamAnalysis({ master, team, engine }: { master: CalcMaster; team: Team; engine: TeamEngine }) {
  const outcome = useMemo(() => analyse(master, team, engine), [master, team, engine]);
  const id = useId();   // two analyses side by side on the comparison page (#178): headings need their own ids
  if (!("summary" in outcome)) return <StatusBlock kind={outcome.tone}>{outcome.message}</StatusBlock>;
  const s = outcome.summary;
  const roleCounts = (Object.entries(s.roles) as [Role, number][]).map(([r, n]) => `${roleLabel(r)}: ${n}`).join(" · ");
  const tone = (x: number) => (x > 1 ? "text-down" : x < 1 ? "text-up" : "");
  return (
    <div data-testid="team-analysis" className="grid gap-4">
      <section aria-labelledby={`${id}-speed`}>
        <h3 id={`${id}-speed`} className="mb-1 mt-2 text-sub font-semibold">Speed tiers</h3>
        <p className={note}>Level-50 Speed, fastest first, with Choice Scarf (×1.5) and Iron Ball (×0.5). Not included: Tailwind, Trick
          Room, paralysis, stat stages, speed abilities.</p>
        <Table label="Speed tiers" head={["Pokémon", "Speed"]}>
          {s.speed_tiers.map((t) => {
            const item = team.members[t.index]?.item;
            return <tr key={t.index}><th scope="row">{`${t.index + 1}. ${t.name}${item ? ` (${displayName(item)})` : ""}`}</th>
              <td className={num}>{t.speed}</td></tr>;
          })}
        </Table>
      </section>
      <section aria-labelledby={`${id}-roles`}>
        <h3 id={`${id}-roles`} className="mb-1 mt-2 text-sub font-semibold">Roles</h3>
        <p className={note}>Engine rule on level-50 stats: Atk or SpA ≥ 170 with Spe ≥ 150 = sweeper; otherwise Def or SpD ≥ 150 = wall;
          else balanced. A stat-based label, not how the Pokémon is used in battles.</p>
        <p className="my-1.5">{roleCounts}</p>
        <Table label="Roles" head={["Pokémon", "Role", "Atk", "SpA", "Def", "SpD", "Spe"]} numericFrom={2}>
          {s.members.map((m, i) => <tr key={i}><th scope="row">{`${i + 1}. ${m.name}`}</th><td>{roleLabel(m.role)}</td>
            {(["atk", "spatk", "def", "spdef", "spe"] as const).map((k) => <td key={k} className={num}>{m.stats[k]}</td>)}</tr>)}
        </Table>
      </section>
      <section aria-labelledby={`${id}-types`}>
        <h3 id={`${id}-types`} className="mb-1 mt-2 text-sub font-semibold">Type weaknesses and resistances</h3>
        <p className={note}>Damage multiplier of each attacking type on each member (type chart from PokéAPI plus the member's defensive
          ability, e.g. Levitate, Flash Fire); blank = neutral. Tera, weather and attacker abilities are not included.</p>
        <Table label="Type weaknesses and resistances" head={["Attacking type", ...s.members.map((m, i) => `${i + 1}. ${m.name}`), "Weak", "Resist", "Immune"]}>
          {s.type_table.map((r) => <tr key={r.type}><th scope="row">{displayName(r.type)}</th>
            {r.multipliers.map((x, i) => <td key={i} className={`${num} ${tone(x)}`}>{multiplierLabel(x)}</td>)}
            <td className={`${num} ${r.weak >= 3 ? "text-down font-semibold" : ""}`}>{r.weak}</td>
            <td className={num}>{r.resist}</td><td className={num}>{r.immune}</td></tr>)}
        </Table>
      </section>
      <section aria-labelledby={`${id}-synergy`}>
        <h3 id={`${id}-synergy`} className="mb-1 mt-2 text-sub font-semibold">Synergy score</h3>
        <p className="my-1.5"><strong data-testid="synergy">{s.synergy_score}</strong></p>
        <p className={note}>Count over the table above: (resisted + immune) − weak, one per member and attacking type. A simple defensive
          tally, not a validated measure of team strength.</p>
      </section>
    </div>
  );
}
