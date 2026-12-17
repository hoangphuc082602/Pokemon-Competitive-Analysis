import type { ReactNode } from "react";

export interface SelectOption { value: string; label: string }
export interface SelectGroup { label: string; options: SelectOption[] }

const list = (options: SelectOption[]) => options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>);

/** M2 select row: a <label> wraps the control (M2 §5), 40 px target, token colours, visible focus ring
 *  (.vgc-ui :focus-visible). The label text is for assistive tech when the page shows it elsewhere (e.g. a <dt>);
 *  `showLabel` puts it above the control instead (filter rows). `note` is plain text after the control;
 *  `groups` come after `options`, each under its own heading. */
export function SelectField({ label, value, options, groups = [], onChange, note, showLabel = false }: {
  label: string; value: string; options: SelectOption[]; groups?: SelectGroup[]; onChange: (value: string) => void; note?: ReactNode;
  showLabel?: boolean;
}) {
  return (
    <>
      <label className={showLabel ? "flex flex-col gap-1 text-label text-muted" : undefined}>
        <span className={showLabel ? undefined : "sr-only"}>{label}</span>
        <select value={value} onChange={(e) => onChange(e.target.value)}
          className="min-h-10 max-w-full rounded-r2 border border-control-border bg-surface px-2.5 py-1.5 font-sans text-table text-text">
          {list(options)}
          {groups.map((g) => <optgroup key={g.label} label={g.label}>{list(g.options)}</optgroup>)}
        </select>
      </label>
      {note}
    </>
  );
}
