import { useId, useMemo, useState, type KeyboardEvent, type ReactNode } from "react";
import type { SelectOption } from "./SelectField";

/** "Flutter-Mane" and "flutter mane" match the same: case, spaces, hyphens and punctuation ignored. */
export const searchKey = (s: string) => s.toLowerCase().normalize("NFKD").replace(/[^a-z0-9]/g, "");

/** The options whose label contains the typed text (searchKey), in list order; all of them for an empty text. */
export function matchOptions(options: SelectOption[], text: string): SelectOption[] {
  const key = searchKey(text);
  return key ? options.filter((o) => searchKey(o.label).includes(key)) : options;
}

/**
 * A field the visitor types into to find one option of a long list (#174, UX-07): the ARIA 1.2 combobox pattern with a
 * list popup. Arrow keys move through the matches, Enter picks, Esc closes and restores the current choice, and the
 * number of matches ("No match") is announced. Controlled: `value` is the picked option's value; the text shows its label
 * until the visitor types. `icon` draws a decoration before a row's label (#215). `data-value` on the input carries the value (the tests read it).
 */
export function Combobox({ label, value, options, onChange, icon }: {
  label: string; value: string; options: SelectOption[]; onChange: (value: string) => void; icon?: (option: SelectOption) => ReactNode;
}) {
  const id = useId();
  const listId = `${id}-list`;
  const [text, setText] = useState<string | null>(null);   // null: not typing, the picked label is shown
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const matches = useMemo(() => matchOptions(options, text ?? ""), [options, text]);
  const picked = options.find((o) => o.value === value);

  const close = () => { setText(null); setOpen(false); };
  const commit = (o: SelectOption) => { close(); if (o.value !== value) onChange(o.value); };
  const openAt = (i: number) => { setOpen(true); setActive(Math.max(0, Math.min(i, matches.length - 1))); };
  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown") { e.preventDefault(); openAt(open ? active + 1 : Math.max(0, matches.findIndex((o) => o.value === value))); }
    else if (e.key === "ArrowUp") { e.preventDefault(); openAt(open ? active - 1 : matches.length - 1); }
    else if (e.key === "Enter" && open) { e.preventDefault(); if (matches[active]) commit(matches[active]); }
    else if (e.key === "Escape" && (open || text !== null)) { e.preventDefault(); close(); }
  };
  const optionId = (i: number) => `${listId}-${i}`;

  return (
    <div className="relative flex min-w-0 flex-col gap-1 text-label text-muted">
      <label htmlFor={`${id}-input`}>{label}</label>
      <input id={`${id}-input`} type="text" role="combobox" autoComplete="off" spellCheck={false}
        aria-expanded={open} aria-controls={listId} aria-autocomplete="list"
        aria-activedescendant={open && matches[active] ? optionId(active) : undefined} data-value={value}
        value={text ?? picked?.label ?? ""} placeholder="Type to search"
        onChange={(e) => { setText(e.target.value); setOpen(true); setActive(0); }}
        onClick={() => (open ? close() : openAt(matches.findIndex((o) => o.value === value)))}
        onKeyDown={onKeyDown} onBlur={close}
        className="min-h-10 w-full min-w-0 rounded-r2 border border-control-border bg-surface px-2.5 py-1.5 font-sans text-[16px] text-text" />
      {open && (
        <ul id={listId} role="listbox" aria-label={`${label} matches`}
          className="absolute top-full z-20 m-0 mt-1 max-h-64 w-full list-none overflow-auto rounded-r2 border border-border bg-surface p-1 shadow-panel">
          {matches.length > 0 ? matches.map((o, i) => (
            <li key={o.value} id={optionId(i)} role="option" aria-selected={i === active} data-value={o.value}
              onMouseDown={(e) => { e.preventDefault(); commit(o); }} onMouseEnter={() => setActive(i)}
              className={`${icon ? "flex items-center gap-2 " : ""}min-h-10 cursor-pointer rounded-r2 px-2.5 py-2 text-table text-text ${i === active ? "bg-primary-soft" : ""} ${o.value === value ? "font-semibold" : ""}`}>
              {icon?.(o)}{o.label}
            </li>)) : <li role="option" aria-selected={false} aria-disabled="true" className="px-2.5 py-2 text-table text-muted">No match</li>}
        </ul>
      )}
      <span className="sr-only" aria-live="polite">{open ? (matches.length ? `${matches.length} ${matches.length === 1 ? "match" : "matches"}` : "No match") : ""}</span>
    </div>
  );
}
