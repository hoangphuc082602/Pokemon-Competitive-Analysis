// @vitest-environment jsdom
// The real team.html with its entry (#170): an old share link opens the same team and leaves the address bar.
import { act, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import teamHtml from "../../../../team.html?raw";
import { manifestFixture } from "../../../services/manifest.fixtures";
import { decodeTeam } from "../../../team";
import master from "../calc/calc-master.fixture.json";
import v1 from "./v1-team.json";
import { valueOf } from "../../../components/ui/combobox.testing";

vi.mock("../../../engine", () => ({ pythonErrorMessage: String, loadEngine: () => Promise.reject(new Error("not in this test")) }));

const urls: string[] = [];
beforeEach(() => { vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true); urls.length = 0; });
afterEach(() => { vi.unstubAllGlobals(); window.history.replaceState(null, "", "/"); });

async function open(url: string) {
  vi.resetModules();
  document.body.innerHTML = new DOMParser().parseFromString(teamHtml, "text/html").body.innerHTML;
  window.history.replaceState(null, "", url);
  vi.stubGlobal("fetch", async (u: string) => {
    urls.push(u);
    const body = u.endsWith("calc_master.json") ? master : u.endsWith("manifest.json") ? manifestFixture() : null;
    return body ? { ok: true, status: 200, json: async () => structuredClone(body) } : { ok: false, status: 404, json: async () => null };
  });
  await act(async () => { await import("./main"); });
  await screen.findByRole("region", { name: "Team" });
}

it("opens a v1.0 share link as the same team and drops it from the address bar", async () => {
  await open(`/team.html?x=1#team=${v1.shared.link}`);
  const team = decodeTeam(v1.shared.link);
  const forms = screen.getAllByRole("group", { name: /^Pokémon \d$/ }).map((g) => valueOf(within(g).getByLabelText("Pokémon")));
  expect(forms).toEqual(team.members.map((m) => String(m.poke_id)));
  expect((screen.getByLabelText("Team name") as HTMLInputElement).value).toBe(team.name);
  expect(window.location.pathname + window.location.search + window.location.hash).toBe("/team.html?x=1");
  expect(document.querySelector("#app-header nav")).toBeTruthy();
  expect(document.querySelector("#app-footer")!.textContent).toContain("Game data from PokéAPI");
  expect(urls.filter((u) => u.endsWith("calc_master.json"))).toHaveLength(1);
});
