// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { CalcResult } from "../../../calc";
import { TEAMS_KEY } from "../../../team";
import { CalcPage, type CalcEngine, type HashSource } from "./CalcPage";
import master from "./calc-master.fixture.json";
import { SAVED, SCENARIOS, type Condition, type Step } from "./calc.scenarios";
import v1 from "./v1-calc.json";
import { pickValue, valueOf } from "../../../components/ui/combobox.testing";

afterEach(cleanup);

interface V1View { request: object | null; result: CalcResult | null; note: string; main: string; detail: string; stats: string[][]; hash: string }
const V1 = v1 as unknown as Record<string, V1View>;
const { type_chart } = master;
const withoutChart = (request: object) => Object.fromEntries(Object.entries(request).filter(([k]) => k !== "type_chart"));

/** The Python engine's recorded answers; it fails on a request the v1.0 page never sent. `sent` = the requests. */
function recordedEngine() {
  const sent: unknown[] = [];
  const answers = new Map(Object.values(V1).filter((v) => v.request).map((v) => [JSON.stringify(v.request), v.result!]));
  const calculate = (request: unknown) => {
    const r = JSON.parse(JSON.stringify(request)) as { type_chart: unknown };
    expect(r.type_chart).toEqual(type_chart);
    sent.push(withoutChart(r));
    return answers.get(JSON.stringify(withoutChart(r))) ?? V1["default view"].result!;   // steps on the way to a scenario's last one
  };
  return { sent, engine: { calculate, seconds: 1.23, bytes: 0 } as CalcEngine };
}

function fakeHash(start = "") {
  let hash = start;
  const listeners = new Set<() => void>();
  const source: HashSource = { read: () => hash, clear: () => { hash = ""; },
    subscribe: (f) => { listeners.add(f); return () => listeners.delete(f); } };
  return { source, current: () => hash, go: (h: string) => act(() => { hash = h; listeners.forEach((f) => f()); }) };
}

const storage = (teams: unknown = SAVED) => () =>
  ({ getItem: (k: string) => (k === TEAMS_KEY ? JSON.stringify(teams) : null) }) as unknown as Storage;

function page({ search = "", hash = "", engine = recordedEngine().engine, load = async () => engine, fetchJson = async (): Promise<unknown> => structuredClone(master),
  store = storage() }: { search?: string; hash?: string; engine?: CalcEngine; load?: () => Promise<CalcEngine>; fetchJson?: (url: string) => Promise<unknown>;
  store?: () => Storage | null } = {}) {
  const location = fakeHash(hash);
  const query = { current: search, read: () => query.current, clear: vi.fn(() => { query.current = ""; }) };
  render(<CalcPage fetchJson={fetchJson} base="data/" loadEngine={load} storage={store} hash={location.source} query={query} />);
  return Object.assign(location, { query });
}
const ready = () => screen.findByText(/^Python engine ready/);

const CONDITION: Record<Condition, string> = {
  spread: "Spread move, 2+ targets (×0.75)", crit: "Critical hit (×1.5)", burn: "Attacker burned (physical ×0.5)", singles: "Singles battle",
  reflect: "Reflect", "light-screen": "Light-Screen", "aurora-veil": "Aurora-Veil", weather: "Weather", tera: "Attacker Tera type", hits: "Hits",
  atk: "Attacker Atk stage", spatk: "Attacker SpA stage", "def-attacker": "Attacker Def stage (Body Press)",
  def: "Defender Def stage", spdef: "Defender SpD stage", "atk-defender": "Defender Atk stage (Foul Play)",
};
const side = (s: "attacker" | "defender") => within(screen.getByRole("group", { name: s === "attacker" ? "Attacker" : "Defender" }));
function choose(el: HTMLElement, value: string) {
  pickValue(el, value);
  expect(valueOf(el)).toBe(value);
}
function perform(step: Step) {
  if ("regulation" in step) choose(screen.getByLabelText("Regulation"), step.regulation);
  else if ("condition" in step) {
    const control = screen.getByLabelText(CONDITION[step.condition]);
    if (step.value === true) fireEvent.click(control); else choose(control, step.value);
  } else if ("saved" in step) choose(side(step.saved).getByLabelText("From a saved team"), step.value);
  else if ("side" in step) choose(side(step.side).getByLabelText(step.field), step.value);
}
const plain = (el: Element | null) => (el?.textContent ?? "").replace(/\s+/g, " ").trim();
const bar = () => screen.getByRole("link", { name: /See the result/ });
const result = () => screen.getByRole("region", { name: "Result" });

describe("same requests and figures as the v1.0 calc", () => {
  for (const [name, steps] of Object.entries(SCENARIOS)) {
    it(name, async () => {
      const { sent, engine } = recordedEngine();
      const link = steps.find((s) => "hash" in s);
      const location = page({ engine, hash: link && "hash" in link ? link.hash : "" });
      await ready();
      steps.forEach(perform);
      const old = V1[name];
      if (old.request) {
        expect(sent.at(-1)).toEqual(old.request);
        const r = old.result!;
        const [, ko] = /HP\) · (.*)$/.exec(old.main)!;
        expect(plain(screen.getByTestId("ko"))).toBe(ko);
        expect(plain(screen.getByTestId("range"))).toBe(`${r.min_percent}–${r.max_percent}%`);
        expect(plain(screen.getByTestId("damage"))).toBe(old.main.replace(/ \([\d.–]+% of (.*?)\) · .*$/, " of $1"));
        expect([...screen.getByTestId("factors").children].map(plain).join(" · ")).toBe(old.detail);
        expect(within(screen.getByRole("list", { name: "16 damage rolls" })).getAllByRole("listitem").map(plain)).toEqual(r.rolls.map(String));
        // v1.0: one row per side; now one row per stat
        const rows = within(result()).getAllByRole("row").map((tr) => [...tr.children].map(plain));
        expect(rows[0].slice(1).map((_, i) => rows.map((row) => row[i + 1])))
          .toEqual(old.stats.map(([who, ...values]) => [who.replace(/^(Attacker|Defender): /, ""), ...values]));
      } else {
        expect(plain(within(result()).getByRole("alert"))).toBe(old.main);
        expect(screen.queryByTestId("ko")).toBeNull();
      }
      expect(plain(screen.getByTestId("team-note"))).toBe(old.note);
      expect(location.current()).toBe(old.hash);
    });
  }
});

describe("lean text (#214)", () => {
  it("keeps the caveat, the rules source and the data month visible", async () => {
    page();
    await ready();
    expect(screen.getByText("Calculated from game mechanics, not observed battle data. Some effects are not modelled.").closest("details, [hidden]")).toBeNull();
    const line = screen.getByTestId("rules-line");
    expect(line.closest("details, [hidden]")).toBeNull();
    expect(line.textContent).toMatch(/^Rules: Pokémon Showdown.* · items and abilities modelled: Smogon usage, Champions Reg M-A, 2026-05$/);
  });

  it.each([["Damage Calculator", "not modelled"], ["KO chances", "one use of the move"]])("the %s ⓘ opens its text and links to the method page", async (label, text) => {
    page();
    await ready();
    const tip = screen.getByRole("button", { name: `About ${label}` });
    expect(screen.queryByRole("link", { name: `Details: ${label}` })).toBeNull();
    fireEvent.click(tip);
    const link = screen.getByRole("link", { name: `Details: ${label}` });
    expect(link.getAttribute("href")).toBe("./method.html#damage-calc");
    expect(link.parentElement!.textContent).toContain(text);
  });
});

describe("CalcPage beyond v1.0", () => {
  it("names the attacker's move when another regulation replaces it", async () => {
    page();
    await ready();
    perform({ regulation: "gen9vgc2025regi" });
    perform({ side: "attacker", field: "Pokémon", value: "727" });
    perform({ side: "attacker", field: "Move", value: "282" });
    perform({ regulation: "gen9championsvgc2026regm-a" });
    expect(plain(screen.getByTestId("team-note"))).toBe("Not in Champions Reg M-A 2026: Knock-Off replaced by Facade.");
  });

  it("repeats the range and the KO estimate, or the error, in the bottom bar of small screens", async () => {
    page();
    await ready();
    expect(plain(bar())).toBe("See the result: 30–35.3% No roll does half the HP");
    perform({ side: "defender", field: "EVs HP", value: "300" });
    expect(plain(bar())).toBe("See the result: Each EV must be 0–252.");
    expect(side("defender").getByLabelText("EVs HP").getAttribute("aria-invalid")).toBe("true");
    expect(side("defender").getByLabelText("EVs Atk").hasAttribute("aria-invalid")).toBe(false);
  });

  it("loads a refused saved member again once its regulation is picked", async () => {
    page();
    await ready();
    perform({ saved: "attacker", value: "t1:0" });
    perform({ regulation: "gen9vgc2025regi" });
    expect((side("attacker").getByLabelText("From a saved team") as HTMLSelectElement).value).toBe("");
    perform({ saved: "attacker", value: "t1:0" });
    expect(valueOf(side("attacker").getByLabelText("Pokémon"))).toBe("901");
  });

  it("loads a Team builder link opened while the page is on screen", async () => {
    const location = page();
    await ready();
    const step = SCENARIOS["a Team builder link"][0] as { hash: string };
    location.go(step.hash);
    expect(valueOf(side("defender").getByLabelText("Pokémon"))).toBe("149");
    expect(location.current()).toBe("");
  });

  it("hides the saved-team picker when this browser has none, or storage is blocked", async () => {
    page({ store: () => null });
    await ready();
    expect(screen.queryByLabelText("From a saved team")).toBeNull();
  });
});

describe("loading and errors", () => {
  it("shows the form while the engine loads, then the result", async () => {
    let done!: (e: CalcEngine) => void;
    page({ load: () => new Promise((resolve) => { done = resolve; }) });
    expect(screen.getByText("Loading the game data…")).toBeTruthy();
    expect(await screen.findByLabelText("Regulation")).toBeTruthy();
    expect(screen.getByText("Loading the Python engine (about 5.6 MB on the first visit, then cached)…")).toBeTruthy();
    expect(plain(bar())).toBe("See the result: Waiting for the Python engine…");
    const live = screen.getByText("Waiting for the Python engine…", { selector: "p" }).closest("[aria-live]")!;
    await waitFor(() => expect(done).toBeTypeOf("function"));   // the engine is asked for in an effect, after the form shows
    await act(async () => done(recordedEngine().engine));
    expect(live.contains(screen.getByTestId("ko"))).toBe(true);   // the same region: the first result is announced
  });

  it("names a game-data failure and does not load the engine", async () => {
    const load = vi.fn(async () => recordedEngine().engine);
    page({ load, fetchJson: async () => { throw new Error("calc_master.json: HTTP 404"); } });
    expect(plain(await screen.findByRole("alert"))).toBe("Could not load the game data (calc_master.json: HTTP 404). Reload the page to retry.");
    expect(load).not.toHaveBeenCalled();
  });

  it("names an engine failure, keeps the form, and tries again on request", async () => {
    let tries = 0;
    page({ load: async () => { if (++tries === 1) throw new Error("network"); return recordedEngine().engine; } });
    expect(plain(await screen.findByRole("alert"))).toBe("The Python engine could not be loaded (network). Check your connection or try another browser.");
    expect(screen.getByLabelText("Regulation")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(screen.getByTestId("ko")).toBeTruthy());
  });

  it("shows why the engine refused an input", async () => {
    page({ engine: { seconds: 1, bytes: 0, calculate: () => { throw new Error("Traceback\nValueError: unknown item"); } } });
    expect(plain(await screen.findByRole("alert"))).toBe("The engine refused this input: unknown item");
  });
});

describe("calc.html?attacker= / ?defender= (#171, from the Meta Overview)", () => {
  it("opens the form with the default set on its side, in a regulation that lists it, and drops the parameters", async () => {
    const { query } = page({ search: "?defender=987&x=1" });   // Flutter Mane: not in Reg M-A, the newest regulation
    await ready();
    expect(valueOf(side("defender").getByLabelText("Pokémon"))).toBe("987");
    expect((screen.getByLabelText("Regulation") as HTMLSelectElement).value).toBe("gen9vgc2025regi");
    expect(screen.getByTestId("team-note").textContent).toContain("Flutter-Mane opened as defender with the default set.");
    expect(query.clear).toHaveBeenCalledWith(["attacker", "defender"]);
  });

  it("names a form the calculator does not have", async () => {
    page({ search: "?attacker=4242" });
    await ready();
    expect(screen.getByTestId("team-note").textContent).toBe("The link's attacker (Pokémon #4242) is not in the calculator's game data.");
  });
});

describe("swap attacker and defender (#173)", () => {
  const pokemonOf = (s: "attacker" | "defender") => valueOf(side(s).getByLabelText("Pokémon"));
  it("swaps from the keyboard, recalculates, and swaps back", async () => {
    const { sent, engine } = recordedEngine();
    page({ engine });
    await ready();
    const before = [pokemonOf("attacker"), pokemonOf("defender")];
    const button = screen.getByRole("button", { name: "⇄ Swap attacker and defender" });
    button.focus();
    expect(document.activeElement).toBe(button);
    fireEvent.click(button);
    expect([pokemonOf("attacker"), pokemonOf("defender")]).toEqual([before[1], before[0]]);
    await waitFor(() => expect(JSON.stringify(sent.at(-1))).not.toBe(JSON.stringify(sent[0])));   // a new request: the result follows
    fireEvent.click(button);
    expect([pokemonOf("attacker"), pokemonOf("defender")]).toEqual(before);
  });
});
