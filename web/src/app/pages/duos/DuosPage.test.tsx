// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it } from "vitest";
import { DuosPage } from "./DuosPage";
import { BASE, fixtureFetcher, INDEX, REG_F } from "./duos.fixtures";
import v1Notes from "./v1-duo-notes.txt?raw";

afterEach(cleanup);

/** The page under a fake location: `navigate` pushes onto `entries`; `back` / `forward` move through them. */
const urlPage = (search = "", fetcher = fixtureFetcher()) => {
  const entries = [search];
  let at = 0;
  let show!: (s: string) => void;
  function Host() {
    const [s, set] = useState(search);
    show = set;
    return <DuosPage fetchJson={fetcher.fetchJson} base={BASE} search={s}
      navigate={(next) => { entries.splice(at + 1, Infinity, next); at += 1; set(next); }} />;
  }
  render(<Host />);
  const move = (by: number) => act(() => { at += by; show(entries[at]); });
  return { ...fetcher, entries, back: () => move(-1), forward: () => move(1) };
};
const page = (fetcher = fixtureFetcher()) => urlPage("", fetcher);
const regValue = () => (screen.getByLabelText("Regulation") as HTMLSelectElement).value;
const bandValue = () => (screen.getByLabelText("Rating band") as HTMLSelectElement).value;
const duoSummaries = async () => (await screen.findAllByRole("group")).map((d) => d.querySelector("summary")!.textContent);

describe("DuosPage default view", () => {
  it("opens on the Insights regulation and band all: duos in order with player-battles and the best counter", async () => {
    page();
    expect(await duoSummaries()).toEqual([
      "1. Incineroar + Rillaboom · 12,345 player-battles · top: Urshifu",
      "2. Flutter Mane + Chi-Yu · 900 player-battles",
    ]);
    expect((screen.getByLabelText("Regulation") as HTMLSelectElement).value).toBe("gen9vgc2026regf");
    expect((screen.getByLabelText("Rating band") as HTMLSelectElement).value).toBe("all");
    expect(within(screen.getByLabelText("Regulation")).getAllByRole("option").map((o) => o.textContent))
      .toEqual(["Reg F 2026", "Reg One"]);   // index order, labels from the manifest
    expect(within(screen.getByLabelText("Rating band")).getAllByRole("option").map((o) => o.textContent))
      .toEqual(["All players", "1500+"]);
    expect(screen.queryByTestId("url-notice")).toBeNull();   // no parameters: nothing ignored
  });

  it("falls back to the first regulation of the index when the Insights regulation has no duo files", async () => {
    const index = { ...INDEX, files: INDEX.files.filter((f) => f.regulation !== REG_F) };
    page(fixtureFetcher({ index }));
    expect(await duoSummaries()).toEqual(["1. Tornadus + Landorus · 777 player-battles · top: Raging Bolt"]);
    expect((screen.getByLabelText("Regulation") as HTMLSelectElement).value).toBe("r1");
    expect((screen.getByLabelText("Rating band") as HTMLSelectElement).value).toBe("all");
  });
});

describe("DuosPage counters table", () => {
  const rows = (duo: number) => within(screen.getAllByRole("group")[duo]).getAllByRole("row")
    .map((r) => [...r.querySelectorAll("th, td")].map((c) => c.textContent));

  it("opens a duo to its top counters: band candidates only, win rate, log5, gap, n, source band, type-only fill", async () => {
    page();
    await duoSummaries();
    expect(rows(0)).toEqual([
      ["#", "Counter", "Win rate", "Expected (log5)", "vs expected", "n", "From band"],
      ["1", "Urshifu", "56.3%", "50.0%", "+6.3 pp", "1,234", "this band"],
      ["2", "Amoonguss", "40.0%", "45.0%", "−5.0 pp", "150", "1400+ (1400–1499 and 1500+ pooled)"],
      ["3", "Glimmora", "no Showdown data against this duo (n < 100 in every band read); ranked by type matchup only, base " +
        "typing (+0.50 with its base typing; −0.25 Terastallized into its species' most used Tera type (n = 2,000 Tera " +
        "events, all players), Grass; a heuristic)"],
    ]);
    expect(rows(1)[1]).toEqual(["1", "Kingambit", "no Showdown data against this duo (n < 100 in every band read); ranked " +
      "by type matchup only, base typing (form not in the game data; a heuristic)"]);
  });

  it("names the fallback band of a counter that comes from all players on a band view", async () => {
    page();
    await duoSummaries();
    fireEvent.change(screen.getByLabelText("Rating band"), { target: { value: "1500_plus" } });
    expect(await duoSummaries()).toEqual(["1. Calyrex-Shadow + Farigiraf · 400 player-battles · top: Ursaluna"]);
    expect(rows(0)[1]).toEqual(["1", "Ursaluna", "56.3%", "50.0%", "+6.3 pp", "1,234", "All players"]);
  });

  it("puts each counters table in a focusable box that scrolls horizontally", async () => {
    page();
    await duoSummaries();
    const box = screen.getByRole("region", { name: "Top counters of Incineroar + Rillaboom" });
    expect([box.tabIndex, box.className.includes("overflow-x-auto")]).toEqual([0, true]);
  });
});

describe("DuosPage pickers", () => {
  it("changing the regulation resets the band to all and loads that file", async () => {
    const f = page();
    await duoSummaries();
    fireEvent.change(screen.getByLabelText("Rating band"), { target: { value: "1500_plus" } });
    await screen.findByText(/Calyrex-Shadow/);
    fireEvent.change(screen.getByLabelText("Regulation"), { target: { value: "r1" } });
    expect(await duoSummaries()).toEqual(["1. Tornadus + Landorus · 777 player-battles · top: Raging Bolt"]);
    expect((screen.getByLabelText("Rating band") as HTMLSelectElement).value).toBe("all");
    expect(within(screen.getByLabelText("Rating band")).getAllByRole("option").map((o) => o.textContent))
      .toEqual(["All players", "1200–1399"]);
    expect(f.calls.at(-1)).toBe(`${BASE}duo_counters/r1__all.json`);
  });

  it("changing the band loads that band's file", async () => {
    const f = page();
    await duoSummaries();
    fireEvent.change(screen.getByLabelText("Rating band"), { target: { value: "1500_plus" } });
    expect(await duoSummaries()).toEqual(["1. Calyrex-Shadow + Farigiraf · 400 player-battles · top: Ursaluna"]);
    expect(f.calls.at(-1)).toBe(`${BASE}duo_counters/${REG_F}__1500_plus.json`);
  });
});

describe("DuosPage URL (reg, band)", () => {
  it("opens the view named by reg and band", async () => {
    urlPage("?reg=r1&band=1200_1399");
    expect(await duoSummaries()).toEqual(["1. Tornadus + Ogerpon · 300 player-battles · top: Pelipper"]);
    expect([regValue(), bandValue()]).toEqual(["r1", "1200_1399"]);
  });

  it("opens band all when the link names only the regulation", async () => {
    urlPage("?reg=r1");
    expect(await duoSummaries()).toEqual(["1. Tornadus + Landorus · 777 player-battles · top: Raging Bolt"]);
    expect([regValue(), bandValue()]).toEqual(["r1", "all"]);
    expect(screen.queryByTestId("url-notice")).toBeNull();
  });

  it("writes each pick into the URL: a regulation pick resets band to all", async () => {
    const u = urlPage();
    await duoSummaries();
    fireEvent.change(screen.getByLabelText("Rating band"), { target: { value: "1500_plus" } });
    await screen.findAllByText(/Calyrex-Shadow/);
    fireEvent.change(screen.getByLabelText("Regulation"), { target: { value: "r1" } });
    await screen.findAllByText(/Raging Bolt/);
    expect(u.entries).toEqual(["", `?reg=${REG_F}&band=1500_plus`, "?reg=r1&band=all"]);
  });

  it("Back and Forward restore the previous and next view", async () => {
    const u = urlPage("?reg=r1&band=1200_1399");
    await screen.findAllByText(/Pelipper/);
    fireEvent.change(screen.getByLabelText("Regulation"), { target: { value: REG_F } });
    await screen.findAllByText(/Incineroar/);
    u.back();
    expect(await duoSummaries()).toEqual(["1. Tornadus + Ogerpon · 300 player-battles · top: Pelipper"]);
    expect([regValue(), bandValue()]).toEqual(["r1", "1200_1399"]);
    u.forward();
    expect(await duoSummaries()).toHaveLength(2);
    expect([regValue(), bandValue()]).toEqual([REG_F, "all"]);
  });

  it("opens the default view with a notice when the link names an unknown regulation", async () => {
    urlPage("?reg=gen1ou&band=all");
    expect(await duoSummaries()).toHaveLength(2);
    expect([regValue(), bandValue()]).toEqual([REG_F, "all"]);
    expect(screen.getByTestId("url-notice").textContent)
      .toBe("This link names a regulation the data does not have (gen1ou): showing the default view.");
  });

  it("keeps the regulation and opens band all with a notice when the link names an unknown band", async () => {
    urlPage("?reg=r1&band=1500_plus");   // as the Meta Overview's readFilters: only the band is reset
    expect(await duoSummaries()).toEqual(["1. Tornadus + Landorus · 777 player-battles · top: Raging Bolt"]);
    expect([regValue(), bandValue()]).toEqual(["r1", "all"]);
    expect(screen.getByTestId("url-notice").textContent)
      .toBe("This link names a rating band the data does not have for r1 (1500_plus): showing all players.");
  });

  it("reads a band without reg on the default regulation, with a notice when that regulation lacks it", async () => {
    urlPage("?band=1500_plus");
    expect(await duoSummaries()).toEqual(["1. Calyrex-Shadow + Farigiraf · 400 player-battles · top: Ursaluna"]);
    cleanup();
    urlPage("?band=1200_1399");
    expect(await duoSummaries()).toHaveLength(2);
    expect([regValue(), bandValue()]).toEqual([REG_F, "all"]);
    expect(screen.getByTestId("url-notice").textContent)
      .toBe(`This link names a rating band the data does not have for ${REG_F} (1200_1399): showing all players.`);
  });

  it("drops the notice once a view is picked", async () => {
    urlPage("?reg=gen1ou");
    await duoSummaries();
    fireEvent.change(screen.getByLabelText("Regulation"), { target: { value: "r1" } });
    await screen.findAllByText(/Raging Bolt/);
    expect(screen.queryByTestId("url-notice")).toBeNull();
  });
});

describe("DuosPage states", () => {
  it("shows Loading… while the data loads", async () => {
    page(fixtureFetcher({ hold: [`${BASE}duo_counters/${REG_F}__all.json`] }));
    expect(screen.getByRole("status").textContent).toBe("Loading…");
    await screen.findByLabelText("Regulation");    // pickers are up, the file is still on its way
    expect(screen.getByRole("status").textContent).toBe("Loading…");
  });

  it("reports a file that cannot be loaded and keeps the pickers usable", async () => {
    page(fixtureFetcher({ fail: [`${BASE}duo_counters/${REG_F}__1500_plus.json`] }));
    await duoSummaries();
    fireEvent.change(screen.getByLabelText("Rating band"), { target: { value: "1500_plus" } });
    expect((await screen.findByRole("alert")).textContent).toMatch(/^Could not load the duo counters: .*1500_plus\.json: HTTP 404$/);
    expect(screen.queryAllByRole("group")).toHaveLength(0);
    fireEvent.change(screen.getByLabelText("Regulation"), { target: { value: "r1" } });
    expect(await duoSummaries()).toEqual(["1. Tornadus + Landorus · 777 player-battles · top: Raging Bolt"]);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("keeps the pickers when only the manifest fails: regulations are then named by their id", async () => {
    page(fixtureFetcher({ fail: [`${BASE}manifest.json`] }));
    expect(await duoSummaries()).toHaveLength(2);
    expect(within(screen.getByLabelText("Regulation")).getAllByRole("option").map((o) => o.textContent))
      .toEqual([REG_F, "r1"]);
  });

  it("reports an index that cannot be loaded", async () => {
    page(fixtureFetcher({ fail: [`${BASE}duo_counters/index.json`] }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/^Could not load the duo counters: .*index\.json: HTTP 404$/);
  });

  it("says so when no duo counter file is published", async () => {
    page(fixtureFetcher({ index: { ...INDEX, files: [] } }));
    await screen.findByText("No duo counter files are published in this data snapshot.");
    expect(screen.queryByLabelText("Regulation")).toBeNull();
  });

  it("reads only the manifest, the duo index and the file shown", async () => {
    const f = page();
    await duoSummaries();
    expect([...f.calls].sort()).toEqual([`${BASE}duo_counters/${REG_F}__all.json`, `${BASE}duo_counters/index.json`,
      `${BASE}manifest.json`]);
  });
});

describe("DuosPage notes keep the v1.0 text (Insights section 5)", () => {
  it("population, band note, n, baseline, how to read, calculation and caution, word for word", async () => {
    page();
    await duoSummaries();
    const squash = (s: string | null) => (s ?? "").replace(/\s+/g, " ").trim();
    const dd = (term: string) => [...document.querySelectorAll("dt")].find((d) => d.textContent === term)!.nextElementSibling!;
    const band = dd("Rating band");
    const got = [
      squash(dd("Population").textContent),
      squash(band.textContent!.replace(band.querySelector("label")!.textContent!, "")),
      squash(dd("n").textContent), squash(dd("Baseline").textContent),
      ...[...screen.getByTestId("duo-notes").querySelectorAll("p")].map((p) => squash(p.textContent)),
    ];
    expect(got).toEqual(v1Notes.trim().split(/\r?\n/));
  });
});
