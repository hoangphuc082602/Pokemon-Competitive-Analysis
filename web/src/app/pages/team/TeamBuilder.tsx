// Team builder in React (#168, #128 M5 module 4): regulation, team name, saved teams, save / new / delete / share link /
// Showdown paste, and up to six members edited with the set editor the damage calc uses. The rules are in team-state.ts;
// the page around it (#169, #170) reads `team` and calls `addForm`.
import { useEffect, useMemo, useRef, useState } from "react";
import { rulesSource, type CalcForm, type CalcMaster } from "../../../calc";
import { PokemonEditor } from "../../../components/pokemon-editor/PokemonEditor";
import type { UsageFile } from "../../../components/pokemon-editor/smogon-usage";
import { Button } from "../../../components/ui/Button";
import { SelectField } from "../../../components/ui/SelectField";
import { calcLink, createTeamStore, MAX_MEMBERS, MAX_NAME, TERA_TYPES, type CalcSide, type Team, type TeamStore } from "../../../team";
import type { HashSource } from "../calc/CalcPage";
import { ADD_PARAM, readFormParam, type QuerySource } from "../../links";
import {
  addDefault, addForm, addFromQuery, clauseError, COPY_MESSAGES, deleteSaved, editMember, isFull, LINK_PREFIX, memberOfSet, newTeam, openLink, openSaved,
  outsideNotes, pasteText, pickRegulation, removeMember, rename, save, savedChoices, say, shareLink, startState, teamOf, teamScope, TEAM_RULES,
  UNTITLED, type BuilderState, type Shown,
} from "./team-state";

/** What the builder needs from the browser; tests pass fakes. */
export interface BuilderEnv {
  storage: () => Storage | null;
  hash: HashSource;
  /** Origin + path of this page: a share link starts with it. */
  pageUrl: () => string;
  confirm: (message: string) => boolean;
  /** Copies to the clipboard; undefined when the browser has no clipboard here (not a secure context). */
  copy: (text: string) => Promise<void> | undefined;
  /** The damage calc page, for the member links. */
  calcUrl: string;
  /** The query string, and how to drop `?add=` from it once read (#171); none = no query. */
  query?: QuerySource;
}

/** The Meta Overview detail of a form's species, with the regulation and band it shows; null = no link (#171). */
export type MetaLinker = (pokeId: number, regulation: string) => MetaLink | null;

export interface MetaLink { href: string; scope: string }

export interface TeamBuilderApi {
  state: BuilderState;
  team: Team;
  store: TeamStore;
  setState: (update: (s: BuilderState) => BuilderState) => void;
  /** Adds a member of this form (suggestions, `?add=`); false when the team is full. */
  addForm: (form: CalcForm) => boolean;
}

const DISCARD = "The current team has unsaved changes. Discard them?";

/** The builder's state, started from a share link or the latest saved team, and following later share links. */
export function useTeamBuilder(master: CalcMaster, env: BuilderEnv): TeamBuilderApi {
  const [{ storage, hash, confirm, query }] = useState(env);
  const store = useMemo(() => createTeamStore(storage), [storage]);
  const [state, setStateRaw] = useState(() => addFromQuery(master, startState(master, store, hash.read()), query?.read() ?? ""));
  const current = useRef(state);
  const setState = (update: (s: BuilderState) => BuilderState) => {
    current.current = update(current.current);
    setStateRaw(current.current);
  };

  useEffect(() => { if (query && readFormParam(query.read(), ADD_PARAM) !== null) query.clear([ADD_PARAM]); }, [query]);

  useEffect(() => {
    const clear = () => { if (hash.read().startsWith(LINK_PREFIX)) hash.clear(); };   // reloading must not re-open the link
    clear();
    // A link pasted into a tab already on this page changes only the fragment: no reload.
    return hash.subscribe(() => {
      const link = hash.read();
      clear();
      const s = current.current;
      const r = openLink(master, s, link, () => !s.dirty || confirm(DISCARD));
      if (r) {
        current.current = r.state;
        setStateRaw(r.state);
      }
    });
  }, [master, hash, confirm]);

  const team = useMemo(() => teamOf(master, state), [master, state]);
  const add = (form: CalcForm) => {
    const next = addForm(master, current.current, form);
    if (next) setState(() => next);
    return next !== null;
  };
  return { state, team, store, setState, addForm: add };
}

const field = "min-h-10 w-full rounded-r2 border border-control-border bg-surface px-2.5 py-1.5 font-sans text-table text-text";

export function TeamBuilder({ master, api, env, metaLink, smogon }: {
  master: CalcMaster; api: TeamBuilderApi; env: BuilderEnv; metaLink?: MetaLinker; smogon?: UsageFile;
}) {
  const { state, store, setState } = api;
  const [{ confirm, copy, pageUrl, calcUrl }] = useState(env);
  const scope = useMemo(() => teamScope(state.regulation), [state.regulation]);
  const clause = clauseError(master, state);
  const outside = outsideNotes(master, state);
  const discardOk = () => !state.dirty || confirm(DISCARD);

  const show = (made: { text: string } | { error: string }, kind: Shown["kind"]) => {
    if ("error" in made) return setState((s) => say(s, made.error));
    setState((s) => ({ ...say(s), shown: { kind, text: made.text } }));
    const { copied, fallback } = COPY_MESSAGES[kind];
    const done = copy(made.text);
    if (!done) return setState((s) => say(s, fallback));
    done.then(() => setState((s) => say(s, copied)), () => setState((s) => say(s, fallback)));
  };

  return (
    <section aria-label="Team" className="my-4">
      <div className="max-w-[75ch]">
        <SelectField showLabel label="Regulation" value={state.regulation.id}
          options={master.regulations.map((r) => ({ value: r.id, label: r.label }))}
          onChange={(id) => setState((s) => pickRegulation(master, s, id))} />
        <p data-testid="rules-line" className="mb-0 mt-1 text-label text-muted">{rulesSource(state.regulation)}</p>
      </div>
      <div className="my-3 grid max-w-[75ch] gap-3 sm:grid-cols-2">
        <label className="flex flex-col gap-1 text-label text-muted">Team name
          <input type="text" maxLength={MAX_NAME} placeholder={UNTITLED} value={state.name} className={field}
            onChange={(e) => setState((s) => rename(s, e.target.value))} />
        </label>
        <SelectField showLabel label="Saved teams" value={state.savedId ?? ""} options={savedChoices(store, state.savedId)}
          onChange={(id) => { if (id !== state.savedId && discardOk()) setState((s) => openSaved(master, s, store, id)); }} />
      </div>
      <div className="flex flex-wrap gap-2">
        <Button variant="primary" onClick={() => setState((s) => save(master, s, store))}>Save</Button>
        <Button onClick={() => { if (discardOk()) setState((s) => newTeam(master, s)); }}>New team</Button>
        <Button disabled={state.savedId === null} onClick={() => {
          if (state.savedId !== null && confirm(`Delete the saved team “${state.name.trim() || UNTITLED}” from this browser?`)) {
            setState((s) => deleteSaved(s, store));
          }
        }}>Delete saved team</Button>
        <Button onClick={() => show(shareLink(master, state, pageUrl()), "share")}>Share link</Button>
        <Button onClick={() => show(pasteText(master, state), "paste")}>Showdown paste</Button>
      </div>
      <ShownField shown={state.shown} />
      <div role="status" aria-live="polite" data-testid="team-status">
        {state.status.length > 0 && <p className="my-2 text-table">{state.status.map((line, i) => <span key={i}>{i > 0 && <br />}{line}</span>)}</p>}
      </div>
      <div role="alert">{clause && <p className="my-2 text-table font-semibold text-down">{clause}</p>}</div>
      <div role="status" data-testid="team-outside">{outside.length > 0 && <p className="my-2 text-table text-down">{outside.join(" ")}</p>}</div>
      <h2 className="mb-2 mt-4 text-section font-bold">Members <span className="text-label font-normal text-muted">{state.slots.length} / {MAX_MEMBERS}</span></h2>
      {state.slots.length === 0
        ? <p className="my-2 text-muted">No Pokémon yet: press “Add Pokémon”.</p>
        : <ol className="m-0 grid list-none gap-4 p-0 md:grid-cols-2">
          {state.slots.map((slot, i) => {
            const member = memberOfSet(master, slot.set);
            const link = (side: CalcSide) => `${calcUrl}${calcLink(side, member)}`;
            return (
              <li key={slot.key} className="min-w-0">
                <PokemonEditor legend={`Pokémon ${i + 1}`} master={master} scope={scope} rules={TEAM_RULES} set={slot.set} teraTypes={TERA_TYPES} smogon={smogon}
                  onChange={(set) => setState((s) => editMember(s, slot.key, set))} />
                <div className="mt-2 flex flex-wrap items-center gap-3 text-table">
                  <a className="text-primary" href={link("attacker")}>Attacker in calc ↗</a>
                  <a className="text-primary" href={link("defender")}>Defender in calc ↗</a>
                  <MetaAnchor link={metaLink?.(member.poke_id, state.regulation.id) ?? null} />
                  <Button variant="ghost" aria-label={`Remove Pokémon ${i + 1}`}
                    onClick={() => setState((s) => removeMember(s, slot.key))}>Remove</Button>
                </div>
              </li>
            );
          })}
        </ol>}
      <div className="mt-4">
        <Button disabled={isFull(state)} onClick={() => setState((s) => addDefault(master, s) ?? s)}>Add Pokémon</Button>
      </div>
    </section>
  );
}

/** "Meta Overview ↗" with the regulation and band the detail shows. */
export function MetaAnchor({ link }: { link: MetaLink | null }) {
  if (!link) return null;
  return <a className="text-primary" href={link.href}>Meta Overview ↗<span className="text-label text-muted">{` (${link.scope})`}</span></a>;
}

/** The share link or paste, selected so it can be copied by hand when the clipboard refuses. */
function ShownField({ shown }: { shown: Shown | null }) {
  const ref = useRef<HTMLInputElement & HTMLTextAreaElement>(null);
  useEffect(() => { ref.current?.select(); }, [shown]);
  if (!shown) return null;
  return shown.kind === "share"
    ? <input ref={ref} type="text" readOnly aria-label="Share link" value={shown.text} className={`${field} mt-3`} />
    : <textarea ref={ref} readOnly aria-label="Showdown paste" rows={12} value={shown.text} className={`${field} mt-3 font-mono`} />;
}
