// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { pickValue } from "../../../components/ui/combobox.testing";
import raw from "../calc/calc-master.fixture.json";
import { formChoices, readView, writeView } from "./explorer";
import { PokemonPage } from "./PokemonPage";
import { parseCalcMaster } from "../../../calc";
import { manifestFixture } from "../../../services/manifest.fixtures";
import type { UsageRow } from "../../../data";
import { observedRows } from "./Observed";

afterEach(cleanup);
const master = parseCalcMaster(structuredClone(raw));

const REG_I = "gen9vgc2025regi";
const row = (over: Partial<UsageRow>): UsageRow => ({ species_id: 727, species: "Incineroar", poke_id: 727, form: "incineroar",
  form_basis: "listed", label: "Incineroar", n: 35534, usage_share: 0.35848, win_rate: 0.50123, win_ci_low: 0.49959,
  win_ci_high: 0.50287, win_rate_delta: 0.00105, lead_rate: 0.33503, ...over });
const USAGE = (band: string) => ({ regulation: REG_I, rating_band: band, player_battles: 99123, baseline_win_rate: 0.50018, min_n: 100,
  rows: band === "all" ? [row({}), row({ species_id: 987, species: "Flutter Mane", poke_id: 987, form: "flutter-mane", label: "Flutter-Mane",
    win_rate: 0.53, win_ci_low: 0.52, win_ci_high: 0.54, win_rate_delta: 0.02982 })]
    : [row({ n: 4100, usage_share: 0.41, win_rate: 0.47, win_ci_low: 0.455, win_ci_high: 0.485, win_rate_delta: -0.03 })] });
const MANIFEST = { ...manifestFixture([{ id: REG_I, label: "Reg I 2025", bands: ["all", "1500_plus"] }]),
  datasets: { ...manifestFixture().datasets, team_usage: ["all", "1500_plus"].map((b) => ({ regulation: REG_I, rating_band: b, path: `team_usage/${b}.json` })) } };
/** calc_master, the manifest and two team usage files of Reg I. */
const routed = async (url: string): Promise<unknown> => url.endsWith("calc_master.json") ? structuredClone(raw)
  : url.endsWith("manifest.json") ? structuredClone(MANIFEST) : USAGE(url.includes("1500_plus") ? "1500_plus" : "all");

function page(search = "", fetchJson = routed) {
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

  it("opens on the newest regulation seen in replays, a newer one only when asked (#232)", () => {
    const rulesOnly = { ...master.regulations[0], id: "gen9championsvgc2027regm-e", forms: [] };
    const withNew = { ...master, regulations: [rulesOnly, ...master.regulations] };
    expect(readView("?form=987", withNew).regulation.id).toBe(master.regulations[0].id);
    expect(readView(`?form=987&reg=${rulesOnly.id}`, withNew).regulation.id).toBe(rulesOnly.id);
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
    page("", async () => Promise.reject(new Error("HTTP 404")));
    expect(screen.getByText("Loading the game data…")).toBeTruthy();
    expect((await screen.findByRole("alert")).textContent).toContain("Could not load the game data (HTTP 404)");
    cleanup();
    page();
    expect(await screen.findByText("Type a Pokémon's name above to see its profile.")).toBeTruthy();
  });

  it("opens straight from a link to one form: typing, base stats, abilities, moves of the regulation's game, links", async () => {
    page("?form=727&reg=gen9vgc2025regi");
    expect(await screen.findByRole("heading", { level: 2, name: "Incineroar" })).toBeTruthy();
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

describe("observed block (#176)", () => {
  it("keeps the form's own row apart from the other rows of its species", () => {
    const rows = [row({}), row({ poke_id: null, form: null, form_basis: "unobserved", label: "Incineroar (form unknown)" }),
      row({ species_id: 898, poke_id: 10194, label: "Calyrex-Shadow" })];
    expect(observedRows(rows, 727, 727)).toEqual({ own: rows[0], others: [rows[1]] });
    expect(observedRows(rows, 10193, 898)).toEqual({ own: undefined, others: [rows[2]] });
    expect(observedRows(rows, 10193, null).others).toEqual([]);
  });

  it("shows the form's figures as the Meta Overview does, with population, band, n and the baseline", async () => {
    page(`?form=727&reg=${REG_I}`);
    const block = within(await screen.findByRole("region", { name: "Observed in battles" }));
    expect(await block.findByText("35,534 player-battles (teams) brought Incineroar")).toBeTruthy();
    expect(block.getByText("Completed Reg I 2025 battles, rating band “All players”: 99,123 player-battles")).toBeTruthy();
    expect(block.getByText(/^50\.0% win rate \(every team of the band\)/)).toBeTruthy();
    expect(block.getByText("35.8% of the band's player-battles")).toBeTruthy();
    expect(block.getByText("50.1% (95% CI 50.0%–50.3%); +0.1 pp vs the band baseline, not distinguishable from the baseline (95% interval includes it)")).toBeTruthy();
    expect(block.getByRole("link", { name: /Teammates, matchups/ }).getAttribute("href")).toBe(`./?reg=${REG_I}&band=all&sp=727#detail`);
  });

  it("reads one band at a time and writes it to the URL", async () => {
    const { navigate, rerender } = page(`?form=727&reg=${REG_I}`);
    const band = await screen.findByLabelText("Rating band");
    fireEvent.change(band, { target: { value: "1500_plus" } });
    expect(navigate).toHaveBeenCalledWith(`?form=727&reg=${REG_I}&band=1500_plus`);
    rerender(`?form=727&reg=${REG_I}&band=1500_plus`);
    expect(await screen.findByText(/^47\.0% \(95% CI 45\.5%–48\.5%\); −3\.0 pp vs the band baseline, below the baseline/)).toBeTruthy();
    expect(screen.getByText("4,100 player-battles (teams) brought Incineroar")).toBeTruthy();
  });

  it("names the n threshold when the form has no row, and says when the regulation has no battle data", async () => {
    page(`?form=6&reg=${REG_I}`);
    expect(await screen.findByText(/forms brought by fewer than 100 teams \(n < 100\) are hidden/)).toBeTruthy();
    cleanup();
    page("?form=727&reg=gen9championsvgc2026regm-a");
    expect(await screen.findByText("No battle data for Champions Reg M-A 2026.")).toBeTruthy();
  });

  it("reports a team usage file that fails to load", async () => {
    page(`?form=727&reg=${REG_I}`, async (url) => url.includes("team_usage") ? Promise.reject(new Error("HTTP 500")) : routed(url));
    expect(await screen.findByText("Could not load the team usage (HTTP 500).")).toBeTruthy();
  });
});
