// The calc's answer (#162, UX-04): range, KO estimate, what made the number, the 16 rolls and both sides' stats. Every
// graphic has its figures as text.
import { displayName, koLabel, STATS } from "../../../calc";
import { STAT_LABEL } from "../../../components/pokemon-editor/editor-state";
import { resultFactors, type Outcome } from "./calc-state";

type Ready = Extract<Outcome, { result: unknown }>;
const CELL = "border-0 border-t border-solid border-border px-2 py-1";
const percent = (r: Ready["result"]) => `${r.min_percent}–${r.max_percent}%`;

/** The defender's HP: solid = lost on every roll, striped = lost on the highest roll. */
function HpBar({ min, max }: { min: number; max: number }) {
  const low = Math.min(min, 100), high = Math.min(max, 100);
  return (
    <div aria-hidden="true" className="my-2 flex h-3 overflow-hidden rounded-full border border-solid border-control-border bg-surface-2">
      <span className="bg-primary" style={{ width: `${low}%` }} />
      <span style={{ width: `${high - low}%`, background: "repeating-linear-gradient(45deg, var(--primary) 0 4px, transparent 4px 8px)" }} />
    </div>
  );
}

/** The answer itself; the page announces it when it changes. */
export function ResultHeadline({ result: r, defender }: Ready) {
  return (
    <>
      <p data-testid="range" className="m-0 text-title font-bold tabular-nums md:text-result">{percent(r)}</p>
      <p data-testid="damage" className="m-0 text-table text-muted">
        {`${r.min_damage}–${r.max_damage} damage of ${displayName(defender.form.form)}'s ${r.defender_stats.hp} HP`}</p>
      <p data-testid="ko" className="mb-0 mt-1 font-semibold">{koLabel(r)}</p>
    </>
  );
}

export function ResultDetails({ result: r, attacker, defender, move }: Ready) {
  const sides = [{ form: attacker.form.form, stats: r.attacker_stats }, { form: defender.form.form, stats: r.defender_stats }];
  return (
    <>
      <HpBar min={r.min_percent} max={r.max_percent} />
      <ul data-testid="factors" className="my-3 flex list-none flex-wrap gap-1 p-0 text-label">
        {resultFactors(r, attacker, move).map((f) => <li key={f} className="rounded-full bg-surface-2 px-2.5 py-0.5">{f}</li>)}
      </ul>
      <ul aria-label="16 damage rolls" className="my-3 grid list-none grid-cols-8 gap-1 p-0 text-center text-label tabular-nums">
        {r.rolls.map((v, i) => <li key={i} className="rounded-r1 bg-surface-2 py-0.5">{v}</li>)}
      </ul>
      <table className="w-full border-collapse text-label tabular-nums">
        <thead>
          <tr className="text-muted">
            <th scope="col" className="px-2 py-1 text-left">Level-50 stats</th>
            {sides.map((s, i) => <th key={i} scope="col" className="px-2 py-1 text-right">{displayName(s.form)}</th>)}
          </tr>
        </thead>
        <tbody>
          {STATS.map((k) => <tr key={k}>
            <th scope="row" className={`${CELL} text-left font-semibold text-muted`}>{STAT_LABEL[k]}</th>
            {sides.map((s, i) => <td key={i} className={`${CELL} text-right`}>{s.stats[k]}</td>)}
          </tr>)}
        </tbody>
      </table>
      <p className="mb-0 mt-3 text-label text-muted">KO chances count one use of the move; “2HKO” = it takes at least half the HP, not the sum of two uses.</p>
    </>
  );
}

/** Small screens: the answer, or why there is none, stays at the bottom of the window while the visitor edits. */
export function ResultBar({ outcome, waiting }: { outcome: Outcome | null; waiting: string }) {
  return (
    <a href="#result" className="sticky bottom-0 z-10 -mx-4 mt-4 flex min-h-12 items-center gap-3 border-0 border-t border-solid border-border bg-surface px-4 py-2 text-table text-text no-underline md:hidden">
      <span className="sr-only">See the result: </span>
      {!outcome ? waiting : "error" in outcome ? <span className="text-down">{outcome.error}</span>
        : <><strong className="whitespace-nowrap tabular-nums">{percent(outcome.result)}</strong>{" "}<span>{koLabel(outcome.result)}</span></>}
    </a>
  );
}
