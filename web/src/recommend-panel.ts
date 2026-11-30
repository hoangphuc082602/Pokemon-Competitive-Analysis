// Recommendations section of the team page (#56): ranked candidates for the next slot from the hybrid scorer
// (python/recommendation/scorer.py through Pyodide), each with its usage / lift / meta matchup contribution and n.
// The engine and the dataset are downloaded only when the visitor asks; after that the list follows every edit.
// With a full team, a member swap (#57) is flagged when a member's best replacement scores more than the scorer's
// threshold higher, with both explanations. DOM only; logic in recommend.ts. The scorer is passed in (loadScorer) so the panel is tested without Pyodide.
import { displayName, type CalcForm, type CalcMaster } from "./calc";
import { BAND_LABEL, type Manifest } from "./data";
import { pythonErrorMessage } from "./engine";
import { el } from "./pokemon-editor";
import {
  candidateLabel, formToAdd, parseRecommendationFile, recommendationBands, recommendationEntry, recommendationRegulations,
  scorerTeam, SET_NOT_AVAILABLE, setInfo, signed, speciesName, SUGGESTIONS, TOP_MOVES, visibleCandidates, weightsNote, type Candidate,
  type RecommendationFile, type RecommendRequest, type SetItem, type SwapRequest, type SwapResult,
} from "./recommend";
import { MAX_MEMBERS, type Team } from "./team";

const DEBOUNCE_MS = 250;

export interface Scorer {
  loadRecommendation(fileJson: string): void;
  recommend(request: RecommendRequest): Candidate[];
  suggestSwaps(request: SwapRequest): SwapResult;
  seconds: number;
  bytes: number;
}

export interface RecommendDeps {
  manifest: Manifest;
  master: CalcMaster;
  /** Text of a data file, by its manifest path. */
  fetchText: (path: string) => Promise<string>;
  loadScorer: () => Promise<Scorer>;
  /** Adds the form to the team (one click); false when the team is full. */
  onAdd: (form: CalcForm) => boolean;
}

const pct = (x: number) => `${(100 * x).toFixed(1)}%`;
const int = (x: number) => x.toLocaleString("en-US");

/** The component table of a candidate: contribution, value and evidence (with n) of each component. */
function explanation(file: RecommendationFile, c: Candidate, team: Team) {
  const name = (id: number) => speciesName(file, id);
  const minN = file.min_n;
  const lifts = c.lift.pairs.filter((p) => p.n >= minN);
  const opponents = c.matchup.pairs.filter((p) => p.n >= minN);
  const row = (component: string, contribution: number, value: string, detail: string, className = "") =>
    el("tr", {}, el("th", { scope: "row", textContent: component }),
      el("td", { className: "num", textContent: signed(contribution) }),
      el("td", { className: `num ${className}`.trim(), textContent: value }), el("td", { textContent: detail }));
  const liftDetail = lifts.length
    ? lifts.map((p) => `with ${name(p.species_id)}: lift ${p.lift.toFixed(2)} (n = ${int(p.n)} teams)`).join("; ")
    : team.members.length ? `no pair with your members on ≥ ${minN} teams` : "no members yet";
  const total = c.matchup.pairs.length + c.matchup.missing.length;
  const matchupDetail = (opponents.length
    ? `vs ${opponents.length} of the ${total} most-used (n = ${int(Math.min(...opponents.map((p) => p.n)))}–${int(Math.max(...opponents.map((p) => p.n)))} battles each), ` +
      `coverage ${pct(c.matchup.coverage)} of their usage`
    : `no opponent of the ${total} most-used with ≥ ${minN} battles`)
    + (c.matchup.missing.length ? `; missing data: ${c.matchup.missing.map(name).join(", ")}` : "");
  return el("div", { className: "table-scroll" }, el("table", {},
      el("thead", {}, el("tr", {}, ...["Component", "Contribution", "Value", "Evidence"]
        .map((h, i) => el("th", { scope: "col", className: i === 1 || i === 2 ? "num" : "", textContent: h })))),
      el("tbody", {},
        row("Usage", c.contributions.usage, pct(c.usage.share),
          `${int(c.usage.appearances)} of ${int(c.usage.n)} player-battles (n = ${int(c.usage.appearances)})`),
        row("Lift with your members", c.contributions.lift, signed(c.lift.value), liftDetail),
        row("Meta matchup", c.contributions.matchup, c.matchup.value === null ? "no data" : signed(c.matchup.value),
          matchupDetail + (c.matchup.low_coverage ? " — low coverage" : ""), c.matchup.low_coverage ? "down" : ""))));
}

/** The common set of a suggestion (#58): Tera types, abilities, top moves with n; information, never a recommendation. */
function setBlock(file: RecommendationFile, c: Candidate) {
  const s = setInfo(file, c.species_id);
  const list = (title: string, items: SetItem[]) => items.length
    ? [el("h4", { textContent: title }),
       el("ul", {}, ...items.map((i) => el("li", { textContent: `${i.name} ${pct(i.share)} (n = ${int(i.n)})` })))]
    : [];
  const body = s
    ? [...list(`Tera types (share of ${int(s.tera_events ?? 0)} Tera events)`, s.tera_types),
       ...list(`Abilities (share of ${int(s.sent_out ?? 0)} sent-out appearances)`, s.abilities),
       ...list(`Top ${TOP_MOVES} moves (share of ${int(s.sent_out ?? 0)} sent-out appearances)`, s.moves)]
    : [el("p", { className: "muted", textContent: `No Tera type, ability or move with n ≥ ${file.min_n} in this regulation and band.` })];
  return el("details", { className: "set-info" },
    el("summary", { textContent: "Common set: observed usage, not a recommendation" }),
    el("p", { className: "context", textContent: `What players of ${speciesName(file, c.species_id)} (all forms together) ` +
      `revealed in ${file.regulation}, band ${BAND_LABEL[file.rating_band] ?? file.rating_band}, counted once per player-battle; items with n < ${file.min_n} are hidden. ` +
      "A move never used or an ability that never activated is not seen." }),
    ...body, el("p", { className: "muted", textContent: SET_NOT_AVAILABLE }));
}

function candidateItem(file: RecommendationFile, c: Candidate, rank: number, team: Team, add: HTMLButtonElement) {
  return el("li", { className: "candidate" },
    el("h3", {}, `${rank}. ${candidateLabel(file, c)} `, el("span", { className: "muted", textContent: `score ${c.score.toFixed(3)}` })),
    explanation(file, c, team), setBlock(file, c), el("div", { className: "team-actions" }, add));
}

/** The member swaps of a full team (#57), or "no swap suggested"; members without a score are named. */
function swapItems(file: RecommendationFile, result: SwapResult, unseen: string[], team: Team): HTMLElement[] {
  const unscored = [...new Set([...result.unscored.map(([s]) => speciesName(file, s)), ...unseen.map(displayName)])];
  const note = unscored.length
    ? ` Not scored (n < ${file.min_n} in this regulation and band, or not seen): ${unscored.join(", ")}.` : "";
  if (result.swaps.length === 0) {
    return [el("p", { className: "muted",
      textContent: `No swap suggested: no member's best replacement scores more than ${signed(result.threshold)} higher.${note}` })];
  }
  return [...result.swaps.map((s) => {
    const out = candidateLabel(file, s.member_out), into = candidateLabel(file, s.candidate_in);
    return el("div", { className: "swap" },
      el("h3", { textContent: `Swap ${out} out for ${into}: score ${signed(s.gain)} (threshold ${signed(result.threshold)})` }),
      el("h4", { textContent: `Out: ${out}, score ${s.member_out.score.toFixed(3)} with the other members` }),
      explanation(file, s.member_out, team),
      el("h4", { textContent: `In: ${into}, score ${s.candidate_in.score.toFixed(3)} in the same slot` }),
      explanation(file, s.candidate_in, team), setBlock(file, s.candidate_in));
  }), ...(note ? [el("p", { className: "muted", textContent: note.trim() })] : [])];
}

/** Mounts the section; returns the function the team panel calls with the team shown. */
export function mountRecommendations(root: HTMLElement, deps: RecommendDeps): (team: Team) => void {
  const { manifest, master } = deps;
  const regs = recommendationRegulations(manifest, master);
  root.append(el("h2", { textContent: "Suggestions for the next slot" }));
  if (regs.length === 0) {
    root.append(el("p", { className: "muted", textContent: "No recommendation data in this export." }));
    return () => {};
  }
  const regSelect = el("select", {}, ...regs.map((r) => el("option", { value: r.id, textContent: r.label })));
  const bandSelect = el("select");
  const start = el("button", { type: "button", textContent: "Suggest Pokémon" });
  const status = el("p", { className: "context", role: "status", ariaLive: "polite",
    textContent: "Runs the project's Python recommender in the browser (Pyodide, about 5.6 MB on the first use, shared with " +
      "the team analysis, then cached) on this regulation and band's component tables." });
  const context = el("p", { className: "context" });
  const swaps = el("div", { className: "swaps" });
  const out = el("ol", { className: "candidates" });
  root.append(el("div", { className: "filters" }, el("label", {}, "Regulation", regSelect), el("label", {}, "Rating band", bandSelect)),
    el("div", { className: "team-actions" }, start), status, context, swaps, out);

  let scorer: Scorer | null = null;
  let file: RecommendationFile | null = null;
  let team: Team = { name: "", members: [] };
  let timer: ReturnType<typeof setTimeout> | undefined;
  const loaded = new Map<string, RecommendationFile>();
  const fill = () => {
    const bands = recommendationBands(manifest, regSelect.value);
    bandSelect.replaceChildren(...bands.map((b) => el("option", { value: b, textContent: BAND_LABEL[b] ?? b })));
  };
  fill();

  const describe = (f: RecommendationFile) => {
    const reg = regs.find((r) => r.id === f.regulation)?.label ?? f.regulation;
    context.textContent = `${reg}, ${BAND_LABEL[f.rating_band] ?? f.rating_band}: ${int(f.player_battles)} player-battles; ` +
      `snapshot ${manifest.snapshot_date}; population: ${manifest.population}. Candidates and pairs with n < ${f.min_n} are hidden. ` +
      `Score = usage + weighted lift + weighted meta matchup (${weightsNote(f)}). Lift is co-occurrence, not ` +
      "synergy; the matchup is team-level win rate against the log5 expectation, correlational, not proof of a counter.";
  };

  const run = () => {
    if (!scorer || !file) return;
    const f = file;
    const { team: members, unseen } = scorerTeam(f, master, team);
    let cands: Candidate[];
    const cell = { regulation: f.regulation, rating_band: f.rating_band, team: members };
    try {   // a swap error never hides the candidates
      swaps.replaceChildren(...(team.members.length >= MAX_MEMBERS ? swapItems(f, scorer.suggestSwaps(cell), unseen, team) : []));
    } catch (e) {
      swaps.replaceChildren(el("p", { className: "down", textContent: `No member swap for this team: ${pythonErrorMessage(e)}` }));
    }
    try {
      cands = visibleCandidates(scorer.recommend({ ...cell, k: SUGGESTIONS }), f.min_n);
    } catch (e) {
      out.replaceChildren(el("li", { className: "down", textContent: `The recommender refused this team: ${pythonErrorMessage(e)}` }));
      return;
    }
    const notes = unseen.length ? [el("li", { className: "muted",
      textContent: `Not seen in this regulation and band (no effect on the scores): ${unseen.map(displayName).join(", ")}.` })] : [];
    if (cands.length === 0) {
      out.replaceChildren(...notes, el("li", { className: "muted", textContent: `No candidate left with n ≥ ${f.min_n}.` }));
      return;
    }
    out.replaceChildren(...notes, ...cands.map((c, i) => {
      const pick = formToAdd(master, f.regulation, f, c);
      const add = el("button", { type: "button", textContent: "Add to team",
        disabled: !pick || team.members.length >= MAX_MEMBERS });
      if (!pick) add.title = "This form is not in the game data.";
      else if (pick.guessed) add.title = `Form not observed: adds ${displayName(pick.form.form)}; check the form.`;
      add.addEventListener("click", () => {
        if (pick && deps.onAdd(pick.form)) status.textContent = `Added ${displayName(pick.form.form)} to the team.`;
      });
      return candidateItem(f, c, i + 1, team, add);
    }));
  };

  /** Loads the selected regulation x band into the scorer (fetched once), then ranks. */
  const select = async () => {
    if (!scorer) return;
    const reg = regSelect.value, band = bandSelect.value, key = `${reg}__${band}`;
    const entry = recommendationEntry(manifest, reg, band);
    if (!entry) return;
    try {
      let f = loaded.get(key);
      if (!f) {
        status.textContent = `Loading the ${band} data of ${reg}…`;
        const text = await deps.fetchText(entry.path);
        f = parseRecommendationFile(JSON.parse(text), reg, band);
        scorer.loadRecommendation(text);
        loaded.set(key, f);
      }
      if (regSelect.value !== reg || bandSelect.value !== band) return;   // changed while loading
      file = f;
      describe(f);
      status.textContent = `Recommender ready (engine loaded in ${scorer.seconds.toFixed(1)} s` +
        (scorer.bytes ? `, ${(scorer.bytes / 2 ** 20).toFixed(1)} MB transferred` : "") +
        `; data ${(entry.bytes / 1024).toFixed(0)} KiB). The list follows every change to the team.`;
      run();
    } catch (e) {
      status.textContent = `The recommendation data could not be loaded (${e instanceof Error ? e.message : e}).`;
    }
  };

  regSelect.addEventListener("change", () => { fill(); void select(); });
  bandSelect.addEventListener("change", () => { void select(); });
  start.addEventListener("click", async () => {
    start.disabled = true;
    status.textContent = "Loading the Python engine…";
    try {
      scorer = await deps.loadScorer();
      start.hidden = true;
      await select();
    } catch (e) {
      start.disabled = false;
      status.textContent = `The Python engine could not be loaded (${e instanceof Error ? e.message : e}). Press the button to retry.`;
    }
  });

  return (next: Team) => {
    team = next;
    clearTimeout(timer);
    timer = setTimeout(run, DEBOUNCE_MS);
  };
}
