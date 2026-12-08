import "./style.css";
import { parseCalcMaster, withoutMegaForms, type CalcForm } from "./calc";
import { parseManifest, type Manifest } from "./data";
import { loadEngine } from "./engine";
import { mountDuoPanel } from "./duo-panel";
import { mountRecommendations } from "./recommend-panel";
import { browserStorage, createTeamStore, type Team } from "./team";
import { mountTeamAnalysis } from "./team-analysis-panel";
import { mountTeamPanel } from "./team-panel";

// Team builder page (#17), team analysis (#19) and suggestions for the next slot (#56). The Python engine (Pyodide)
// and the recommendation data are loaded only when the visitor asks; building and saving teams needs calc_master.json alone.
const BASE = `${import.meta.env.BASE_URL}data/`;

async function fetchText(path: string): Promise<string> {
  const res = await fetch(`${BASE}${path}`);
  if (!res.ok) throw new Error(`${path}: HTTP ${res.status}`);
  return res.text();
}

async function main() {
  const status = document.getElementById("data-status") as HTMLParagraphElement;
  let master;
  try {
    master = withoutMegaForms(parseCalcMaster(JSON.parse(await fetchText("calc_master.json"))));   // #97: battle-only
  } catch (e) {
    status.textContent = `Could not load the game data (${e instanceof Error ? e.message : e}). Reload the page to retry.`;
    return;
  }
  status.hidden = true;
  const analyse = mountTeamAnalysis(document.getElementById("analysis")!, master);
  const recommendRoot = document.getElementById("recommend")!;
  let suggest: ((team: Team) => void) | null = null, duos: ((team: Team) => void) | null = null;
  let shown: Team = { name: "", members: [] };
  const { addForm } = mountTeamPanel(document.getElementById("team")!, master, createTeamStore(browserStorage), "./calc.html",
    (team) => { shown = team; analyse(team); suggest?.(team); duos?.(team); });
  document.getElementById("analysis")!.hidden = false;
  // The suggestions need manifest.json; the team builder does not wait for it.
  let manifest: Manifest;
  try {
    manifest = parseManifest(JSON.parse(await fetchText("manifest.json")));
  } catch (e) {
    recommendRoot.append(`Suggestions unavailable: the data manifest could not be loaded (${e instanceof Error ? e.message : e}).`);
    recommendRoot.hidden = false;
    return;
  }
  suggest = mountRecommendations(recommendRoot, { manifest, master, fetchText, loadScorer: loadEngine, onAdd: (f: CalcForm) => addForm(f) });
  suggest(shown);
  recommendRoot.hidden = false;
  const duoRoot = document.getElementById("duos")!;
  duos = mountDuoPanel(duoRoot, { manifest, master, base: BASE, fetchJson: async (url) => {
    const res = await fetch(url);
    if (!res.ok) throw new Error(`${url}: HTTP ${res.status}`);
    return res.json();
  } });
  duos(shown);
  duoRoot.hidden = false;
}

void main();
