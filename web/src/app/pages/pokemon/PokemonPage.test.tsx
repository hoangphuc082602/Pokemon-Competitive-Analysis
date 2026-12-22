// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { pickValue } from "../../../components/ui/combobox.testing";
import raw from "../calc/calc-master.fixture.json";
import { formChoices, readView, writeView } from "./explorer";
import { PokemonPage } from "./PokemonPage";
import { parseCalcMaster } from "../../../calc";

afterEach(cleanup);
const master = parseCalcMaster(structuredClone(raw));

function page(search = "", fetchJson = async (): Promise<unknown> => structuredClone(raw)) {
  const navigate = vi.fn();
  const view = render(<PokemonPage fetchJson={fetchJson} base="data/" search={search} navigate={navigate} />);
  return { navigate, rerender: (s: string) => view.rerender(<PokemonPage fetchJson={fetchJson} base="data/" search={s} navigate={navigate} />) };
}
const rows = (name: string) => [...within(screen.getByRole("region", { name })).getByRole("table").querySelectorAll("tbody tr")]
  .map((tr) => [...tr.children].map((c) => c.textContent));

describe("explorer view in the URL (#175)", () => {
  it("reads and writes form, regulation and band", () => {
    expect(writeView(987, "gen9vgc2025regi")).toBe("?form=987&reg=gen9vgc2025regi");
    expect(writeView(987, "gen9vgc2025regi", "1500_plus")).toBe("?form=987&reg=gen9vgc2025regi&band=1500_plus");
    const v = readView("?form=987&reg=gen9vgc2025regi&band=1500_plus", master);
    expect([typeof v.form === "object" && v.form?.form, v.regulation.id, v.band]).toEqual(["flutter-mane", "gen9vgc2025regi", "1500_plus"]);
    expect(readView("?form=4242", master).form).toBe("unknown");
    expect(readView("?form=x", master).form).toBe("unknown");
    expect(readView("", master)).toMatchObject({ form: null, band: "all", regulation: { id: master.regulations[0].id } });
  });

  it("lists every form by name, a Mega named apart from its base form", () => {
    const labels = formChoices(master).map((c) => c.label);
    expect(labels).toContain("Charizard");
    expect(labels).toContain("Charizard-Mega-X (Mega, battle only)");
    expect(labels).toHaveLength(master.forms.length);
  });
});

describe("Pokémon explorer page (#175)", () => {
  it("shows the loading and error states, then asks for a Pokémon", async () => {
    page("", () => Promise.reject(new Error("HTTP 404")));
    expect(screen.getByText("Loading the game data…")).toBeTruthy();
    expect((await screen.findByRole("alert")).textContent).toContain("Could not load the game data (HTTP 404)");
    cleanup();
    page();
    expect(await screen.findByText("Type a Pokémon's name above to see its profile.")).toBeTruthy();
  });

  it("opens straight from a link to one form: typing, base stats, abilities, moves of the regulation's game, links", async () => {
    page("?form=727&reg=gen9vgc2025regi");
    expect((await screen.findByRole("heading", { level: 2 })).textContent).toBe("Incineroar");
    expect(screen.getByText("Game mechanics from PokéAPI, not observed battle data.")).toBeTruthy();
    expect(screen.getAllByTestId("type-badge").map((b) => b.textContent)).toEqual(["Fire", "Dark"]);
    const stats = rows("Base stats");
    expect(stats.at(-1)![0]).toBe("Total");
    expect(Number(stats.at(-1)![1])).toBe(stats.slice(0, 6).reduce((t, r) => t + Number(r[1]), 0));
    expect(screen.getByText("Blaze")).toBeTruthy();
    expect(screen.getByText(/^Learnset of Scarlet \/ Violet \(Reg I 2025\)\. Damaging moves only/)).toBeTruthy();
    expect(rows("Damaging moves").map((r) => r[0])).toContain("Knock-Off");
    const links = within(screen.getByRole("navigation", { name: "Incineroar in the other tools" })).getAllByRole("link");
    expect(links.map((a) => a.getAttribute("href"))).toEqual(["./calc.html?attacker=727", "./calc.html?defender=727", "./team.html?add=727"]);
  });

  it("lists the other game's moves for another regulation, and names a form it does not list", async () => {
    const { rerender } = page("?form=727&reg=gen9championsvgc2026regm-a");
    expect(await screen.findByText(/^Learnset of Champions/)).toBeTruthy();
    expect(rows("Damaging moves").map((r) => r[0])).not.toContain("Knock-Off");
    rerender("?form=987&reg=gen9championsvgc2026regm-a");
    expect(await screen.findByText("Flutter-Mane is not allowed in Champions Reg M-A 2026.")).toBeTruthy();
  });

  it("gives a Mega form no team link, and says why", async () => {
    page("?form=10034");
    expect(await screen.findByText("A team holds the base form and its Mega Stone: no team link.")).toBeTruthy();
    expect(screen.getByText(/A Mega form: it exists only in battle/)).toBeTruthy();
  });

  it("names an unknown form, and a pick writes the view", async () => {
    const { navigate } = page("?form=4242&reg=gen9vgc2025regi&band=1500_plus");
    expect((await screen.findByRole("alert")).textContent).toBe("No form “4242” in the game data: the link may be old or mistyped. Search for the Pokémon above.");
    pickValue(screen.getByRole("combobox", { name: "Pokémon" }), "987");
    expect(navigate).toHaveBeenCalledWith("?form=987&reg=gen9vgc2025regi&band=1500_plus");
  });
});
