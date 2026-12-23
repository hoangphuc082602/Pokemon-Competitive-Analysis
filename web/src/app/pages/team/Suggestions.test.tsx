// @vitest-environment jsdom
// The v1.0 recommendation panel's tests (recommend-panel.test.ts, #56 / #57 / #58), moved to the React panel (#170).
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { CalcForm } from "../../../calc";
import type { Manifest } from "../../../data";
import { weightsNote, type RecommendRequest, type SwapRequest, type SwapResult } from "../../../recommend";
import { cand, FILE, MASTER, stats } from "../../../recommend.fixtures";
import { memberFromSide } from "../../../team";
import { defaultSide } from "../../../calc";
import type { Team } from "../../../team";
import { Suggestions } from "./Suggestions";
import type { TeamEngine } from "./useTeamEngine";

afterEach(cleanup);
const MANIFEST = {
  snapshot_date: "2026-11-20", population: "completed VGC battles; unit = player-battle", min_n: 100,
  regulations: [{ id: "regNew", label: "Reg New" }],
  datasets: { recommendation: [{ regulation: "regNew", rating_band: "all", path: "recommendation/regNew__all.json", rows: 3, bytes: 2048 }] },
} as unknown as Manifest;
const INCINEROAR = cand(727, 727, 300, {
  score: 0.4, contributions: { usage: 0.3, lift: 0.085, matchup: 0.015 },
  lift: { value: 0.85, pairs: [{ species_id: 892, lift: 1.85, n: 150 }] },
  matchup: { value: 0.015, coverage: 0.4, low_coverage: true, pairs: [{ species_id: 892, vs_expected: 0.05, n: 200, weight: 0.27 }], missing: [898] },
});

function fakeEngine(candidates = [INCINEROAR, cand(1, 1, 99)], swaps: (r: SwapRequest) => SwapResult = () => ({ threshold: 0.05, swaps: [], unscored: [] })) {
  const requests: RecommendRequest[] = [], swapRequests: SwapRequest[] = [];
  const engine = { seconds: 1.5, bytes: 0, teamSummary: vi.fn(), loadRecommendation: vi.fn(),
    recommend: (r: RecommendRequest) => { requests.push(r); return candidates.filter((c) => !r.team.some(([s]) => s === c.species_id)); },
    suggestSwaps: (r: SwapRequest) => { swapRequests.push(r); return swaps(r); } } as unknown as TeamEngine;
  return { engine, requests, swapRequests };
}

/** The panel with a team it can add to, as the page wires it. */
function Harness({ engine, start }: { engine: TeamEngine | null; start: Team }) {
  const [team, setTeam] = useState(start);
  const onAdd = (form: CalcForm) => {
    setTeam((t) => ({ ...t, members: [...t.members, memberFromSide(defaultSide(form), [], "")] }));
    return true;
  };
  return <Suggestions master={MASTER} manifest={MANIFEST} fetchJson={async () => structuredClone(FILE)} base="" engine={engine} team={team} onAdd={onAdd} />;
}

const EMPTY: Team = { name: "", members: [] };
async function mount(engine: TeamEngine | null, team = EMPTY) {
  render(<Harness engine={engine} start={team} />);
  if (engine) await screen.findByTestId("suggestions-context");
}
/** The regulation and band picked, as the pickers name them. */
const scope = () => ["Regulation", "Rating band"].map((l) => (screen.getByLabelText(l) as HTMLSelectElement).selectedOptions[0].textContent).join(", ");
const candidates = () => screen.queryAllByRole("listitem").filter((li) => li.parentElement?.getAttribute("aria-label") === "Candidates");
const rows = (el: HTMLElement) => [...el.querySelectorAll("tbody tr")].map((tr) => [...tr.children].map((c) => c.textContent));

describe("suggestions", () => {
  it("shows the regulation and band pickers, and loads nothing before the engine", async () => {
    const fetchJson = vi.fn();
    render(<Suggestions master={MASTER} manifest={MANIFEST} fetchJson={fetchJson} base="" engine={null} team={EMPTY} onAdd={() => false} />);
    expect((screen.getByLabelText("Regulation") as HTMLSelectElement).value).toBe("regNew");
    expect((screen.getByLabelText("Rating band") as HTMLSelectElement).value).toBe("all");
    expect(fetchJson).not.toHaveBeenCalled();
  });

  it("renders each candidate's component contributions with n, and the snapshot and population", async () => {
    const { engine } = fakeEngine();
    await mount(engine);
    expect(engine.loadRecommendation).toHaveBeenCalledWith(JSON.stringify(FILE));
    const item = (await waitFor(() => { const c = candidates(); expect(c.length).toBeGreaterThan(0); return c; }))[0];
    expect(item.querySelector("h3")!.textContent).toBe("1. Incineroar score 0.400");
    const r = rows(item);
    expect(r[0]).toEqual(["Usage", "+0.300", "30.0%", "300 of 1,000 player-battles (n = 300)"]);
    expect(r[1]).toEqual(["Lift with your members", "+0.085", "+0.850", "with Urshifu: lift 1.85 (n = 150 teams)"]);
    expect(r[2][3]).toBe("vs 1 of the 2 most-used (n = 200–200 battles each), coverage 40.0% of their usage; missing data: Calyrex — low coverage");
    expect(screen.getByTestId("suggestions-context").textContent).toBe(
      `${scope()} · 1,000 player-battles · completed VGC battles · n ≥ 100 · Showdown replays, snapshot 2026-11-20`);
    expect(screen.getByTestId("suggestions-caveat").textContent).toMatch(/^Lift is co-occurrence, not synergy; .* not proof of a counter\.$/);
    const tip = screen.getByRole("button", { name: "About Suggestion scores" });
    expect(document.getElementById(tip.getAttribute("aria-describedby")!)!.textContent).toContain(`(${weightsNote(FILE)})`);
  });

  it("hides candidates with n < 100, and lift and matchup pairs with n < 100", async () => {
    const weak = cand(727, 727, 300, {
      lift: { value: 0.5, pairs: [{ species_id: 892, lift: 1.5, n: 99 }] },
      matchup: { value: 0.01, coverage: 0.5, low_coverage: false, pairs: [{ species_id: 892, vs_expected: 0.01, n: 99, weight: 0.27 }], missing: [] },
    });
    await mount(fakeEngine([weak, cand(1, 1, 99)]).engine);
    await waitFor(() => expect(candidates()).toHaveLength(1));
    const r = rows(candidates()[0]).map((x) => x[3]);
    expect(r[1]).toBe("no members yet");
    expect(r[2]).toBe("no opponent of the 1 most-used with ≥ 100 battles");
    expect(screen.getByTestId("suggestions").textContent).not.toContain("n = 99");
  });

  it("shows a suggestion's common set with n as observed usage, with its regulation and band", async () => {
    await mount(fakeEngine().engine);
    const set = (await waitFor(() => candidates()[0])).querySelector("details")!;
    expect(set.querySelector("summary")!.textContent).toBe("Common set: observed usage, not a recommendation");
    const list = (title: string) => [...[...set.querySelectorAll("h4")].find((h) => h.textContent === title)!
      .nextElementSibling!.querySelectorAll("li")].map((li) => li.textContent);
    expect(list("Tera types (share of 150 Tera events)")).toEqual(["Ghost 80.0% (n = 120)"]);
    expect(list("Abilities (share of 400 sent-out appearances)")).toEqual(["Intimidate 95.0% (n = 380)"]);
    const moves = list("Top 8 moves (share of 400 sent-out appearances)");
    expect([moves.length, moves[0]]).toEqual([8, "Move 0 97.5% (n = 390)"]);
    expect(set.querySelector("p")!.textContent).toBe(`Revealed by players of Incineroar (all forms) · ${scope()} · once per player-battle · n ≥ 100`);
    expect(screen.getByTestId("suggestions").textContent).not.toMatch(/recommended set/i);
  });

  it("says when a suggestion has no common set with n ≥ 100", async () => {
    await mount(fakeEngine([cand(892, 10191, 150)]).engine);
    const set = (await waitFor(() => candidates()[0])).querySelector("details")!;
    expect(set.textContent).toContain("No Tera type, ability or move with n ≥ 100 in this regulation and band.");
  });

  it("adds a suggestion to the team in one click and re-ranks without it", async () => {
    const { engine, requests } = fakeEngine();
    await mount(engine);
    await waitFor(() => expect(candidates()).toHaveLength(1));
    expect(requests.at(-1)!.team).toEqual([]);
    fireEvent.click(screen.getByRole("button", { name: "Add to team: Incineroar" }));
    await waitFor(() => expect(requests.at(-1)!.team).toEqual([[727, 727]]));
    expect(candidates()).toHaveLength(0);
    expect(screen.getByText("Added Incineroar to the team.")).toBeTruthy();
  });
});

describe("member swap (#57)", () => {
  const member = (poke_id: number) => ({ poke_id, ability: "none", item: "", tera: "", nature: "hardy", evs: stats(0), ivs: stats(31), moves: [] });
  const FULL: Team = { name: "", members: [727, 892, 1000, 1000, 1000, 1000].map(member) };
  const URSHIFU = cand(892, 10191, 150, { score: 0.15 });

  it("shows the swap with the member out's and the candidate in's explanations", async () => {
    const { engine, swapRequests } = fakeEngine([], () => ({ threshold: 0.05, swaps: [{ member_out: URSHIFU, candidate_in: INCINEROAR, gain: 0.25 }], unscored: [] }));
    await mount(engine, FULL);
    const swap = within(await screen.findByTestId("swaps"));
    expect(swapRequests.at(-1)!.team).toHaveLength(2);           // Gholdengo is not in the file: unseen
    expect(swap.getByRole("heading", { level: 3 }).textContent).toBe("Swap Urshifu-Rapid-Strike out for Incineroar: score +0.250 (threshold +0.050)");
    expect(swap.getAllByRole("heading", { level: 4 }).slice(0, 2).map((h) => h.textContent)).toEqual([
      "Out: Urshifu-Rapid-Strike, score 0.150 with the other members", "In: Incineroar, score 0.400 in the same slot"]);
    const tables = screen.getByTestId("swaps").querySelectorAll("table");
    expect(tables).toHaveLength(2);
    expect(tables[1].querySelectorAll("tbody tr")[1].children[3].textContent).toBe("with Urshifu: lift 1.85 (n = 150 teams)");
    expect(screen.getByTestId("swaps").querySelectorAll("details")).toHaveLength(1);   // the candidate in's common set (#58)
  });

  it("says no swap is suggested when none clears the threshold, and names the unscored members", async () => {
    await mount(fakeEngine([], () => ({ threshold: 0.05, swaps: [], unscored: [[892, 10191]] })).engine, FULL);
    expect(await screen.findByText("No swap suggested: no member's best replacement scores more than +0.050 higher. " +
      "Not scored (n < 100 in this regulation and band, or not seen): Urshifu, Gholdengo.")).toBeTruthy();
  });

  it("keeps the candidates when the swap call fails", async () => {
    await mount(fakeEngine([cand(5, 5, 200)], () => { throw new Error("KeyError: boom"); }).engine, FULL);
    expect(await screen.findByText("No member swap for this team: boom")).toBeTruthy();
    expect(candidates()).toHaveLength(1);
  });

  it("asks for swaps only with a full team", async () => {
    const { engine, swapRequests } = fakeEngine();
    await mount(engine, { name: "", members: FULL.members.slice(0, 5) });
    await waitFor(() => expect(candidates().length).toBeGreaterThanOrEqual(0));
    expect(swapRequests).toEqual([]);
    expect(screen.queryByText(/swap/i)).toBeNull();
  });
});
