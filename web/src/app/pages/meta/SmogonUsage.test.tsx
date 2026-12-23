// @vitest-environment jsdom
// Smogon usage section of the Meta page (#204): a separate population with its own regulation. Seam: the page on a fake fetcher.
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { MetaOverviewPage } from "./MetaOverviewPage";
import { BASE, fixtureFetcher, SMOGON_MANIFEST, smogonUrl } from "./meta.fixtures";

afterEach(cleanup);

const LATEST = smogonUrl("s1", "2026-11");
const page = (opts: Parameters<typeof fixtureFetcher>[0] = {}) => {
  const fetcher = fixtureFetcher({ manifest: SMOGON_MANIFEST, ...opts });
  render(<MetaOverviewPage fetchJson={fetcher.fetchJson} base={BASE} search="" replaceUrl={() => {}} />);
  return fetcher;
};
const section = async () => within(await screen.findByRole("region", { name: "Smogon usage" }));
const rows = async () => within(await (await section()).findByRole("region", { name: "Smogon usage table" }))
  .getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell").map((c) => c.textContent));

describe("Smogon usage section", () => {
  it("shows the latest month of the newest regulation: top 3 items and top 4 moves with their share", async () => {
    const { calls } = page();
    const shown = await rows();
    expect(shown).toHaveLength(15);
    expect(shown[0]).toEqual(["1", "Sneasler", "34.5%", "693,541", "White-Herb 42.5%, No item 20.0%, leek 10.0%",
      "Close-Combat 99.6%, U-Turn 50.0%, Protect 40.0%, Fake-Out 30.0%"]);
    expect(calls.filter((u) => u.includes("smogon_usage"))).toEqual([LATEST]);   // no other month, never combined
  });

  it("names its source, cutoff, month and n in one line", async () => {
    page();
    await rows();
    expect((await section()).getByTestId("smogon-source").textContent)
      .toContain("Smogon usage ≥1500 · 2026-11 · n=1,063,949 battles (all ratings)");
  });

  it("pages on; another regulation starts at its first page", async () => {
    page();
    await rows();
    const s = await section();
    fireEvent.click(s.getByRole("button", { name: "Next page" }));
    expect((await rows()).map((r) => r[0])).toEqual(["16", "17", "18", "19", "20"]);
    fireEvent.change(s.getByRole("combobox", { name: "Smogon regulation" }), { target: { value: "s2" } });
    await waitFor(async () => expect((await rows()).map((r) => r.slice(0, 2))).toEqual([["1", "Other Reg Mon"]]));
    expect(s.getByTestId("smogon-source").textContent).toContain("2026-09");
  });

  it("says so while loading", async () => {
    const { release } = page({ hold: [LATEST] });
    expect((await (await section()).findByRole("status")).textContent).toBe("Loading…");
    await waitFor(() => { release(LATEST); expect(screen.getByRole("region", { name: "Smogon usage table" })).toBeTruthy(); });
  });

  it("a failed file is an error of this section only", async () => {
    page({ fail: [LATEST] });
    expect((await (await section()).findByRole("alert")).textContent).toMatch(/^Could not load Smogon usage: .*HTTP 500/);
    expect(await screen.findByRole("region", { name: "Team usage table" })).toBeTruthy();
  });

  it("shows the latest month that has a Pokémon: a format can fade out in a month with none (Reg G 2024, 2026-11)", async () => {
    const faded = { regulation: "s1", label: "Smogon Reg", month: "2026-12", path: "smogon_usage/s1__2026-12.json", rows: 0, bytes: 1 };
    const only = { ...faded, regulation: "s3", label: "Never Played Reg", path: "smogon_usage/s3__2026-12.json" };
    const { datasets } = SMOGON_MANIFEST;
    page({ manifest: { ...SMOGON_MANIFEST, datasets: { ...datasets, smogon_usage: [...datasets.smogon_usage, faded, only] } } });
    await rows();
    const s = await section();
    expect(s.getByTestId("smogon-source").textContent).toContain("2026-11");
    expect(s.queryByRole("option", { name: "Never Played Reg" })).toBeNull();
  });

  it("without any exported month it is empty and has no regulation to pick", async () => {
    page({ manifest: { ...SMOGON_MANIFEST, datasets: { ...SMOGON_MANIFEST.datasets, smogon_usage: [] } } });
    const s = await section();
    expect((await s.findByRole("status")).textContent).toBe("No Smogon usage has been exported yet.");
    expect(s.queryByRole("combobox")).toBeNull();
  });
});
