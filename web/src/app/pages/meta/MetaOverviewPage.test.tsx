// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MetaOverviewPage } from "./MetaOverviewPage";
import { BASE, fixtureFetcher, MANIFEST, usageUrl } from "./meta.fixtures";
import { readUsage, v1Usage } from "./meta.parity";

afterEach(cleanup);

/** The page on a fake location; `urls` records every address-bar write, in order. */
const page = (search = "", fetcher = fixtureFetcher(), hash = "") => {
  const urls: string[] = [];
  const { container } = render(<MetaOverviewPage fetchJson={fetcher.fetchJson} base={BASE} search={search} hash={hash}
    replaceUrl={(u) => urls.push(u)} />);
  return { ...fetcher, urls, container };
};
const table = () => screen.findByRole("table");
const usageView = (container: HTMLElement) =>
  readUsage(container, { table: "table", context: "[data-testid=usage-context]", notice: "[data-testid=unrated-note]" });

describe("same usage section as the v1.0 page", () => {
  for (const search of ["", "?reg=r1&band=all&p=2", "?reg=r1&band=all&p=99&sp=3", "?reg=r1&band=1200_1399", "?reg=r1&band=1500_plus",
    "?reg=r2&band=all&q=filler&p=1", "?q=urshifu", "?q=zzz", "?reg=nope&band=nope&p=-1&sp=x"]) {
    it(`"${search}": cells, tooltips, marking, context, notice, pager and URL`, async () => {
      const v1 = await v1Usage(search, fixtureFetcher().fetchJson);
      const { container, urls } = page(search);
      await table();
      expect(usageView(container)).toEqual(v1.view);
      await waitFor(() => expect(urls.at(-1)).toBe(v1.url));
    });
  }
});

const select = (name: string) => screen.getByLabelText<HTMLSelectElement>(name);
const pickOption = (name: string, value: string) => fireEvent.change(select(name), { target: { value } });
const typeQuery = (value: string) => fireEvent.change(screen.getByRole("searchbox", { name: "Search" }), { target: { value } });
const names = () => screen.getAllByRole("link").map((a) => a.textContent);
const pager = () => within(screen.getByRole("navigation", { name: "Team usage pages" }));
const currentPage = () => pager().getAllByRole("button").find((b) => b.getAttribute("aria-current") === "page")?.textContent;
const context = () => screen.getByTestId("usage-context").textContent;

describe("figures of a row", () => {
  it("shows the form, its types, BST with the six stats on hover, n, rates, CI, gap to the band and lead rate", async () => {
    page();
    const cells = within((await screen.findByRole("link", { name: "Urshifu (seen in battle)" })).closest("tr")!).getAllByRole("cell");
    expect(cells.map((c) => c.textContent)).toEqual(
      ["1", "Urshifu (seen in battle)", "FightingWater", "550", "54,321", "40.0%", "53.0%", "52.0%–54.0%", "+2.9 pp", "25.0%"]);
    expect(cells[3].title).toBe("HP 100 · Atk 130 · Def 100 · SpA 63 · SpD 60 · Spe 97");
  });

  it("marks vs band only when the 95% CI excludes the band baseline (50.1%), not by the sign of the gap", async () => {
    page();
    await table();
    const mark = (text: string) => screen.getAllByText(text)[0].getAttribute("data-vs-band");
    expect([mark("+2.9 pp"), mark("−5.1 pp"), mark("+1.0 pp")]).toEqual(["up", "down", null]);   // +1.0: the CI starts at 50.1%
  });
});

describe("filters and URL", () => {
  it("a rating band change goes back to page 1, drops p and shows that band's rows", async () => {
    const { urls } = page("?reg=r1&band=all&q=filler&p=2");
    await table();
    expect(currentPage()).toBe("2");
    pickOption("Rating band", "1200_1399");
    await waitFor(() => expect(context()).toContain("1200–1399"));
    expect(currentPage()).toBe("1");
    expect(urls.at(-1)).toBe("?reg=r1&band=1200_1399&q=filler");
  });

  it("a regulation change goes back to page 1", async () => {
    const { urls } = page("?reg=r1&band=all&p=2");
    await table();
    pickOption("Regulation", "r2");   // 16 forms: it has a page 2 of its own
    await screen.findByText("Reg Two Mon");
    expect(currentPage()).toBe("1");
    expect(urls.at(-1)).toBe("?reg=r2&band=all");
  });

  it("a regulation change keeps the band when the new regulation has it, and the species", async () => {
    const { urls } = page("?reg=r1&band=1200_1399&sp=3");
    await table();
    pickOption("Regulation", "r2");
    await screen.findByText("Reg Two Low Mon");
    expect(urls.at(-1)).toBe("?reg=r2&band=1200_1399&sp=3");
  });

  it("a regulation change falls back to all players when the new regulation lacks the band", async () => {
    const { urls } = page("?reg=r1&band=1500_plus");
    await table();
    pickOption("Regulation", "r2");
    await screen.findByText("Reg Two Mon");
    expect(select("Rating band").value).toBe("all");
    expect(urls.at(-1)).toBe("?reg=r2&band=all");
  });

  it("search filters the rows, keeps their rank in the band, goes back to page 1 and writes q", async () => {
    const { urls } = page("?reg=r1&band=all&p=3");
    await table();
    typeQuery("iron ");
    expect(names()).toEqual(["Iron Hands"]);
    expect(screen.getAllByRole("cell")[0].textContent).toBe("4");
    expect(urls.at(-1)).toBe("?reg=r1&band=all&q=iron");
    expect(screen.getByRole<HTMLInputElement>("searchbox").value).toBe("iron ");   // the typed space stays, for "iron h"
  });

  it("says when nothing matches the search and when no form reaches the minimum sample", async () => {
    page();
    await table();
    typeQuery("zzz");
    expect(screen.getByText("No Pokémon matches “zzz”.")).toBeTruthy();
    typeQuery("");
    pickOption("Rating band", "1500_plus");
    expect(await screen.findByText("No form reaches the minimum sample size.")).toBeTruthy();
  });

  it("a name writes sp and keeps the view and the fragment; its link is the shareable #detail address", async () => {
    const { urls } = page("?reg=r1&band=all&q=filler&p=2", undefined, "#detail");
    await table();
    const link = screen.getByRole("link", { name: "Filler 16" });
    expect(link.getAttribute("href")).toBe("?reg=r1&band=all&q=filler&p=2&sp=115#detail");
    fireEvent.click(link);
    expect(urls.at(-1)).toBe("?reg=r1&band=all&q=filler&p=2&sp=115#detail");
    expect(currentPage()).toBe("2");
  });
});

describe("pager", () => {
  it("moves by step and by page number, writes p, and stops at both ends", async () => {
    const { urls } = page();
    await table();
    const button = (name: string) => pager().getByRole<HTMLButtonElement>("button", { name });
    expect(button("Previous page").disabled).toBe(true);
    fireEvent.click(button("Next page"));
    expect([currentPage(), urls.at(-1)]).toEqual(["2", "?reg=r1&band=all&p=2"]);
    fireEvent.click(button("3"));
    expect([currentPage(), button("Next page").disabled, names().length]).toEqual(["3", true, 10]);
    fireEvent.click(button("Previous page"));
    expect(currentPage()).toBe("2");
  });

  it("steps back from a page past the end to the one before the last", async () => {
    page("?p=99");
    await table();
    expect(currentPage()).toBe("3");
    fireEvent.click(pager().getByRole("button", { name: "Previous page" }));
    expect(currentPage()).toBe("2");
  });
});

describe("loading, errors and late answers", () => {
  it("says Loading until the usage file arrives", async () => {
    const url = usageUrl("r1", "all"), fetcher = fixtureFetcher({ hold: [url] });
    page("", fetcher);
    await waitFor(() => expect(fetcher.calls).toContain(url));
    expect(context()).toBe("Loading…");
    expect(screen.getByTestId("usage-context").getAttribute("aria-live")).toBe("polite");
    expect(screen.queryByRole("table")).toBeNull();
    await act(async () => fetcher.release(url));
    expect(await table()).toBeTruthy();
  });

  it("names a usage file that fails, keeps the filters, and recovers on another band", async () => {
    const url = usageUrl("r1", "all");
    page("", fixtureFetcher({ fail: [url] }));
    expect((await screen.findByRole("alert")).textContent).toBe(`Could not load data: ${url}: HTTP 500`);
    expect(screen.queryByRole("table")).toBeNull();
    pickOption("Rating band", "1200_1399");
    expect(await screen.findByText("Low Band Mon")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("never shows the previous band's rows under a band that is still loading", async () => {
    const url = usageUrl("r1", "1200_1399");
    page("", fixtureFetcher({ hold: [url] }));
    await table();
    pickOption("Rating band", "1200_1399");
    expect(context()).toBe("Loading…");
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("drops a late answer for a band no longer shown", async () => {
    const url = usageUrl("r1", "all"), fetcher = fixtureFetcher({ hold: [url] });
    page("", fetcher);
    await waitFor(() => expect(fetcher.calls).toContain(url));
    pickOption("Rating band", "1200_1399");
    await screen.findByText("Low Band Mon");
    await act(async () => fetcher.release(url));
    expect(screen.getByText("Low Band Mon")).toBeTruthy();
    expect(context()).toContain("1200–1399");
  });

  it("shows types and stats as unknown when species_forms.json fails; the usage figures stay", async () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    page("", fixtureFetcher({ fail: [`${BASE}species_forms.json`] }));
    const cells = within((await screen.findByRole("link", { name: "Iron Hands" })).closest("tr")!).getAllByRole("cell");
    expect(cells.slice(2, 5).map((c) => c.textContent)).toEqual(["—", "—", "1,234"]);
    expect(warn).toHaveBeenCalledOnce();
    warn.mockRestore();
  });

  it("tells a missing manifest from one with another schema version", async () => {
    page("", fixtureFetcher({ fail: [`${BASE}manifest.json`] }));
    expect((await screen.findByRole("alert")).textContent)
      .toBe("No data has been exported yet. Run: python -m python.analytics.export_web");
    cleanup();
    page("", fixtureFetcher({ manifest: { ...MANIFEST, schema_version: 1 } }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/^Data error: data schema v1 does not match app schema/);
  });
});
