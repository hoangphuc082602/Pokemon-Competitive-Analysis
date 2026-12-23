// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MetaOverviewPage } from "./MetaOverviewPage";
import { BASE, detailUrl, fixtureFetcher, MANIFEST, usageUrl } from "./meta.fixtures";
import { readDetail, readUsage, type DetailView, type UsageView } from "./meta.parity";
import v1Json from "./v1-meta.json";

/** The v1.0 page on these fixtures, read before it was removed (#153). */
const v1 = v1Json as unknown as {
  header: { title: string; ledes: Piece[]; links: [string, string][] }; datasetSize: string;
  usage: Record<string, { view: UsageView; url: string }>; detail: Record<string, DetailView>;
};
interface Piece { text: string; strong: string[]; sub: string[] }

afterEach(cleanup);
/** jsdom has no scrollIntoView; the tests read which element was scrolled to. */
const scrolled: Element[] = [];
beforeEach(() => {
  scrolled.length = 0;
  Element.prototype.scrollIntoView = function (this: Element) { scrolled.push(this); };
});

/** The page on a fake location; `urls` records every address-bar write, in order. */
const page = (search = "", fetcher = fixtureFetcher(), hash = "") => {
  const urls: string[] = [];
  const { container } = render(<MetaOverviewPage fetchJson={fetcher.fetchJson} base={BASE} search={search} hash={hash}
    replaceUrl={(u) => urls.push(u)} />);
  return { ...fetcher, urls, container };
};
const table = async () => within(await screen.findByRole("region", { name: "Team usage table" })).getByRole("table");
const usageView = (container: HTMLElement) =>
  readUsage(container, { table: "table", context: "[data-testid=usage-context]", notice: "[data-testid=unrated-note]" });

describe("same usage section as the v1.0 page", () => {
  for (const [search, old] of Object.entries(v1.usage)) {
    it(`"${search}": cells, tooltips, marking, context, notice, pager and URL`, async () => {
      const { container, urls } = page(search);
      await table();
      expect(usageView(container)).toEqual(old.view);
      await waitFor(() => expect(urls.at(-1)).toBe(old.url));
    });
  }
});

const detailSettled = () => waitFor(() => {
  if (/Loading…/.test(document.querySelector("#detail")!.textContent!)) throw new Error("detail still loading");
});
const detailView = (container: HTMLElement) => readDetail(container, { context: "[data-testid=detail-context]",
  body: "[data-testid=detail-body]", trend: "[data-testid=trend-context]", chart: "[data-testid=trend-chart]",
  note: "[data-testid=trend-note]", tera: "[data-testid=tera-context]" });

/** Approved difference from v1.0 (#181, accessibility audit): the trend chart is a group of focusable month points, each
 * an image with its label (an img's children are hidden from screen readers, and a <g> may not carry aria-label alone). */
function withChartRoles<T>(view: T): T {
  return JSON.parse(JSON.stringify(view), (_k, v: unknown) => typeof v !== "string" ? v
    : v.startsWith("svg aria-label=Monthly usage share") ? v.replace(" role=img ", " role=group ")
    : v.startsWith("g aria-label=") && v.endsWith(" tabindex=0") ? v.replace(/ tabindex=0$/, " role=img tabindex=0") : v) as T;
}

describe("same species detail as the v1.0 page", () => {
  for (const [what, search] of [["no species chosen", ""], ["every block filled", "?sp=1"], ["no matchups, tail months only, Tera types hidden", "?sp=3"],
    ["no partner pair", "?sp=2"], ["a species of the table without data", "?sp=100"], ["an unknown species", "?sp=777"],
    ["partners only exported", "?reg=r2&band=all&sp=8"], ["nothing exported for the band", "?reg=r1&band=1200_1399&sp=1"]]) {
    it(`${what}: "${search}"`, async () => {
      const { container } = page(search);
      await table();
      await detailSettled();
      expect(detailView(container)).toEqual(withChartRoles(v1.detail[search]));
    });
  }
});

const squash = (s: string | null | undefined) => (s ?? "").replace(/\s+/g, " ").trim();
const piece = (p: Element): Piece => ({ text: squash(p.textContent), strong: [...p.querySelectorAll("strong")].map((x) => squash(x.textContent)),
  sub: [...p.querySelectorAll("sub")].map((x) => squash(x.textContent)) });

describe("header and method notes (#153)", () => {
  it("has the v1.0 title, question, data sentence and links, then the dataset size", async () => {
    const fetcher = fixtureFetcher({ hold: [`${BASE}manifest.json`] });
    page("", fetcher);
    const header = screen.getByRole("heading", { level: 1 }).parentElement!;
    const ledes = () => [...header.querySelectorAll("p")].slice(0, 2).map(piece);
    expect(header.querySelector("h1")!.textContent).toBe(v1.header.title);
    expect(ledes()).toEqual(v1.header.ledes);
    expect([...header.querySelectorAll("a")].map((a) => [a.textContent, a.getAttribute("href")])).toEqual(v1.header.links);
    fetcher.release(`${BASE}manifest.json`);
    await table();
    expect(screen.getByTestId("dataset-size").textContent).toBe(v1.datasetSize);
  });

  it("leaves the dataset size empty without a manifest; the usage caveat stays", async () => {
    page("", fixtureFetcher({ fail: [`${BASE}manifest.json`] }));
    await screen.findByText(/No data has been exported yet/);
    expect(screen.getByTestId("dataset-size").textContent).toBe("");
    expect(screen.getByTestId("caveat-usage")).toBeTruthy();
  });

  // the v1.0 notes themselves are on method.html since #212 (MethodPage.test.tsx compares them)
  it.each([["Team usage", "usage"], ["Most frequent partners", "partners"], ["Team-level matchups", "matchups"], ["Monthly usage", "trend"],
    ["Tera", "tera"], ["Smogon usage", "smogon-usage"]])("%s: an ⓘ next to the heading links to its method section", async (title, anchor) => {
    page("?sp=1");
    await table();
    fireEvent.click(screen.getByRole("button", { name: `About ${title}` }));
    expect(screen.getByRole("link", { name: `Details: ${title}` }).getAttribute("href")).toBe(`./method.html#${anchor}`);
  });

  it("shows no ⓘ while the manifest loads: the frame is replaced then, and an open tip would close by itself", async () => {
    const fetcher = fixtureFetcher({ hold: [`${BASE}manifest.json`] });
    page("", fetcher);
    expect(screen.queryByRole("button", { name: "About Team usage" })).toBeNull();
    fetcher.release(`${BASE}manifest.json`);
    await table();
    expect(screen.getByRole("button", { name: "About Team usage" })).toBeTruthy();
  });

  it.each([["usage", "correlation, not causation"], ["partners", "co-occurrence, not synergy"], ["matchups", "team-level, not on-field"],
    ["tera", "not comparable (survivorship)"]])("%s: the key caveat is visible without opening the tip", async (id, line) => {
    page("?sp=1");
    await table();
    expect(screen.getByTestId(`caveat-${id}`).textContent).toContain(line);
  });

  it("a broken detail file keeps its block's caveat and tip", async () => {
    page("?sp=1", fixtureFetcher({ fail: [detailUrl("partners", "r1", "all")] }));
    await table();
    await detailSettled();
    expect(document.querySelector("#d-partners [data-testid=caveat-partners]")).toBeTruthy();
    expect(screen.getByRole("button", { name: "About Most frequent partners" })).toBeTruthy();
  });
});

const select = (name: string) => screen.getByLabelText<HTMLSelectElement>(name);
const pickOption = (name: string, value: string) => fireEvent.change(select(name), { target: { value } });
const typeQuery = (value: string) => fireEvent.change(screen.getByRole("searchbox", { name: "Search" }), { target: { value } });
/** Links of the usage table and the detail, without the page header's. */
const names = () => screen.getAllByRole("link").filter((a) => !a.closest("header")).map((a) => a.textContent);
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
    const mark = (text: string) => screen.getAllByText(text)[0].getAttribute("data-mark");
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
    await screen.findByRole("link", { name: "Reg Two Mon" });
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
    await screen.findByRole("link", { name: "Reg Two Mon" });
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

const region = (name: string) => within(screen.getByRole("region", { name }));
const block = (name: string) => within(screen.getByRole("region", { name }).closest<HTMLElement>("section[id]") ?? screen.getByRole("region", { name }));
const follow = (name: string) => fireEvent.click(screen.getByRole("link", { name }));
const openedSpecies = () => screen.getByTestId("detail-bar").querySelector("strong")?.textContent;
const scrolledTo = () => scrolled.map((e) => e.id || e.textContent);
/** Opens the page and waits for the table and the four detail files. */
const ready = async (...args: Parameters<typeof page>) => {
  const opened = page(...args);
  await table();
  await detailSettled();
  return opened;
};

describe("species detail: opening, switching, going back", () => {
  it("a row opens its species below the table, writes sp and scrolls to the detail", async () => {
    const { urls } = await ready("?reg=r1&band=all&q=iron");
    expect(screen.queryByRole("navigation", { name: "Species detail sections" })).toBeNull();
    follow("Iron Hands");
    expect(screen.getByTestId("detail-bar").textContent).toContain("Iron Hands · Reg One · All players");
    expect(urls.at(-1)).toBe("?reg=r1&band=all&q=iron&sp=3");
    expect(scrolledTo()).toEqual(["detail"]);
    expect(document.activeElement?.id).toBe("detail-title");
  });

  it("an opened row with a known form links to the calc and to the team builder; a form-unknown row gets no guessed form (#171)", async () => {
    await ready("?reg=r1&band=all&q=iron");
    follow("Iron Hands");
    const links = within(screen.getByTestId("form-links")).getAllByRole("link");
    expect(links.map((a) => [a.textContent, a.getAttribute("href")])).toEqual([
      ["Iron Hands as attacker in the calc ↗", "./calc.html?attacker=3"], ["Iron Hands as defender in the calc ↗", "./calc.html?defender=3"],
      ["Add Iron Hands to your team ↗", "./team.html?add=3"]]);
  });

  it("a form-unknown row names why it has no calc or team link (#171)", async () => {
    await ready("?reg=r1&band=all&q=arceus");
    follow("Arceus");
    expect(screen.queryByTestId("form-links")).toBeNull();
    expect(screen.getByText("Arceus: form unknown, so no calc or team link (no form is guessed).")).toBeTruthy();
  });

  it("the switcher changes the species in place and can close the detail", async () => {
    const { urls } = await ready("?reg=r1&band=all&p=2&sp=1");
    pickOption("Species", "3");
    expect([openedSpecies(), urls.at(-1), currentPage()]).toEqual(["Iron Hands", "?reg=r1&band=all&p=2&sp=3", "2"]);
    pickOption("Species", "");
    expect(urls.at(-1)).toBe("?reg=r1&band=all&p=2");
    expect(screen.queryByRole("region", { name: "Partners table" })).toBeNull();
    expect(scrolledTo()).toEqual([]);
  });

  it("a partner's name opens that species", async () => {
    const { urls } = await ready("?sp=1", undefined, "#d-partners");
    fireEvent.click(region("Partners table").getByRole("link", { name: "Iron Hands" }));
    expect([openedSpecies(), urls.at(-1)]).toEqual(["Iron Hands", "?reg=r1&band=all&sp=3#detail"]);
  });

  it("Back to the table returns to the page and the row that was opened, not another form, and drops the fragment", async () => {
    const { urls } = await ready("", undefined, "#detail");
    follow("Urshifu");   // the second Urshifu row: the form never sent out
    fireEvent.click(pager().getByRole("button", { name: "3" }));
    follow("↑ Back to the table");
    expect([currentPage(), urls.at(-1)]).toEqual(["1", "?reg=r1&band=all&sp=1"]);
    expect(document.activeElement?.textContent).toBe("Urshifu");
    expect(scrolledTo().at(-1)).toBe("Urshifu");
  });

  it("Back to the table from a link goes to the species' first row, on its page", async () => {
    const { urls } = await ready("?reg=r1&band=all&sp=120", undefined, "#detail");
    expect(currentPage()).toBe("1");
    follow("↑ Back to the table");
    expect([currentPage(), urls.at(-1), document.activeElement?.textContent]).toEqual(["2", "?reg=r1&band=all&p=2&sp=120", "Filler 21"]);
  });

  it("the switcher forgets the row that was opened: Back goes to the species' first row", async () => {
    await ready();
    follow("Urshifu");
    pickOption("Species", "3");
    pickOption("Species", "1");
    follow("↑ Back to the table");
    expect(document.activeElement?.textContent).toBe("Urshifu (seen in battle)");
  });

  it("in a band without detail files, still names the view and offers the way back", async () => {
    await ready("?reg=r1&band=1200_1399&sp=7", undefined, "#d-tera");
    await waitFor(() => expect(scrolledTo()).toEqual(["detail"]));   // the block does not exist: its link lands on the detail
    expect(screen.getByTestId("detail-bar").textContent).toContain("Low Band Mon · Reg One · 1200–1399");
    expect(screen.queryByRole("navigation", { name: "Species detail sections" })).toBeNull();
    follow("↑ Back to the table");
    expect(document.activeElement?.textContent).toBe("Low Band Mon");
  });

  it("Back to the table keeps a search that hides the species and goes to the table", async () => {
    const { urls } = await ready("?reg=r1&band=all&q=filler&p=2&sp=1");
    follow("↑ Back to the table");
    expect(urls.at(-1)).toBe("?reg=r1&band=all&q=filler&p=2&sp=1");
    expect(document.activeElement?.getAttribute("aria-label")).toBe("Team usage table");
  });
});

describe("species detail: links into it", () => {
  for (const [hash, target] of [["#detail", "detail"], ["#d-tera", "d-tera"]]) {
    it(`${hash} is scrolled to once, after every file is in`, async () => {
      const url = detailUrl("tera", "r1", "all"), fetcher = fixtureFetcher({ hold: [url] });
      page("?sp=1", fetcher, hash);
      await table();
      await screen.findByRole("region", { name: "Partners table" });
      expect(scrolledTo()).toEqual([]);
      await act(async () => fetcher.release(url));
      expect(scrolledTo()).toEqual([target]);
      pickOption("Rating band", "1200_1399");
      await screen.findByText("Low Band Mon");
      await detailSettled();
      expect(scrolledTo()).toEqual([target]);
    });
  }

  it("a slow file does not pull back a visitor who already moved on", async () => {
    const url = detailUrl("tera", "r1", "all"), fetcher = fixtureFetcher({ hold: [url] });
    page("?sp=1", fetcher, "#d-tera");
    await table();
    follow("↑ Back to the table");
    const before = scrolledTo();
    fireEvent.click(region("Team usage table").getByRole("link", { name: "Iron Hands" }));
    follow("Matchups");
    await act(async () => fetcher.release(url));
    expect(scrolledTo()).toEqual([...before, "detail", "d-matchups"]);
  });

  it("leaves a Ctrl-click to the browser, so a species can open in a new tab", async () => {
    const { urls } = await ready();
    const link = screen.getByRole("link", { name: "Iron Hands" });
    expect(fireEvent.click(link, { ctrlKey: true })).toBe(true);   // default not prevented
    expect(urls.at(-1)).toBe("?reg=r1&band=all");
  });

  it("without the fragment, or without a species, the page opens at the top", async () => {
    await ready("?sp=1");
    cleanup();
    await ready("", undefined, "#detail");
    expect(scrolledTo()).toEqual([]);
  });

  it("the sub-nav jumps to each block, moves the keyboard focus there and writes its link", async () => {
    const { urls } = await ready("?sp=1");
    const nav = within(screen.getByRole("navigation", { name: "Species detail sections" }));
    for (const [name, id, title] of [["Partners", "d-partners", "Most frequent partners"], ["Matchups", "d-matchups", "Team-level matchups"],
      ["Monthly usage", "d-trend", "Monthly usage"], ["Tera", "d-tera", "Tera"]]) {
      fireEvent.click(nav.getByRole("link", { name }));
      expect([urls.at(-1), scrolledTo().at(-1), document.activeElement?.textContent]).toEqual([`?reg=r1&band=all&sp=1#${id}`, id, title]);
    }
  });

  it("follows a fragment the visitor changes", async () => {
    const urls: string[] = [], { fetchJson } = fixtureFetcher();
    const at = (hash: string) => <MetaOverviewPage fetchJson={fetchJson} base={BASE} search="?sp=1" hash={hash} replaceUrl={(u) => urls.push(u)} />;
    const { rerender } = render(at("#detail"));
    await table();
    rerender(at("#d-trend"));
    expect(urls.at(-1)).toBe("?reg=r1&band=all&sp=1#d-trend");
  });
});

describe("species detail: figures, loading and errors", () => {
  it("leaves a matchup with |z| < 4 unmarked and marks it from 4 on", async () => {
    await ready("?sp=1");
    const z = region("Matchups table").getAllByRole("row").slice(1).map((r) => {
      const cell = within(r).getAllByRole("cell")[6];
      return [cell.textContent, cell.getAttribute("data-mark")];
    });
    expect(z).toEqual([["4.0", "up"], ["3.9", null], ["-3.9", null], ["-4.0", "down"]]);
  });

  it("a point of the chart tells its month, n, win rate and band baseline on focus", async () => {
    await ready("?sp=1");
    const chart = within(screen.getByTestId("trend-chart"));
    const point = chart.getByLabelText(/^2025-04/);
    expect(chart.queryByRole("status")).toBeNull();
    fireEvent.focus(point);
    const tip = chart.getByRole("status").textContent;
    for (const t of ["2025-04 · All players", "20.0%", "400 of 900 teams", "95% CI 48.0%–52.0%", "band baseline 49.5%", "Few battles"]) expect(tip).toContain(t);
    fireEvent.blur(point);
    expect(chart.queryByRole("status")).toBeNull();
  });

  it("a tooltip left open does not outlive its species", async () => {
    await ready("?sp=1");
    fireEvent.focus(within(screen.getByTestId("trend-chart")).getByLabelText(/^2025-01/));
    pickOption("Species", "4");   // charted too, but not in January
    const chart = screen.getByTestId("trend-chart");
    fireEvent.scroll(within(chart).getByRole("region"));   // threw: the open month has no point any more
    pickOption("Species", "1");
    expect(within(screen.getByTestId("trend-chart")).queryByRole("status")).toBeNull();
  });

  it("each block says Loading until its own file arrives", async () => {
    const url = detailUrl("matchups", "r1", "all"), fetcher = fixtureFetcher({ hold: [url] });
    page("?sp=1", fetcher);
    await table();
    await screen.findByRole("region", { name: "Partners table" });
    expect(block("Team-level matchups").getByRole("status").textContent).toBe("Loading…");
    await act(async () => fetcher.release(url));
    expect(screen.getByRole("region", { name: "Matchups table" })).toBeTruthy();
  });

  for (const dataset of ["partners", "matchups", "trend", "tera"] as const) {
    it(`a broken ${dataset} file hides only its block; the usage table and the other three stay`, async () => {
      const url = detailUrl(dataset, "r1", "all");
      await ready("?sp=1", fixtureFetcher({ fail: [url] }));
      expect(screen.getAllByRole("alert").map((a) => a.textContent)).toEqual([`Could not load species detail: ${url}: HTTP 500`]);
      expect(names()).toContain("Urshifu (seen in battle)");
      const shown = { partners: "Partners table", matchups: "Matchups table", trend: "Monthly usage table", tera: "Tera types table" };
      for (const [d, name] of Object.entries(shown)) expect([d, !!screen.queryByRole("region", { name })]).toEqual([d, d !== dataset]);
    });
  }

  it("does not say (no data) of a species whose files failed to load", async () => {
    await ready("?sp=1", fixtureFetcher({ fail: (["partners", "matchups", "trend", "tera"] as const).map((d) => detailUrl(d, "r1", "all")) }));
    expect(select("Species").selectedOptions[0].text).toBe("Urshifu");
  });

  it("names a broken file even before a species is chosen", async () => {
    const url = detailUrl("tera", "r1", "all");
    await ready("", fixtureFetcher({ fail: [url] }));
    expect(screen.getByRole("alert").textContent).toBe(`Could not load species detail: ${url}: HTTP 500`);
  });

  it("a broken usage file keeps the detail", async () => {
    page("?sp=1", fixtureFetcher({ fail: [usageUrl("r1", "all")] }));
    expect(await screen.findByRole("region", { name: "Partners table" })).toBeTruthy();
    expect(screen.getByRole("alert").textContent).toMatch(/^Could not load data/);
  });

  it("drops a late detail answer for a band no longer shown", async () => {
    const url = detailUrl("partners", "r1", "all"), fetcher = fixtureFetcher({ hold: [url] });
    page("?sp=1", fetcher);
    await table();
    pickOption("Rating band", "1200_1399");
    await screen.findByText("Low Band Mon");
    await act(async () => fetcher.release(url));
    expect(screen.getByTestId("detail-context").textContent).toBe("No species detail exported for Reg One / 1200–1399.");
    expect(screen.queryByRole("region", { name: "Partners table" })).toBeNull();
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
