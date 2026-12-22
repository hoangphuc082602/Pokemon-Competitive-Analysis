// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import rec from "../../../../public/data/recommendation/gen9vgc2023regd__all.json";
import type { Manifest } from "../../../data";
import type { RecommendRequest, SwapRequest } from "../../../recommend";
import { mountRecommendations } from "../../../recommend-panel";
import { manifestFixture } from "../../../services/manifest.fixtures";
import { createTeamStore, encodeTeam, type Team } from "../../../team";
import { mountTeamAnalysis } from "../../../team-analysis-panel";
import { mountTeamPanel } from "../../../team-panel";
import type { HashSource } from "../calc/CalcPage";
import raw from "../calc/calc-master.fixture.json";
import { REC, TEAMS } from "./teams.fixtures";
import { parseTeamMaster, TeamPage } from "./TeamPage";
import type { TeamEngine } from "./useTeamEngine";
import recorded from "./v1-team-engine.json";

// v1.0's analysis panel imports loadEngine itself: it gets the same recorded engine.
const engineRef: { current: TeamEngine | null } = { current: null };
vi.mock("../../../engine", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../../engine")>()),
  loadEngine: () => Promise.resolve(engineRef.current!),
}));

afterEach(cleanup);
const master = parseTeamMaster(structuredClone(raw));
type Recorded = Record<string, { summary: { request: unknown; response: unknown } | null; recommend: { request: unknown; response: unknown };
  swaps: { request: unknown; response: unknown } | null }>;
const RECORDED = recorded as unknown as Recorded;
const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

/** Answers of the real Python engine (v1-team-engine.json: calc_facade / recommend_facade on these teams). */
function recordedEngine() {
  const answer = (kind: "summary" | "recommend" | "swaps", request: unknown) => {
    const hit = Object.values(RECORDED).map((r) => r[kind]).find((r) => r && same(r.request, JSON.parse(JSON.stringify(request))));
    if (!hit) throw new Error(`unrecorded ${kind} request`);
    return structuredClone(hit.response);
  };
  return {
    teamSummary: (r: unknown) => answer("summary", r), loadRecommendation: vi.fn(),
    recommend: (r: RecommendRequest) => answer("recommend", r), suggestSwaps: (r: SwapRequest) => answer("swaps", r),
    seconds: 1.5, bytes: 0,
  } as unknown as TeamEngine;
}

const ENTRY = { regulation: REC.regulation, rating_band: REC.band, path: `recommendation/${REC.regulation}__${REC.band}.json`, rows: 39, bytes: 6553 };
const MANIFEST = { ...manifestFixture([{ id: REC.regulation, label: "Reg D 2023" }]),
  datasets: { ...manifestFixture().datasets, recommendation: [ENTRY] } };
const fetchJson = async (url: string): Promise<unknown> => {
  if (url.endsWith("calc_master.json")) return structuredClone(raw);
  if (url.endsWith("manifest.json")) return structuredClone(MANIFEST);
  if (url.endsWith(ENTRY.path)) return structuredClone(rec);
  throw new Error(`${url}: HTTP 404`);
};

function page(team: Team, load: () => Promise<TeamEngine>) {
  const hash: HashSource = { read: () => `#team=${encodeTeam(team)}`, clear: () => {}, subscribe: () => () => {} };
  render(<TeamPage fetchJson={fetchJson} base="data/" storage={() => null} hash={hash} pageUrl={() => "https://x.test/team.html"}
    confirm={() => true} copy={() => undefined} calcUrl="./calc.html" loadEngine={load} />);
}

/** Every table's rows as cell texts, every h3 and every list item: what a visitor reads. */
function reading(root: Element) {
  const text = (e: Element) => (e.textContent ?? "").replace(/\s+/g, " ").trim();
  return {
    tables: [...root.querySelectorAll("table")].map((t) => [...t.querySelectorAll("tr")].map((r) => [...r.children].map(text))),
    headings: [...root.querySelectorAll("h3, h4")].map(text),
    items: [...root.querySelectorAll("details li")].map(text),
  };
}

/** v1.0's three panels on the same team and engine. */
async function v1Reading(team: Team) {
  const roots = { team: document.createElement("div"), analysis: document.createElement("div"), rec: document.createElement("div") };
  const host = document.createElement("div");
  host.append(roots.team, roots.analysis, roots.rec);
  document.body.append(host);
  history.replaceState(null, "", `${location.pathname}#team=${encodeTeam(team)}`);
  const analyse = mountTeamAnalysis(roots.analysis, master);
  const suggest = mountRecommendations(roots.rec, { manifest: MANIFEST as unknown as Manifest, master, fetchText: async () => JSON.stringify(rec),
    loadScorer: async () => engineRef.current!, onAdd: () => false });
  mountTeamPanel(roots.team, master, createTeamStore(() => null), "./calc.html", (t) => { analyse(t); suggest(t); });
  const press = (root: Element, name: string) => [...root.querySelectorAll("button")].find((b) => b.textContent === name)!.click();
  await act(async () => { press(roots.analysis, "Analyse this team"); press(roots.rec, "Suggest Pokémon"); });
  await waitFor(() => expect(roots.rec.querySelectorAll("li.candidate").length).toBeGreaterThan(0));
  await waitFor(() => expect(roots.analysis.querySelectorAll("table").length).toBe(3));
  const out = { analysis: reading(roots.analysis), suggestions: reading(roots.rec) };
  host.remove();
  return out;
}

describe("one engine load for the analysis and the suggestions", () => {
  it("loads the engine only when asked, once, and retries after a failure", async () => {
    const engine = recordedEngine();
    const load = vi.fn().mockRejectedValueOnce(new Error("offline")).mockResolvedValue(engine);
    page(TEAMS.pair, load);
    await screen.findByRole("region", { name: "Team" });
    expect(load).not.toHaveBeenCalled();
    expect(screen.getByText(/^Runs the project's Python engine in the browser/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Analyse and suggest" }));
    expect(await screen.findByText("The Python engine could not be loaded (offline). Press the button to retry.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText(/^Python engine ready \(loaded in 1\.5 s\)/)).toBeTruthy();
    expect(load).toHaveBeenCalledTimes(2);
    expect(screen.queryByRole("button", { name: /Analyse and suggest|Try again/ })).toBeNull();
    await screen.findByTestId("team-analysis");
    await within(screen.getByTestId("suggestions")).findAllByRole("button", { name: /^Add .* to the team$/ });
    expect(engine.loadRecommendation).toHaveBeenCalledTimes(1);
  });

  for (const name of ["pair", "full"] as const) {
    it(`shows the same analysis, candidates, score parts and swaps as v1.0 (${name} team, real engine answers)`, async () => {
      engineRef.current = recordedEngine();
      const v1 = await v1Reading(TEAMS[name]);
      page(TEAMS[name], async () => engineRef.current!);
      fireEvent.click(await screen.findByRole("button", { name: "Analyse and suggest" }));
      const analysis = await screen.findByTestId("team-analysis");
      const suggestions = screen.getByTestId("suggestions");
      await within(suggestions).findAllByRole("button", { name: /^Add .* to the team$/ });
      expect(reading(analysis)).toEqual(v1.analysis);
      expect(reading(suggestions)).toEqual(v1.suggestions);
      if (name === "full") expect(within(suggestions).getAllByText(/^Swap .* out for /)).toHaveLength(3);
    });
  }

  it("adds a suggestion to the team in one click, and follows the edit", async () => {
    page(TEAMS.pair, async () => recordedEngine());
    fireEvent.click(await screen.findByRole("button", { name: "Analyse and suggest" }));
    const add = await within(screen.getByTestId("suggestions")).findAllByRole("button", { name: /^Add .* to the team$/ });
    const enabled = add.find((b) => !(b as HTMLButtonElement).disabled)!;
    fireEvent.click(enabled);
    expect(screen.getAllByRole("group", { name: /^Pokémon \d$/ })).toHaveLength(3);
    expect(await screen.findByText(/^Added .* to the team\.$/)).toBeTruthy();
  });

  it("names each panel's own error: the engine refusing a team, the manifest missing", async () => {
    const engine = { ...recordedEngine(), teamSummary: () => { throw new Error("Traceback\nValueError: bad team"); } } as TeamEngine;
    const hash: HashSource = { read: () => `#team=${encodeTeam(TEAMS.pair)}`, clear: () => {}, subscribe: () => () => {} };
    render(<TeamPage fetchJson={(url) => (url.endsWith("manifest.json") ? Promise.reject(new Error("HTTP 500")) : fetchJson(url))} base="data/"
      storage={() => null} hash={hash} pageUrl={() => ""} confirm={() => true} copy={() => undefined} calcUrl="./calc.html" loadEngine={async () => engine} />);
    expect(await screen.findByText("Suggestions unavailable: the data manifest could not be loaded (HTTP 500).")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Analyse and suggest" }));
    expect(await screen.findByText("The engine refused this team: bad team")).toBeTruthy();
  });
});
