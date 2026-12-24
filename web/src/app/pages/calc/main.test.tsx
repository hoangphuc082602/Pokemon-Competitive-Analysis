// @vitest-environment jsdom
// The real calc.html with its entry (#163): what a Team builder link opens, and the address bar after it.
import { act, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import calcHtml from "../../../../calc.html?raw";
import { SCENARIOS } from "./calc.scenarios";
import master from "./calc-master.fixture.json";
import v1 from "./v1-calc.json";
import { valueOf } from "../../../components/ui/combobox.testing";

vi.mock("../../../engine", () => ({ pythonErrorMessage: String,
  loadEngine: async () => ({ seconds: 1, bytes: 0, calculate: () => v1["a Team builder link"].result }) }));

const urls: string[] = [];
beforeEach(() => { vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true); urls.length = 0; });
afterEach(() => { vi.unstubAllGlobals(); window.history.replaceState(null, "", "/"); });

const LINK = (SCENARIOS["a Team builder link"][0] as { hash: string }).hash;

async function open(url: string) {
  vi.resetModules();
  document.body.innerHTML = new DOMParser().parseFromString(calcHtml, "text/html").body.innerHTML;
  window.history.replaceState(null, "", url);
  vi.stubGlobal("fetch", async (u: string) => { urls.push(u); return { ok: true, status: 200, json: async () => structuredClone(master) }; });
  await act(async () => { await import("./main"); });
  await screen.findByText(/^Python engine ready/);
}
const pokemon = (side: string) => valueOf(within(screen.getByRole("group", { name: side })).getByLabelText("Pokémon"));

it("opens a Team builder link on its side and drops it from the address bar, on arrival and while on screen", async () => {
  await open(`/calc.html?x=1${LINK}`);
  expect([pokemon("Attacker"), pokemon("Defender")]).toEqual(["6", "149"]);
  expect(screen.getByTestId("team-note").textContent).toContain("Team member loaded as defender.");
  expect(window.location.pathname + window.location.search + window.location.hash).toBe("/calc.html?x=1");
  expect(document.querySelector("#app-header nav")).toBeTruthy();
  expect(document.querySelector("#app-footer")!.textContent).toContain("Pyodide (MPL-2.0)");
  expect(urls.filter((u) => u.endsWith("calc_master.json"))).toHaveLength(1);
  expect(urls.filter((u) => u.endsWith("manifest.json"))).toHaveLength(1);   // for the Smogon usage of the lists (#209)

  await act(async () => {
    window.location.hash = LINK.replace("#defender", "#attacker");
    await new Promise((r) => window.addEventListener("hashchange", r, { once: true }));
  });
  expect(pokemon("Attacker")).toBe("149");
  expect(window.location.hash).toBe("");
});
