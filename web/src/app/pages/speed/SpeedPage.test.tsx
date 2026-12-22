// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import raw from "../calc/calc-master.fixture.json";
import { parseCalcMaster } from "../../../calc";
import { regulationOthers, tally, type SpeedRequest, type SpeedResult } from "../../../speed";
import recorded from "./speed-engine.fixture.json";
import { NOT_MODELLED, SpeedPage, type SpeedEngine } from "./SpeedPage";

afterEach(cleanup);
const RECORDED = recorded as Record<string, { request: SpeedRequest; response: SpeedResult }>;

/** The answers of the real Python façade (calc_facade.speed_compare) to the requests the page sends, recorded. */
function recordedEngine(): { engine: SpeedEngine; sent: SpeedRequest[] } {
  const sent: SpeedRequest[] = [];
  const engine: SpeedEngine = { seconds: 1, bytes: 0, speedCompare: (request) => {
    sent.push(request);
    const hit = Object.values(RECORDED).find((r) => JSON.stringify(r.request) === JSON.stringify(request));
    if (!hit) throw new Error("ValueError: not recorded");
    return hit.response;
  } };
  return { engine, sent };
}

function page(load: () => Promise<SpeedEngine>, fetchJson = async (): Promise<unknown> => structuredClone(raw)) {
  render(<SpeedPage fetchJson={fetchJson} base="data/" loadEngine={load} />);
}
const rows = (label: string) => [...screen.getByRole("region", { name: label }).querySelectorAll("tbody tr")].map((tr) => [...tr.children].map((c) => c.textContent));

describe("speed request and tallies (#177)", () => {
  it("compares with every form the calc lists for the regulation, Megas included", () => {
    const master = parseCalcMaster(structuredClone(raw));
    const reg = master.regulations.find((r) => r.id === "gen9championsvgc2026regm-a")!;
    expect(regulationOthers(master, reg).map((o) => o.poke_id).sort()).toEqual([...reg.allowed_forms ?? reg.forms, ...reg.mega_forms].sort());
  });

  it("counts each verdict once per spread", () => {
    const { response } = RECORDED["gen9vgc2025regi+scarf"];
    const counts = tally(response);
    expect(counts.every((c) => c.faster + c.tie + c.slower === response.others.length)).toBe(true);
  });
});

describe("Speed analyzer page (#177)", () => {
  it("does not load the engine until asked, then shows the engine's Speeds and verdicts", async () => {
    const { engine, sent } = recordedEngine();
    const load = vi.fn(async () => engine);
    page(load);
    const ask = await screen.findByRole("button", { name: "Compare Speed" });
    expect(load).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText("Regulation"), { target: { value: "gen9vgc2025regi" } });
    fireEvent.click(ask);
    expect(load).toHaveBeenCalledTimes(1);
    const { response } = RECORDED["gen9vgc2025regi"];
    expect(await screen.findByRole("heading", { level: 2 })).toHaveProperty("textContent", `Charizard: ${response.speed} Speed at level 50`);
    expect(sent).toHaveLength(1);
    expect(screen.getByText(NOT_MODELLED)).toBeTruthy();
    const counts = tally(response);
    expect(rows("Speed against the regulation, by assumed spread")).toEqual(response.spreads.map((sp, i) =>
      [sp.label, String(counts[i].faster), String(counts[i].tie), String(counts[i].slower)]));
    const table = rows("Speed of each Pokémon");
    const fastest = [...response.others].sort((a, b) => b.speeds[0] - a.speeds[0] || a.name.localeCompare(b.name))[0];
    expect(table[0]).toEqual([fastest.name, String(fastest.base_spe), String(fastest.speeds[0]),
      { faster: "outspeeds", tie: "speed tie", slower: "outsped" }[fastest.verdicts[0]]]);
  });

  it("follows the set: Choice Scarf and Speed EVs give the recorded answer", async () => {
    const { engine } = recordedEngine();
    page(async () => engine);
    fireEvent.change(await screen.findByLabelText("Regulation"), { target: { value: "gen9vgc2025regi" } });
    fireEvent.change(screen.getByLabelText("Nature"), { target: { value: "timid" } });
    fireEvent.change(screen.getByLabelText("EVs Spe"), { target: { value: "252" } });
    fireEvent.change(screen.getByLabelText("Item"), { target: { value: "choice-scarf" } });
    fireEvent.click(screen.getByRole("button", { name: "Compare Speed" }));
    const { response } = RECORDED["gen9vgc2025regi+scarf"];
    expect(await screen.findByText(`Charizard: ${response.speed} Speed at level 50`)).toBeTruthy();
    expect(screen.getByText(/^Holding Choice-Scarf\./)).toBeTruthy();
  });

  it("switches the assumed spread and filters the Pokémon", async () => {
    const { engine } = recordedEngine();
    page(async () => engine);
    fireEvent.change(await screen.findByLabelText("Regulation"), { target: { value: "gen9vgc2025regi" } });
    fireEvent.click(screen.getByRole("button", { name: "Compare Speed" }));
    await screen.findByRole("heading", { level: 2 });
    const { response } = RECORDED["gen9vgc2025regi"];
    fireEvent.change(screen.getByLabelText("Spread of the others"), { target: { value: "3" } });
    const inc = response.others.find((o) => o.name === "Incineroar")!;
    fireEvent.change(screen.getByLabelText("Find a Pokémon"), { target: { value: "incin" } });
    expect(rows("Speed of each Pokémon")).toEqual([["Incineroar", "60", String(inc.speeds[3]), "outspeeds"]]);
    fireEvent.change(screen.getByLabelText("Find a Pokémon"), { target: { value: "zzz" } });
    expect(within(screen.getByRole("region", { name: "Speed of each Pokémon" })).getByText("No Pokémon matches “zzz”.")).toBeTruthy();
  });

  it("reports a failed engine load and retries it, and a set the engine refuses", async () => {
    const load = vi.fn().mockRejectedValueOnce(new Error("network down")).mockResolvedValueOnce(recordedEngine().engine);
    page(load);
    fireEvent.click(await screen.findByRole("button", { name: "Compare Speed" }));   // the first regulation and its default set: recorded
    expect((await screen.findByRole("alert")).textContent).toContain("The Python engine could not be loaded (network down)");
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { level: 2 })).toBeTruthy();
    fireEvent.change(screen.getByLabelText("EVs Atk"), { target: { value: "4" } });   // a request nobody recorded
    expect((await screen.findByRole("alert")).textContent).toBe("The engine refused this set: not recorded");
  });

  it("reports game data that fails to load", async () => {
    page(async () => recordedEngine().engine, async () => Promise.reject(new Error("HTTP 404")));
    expect((await screen.findByRole("alert")).textContent).toContain("Could not load the game data (HTTP 404)");
  });
});
