// One Pokémon's set as form controls (#161; the Pokémon is a searchable field since #174): the calc's two sides (one move, none) and, with #128 M5 module 4, a team
// member (four moves, Tera type). Controlled: the page holds the set; the rules are in editor-state.ts.
import { useMemo, type ReactNode } from "react";
import { displayName, learnsetNote, MAX_EV, MAX_IV, STATS, validSpreadValue, type CalcMaster, type Nature, type Stat } from "../../calc";
import { Combobox } from "../ui/Combobox";
import { SelectField } from "../ui/SelectField";
import { TypeBadge } from "../ui/TypeBadge";
import { Sprite } from "./Sprite";
import { formChoices, formOf, itemChoices, moveChoices, pickForm, STAT_LABEL, type EditorRules, type EditorScope, type PokemonSet } from "./editor-state";
import { usageOfForm, type UsageFile } from "./smogon-usage";

const rowSprite = (o: { value: string }) => <Sprite pokeId={Number(o.value)} size={32} alt="" />;
const NONE = { value: "", label: "—" };

function natureLabel({ name, increased, decreased }: Nature): string {
  return increased && decreased && increased !== decreased
    ? `${displayName(name)} (+${STAT_LABEL[increased]} −${STAT_LABEL[decreased]})` : `${displayName(name)} (neutral)`;
}

function StatInputs({ legend, max, values, onChange }: {
  legend: string; max: number; values: Record<Stat, string>; onChange: (values: Record<Stat, string>) => void;
}) {
  return (
    <div role="group" aria-label={legend} className="grid grid-cols-3 gap-2 @md:grid-cols-6">
      {STATS.map((s) => (
        <label key={s} className="flex min-w-0 flex-col gap-1 text-label text-muted">
          {STAT_LABEL[s]}
          <input type="number" inputMode="numeric" min={0} max={max} step={1} aria-label={`${legend} ${STAT_LABEL[s]}`}
            aria-invalid={!validSpreadValue(Number(values[s]), max) || undefined}
            value={values[s]} onChange={(e) => onChange({ ...values, [s]: e.target.value })}
            className="min-h-10 w-full min-w-0 rounded-r2 border border-control-border bg-surface px-2 py-1.5 font-sans text-[16px] text-text tabular-nums aria-invalid:border-down" />
        </label>
      ))}
    </div>
  );
}

export function PokemonEditor({ legend, master, scope, rules, set, onChange, teraTypes, smogon, children }: {
  legend: string; master: CalcMaster; scope: EditorScope; rules: EditorRules; set: PokemonSet; onChange: (set: PokemonSet) => void;
  /** Lists a Tera type control with these types (team builder). */
  teraTypes?: readonly string[];
  /** Orders the items and moves by Smogon usage (#209); without data for the form, the usual order. */
  smogon?: UsageFile;
  /** Shown above the Pokémon picker, e.g. "From a saved team". */
  children?: ReactNode;
}) {
  const form = formOf(master, set.formId);
  const forms = useMemo(() => formChoices(master, scope, rules, { formId: set.formId }), [master, scope, rules, set.formId]);
  const usageFile = smogon?.file ?? null;
  const usage = useMemo(() => usageFile && usageOfForm(usageFile, form), [usageFile, form]);
  const items = useMemo(() => itemChoices(master, scope, rules, { item: set.item }, usage?.items), [master, scope, rules, set.item, usage]);
  const moves = useMemo(() => set.moves.map((_, i) => moveChoices(master, scope, rules, { formId: set.formId, moves: set.moves }, i, usage?.moves)),
    [master, scope, rules, set.formId, set.moves, usage]);
  const natures = useMemo(() => master.natures.map((n) => ({ value: n.name, label: natureLabel(n) })), [master]);
  const edit = (change: Partial<PokemonSet>) => onChange({ ...set, ...change });
  const optional = rules.moveSlots > 1;
  const abilitiesFrom = form.abilities_from === null ? null : master.forms.find((f) => f.poke_id === form.abilities_from);
  const moveNote = rules.moveSlots > 0 ? learnsetNote(master, form, scope.versionGroup) : "";
  return (
    <fieldset className="m-0 min-w-0 rounded-r2 border border-border bg-surface p-4">
      <legend className="px-1 text-sub font-semibold">{legend}</legend>
      <div className="@container">   {/* columns follow the box, not the window: the calc shows two side by side */}
      {children}
      <div className="grid grid-cols-1 gap-3 @xs:grid-cols-2">   {/* grid-cols-1 = minmax(0, 1fr): a long option never widens the page (#183) */}
        <Combobox label="Pokémon" value={String(set.formId)} options={forms} icon={rowSprite}
          onChange={(v) => onChange(pickForm(master, scope, rules, set, Number(v)))} />
        <SelectField showLabel label="Ability" value={set.ability} onChange={(ability) => edit({ ability })}
          options={form.abilities.map((a) => ({ value: a, label: displayName(a) }))} />
        <SelectField showLabel label="Nature" value={set.nature} options={natures} onChange={(nature) => edit({ nature })} />
        <SelectField showLabel label="Item" value={set.item} options={[{ value: "", label: "— no item —" }]} groups={items}
          onChange={(item) => edit({ item })} />
        {teraTypes && <SelectField showLabel label="Tera type" value={set.tera} onChange={(tera) => edit({ tera })}
          options={[{ value: "", label: "— not chosen —" }, ...teraTypes.map((t) => ({ value: t, label: displayName(t) }))]} />}
      </div>
      <div className="my-2 flex items-center gap-2">
        <Sprite pokeId={form.poke_id} size={64} alt={displayName(form.form)} />
        <p className="m-0">{form.types.map((t) => <TypeBadge key={t} type={t} />)}</p>
      </div>
      {form.abilities_from !== null && <p className="my-2 text-label text-muted">
        {`Abilities from ${abilitiesFrom ? displayName(abilitiesFrom.form) : form.species}: this form has none in the data.`}</p>}
      {moves.length > 0 && <div className={`grid grid-cols-1 gap-3 ${optional ? "@xs:grid-cols-2" : ""}`}>
        {moves.map((list, i) => <SelectField key={i} showLabel label={optional ? `Move ${i + 1}` : "Move"}
          value={String(set.moves[i] ?? "")} options={optional ? [NONE, ...list] : list}
          onChange={(v) => edit({ moves: set.moves.map((id, j) => (j === i ? (v === "" ? null : Number(v)) : id)) })} />)}
      </div>}
      {(usage || smogon?.failed) && <p data-testid="smogon-source" className="my-2 text-label text-muted">
        {usage?.source ?? "Smogon usage could not be loaded: usual order."}</p>}
      {moveNote && <p className="my-2 text-label text-muted">{moveNote}</p>}
      <p className="mb-1 mt-3 text-label font-semibold text-muted">EVs</p>
      <StatInputs legend="EVs" max={MAX_EV} values={set.evs} onChange={(evs) => edit({ evs })} />
      <details className="mt-2">
        <summary className="min-h-10 cursor-pointer py-2.5 text-label font-semibold text-primary">IVs (31 by default)</summary>
        <StatInputs legend="IVs" max={MAX_IV} values={set.ivs} onChange={(ivs) => edit({ ivs })} />
      </details>
      </div>
    </fieldset>
  );
}
