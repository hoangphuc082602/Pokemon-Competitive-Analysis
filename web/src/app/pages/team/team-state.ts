// State of the Team builder in React (#168, #128 M5 module 4), no DOM: the members as editor sets, the picked regulation,
// the saved team shown, and what save / share / paste / a share link do. Same rules and messages as v1.0's team-panel.ts;
// the team logic itself stays in team.ts (codec, item clause, store, repair notes).
import { defaultSide, displayName, listedForms, type CalcForm, type CalcMaster, type CalcRegulation } from "../../../calc";
import { initialSet, loadSet, pickedMoves, setSide, type EditorRules, type EditorScope,
  type PokemonSet } from "../../../components/pokemon-editor/editor-state";
import { showdownPaste } from "../../../showdown";
import { ADD_PARAM, readFormParam } from "../../links";
import { decodeTeam, encodeTeam, itemClauseError, MAX_MEMBERS, memberFromSide, regulationNotes, resolveTeam, sideFromMember, teamError,
  TeamLinkError, type Team, type TeamMember, type TeamStore } from "../../../team";

export const LINK_PREFIX = "#team=";
export const UNTITLED = "Untitled team";

/** Four optional move slots; a member outside the picked regulation stays and is marked (v1.0 keepOutside). */
export const TEAM_RULES: EditorRules = { moveSlots: 4, keepOutside: true };

/** One member: `key` keeps its editor when an earlier member is removed. */
export interface Slot { key: number; set: PokemonSet }

/** What the share link or Showdown paste field shows; null = hidden (the team changed since). */
export interface Shown { kind: "share" | "paste"; text: string }

export interface BuilderState {
  regulation: CalcRegulation;
  name: string;
  slots: Slot[];
  savedId: string | null;
  /** The team shown differs from the saved one (or is not saved): "New team" and opening another one ask first. */
  dirty: boolean;
  /** Lines of the status message; [] = none. */
  status: string[];
  shown: Shown | null;
  nextKey: number;
}

export const teamScope = (reg: CalcRegulation): EditorScope =>
  ({ versionGroup: reg.version_group, formIds: listedForms(reg), itemNames: reg.items });

/** A resolved member as an editor set (its form is in the data). */
export function setOfMember(master: CalcMaster, reg: CalcRegulation, m: TeamMember): PokemonSet {
  const form = master.forms.find((f) => f.poke_id === m.poke_id);
  if (!form) throw new Error(`form ${m.poke_id} is not in the game data`);
  const scope = teamScope(reg);
  return loadSet(master, scope, TEAM_RULES, initialSet(master, scope, TEAM_RULES), sideFromMember(form, m), m.moves, m.item, m.tera);
}

export const memberOfSet = (master: CalcMaster, set: PokemonSet): TeamMember =>
  memberFromSide(setSide(master, set), pickedMoves(set), set.item, set.tera);

/** The team as shown; the name trimmed, as v1.0 saved and shared it. */
export const teamOf = (master: CalcMaster, s: BuilderState): Team =>
  ({ name: s.name.trim(), members: s.slots.map((slot) => memberOfSet(master, slot.set)) });

const withSlots = (s: BuilderState, sets: PokemonSet[]): BuilderState =>
  ({ ...s, slots: sets.map((set, i) => ({ key: s.nextKey + i, set })), nextKey: s.nextKey + sets.length });

/** The team changed: the share link and paste shown no longer match it (#41). */
const edited = (s: BuilderState): BuilderState => ({ ...s, dirty: true, shown: null });

/** Shows a team checked against the game data; any game's moves (the picked regulation only marks them). */
export function openTeam(master: CalcMaster, s: BuilderState, team: Team, id: string | null): { state: BuilderState; notes: string[] } {
  const r = resolveTeam(master, team, null);
  const next = withSlots({ ...s, name: r.team.name, savedId: id, dirty: r.notes.length > 0, shown: null },
    r.team.members.map((m) => setOfMember(master, s.regulation, m)));
  return { state: next, notes: r.notes };
}

export const say = (s: BuilderState, ...lines: string[]): BuilderState => ({ ...s, status: lines.filter(Boolean) });

export function emptyState(master: CalcMaster): BuilderState {
  return { regulation: master.regulations[0], name: "", slots: [], savedId: null, dirty: false, status: [], shown: null, nextKey: 0 };
}

/** A share link in the fragment, opened as unsaved; null when the fragment holds none. `discardOk` is asked only once the
 *  link reads as a team (v1.0: a damaged link never asks); `opened` = false when it was refused or the visitor said no. */
export function openLink(master: CalcMaster, s: BuilderState, hash: string, discardOk: () => boolean = () => true):
  { state: BuilderState; opened: boolean } | null {
  if (!hash.startsWith(LINK_PREFIX)) return null;
  let linked: Team;
  try {
    linked = decodeTeam(hash.slice(LINK_PREFIX.length));
  } catch (e) {
    if (!(e instanceof TeamLinkError)) throw e;
    return { state: say(s, `The team link could not be opened: ${e.message} Your saved teams are unchanged.`), opened: false };
  }
  if (!discardOk()) return { state: s, opened: false };
  const { state, notes } = openTeam(master, s, linked, null);
  return { state: say({ ...state, dirty: true }, "Team opened from a share link. It is not saved: press Save to keep it in this browser. " +
    "Your saved teams are unchanged.", ...notes), opened: true };
}

/** Start: a share link wins (opened as unsaved), otherwise the most recently saved team; a refused link's message is kept
 *  above the repair notes of the saved team. */
export function startState(master: CalcMaster, store: TeamStore, hash: string): BuilderState {
  const empty = emptyState(master);
  const linked = openLink(master, empty, hash);
  if (linked?.opened) return linked.state;
  const latest = store.list()[0];
  const { state, notes } = openTeam(master, empty, latest ?? { name: "", members: [] }, latest?.id ?? null);
  return say(state, ...(linked?.state.status ?? []), ...notes);
}

export const isFull = (s: BuilderState) => s.slots.length >= MAX_MEMBERS;

/** Adds a member of this form with the default spread (one-click add, #56); null when the team is full. */
export function addForm(master: CalcMaster, s: BuilderState, form: CalcForm): BuilderState | null {
  if (isFull(s)) return null;
  const set = setOfMember(master, s.regulation, memberFromSide(defaultSide(form), [], ""));
  return edited({ ...s, slots: [...s.slots, { key: s.nextKey, set }], nextKey: s.nextKey + 1 });
}

/** "Add Pokémon": the first Pokémon by name the regulation lists (any when it lists none in the data). */
export function addDefault(master: CalcMaster, s: BuilderState): BuilderState | null {
  const listed = new Set(listedForms(s.regulation));
  const byName = [...master.forms].sort((a, b) => displayName(a.form).localeCompare(displayName(b.form)));
  return addForm(master, s, byName.find((f) => listed.has(f.poke_id)) ?? byName[0]);
}

/** `team.html?add=<poke_id>` (#171): that form joins the team shown, after the start messages; the page then drops the
 *  parameter, so a reload does not add it twice. */
export function addFromQuery(master: CalcMaster, s: BuilderState, search: string): BuilderState {
  const id = readFormParam(search, ADD_PARAM);
  if (id === null) return s;
  const form = id === "invalid" ? undefined : master.forms.find((f) => f.poke_id === id);
  if (!form) {
    return say(s, ...s.status, `Nothing added: ${id === "invalid" ? "the link does not name a Pokémon" : `Pokémon #${id} is not in the team builder's game data`}.`);
  }
  const next = addForm(master, s, form);
  if (!next) return say(s, ...s.status, `Nothing added: the team already has ${MAX_MEMBERS} Pokémon. Remove one to add ${displayName(form.form)}.`);
  return say(next, ...s.status, `${displayName(form.form)} added to the team. It is not saved yet: press Save to keep it.`);
}

export const editMember = (s: BuilderState, key: number, set: PokemonSet): BuilderState =>
  edited({ ...s, slots: s.slots.map((slot) => (slot.key === key ? { key, set } : slot)) });

export const removeMember = (s: BuilderState, key: number): BuilderState =>
  edited({ ...s, slots: s.slots.filter((slot) => slot.key !== key) });

export const rename = (s: BuilderState, name: string): BuilderState => edited({ ...s, name });

/** The team stays as it is: what the regulation lacks is marked and named. */
export const pickRegulation = (master: CalcMaster, s: BuilderState, id: string): BuilderState =>
  ({ ...s, regulation: master.regulations.find((r) => r.id === id) ?? master.regulations[0] });

/** Item clause named as soon as two members hold the same item; Save and Share link refuse such a team. */
export const clauseError = (master: CalcMaster, s: BuilderState) => itemClauseError(teamOf(master, s));

/** What the picked regulation does not allow (#147); such a team can still be saved: it may be for another one. */
export const outsideNotes = (master: CalcMaster, s: BuilderState) => regulationNotes(master, s.regulation, teamOf(master, s));

/** The team as shown, or why it cannot be saved / shared (includes each member's EV / IV limits). */
function current(master: CalcMaster, s: BuilderState): Team | string {
  const team = teamOf(master, s);
  return teamError(team) ?? team;
}

export function save(master: CalcMaster, s: BuilderState, store: TeamStore): BuilderState {
  const t = current(master, s);
  if (typeof t === "string") return say(s, `Not saved: ${t}`);
  const result = store.save(t, s.savedId ?? undefined);
  if (!result) {
    return say(s, "This browser did not let the page store data (site data blocked, private window or storage full): " +
      "the team is not saved. The share link still keeps it.");
  }
  return say({ ...s, name: t.name, savedId: result.id, dirty: false }, `Saved “${result.name || UNTITLED}” in this browser.`);
}

export const newTeam = (master: CalcMaster, s: BuilderState): BuilderState =>
  say(openTeam(master, s, { name: "", members: [] }, null).state, "New team (not saved yet).");

export function openSaved(master: CalcMaster, s: BuilderState, store: TeamStore, id: string): BuilderState {
  const pick = store.list().find((t) => t.id === id);
  if (!pick) return s;
  const { state, notes } = openTeam(master, s, pick, pick.id);
  return say(state, `Opened “${pick.name || UNTITLED}”.`, ...notes);
}

export function deleteSaved(s: BuilderState, store: TeamStore): BuilderState {
  if (s.savedId === null) return s;
  if (!store.remove(s.savedId)) return say(s, "The saved team could not be deleted (storage unavailable).");
  return say({ ...s, savedId: null, dirty: true }, "Saved team deleted. It is still shown here: press Save to keep it again.");
}

/** The share link of the team shown, at `pageUrl` (origin + path of the page), or why there is none. */
export function shareLink(master: CalcMaster, s: BuilderState, pageUrl: string): { text: string } | { error: string } {
  const t = current(master, s);
  return typeof t === "string" ? { error: `No link: ${t}` } : { text: `${pageUrl}${LINK_PREFIX}${encodeTeam(t)}` };
}

export function pasteText(master: CalcMaster, s: BuilderState): { text: string } | { error: string } {
  const t = current(master, s);
  if (typeof t === "string") return { error: `No paste: ${t}` };
  if (t.members.length === 0) return { error: "No paste: the team has no Pokémon." };
  try {
    return { text: showdownPaste(master, t) };
  } catch (e) {
    console.warn("Showdown paste refused:", e);
    return { error: `No paste: ${e instanceof Error ? e.message : String(e)}` };
  }
}

export const COPY_MESSAGES: Record<Shown["kind"], { copied: string; fallback: string }> = {
  share: { copied: "Share link copied. Anyone opening it sees this team; their saved teams are not changed.", fallback: "Copy the share link below." },
  paste: { copied: "Showdown paste copied: import it in Showdown's teambuilder (Import from text).", fallback: "Copy the Showdown paste below." },
};

/** Saved teams for the picker: "— not saved —" first when the team shown is not one of them. */
export function savedChoices(store: TeamStore, savedId: string | null): { value: string; label: string }[] {
  const items = store.list().map((t) => ({ value: t.id, label: `${t.name || UNTITLED} (${t.members.length})` }));
  return savedId === null ? [{ value: "", label: "— not saved —" }, ...items] : items;
}
