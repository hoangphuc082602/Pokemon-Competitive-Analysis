// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { withoutMegaForms, parseCalcMaster } from "../../../calc";
import { encodeTeam, type SavedTeam } from "../../../team";
import type { TeamSummary } from "../../../team-analysis";
import raw from "../calc/calc-master.fixture.json";
import { TeamAnalysis } from "../team/TeamAnalysis";
import { TEAMS } from "../team/teams.fixtures";
import recorded from "../team/v1-team-engine.json";
import { contrast, fromLink, notReady, NO_TEAM } from "./compare";
import { ComparePage, type CompareEngine } from "./ComparePage";

afterEach(cleanup);
const master = withoutMegaForms(parseCalcMaster(structuredClone(raw)));
type Rec = Record<string, { summary: { request: unknown; response: TeamSummary } | null }>;
const RECORDED = recorded as unknown as Rec;

/** Answers of the real Python engine to the team builder's requests for these teams (v1-team-engine.json). */
function recordedEngine(): CompareEngine {
  return { seconds: 1, bytes: 0, loadRecommendation: vi.fn(), recommend: vi.fn(), suggestSwaps: vi.fn(),
    teamSummary: (r: unknown) => {
      const hit = Object.values(RECORDED).map((x) => x.summary).find((x) => x && JSON.stringify(x.request) === JSON.stringify(r));
      if (!hit) throw new Error("ValueError: unrecorded team");
      return structuredClone(hit.response);
    } } as unknown as CompareEngine;
}
const SAVED: SavedTeam[] = [{ ...TEAMS.pair, id: "p", saved_at: "2026-12-01T00:00:00Z" }, { ...TEAMS.full, id: "f", saved_at: "2026-12-02T00:00:00Z" }];

function page(saved: SavedTeam[] = SAVED, load: () => Promise<CompareEngine> = async () => recordedEngine()) {
  const list = vi.fn(() => structuredClone(saved));
  render(<ComparePage fetchJson={async () => structuredClone(raw)} base="data/" store={{ list }} loadEngine={load} />);
  return { list };
}
const picker = (t: "Team A" | "Team B") => within(screen.getByRole("group", { name: t }));
const pickSaved = (t: "Team A" | "Team B", id: string) => fireEvent.change(picker(t).getByLabelText("Saved team"), { target: { value: id } });
const openLink = (t: "Team A" | "Team B", text: string) => {
  fireEvent.change(picker(t).getByLabelText("Or a team link"), { target: { value: text } });
  fireEvent.click(picker(t).getByRole("button", { name: `Open link as ${t}` }));
};
const tables = (root: HTMLElement) => [...root.querySelectorAll("table")].map((t) => [...t.querySelectorAll("tr")].map((tr) => tr.textContent));

describe("team comparison rules (#178)", () => {
  it("opens a link as the team builder does, and names a broken one", () => {
    const ok = fromLink(master, `https://x.github.io/repo/team.html#team=${encodeTeam(TEAMS.pair)}`);
    expect(ok.status === "ready" && ok.team.members.map((m) => m.poke_id)).toEqual([987, 727]);
    expect(fromLink(master, encodeTeam(TEAMS.pair)).status).toBe("ready");
    const bad = fromLink(master, "#team=9.zz");
    expect(bad.status === "error" && bad.message).toMatch(/^The team link could not be opened: This link uses team format 9/);
    expect(fromLink(master, "  ")).toEqual({ status: "error", message: "Paste a team link first." });
  });

  it("says what is missing before comparing", () => {
    const pair = fromLink(master, encodeTeam(TEAMS.pair));
    const empty = fromLink(master, encodeTeam(TEAMS.empty));
    expect(notReady(NO_TEAM, NO_TEAM)).toBe("Pick two teams to compare.");
    expect(notReady(pair, NO_TEAM)).toBe("Pick the second team to compare.");
    expect(notReady(pair, empty)).toBe("An empty team has nothing to compare: pick a team with at least one Pokémon.");
    expect(notReady(pair, pair)).toBeNull();
  });

  it("puts calculated properties side by side, with no winner", () => {
    const rows = contrast(RECORDED.pair.summary!.response, RECORDED.full.summary!.response);
    expect(rows.map((r) => r[0])).toEqual(["Pokémon", "Fastest level-50 Speed", "Slowest level-50 Speed", "Roles",
      "Attacking types 3+ members are weak to", "Synergy score"]);
    expect(rows[0].slice(1)).toEqual(["2", "6"]);
    const tiers = (k: string) => RECORDED[k].summary!.response.speed_tiers.map((t) => t.speed);
    expect(rows[1].slice(1)).toEqual([Math.max(...tiers("pair")), Math.max(...tiers("full"))].map(String));
    expect(rows[2].slice(1)).toEqual([Math.min(...tiers("pair")), Math.min(...tiers("full"))].map(String));
    expect(rows[5].slice(1)).toEqual([RECORDED.pair.summary!.response.synergy_score, RECORDED.full.summary!.response.synergy_score].map(String));
    expect(JSON.stringify(rows)).not.toMatch(/win|probab|better/i);
  });
});

describe("Team comparison page (#178)", () => {
  it("loads the engine only when asked, then shows each team's analysis as the team builder does", async () => {
    const load = vi.fn(async () => recordedEngine());
    page(SAVED, load);
    await screen.findByRole("group", { name: "Team A" });
    pickSaved("Team A", "p");
    pickSaved("Team B", "f");
    expect(load).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Compare teams" }));
    expect(await screen.findByRole("heading", { level: 2, name: "Pair and Full" })).toBeTruthy();
    expect(load).toHaveBeenCalledTimes(1);
    const side = screen.getByRole("region", { name: "Side by side" });
    expect(within(side).getAllByRole("row")[1].textContent).toBe("Pokémon26");
    // each column equals the team builder's analysis of the same team
    for (const [label, team] of [["Team A: Pair", TEAMS.pair], ["Team B: Full", TEAMS.full]] as const) {
      const column = screen.getByRole("region", { name: label });
      const opened = fromLink(master, encodeTeam(team));   // the team as the team builder opens and analyses it
      if (opened.status !== "ready") throw new Error("fixture team did not open");
      const { container } = render(<TeamAnalysis master={master} team={opened.team} engine={recordedEngine()} />);
      expect(tables(column)).toEqual(tables(container));
    }
  });

  it("never writes the saved teams, and says when nothing is saved", async () => {
    const setItem = vi.spyOn(Storage.prototype, "setItem");
    page([]);
    expect(await screen.findByText("No team is saved in this browser: paste share links, or save teams in the Team builder.")).toBeTruthy();
    openLink("Team A", encodeTeam(TEAMS.pair));
    fireEvent.click(screen.getByRole("button", { name: "Compare teams" }));
    expect(await screen.findByText("Pick the second team to compare.")).toBeTruthy();
    openLink("Team B", "#team=2.zz");
    expect(picker("Team B").getByRole("alert").textContent).toMatch(/^The team link could not be opened/);
    openLink("Team B", encodeTeam(TEAMS.empty));
    expect(await screen.findByText("An empty team has nothing to compare: pick a team with at least one Pokémon.")).toBeTruthy();
    expect(setItem).not.toHaveBeenCalled();
    setItem.mockRestore();
  });

  it("reports a failed engine load and retries it", async () => {
    const load = vi.fn().mockRejectedValueOnce(new Error("network down")).mockResolvedValueOnce(recordedEngine());
    page(SAVED, load);
    await screen.findByRole("group", { name: "Team A" });
    pickSaved("Team A", "p");
    pickSaved("Team B", "f");
    fireEvent.click(screen.getByRole("button", { name: "Compare teams" }));
    expect((await screen.findByRole("alert")).textContent).toContain("The Python engine could not be loaded (network down)");
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { level: 2, name: "Pair and Full" })).toBeTruthy();
  });
});
