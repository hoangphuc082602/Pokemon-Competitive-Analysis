// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Manifest } from "./data";
import type { RecommendRequest, SwapRequest, SwapResult } from "./recommend";
import { cand, FILE, MASTER, stats } from "./recommend.fixtures";
import { mountRecommendations, type Scorer } from "./recommend-panel";
import { createTeamStore, type Team } from "./team";
import { mountTeamPanel } from "./team-panel";

const SET_NOTE = "Held items revealed in replays are not part of this exported common set; " +
  "EV / IV spreads cannot be seen in replays.";                                                       // #139
const notes = (set: Element) => [...set.querySelectorAll("p.muted")].map((p) => p.textContent);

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
  const scorer: Scorer = { suggestSwaps: () => ({ threshold: 0.05, swaps: [], unscored: [] }),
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

  it("shows a suggestion's common set with n as observed usage, and why held items and EV / IV are not shown", async () => {
    const { recRoot } = await mount();
    const set = recRoot.querySelector("li.candidate .set-info")!;
    expect(set.querySelector("summary")!.textContent).toBe("Common set: observed usage, not a recommendation");
    const list = (title: string) => [...[...set.querySelectorAll("h4")].find((h) => h.textContent === title)!
      .nextElementSibling!.querySelectorAll("li")].map((li) => li.textContent);
    expect(list("Tera types (share of 150 Tera events)")).toEqual(["Ghost 80.0% (n = 120)"]);           // Grass: n = 99
    expect(list("Abilities (share of 400 sent-out appearances)")).toEqual(["Intimidate 95.0% (n = 380)"]);
    const moves = list("Top 8 moves (share of 400 sent-out appearances)");
    expect(moves).toHaveLength(8);
    expect(moves[0]).toBe("Move 0 97.5% (n = 390)");
    expect(notes(set)).toContain(SET_NOTE);
    expect(set.textContent).not.toMatch(/held-item table/);
    expect(set.querySelector("p.context")!.textContent).toContain(`revealed in ${FILE.regulation}, band `);
    expect(recRoot.textContent).not.toMatch(/recommended set/i);
  });

  it("says when a suggestion has no common set with n ≥ 100, and still says why items / EV-IV are not shown", async () => {
    const { recRoot } = await mount([cand(892, 10191, 150)]);
    const set = recRoot.querySelector("li.candidate .set-info")!;
    expect(set.textContent).toContain("No Tera type, ability or move with n ≥ 100 in this regulation and band.");
    expect(notes(set)).toContain(SET_NOTE);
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

describe("member swap (#57)", () => {
  const member = (poke_id: number) => ({ poke_id, ability: "none", item: "", tera: "", nature: "hardy",
    evs: stats(0), ivs: stats(31), moves: [] });
  const FULL: Team = { name: "", members: [727, 892, 1000, 1000, 1000, 1000].map(member) };
  const URSHIFU = cand(892, 10191, 150, { score: 0.15 });

  async function mountWithSwaps(result: SwapResult, team: Team) {
    vi.useFakeTimers();
    const root = document.createElement("div");
    const swapRequests: SwapRequest[] = [];
    const scorer: Scorer = { seconds: 1, bytes: 0, loadRecommendation: vi.fn(), recommend: () => [],
      suggestSwaps: (r) => { swapRequests.push(r); return result; } };
    const suggest = mountRecommendations(root, { manifest: MANIFEST, master: MASTER, fetchText: async () => JSON.stringify(FILE),
      loadScorer: async () => scorer, onAdd: () => false });
    [...root.querySelectorAll("button")].find((b) => b.textContent === "Suggest Pokémon")!.click();
    await vi.runAllTimersAsync();
    suggest(team);
    await vi.runAllTimersAsync();
    return { root, swapRequests };
  }

  it("shows the swap with the member out's and the candidate in's explanations", async () => {
    const { root, swapRequests } = await mountWithSwaps(
      { threshold: 0.05, swaps: [{ member_out: URSHIFU, candidate_in: INCINEROAR, gain: 0.25 }], unscored: [] }, FULL);
    expect(swapRequests.at(-1)!.team).toHaveLength(2);           // Gholdengo is not in the file: unseen
    const swap = root.querySelector(".swap")!;
    expect(swap.querySelector("h3")!.textContent).toBe("Swap Urshifu-Rapid-Strike out for Incineroar: score +0.250 (threshold +0.050)");
    const heads = [...swap.querySelectorAll(":scope > h4")].map((h) => h.textContent);
    expect(heads).toEqual(["Out: Urshifu-Rapid-Strike, score 0.150 with the other members",
      "In: Incineroar, score 0.400 in the same slot"]);
    const tables = [...swap.querySelectorAll("table")];
    expect(tables).toHaveLength(2);
    expect(tables[1].querySelectorAll("tbody tr")[1].children[3].textContent).toBe("with Urshifu: lift 1.85 (n = 150 teams)");
    expect([...swap.querySelectorAll(".set-info")]).toHaveLength(1);                  // the candidate in's common set (#58)
  });

  it("says no swap is suggested when none clears the threshold, and names the unscored members", async () => {
    const { root } = await mountWithSwaps({ threshold: 0.05, swaps: [], unscored: [[892, 10191]] }, FULL);
    expect(root.querySelector(".swap")).toBeNull();
    expect(root.querySelector(".swaps")!.textContent).toBe("No swap suggested: no member's best replacement scores more than " +
      "+0.050 higher. Not scored (n < 100 in this regulation and band, or not seen): Urshifu, Gholdengo.");
  });

  it("keeps the candidates when the swap call fails", async () => {
    vi.useFakeTimers();
    const root = document.createElement("div");
    const scorer: Scorer = { seconds: 1, bytes: 0, loadRecommendation: vi.fn(), recommend: () => [INCINEROAR],
      suggestSwaps: () => { throw new Error("KeyError: boom"); } };
    const suggest = mountRecommendations(root, { manifest: MANIFEST, master: MASTER, fetchText: async () => JSON.stringify(FILE),
      loadScorer: async () => scorer, onAdd: () => false });
    [...root.querySelectorAll("button")].find((b) => b.textContent === "Suggest Pokémon")!.click();
    await vi.runAllTimersAsync();
    suggest(FULL);
    await vi.runAllTimersAsync();
    expect(root.querySelector(".swaps")!.textContent).toBe("No member swap for this team: boom");
    expect(root.querySelectorAll("li.candidate")).toHaveLength(1);
  });

  it("asks for swaps only with a full team", async () => {
    const { root, swapRequests } = await mountWithSwaps({ threshold: 0.05, swaps: [], unscored: [] },
      { name: "", members: FULL.members.slice(0, 5) });
    expect(swapRequests).toEqual([]);
    expect(root.querySelector(".swaps")!.textContent).toBe("");
  });
});
