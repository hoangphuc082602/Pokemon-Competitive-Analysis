// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Manifest } from "./data";
import type { RecommendRequest } from "./recommend";
import { cand, FILE, MASTER } from "./recommend.fixtures";
import { mountRecommendations, type Scorer } from "./recommend-panel";
import { createTeamStore, type Team } from "./team";
import { mountTeamPanel } from "./team-panel";

const MANIFEST = {
  snapshot_date: "2026-11-20", population: "completed VGC battles; unit = player-battle", min_n: 100,
  regulations: [{ id: "regNew", label: "Reg New" }],
  datasets: { recommendation: [{ regulation: "regNew", rating_band: "all", path: "recommendation/regNew__all.json", rows: 3, bytes: 2048 }] },
} as unknown as Manifest;

const INCINEROAR = cand(727, 727, 300, {
  score: 0.4, contributions: { usage: 0.3, lift: 0.085, matchup: 0.015 },
  lift: { value: 0.85, pairs: [{ species_id: 892, lift: 1.85, n: 150 }] },
  matchup: { value: 0.015, coverage: 0.4, low_coverage: true, pairs: [{ species_id: 892, vs_expected: 0.05, n: 200, weight: 0.27 }],
             missing: [898] },
});

function fakeScorer(candidates = [INCINEROAR, cand(1, 1, 99)]) {
  const requests: RecommendRequest[] = [];
  const scorer: Scorer = {
    seconds: 1.5, bytes: 0, loadRecommendation: vi.fn(),
    recommend: (r) => { requests.push(r); return candidates.filter((c) => !r.team.some(([s]) => s === c.species_id)); },
  };
  return { scorer, requests };
}

async function mount(candidates?: ReturnType<typeof cand>[]) {
  vi.useFakeTimers();
  document.body.replaceChildren();
  const teamRoot = document.createElement("div"), recRoot = document.createElement("div");
  document.body.append(teamRoot, recRoot);
  const { scorer, requests } = fakeScorer(candidates);
  let addForm: ReturnType<typeof mountTeamPanel>["addForm"] = () => false;
  let shown: Team = { name: "", members: [] };
  const suggest = mountRecommendations(recRoot, { manifest: MANIFEST, master: MASTER, fetchText: async () => JSON.stringify(FILE),
    loadScorer: async () => scorer, onAdd: (f) => addForm(f) });
  ({ addForm } = mountTeamPanel(teamRoot, MASTER, createTeamStore(() => null), "calc.html", (t) => { shown = t; suggest(t); }));
  [...recRoot.querySelectorAll("button")].find((b) => b.textContent === "Suggest Pokémon")!.click();
  await vi.runAllTimersAsync();
  return { recRoot, teamRoot, scorer, requests, team: () => shown };
}

afterEach(() => { vi.useRealTimers(); });

describe("recommendations panel", () => {
  it("loads the scorer and the regulation's data only when asked", async () => {
    const { scorer } = fakeScorer();
    const loadScorer = vi.fn(async () => scorer);
    const root = document.createElement("div");
    mountRecommendations(root, { manifest: MANIFEST, master: MASTER, fetchText: async () => JSON.stringify(FILE), loadScorer, onAdd: () => false });
    expect(loadScorer).not.toHaveBeenCalled();
    expect(root.querySelector("select")!.value).toBe("regNew");
    expect(root.querySelectorAll("select")[1].value).toBe("all");
  });

  it("renders each candidate's component contributions with n, and the snapshot and population", async () => {
    const { recRoot, scorer } = await mount();
    expect(scorer.loadRecommendation).toHaveBeenCalledWith(JSON.stringify(FILE));
    const item = recRoot.querySelector("li.candidate")!;
    expect(item.querySelector("h3")!.textContent).toBe("1. Incineroar score 0.400");
    const rows = [...item.querySelectorAll("tbody tr")].map((tr) => [...tr.children].map((c) => c.textContent));
    expect(rows[0]).toEqual(["Usage", "+0.300", "30.0%", "300 of 1,000 player-battles (n = 300)"]);
    expect(rows[1]).toEqual(["Lift with your members", "+0.085", "+0.850", "with Urshifu: lift 1.85 (n = 150 teams)"]);
    expect(rows[2][0]).toBe("Meta matchup");
    expect(rows[2][3]).toBe("vs 1 of the 2 most-used (n = 200–200 battles each), coverage 40.0% of their usage; " +
      "missing data: Calyrex — low coverage");
    expect(recRoot.textContent).toContain("snapshot 2026-11-20");
    expect(recRoot.textContent).toContain("population: completed VGC battles; unit = player-battle");
  });

  it("hides candidates with n < 100", async () => {
    const { recRoot } = await mount();
    expect(recRoot.querySelectorAll("li.candidate")).toHaveLength(1);     // the 99-appearance candidate is not shown
    expect(recRoot.textContent).toContain("n < 100 are hidden");
  });

  it("hides lift and matchup pairs with n < 100", async () => {
    const weak = cand(727, 727, 300, {
      lift: { value: 0.5, pairs: [{ species_id: 892, lift: 1.5, n: 99 }] },
      matchup: { value: 0.01, coverage: 0.5, low_coverage: false, pairs: [{ species_id: 892, vs_expected: 0.01, n: 99, weight: 0.27 }], missing: [] },
    });
    const { recRoot } = await mount([weak]);
    const rows = [...recRoot.querySelectorAll("li.candidate tbody tr")].map((tr) => tr.children[3].textContent);
    expect(rows[1]).toBe("no members yet");
    expect(rows[2]).toBe("no opponent of the 1 most-used with ≥ 100 battles");
    expect(recRoot.textContent).not.toContain("n = 99");
  });

  it("adds a suggestion to the team in one click and re-ranks without it", async () => {
    const { recRoot, requests, team } = await mount();
    expect(requests.at(-1)!.team).toEqual([]);
    [...recRoot.querySelectorAll("button")].find((b) => b.textContent === "Add to team")!.click();
    expect(team().members.map((m) => m.poke_id)).toEqual([727]);
    await vi.runAllTimersAsync();
    expect(requests.at(-1)!.team).toEqual([[727, 727]]);
    expect(recRoot.querySelectorAll("li.candidate")).toHaveLength(0);
  });
});
