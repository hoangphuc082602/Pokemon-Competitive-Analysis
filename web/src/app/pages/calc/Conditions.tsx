// Battle conditions of the calc (#162): each control sets one field of CalcField; the hint under a group says only what
// changes how to use it. The full limits are in the page's method note (#163).
import type { ReactNode } from "react";
import { CALC_SCREENS, CALC_STAGES, CALC_TERA_TYPES, displayName, stageLabel, type CalcField, type CalcTeraType,
  type CalcWeather } from "../../../calc";
import { SelectField } from "../../../components/ui/SelectField";

const WEATHER = [["", "None"], ["sun", "Sun"], ["rain", "Rain"], ["snow", "Snow"], ["sand", "Sand"]].map(([value, label]) => ({ value, label }));
const TERA = [{ value: "", label: "Not Terastallized" }, ...CALC_TERA_TYPES.map((t) => ({ value: t, label: displayName(t) }))];
const HITS = [{ value: "", label: "Auto" }, ...Array.from({ length: 10 }, (_, i) => ({ value: String(i + 1), label: String(i + 1) }))];
const STAGES = CALC_STAGES.map((n) => ({ value: String(n), label: stageLabel(n) }));

function Check({ label, checked, onChange }: { label: string; checked: boolean; onChange: (checked: boolean) => void }) {
  return (
    <label className="flex min-h-10 cursor-pointer items-center gap-2 text-table">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} className="size-4 shrink-0" />
      {label}
    </label>
  );
}

function Group({ hint, children }: { hint: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <div className="flex flex-wrap items-end gap-x-4 gap-y-2">{children}</div>
      <p className="mb-0 mt-1 text-label text-muted">{hint}</p>
    </div>
  );
}

export function Conditions({ field, onChange }: { field: CalcField; onChange: (field: CalcField) => void }) {
  const edit = (change: Partial<CalcField>) => onChange({ ...field, ...change });
  const attackerStage = (label: string, stat: "atk" | "spatk" | "def") => (
    <SelectField showLabel label={label} options={STAGES} value={String(field.attacker_stages[stat])}
      onChange={(v) => edit({ attacker_stages: { ...field.attacker_stages, [stat]: Number(v) } })} />);
  const defenderStage = (label: string, stat: "def" | "spdef" | "atk") => (
    <SelectField showLabel label={label} options={STAGES} value={String(field.defender_stages[stat])}
      onChange={(v) => edit({ defender_stages: { ...field.defender_stages, [stat]: Number(v) } })} />);
  return (
    <fieldset className="m-0 min-w-0 rounded-r2 border border-border bg-surface p-4">
      <legend className="px-1 text-sub font-semibold">Battle conditions</legend>
      <div className="grid gap-4 md:grid-cols-2">
        <Group hint="Multi-hit moves only. Auto: 3 for 2–5 hits, 5 with Skill Link.">
          <SelectField showLabel label="Hits" value={field.hits ? String(field.hits) : ""} options={HITS}
            onChange={(v) => edit({ hits: v ? Number(v) : null })} />
        </Group>
        <Group hint="Pick it yourself: abilities do not set it.">
          <SelectField showLabel label="Weather" value={field.weather ?? ""} options={WEATHER}
            onChange={(v) => edit({ weather: (v || null) as CalcWeather })} />
        </Group>
        <Group hint="Changes STAB only.">
          <SelectField showLabel label="Attacker Tera type" value={field.attacker_tera ?? ""} options={TERA}
            onChange={(v) => edit({ attacker_tera: (v || null) as CalcTeraType | null })} />
        </Group>
        <Group hint="You choose: the move's targets and the crit chance are not checked.">
          <Check label="Spread move, 2+ targets (×0.75)" checked={field.multiple_targets} onChange={(multiple_targets) => edit({ multiple_targets })} />
          <Check label="Critical hit (×1.5)" checked={field.critical_hit} onChange={(critical_hit) => edit({ critical_hit })} />
          <Check label="Attacker burned (physical ×0.5)" checked={field.attacker_burned} onChange={(attacker_burned) => edit({ attacker_burned })} />
        </Group>
      </div>
      <p className="mb-1 mt-4 text-label font-semibold text-muted">Defender's screens</p>
      <Group hint="Reflect: physical; Light Screen: special; Aurora Veil: both. ×0.67 in doubles, ×0.5 in singles; a critical hit ignores them.">
        {CALC_SCREENS.map((s) => <Check key={s} label={displayName(s)} checked={field.defender_screens.includes(s)}
          onChange={(on) => edit({ defender_screens: CALC_SCREENS.filter((x) => (x === s ? on : field.defender_screens.includes(x))) })} />)}
        <Check label="Singles battle" checked={!field.doubles} onChange={(singles) => edit({ doubles: !singles })} />
      </Group>
      <details className="mt-3">
        <summary className="min-h-10 cursor-pointer py-2.5 text-label font-semibold text-primary">Stat stages</summary>
        <Group hint="The final stage: Intimidate and other stage changes are not applied for you.">
          {attackerStage("Attacker Atk stage", "atk")}
          {attackerStage("Attacker SpA stage", "spatk")}
          {attackerStage("Attacker Def stage (Body Press)", "def")}
          {defenderStage("Defender Def stage", "def")}
          {defenderStage("Defender SpD stage", "spdef")}
          {defenderStage("Defender Atk stage (Foul Play)", "atk")}
        </Group>
      </details>
    </fieldset>
  );
}
