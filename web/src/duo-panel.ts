// Team page: which saved members did best against the meta duos (#69). Reads the pre-computed duo counter files
// (python.analytics.export_duo_counters); no Pyodide. A member counts for a duo when it would be one of the top-k
// counters of that duo among the band's candidates of other species (duo-counters.ts memberRank).
import { displayName, type CalcMaster } from "./calc";
import { BAND_LABEL, regulationLabel, type FetchJson, type Manifest } from "./data";
import { duoLabel, duoTeam, loadDuoCounters, loadDuoIndex, teamCoverage, TYPE_MATCHUP_SCOPE, type DuoCounterFile,
  type DuoIndex } from "./duo-counters";
import { el } from "./pokemon-editor";
import type { Team } from "./team";

export interface DuoPanelDeps { manifest: Manifest; master: CalcMaster; fetchJson: FetchJson; base: string }

const pp = (v: number) => `${v >= 0 ? "+" : "−"}${Math.abs(100 * v).toFixed(1)} pp`;
const fmt = new Intl.NumberFormat("en");

export function coverageRows(file: DuoCounterFile, master: CalcMaster, team: Team): HTMLElement[] {
  const forms = new Map(master.forms.map((f) => [f.poke_id, f]));
  const { team: members, names, unseen } = duoTeam(file, forms, team.members);
  const cov = teamCoverage(file, members).map((c, i) => ({ ...c, name: displayName(names[i]) }))
    .sort((a, b) => b.top.length - a.top.length || b.withData - a.withData);
  const rows = cov.map((c) => el("tr", {},
    el("td", { textContent: c.name }),
    el("td", { textContent: `${c.top.length} of ${file.duos.length}` }),
    el("td", {}, ...(c.top.length ? c.top.map((t, i) => el("span", {
      title: `rank ${t.rank} of the candidates; win rate vs expected ${pp(t.counter.win_rate_vs_expected)}, ` +
        `n ${fmt.format(t.counter.n)}${t.counter.band === file.rating_band ? "" : `, from band ${BAND_LABEL[t.counter.band] ?? t.counter.band}`}`,
      textContent: `${i ? "; " : ""}${duoLabel(file.duos[t.duo])} (#${t.rank}, ${pp(t.counter.win_rate_vs_expected)})` }))
      : [el("span", { className: "muted", textContent: "—" })])),
    el("td", { textContent: `${c.withData} of ${file.duos.length}` })));
  const table = el("table", {}, el("thead", {}, el("tr", {}, ...["Member", `Top-${file.top_k} counter of`, "Duos",
    "Duos with Showdown data"].map((h) => el("th", { textContent: h })))), el("tbody", {}, ...rows));
  const notes = [el("p", { className: "muted", textContent:
    `A member counts for a duo when it would rank in the top ${file.top_k} of that duo's counters among the forms used ` +
    `in ≥ ${file.min_n} teams of other species (score: win rate vs its log5 expectation × n, shrunk for small n, ` +
    `+ ${file.weights.type ?? "?"} × type matchup; weights ${file.weights_version}). ${TYPE_MATCHUP_SCOPE} ` +
    `Forms are matched exactly. No Showdown data against a duo (n < ${file.min_n}) ` +
    "means not observed, not a bad matchup. Associations from observed battles, not proof of a counter; on held-out " +
    "weeks this ranking did worse than ranking by popularity, so read it as information." })];
  if (unseen.length) notes.push(el("p", { className: "muted",
    textContent: `Not in this regulation and band's duo data: ${unseen.map(displayName).join(", ")}.` }));
  return [table, ...notes];
}

/** Mounts the section; returns the function the team panel calls with the team shown. */
export function mountDuoPanel(root: HTMLElement, deps: DuoPanelDeps): (team: Team) => void {
  root.append(el("h2", { textContent: "Against the meta duos" }));
  const regSelect = el("select"), bandSelect = el("select");
  const start = el("button", { type: "button", textContent: "Check the team" });
  const status = el("p", { className: "context", role: "status", ariaLive: "polite",
    textContent: "Which of your members did best against the most frequent opposing on-field duos of a regulation and rating band." });
  const out = el("div");
  root.append(el("div", { className: "filters" }, el("label", {}, "Regulation", regSelect), el("label", {}, "Rating band", bandSelect)),
    el("div", { className: "team-actions" }, start), status, out);
  let index: DuoIndex | null = null, file: DuoCounterFile | null = null, shown: Team = { name: "", members: [] };
  const cache = new Map<string, DuoCounterFile>();

  const fillBands = () => {
    const bands = index!.files.filter((f) => f.regulation === regSelect.value).map((f) => f.rating_band);
    bandSelect.replaceChildren(...bands.map((b) => el("option", { value: b, textContent: BAND_LABEL[b] ?? b })));
  };
  const render = () => {
    if (!file) return;
    out.replaceChildren(...(shown.members.length ? coverageRows(file, deps.master, shown)
      : [el("p", { className: "muted", textContent: "Add Pokémon to the team to see how they fare against these duos." })]));
  };
  const select = async () => {
    const reg = regSelect.value, band = bandSelect.value, key = `${reg}__${band}`;
    status.textContent = "Loading the duo data…";
    try {
      const f = cache.get(key) ?? await loadDuoCounters(index!, reg, band, deps.fetchJson, deps.base);
      cache.set(key, f);
      if (regSelect.value !== reg || bandSelect.value !== band) return;   // changed while loading
      file = f;
      status.textContent = `${regulationLabel(deps.manifest, reg)}, ${BAND_LABEL[band] ?? band}: the ${f.duos.length} most ` +
        `frequent opposing duos (≥ ${f.min_n} player-battles each). Data snapshot ${deps.manifest.snapshot_date}.`;
      render();
    } catch (e) {
      status.textContent = `Could not load the duo data: ${e instanceof Error ? e.message : e}`;
    }
  };
  /** Loads the index (once) and fills the pickers; false when the export has no duo data. */
  const fillPickers = async (): Promise<boolean> => {
    if (index) return index.files.length > 0;
    index = await loadDuoIndex(deps.fetchJson, deps.base);
    const has = new Set(index.files.map((f) => f.regulation));      // newest first, as the suggestions panel
    const regs = [...deps.master.regulations.map((r) => r.id).filter((r) => has.has(r)),
      ...[...has].filter((r) => !deps.master.regulations.some((m) => m.id === r))];
    if (!regs.length) { status.textContent = "No duo counter data in this export."; return false; }
    regSelect.replaceChildren(...regs.map((r) => el("option", { value: r, textContent: regulationLabel(deps.manifest, r) })));
    regSelect.value = regs[0];
    fillBands();
    return true;
  };
  const unavailable = (e: unknown) => { status.textContent = `Duo data unavailable: ${e instanceof Error ? e.message : e}`; };
  start.addEventListener("click", async () => {
    start.disabled = true;
    try {
      await filling;      // the first load may still be running
      if (!await fillPickers()) return;
      start.hidden = true;
      await select();
    } catch (e) {
      unavailable(e);
      start.disabled = false;
    }
  });
  // before the check a pick only changes the pickers; after it, the chosen duo file is loaded
  regSelect.addEventListener("change", () => { fillBands(); if (start.hidden) void select(); });
  bandSelect.addEventListener("change", () => { if (start.hidden) void select(); });
  const filling = fillPickers().catch(unavailable);      // the button retries
  return (team: Team) => { shown = team; render(); };
}
