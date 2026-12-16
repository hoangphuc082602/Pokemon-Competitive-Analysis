import "./style.css";
import {
  buildRequest,
  calculableMaster,
  calcScope,
  rulesNote,
  uncalculableNote,
  displayName,
  hitsLabel,
  listedForms,
  weatherDefenseLabel,
  koLabel,
  parseCalcMaster,
  spreadError,
  STATS,
  CALC_SCREENS,
  CALC_TERA_TYPES,
  CALC_STAGES,
  stageLabel,
  stagesLabel,
  type CalcMaster,
  type CalcMove,
  type CalcField,
  type CalcTeraType,
  type CalcWeather,
  type CalcRegulation,
  type CalcResult,
  type SideInput,
  type Stats,
} from "./calc";
import { loadEngine, pythonErrorMessage, type Engine } from "./engine";
import { createPokemonEditor, el, options, type PokemonEditor } from "./pokemon-editor";
import {
  browserStorage,
  createTeamStore,
  readCalcLink,
  resolveTeam,
  sideFromMember,
  TeamLinkError,
  type CalcSide,
  type TeamMember,
} from "./team";

const BASE = `${import.meta.env.BASE_URL}data/`;
const DEFAULTS = { attacker: "flutter-mane", defender: "incineroar" };   // fall back to the first form when absent

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const status = $<HTMLParagraphElement>("engine-status");
const teamNote = $<HTMLParagraphElement>("team-note");
let fullMaster: CalcMaster;   // calc_master.json as loaded; the page itself uses calculableMaster(fullMaster)

const modifierList = (label: string, names: string[]) =>
  names.length > 0 ? ` · ${label}: ${names.map(displayName).join(", ")}` : "";

function render(r: CalcResult, a: SideInput, d: SideInput, mv: CalcMove) {
  $("result-main").replaceChildren(
    el("strong", { textContent: `${r.min_damage}–${r.max_damage} damage` }),
    ` (${r.min_percent}–${r.max_percent}% of ${displayName(d.form.form)}'s ${r.defender_stats.hp} HP) · `,
    el("strong", { textContent: koLabel(r) }));
  $("result-detail").textContent = `${displayName(a.form.form)} ${displayName(mv.name)} (${displayName(mv.type)}, ` +
    `power ${r.power}, ${r.category})${hitsLabel(r) ? ` · ${hitsLabel(r)}` : ""}${modifierList("power", r.power_modifiers)}` +
    `${modifierList("final", r.final_modifiers)}${r.spread_modifier !== 1 ? ` · spread ×${r.spread_modifier}` : ""}` +
    `${r.weather_modifier !== 1 ? ` · weather ×${r.weather_modifier}` : ""}${weatherDefenseLabel(r)}` +
    `${r.crit_modifier !== 1 ? ` · critical hit ×${r.crit_modifier}` : ""}` +
    `${r.burn_modifier !== 1 ? ` · burn ×${r.burn_modifier}` : ""}` +
    `${r.guts_modifier !== 1 ? ` · Guts Atk ×${r.guts_modifier}` : ""}` +
    `${modifierList("attack ×0.5", r.attack_modifiers)}` +
    `${stagesLabel(r)} · ` +
    `type ×${r.type_modifier} · STAB ×${r.stab}`;
  const row = (who: string, s: Stats) =>
    el("tr", {}, el("th", { scope: "row", textContent: who }), ...STATS.map((k) => el("td", { className: "num", textContent: String(s[k]) })));
  $("result-stats").querySelector("tbody")!.replaceChildren(
    row(`Attacker: ${displayName(a.form.form)}`, r.attacker_stats), row(`Defender: ${displayName(d.form.form)}`, r.defender_stats));
  $("result").hidden = false;
}

function showError(text: string) {
  $("result-main").replaceChildren(el("span", { className: "down", textContent: text }));
  $("result-detail").textContent = "";
  $("result-stats").querySelector("tbody")!.replaceChildren();
  $("result").hidden = false;
}

/** Puts a team member (from a saved team or a team-builder link) on one side, checked against the learnsets of the
 * selected regulation's game; null when the data or that regulation lacks the form. */
function loadMember(master: CalcMaster, editor: PokemonEditor, member: TeamMember, reg: CalcRegulation): string[] | null {
  if (!listedForms(reg).includes(member.poke_id)) return null;
  const skipped = uncalculableNote(fullMaster, member.moves);   // named here, not as "not in its damaging-move list"
  const calculable = new Set(master.moves.map((mv) => mv.id));
  const all = new Set(fullMaster.moves.map((mv) => mv.id));
  const kept = { ...member, moves: member.moves.filter((id) => calculable.has(id) || !all.has(id)) };
  const { team, notes } = resolveTeam(master, { name: "", members: [kept] }, reg.version_group);
  if (skipped) notes.unshift(skipped);
  if (team.members.length === 0) return null;
  const m = team.members[0];
  if (m.item && reg.items && !reg.items.includes(m.item)) {
    notes.push(`${displayName(m.item)} is not allowed in ${reg.label}: removed.`);
    m.item = "";
  }
  editor.load(sideFromMember(master.forms.find((f) => f.poke_id === m.poke_id)!, m), m.moves, m.item);
  return notes;
}

/** "From a saved team" picker at the top of a side; hidden when this browser has no saved team. */
function savedTeamPicker(root: HTMLElement, master: CalcMaster, editor: PokemonEditor, reg: () => CalcRegulation,
  onLoad: () => void) {
  const teams = createTeamStore(browserStorage).list();
  if (teams.every((t) => t.members.length === 0)) return;
  const pick = el("select");
  const members = new Map<string, TeamMember>();
  options(pick, [["", "—"]]);
  for (const t of teams) {
    const group = el("optgroup", { label: t.name || "Untitled team" });
    t.members.forEach((m, i) => {
      const key = `${t.id}:${i}`;
      members.set(key, m);
      const form = master.forms.find((f) => f.poke_id === m.poke_id);
      group.append(el("option", { value: key, textContent: form ? displayName(form.form) : `Pokémon #${m.poke_id}` }));
    });
    pick.append(group);
  }
  pick.addEventListener("change", (e) => {
    e.stopPropagation();   // not an edit of the side itself
    const m = members.get(pick.value);
    if (!m) return;
    const notes = loadMember(master, editor, m, reg());
    teamNote.textContent = notes === null ? notInData(reg()) : notes.join(" ");
    onLoad();
  });
  root.insertBefore(el("div", { className: "filters" }, el("label", {}, "From a saved team", pick)), root.children[1] ?? null);
}

const notInData = (reg: CalcRegulation) =>
  `This Pokémon is ${reg.allowed_forms ? "not allowed in" : "not seen in the team usage of"} ${reg.label}: pick another regulation.`;

/** Battle conditions under the sides (spread move #60, critical hit #61, weather #62 / #96, burn #63, Tera #64, stat stages #65,
 * screens #86, hits of a multi-hit move #94);
 * `onChange` recalculates. */
function fieldInputs(onChange: () => void): () => CalcField {
  const watch = <T extends HTMLInputElement | HTMLSelectElement>(input: T) => {
    input.addEventListener("change", (e) => {
      e.stopPropagation();   // not an edit of a side
      onChange();
    });
    return input;
  };
  const box = () => watch(el("input", { type: "checkbox" }));
  const spread = box(), crit = box(), burn = box(), singles = box();
  const screens = CALC_SCREENS.map((name) => [name, box()] as const);
  const weather = watch(el("select"));
  options(weather, [["", "None"], ["sun", "Sun"], ["rain", "Rain"], ["snow", "Snow"], ["sand", "Sand"]], "");
  const tera = watch(el("select"));
  options(tera, [["", "Not Terastallized"], ...CALC_TERA_TYPES.map((t) => [t, displayName(t)] as [string, string])], "");
  const stage = (label: string) => {
    const select = watch(el("select"));
    select.setAttribute("aria-label", label);
    options(select, CALC_STAGES.map((n) => [String(n), stageLabel(n)] as [string, string]), "0");
    return select;
  };
  const hits = watch(el("select"));
  options(hits, [["", "Auto"], ...Array.from({ length: 10 }, (_, i) => [String(i + 1), String(i + 1)] as [string, string])], "");
  const atk = stage("Attacker Atk stage"), spatk = stage("Attacker SpA stage");
  const def = stage("Defender Def stage"), spdef = stage("Defender SpD stage");
  const atkDef = stage("Attacker Def stage (Body Press)"), defAtk = stage("Defender Atk stage (Foul Play)");
  $("calc").append(el("div", { className: "filters calc-field" },
    el("label", {}, spread, " Spread move hitting more than one target (×0.75)"),
    el("span", { className: "muted", textContent: "e.g. Earthquake or Heat Wave with two Pokémon in range; you choose: the move's targets are not checked." })),
    el("div", { className: "filters calc-field" },
      el("label", {}, crit, " Critical hit (×1.5)"),
      el("span", { className: "muted", textContent: "the damage if the hit is critical; the chance of one is not computed." })),
    el("div", { className: "filters calc-field" },
      el("label", {}, "Hits ", hits),
      el("span", { className: "muted", textContent: "multi-hit moves only (e.g. Bullet Seed 2–5, Triple Axel 1–3, Population Bomb 1–10). Auto: the fixed count, 3 for 2–5 hits (5 with Skill Link), the most for a move that checks accuracy each hit. Each hit rolls on its own; Multiscale and resist berries act on the first hit only. Loaded Dice and Parental Bond are not modelled." })),
    el("div", { className: "filters calc-field" },
      el("label", {}, "Weather ", weather),
      el("span", { className: "muted", textContent: "sun: Fire ×1.5, Water ×0.5; rain: Water ×1.5, Fire ×0.5; snow: an Ice-type defender's Def ×1.5; sand: a Rock-type defender's SpD ×1.5. Pick it yourself for Drought, Drizzle, Snow Warning or Sand Stream: abilities do not set it. Cloud Nine / Air Lock, Utility Umbrella, the defender's Tera type and other weather abilities are not checked." })),
    el("div", { className: "filters calc-field" },
      el("label", {}, burn, " Attacker burned (physical ×0.5)"),
      el("span", { className: "muted", textContent: "Guts is not halved and gets Atk ×1.5; Facade is not halved and gets power ×2." })),
    el("div", { className: "filters calc-field" },
      el("label", {}, "Attacker Tera type ", tera),
      el("span", { className: "muted", textContent: "STAB only: ×1.5 on the Tera type, ×2 when it is also an original type; Adaptability ×2 / ×2.25. The defender's Tera, Tera Blast and Stellar are not modelled." })),
    el("div", { className: "filters calc-field" },
      el("label", {}, "Stat stages: attacker Atk ", atk), el("label", {}, " SpA ", spatk),
      el("label", {}, " Def (Body Press) ", atkDef),
      el("label", {}, " · defender Def ", def), el("label", {}, " SpD ", spdef), el("label", {}, " Atk (Foul Play) ", defAtk),
      el("span", { className: "muted", textContent: "the final stage: the move's category picks the stats used (Body Press: the attacker's Def; Foul Play: the defender's Atk). A critical hit ignores the attacking stat's drops and the defender's boosts; a defender's Unaware ignores the attacking stat's stage (not against Mold Breaker), an attacker's Unaware the defender's; the result names a stage ignored. Intimidate, Simple, Contrary, Clear Body, Defiant are not applied: set the stage yourself." })),
    el("div", { className: "filters calc-field" },
      "Defender's screens: ", ...screens.map(([name, input]) => el("label", {}, input, ` ${displayName(name)} `)),
      el("label", {}, singles, " Singles battle"),
      el("span", { className: "muted", textContent: "Reflect: physical, Light Screen: special, Aurora Veil: both (does not stack with them); ×0.67 with two Pokémon per side, ×0.5 in singles; a critical hit ignores them. Infiltrator and screen-breaking moves are not checked." })));
  return () => ({ multiple_targets: spread.checked, critical_hit: crit.checked,
    weather: (weather.value || null) as CalcWeather, attacker_burned: burn.checked,
    attacker_tera: (tera.value || null) as CalcTeraType | null,
    attacker_stages: { atk: Number(atk.value), spatk: Number(spatk.value), def: Number(atkDef.value) },
    defender_stages: { def: Number(def.value), spdef: Number(spdef.value), atk: Number(defAtk.value) },
    defender_screens: screens.filter(([, input]) => input.checked).map(([name]) => name), doubles: !singles.checked,
    hits: hits.value ? Number(hits.value) : null });
}

/** Regulation picker (#37), newest first: it sets the forms listed and the game whose learnsets are used; the
 * note under it says where its rules come from, or that they are not checked (#131, #147). */
function regulationPicker(master: CalcMaster, onPick: (reg: CalcRegulation) => void) {
  const pick = el("select");
  options(pick, master.regulations.map((r) => [r.id, r.label]), master.regulations[0].id);
  const rules = el("span", { className: "muted", textContent: rulesNote(master.regulations[0]) });
  pick.addEventListener("change", (e) => {
    e.stopPropagation();   // not an edit of a side
    const reg = master.regulations.find((r) => r.id === pick.value) ?? master.regulations[0];
    rules.textContent = rulesNote(reg);
    onPick(reg);
  });
  $("calc").prepend(el("div", { className: "filters calc-regulation" }, el("label", {}, "Regulation", pick),
    el("span", { className: "muted", textContent: "Learnsets of its game (PokéAPI)." }),
    rules));
}

async function main() {
  let master: CalcMaster;
  try {
    const res = await fetch(`${BASE}calc_master.json`);
    if (!res.ok) throw new Error(`calc_master.json: HTTP ${res.status}`);
    fullMaster = parseCalcMaster(await res.json());
    master = calculableMaster(fullMaster);   // moves without a base power are not computed (#103)
  } catch (e) {
    status.textContent = `Could not load the game data (${e instanceof Error ? e.message : e}). Reload the page to retry.`;
    return;
  }

  let engine: Engine | null = null;
  const calculate = () => {
    if (!engine) return;
    const a = attacker.read(), d = defender.read(), mv = master.moves.find((m) => m.id === attacker.moves()[0]);
    const bad = spreadError(a.evs, a.ivs) ?? spreadError(d.evs, d.ivs);
    if (bad) return showError(bad);
    if (!mv) return showError("Pick a move.");
    try {
      const items = { attacker: attacker.item(), defender: defender.item() };
      render(engine.calculate(buildRequest(master, a, d, mv, field(), items)), a, d, mv);
    } catch (e) {
      showError(`The engine refused this input: ${pythonErrorMessage(e)}`);
    }
  };
  const field = fieldInputs(calculate);
  let reg = master.regulations[0];
  const scoped = { versionGroup: reg.version_group, onChange: calculate };
  const attacker = createPokemonEditor($("attacker"), master, { ...scoped, preferred: DEFAULTS.attacker, moveSlots: 1, withItem: true });
  const defender = createPokemonEditor($("defender"), master, { ...scoped, preferred: DEFAULTS.defender, moveSlots: 0, withItem: true });
  const editors: Record<CalcSide, PokemonEditor> = { attacker, defender };
  const scope = () => Object.values(editors).flatMap((ed) => ed.setScope(reg.version_group, calcScope(reg), reg.items));
  scope();
  regulationPicker(master, (r) => {
    reg = r;
    const changes = scope();
    teamNote.textContent = changes.length ? `Not in ${reg.label}: ${changes.join("; ")}.` : "";
    calculate();
  });
  savedTeamPicker($("attacker"), master, attacker, () => reg, calculate);
  savedTeamPicker($("defender"), master, defender, () => reg, calculate);

  // A team-builder link (#attacker=… / #defender=…) puts that member on its side.
  const openLink = () => {
    let link;
    try {
      link = readCalcLink(location.hash);
    } catch (e) {
      if (!(e instanceof TeamLinkError)) throw e;
      teamNote.textContent = `The team link could not be opened: ${e.message}`;
      return;
    }
    if (!link) return;
    history.replaceState(null, "", location.pathname + location.search);
    const notes = loadMember(master, editors[link.side], link.member, reg);
    teamNote.textContent = notes === null ? notInData(reg)
      : [`Team member loaded as ${link.side}.`, ...notes].join(" ");
    calculate();
  };
  openLink();
  window.addEventListener("hashchange", openLink);
  $("calc").hidden = false;

  status.textContent = "Loading the Python engine (Pyodide, about 5.6 MB on the first visit, then cached)…";
  try {
    engine = await loadEngine();
    const size = engine.bytes > 0 ? `, ${(engine.bytes / 2 ** 20).toFixed(1)} MiB downloaded` : "";
    status.textContent = `Python engine ready (Pyodide, loaded in ${engine.seconds.toFixed(1)} s${size}).`;
    calculate();
  } catch (e) {
    status.textContent = `The Python engine could not be loaded (${e instanceof Error ? e.message : e}). ` +
      "Check your connection or try another browser, then reload the page.";
  }
}

void main();
