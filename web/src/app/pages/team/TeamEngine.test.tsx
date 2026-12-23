// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import rec from "../../../../public/data/recommendation/gen9vgc2023regd__all.json";
import type { RecommendRequest, SwapRequest } from "../../../recommend";
import { manifestFixture } from "../../../services/manifest.fixtures";
import { encodeTeam, type Team } from "../../../team";
import type { HashSource } from "../calc/CalcPage";
import raw from "../calc/calc-master.fixture.json";
import { REC, TEAMS } from "./teams.fixtures";
import { TeamPage } from "./TeamPage";
import type { TeamEngine } from "./useTeamEngine";
import recorded from "./v1-team-engine.json";
import v1Team from "./v1-team.json";

afterEach(cleanup);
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

describe("one engine load for the analysis and the suggestions", () => {
  it("loads the engine only when asked, once, and retries after a failure", async () => {
    const engine = recordedEngine();
    const load = vi.fn().mockRejectedValueOnce(new Error("offline")).mockResolvedValue(engine);
    page(TEAMS.pair, load);
    await screen.findByRole("region", { name: "Team" });
    expect(load).not.toHaveBeenCalled();
    expect(screen.getByText(/^Python engine in your browser/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Analyse and suggest" }));
    expect(await screen.findByText("The Python engine could not be loaded (offline). Press the button to retry.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText(/^Python engine ready \(loaded in 1\.5 s\)/)).toBeTruthy();
    expect(load).toHaveBeenCalledTimes(2);
    expect(screen.queryByRole("button", { name: /Analyse and suggest|Try again/ })).toBeNull();
    await screen.findByTestId("team-analysis");
    await within(await screen.findByTestId("suggestions")).findAllByRole("button", { name: /^Add to team: / });
    expect(engine.loadRecommendation).toHaveBeenCalledTimes(1);
  });

  for (const name of ["pair", "full"] as const) {
    it(`shows the same analysis, candidates, score parts and swaps as v1.0 (${name} team, real engine answers)`, async () => {
      const v1 = v1Team[name];   // read from the v1.0 panels on the same engine answers before their code was removed (#170)
      const engine = recordedEngine();
      page(TEAMS[name], async () => engine);
      fireEvent.click(await screen.findByRole("button", { name: "Analyse and suggest" }));
      const analysis = await screen.findByTestId("team-analysis");
      const suggestions = await screen.findByTestId("suggestions");
      await within(suggestions).findAllByRole("button", { name: /^Add to team: / });
      expect(reading(analysis)).toEqual(v1.analysis);
      for (const section of within(analysis).getAllByRole("region").filter((r) => r.querySelector("h3"))) {   // #213: one line of limits, the rest behind the ⓘ
        expect(section.querySelectorAll("p.text-muted")).toHaveLength(1);
        expect(within(section).getByRole("button", { name: `About ${section.querySelector("h3")!.textContent}` })).toBeTruthy();
      }
      expect(reading(suggestions)).toEqual(v1.suggestions);
      if (name === "full") expect(within(suggestions).getAllByText(/^Swap .* out for /)).toHaveLength(3);
    });
  }

  it("adds a suggestion to the team in one click, and follows the edit", async () => {
    page(TEAMS.pair, async () => recordedEngine());
    fireEvent.click(await screen.findByRole("button", { name: "Analyse and suggest" }));
    const add = await within(await screen.findByTestId("suggestions")).findAllByRole("button", { name: /^Add to team: / });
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
