// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { overviewLink } from "../../../insights";
import { sharedFetcher } from "../../../services/manifest";
import { AppHeader } from "../../shell/AppHeader";
import { InsightsPage } from "./InsightsPage";
import { BASE, DONDOZO, FILES, fixtureFetcher, PELIPPER, REG_F } from "./insights.fixtures";
import { FINDING_IDS, snapshotFindings } from "./insights.parity";
import v1 from "./v1-insights.json";

afterEach(cleanup);

const page = (fetcher = fixtureFetcher(), hash = "") => {
  render(<InsightsPage fetchJson={fetcher.fetchJson} base={BASE} hash={hash} />);
  return fetcher;
};
const findings = () => screen.findByTestId("findings");

describe("InsightsPage findings (parity with v1.0)", () => {
  it("shows the four findings with the v1.0 figures, n, texts, notes, links, chart geometry and tooltips", async () => {
    page();
    const root = await findings();
    expect(snapshotFindings(root, FINDING_IDS)).toEqual(v1.findings);
  });

  it("gives each chart a table view of the same Pokémon (#181, UX-10)", async () => {
    page();
    const root = await findings();
    const sections = FINDING_IDS.map((id) => root.querySelector<HTMLElement>(`#${id}`)!).filter((s) => s.querySelector("svg"));
    expect(sections).toHaveLength(4);
    for (const section of sections) {
      const table = within(section).getByRole("region", { name: /table view$/ });
      const names = [...table.querySelectorAll("tbody th")].map((th) => th.textContent ?? "");
      const svg = section.querySelector("svg")!;
      expect(names.length).toBeGreaterThan(0);
      for (const name of names) expect(`${svg.textContent} ${svg.getAttribute("aria-label")}`).toContain(name);
    }
  });

  it("names the regulation and the data snapshot in the lede, as v1.0", async () => {
    page();
    await findings();
    const lede = screen.getByText(/Four findings from the exploratory analysis/);
    expect(within(lede).getByText(v1.reg).tagName).toBe("STRONG");
    expect(screen.getByText(/Figures marked/).textContent).toContain(` ${v1.snapshot}`);
  });

  it("marks each figure with its source: computed from the export, or quoted from the EDA report", async () => {
    page();
    const shift = within((await findings()).querySelector("section#band-shift") as HTMLElement);
    const n = shift.getByText("10");   // forms compared in both bands, from the fixtures
    expect(n.getAttribute("title")).toBe("Computed from the exported data (Meta Overview)");
    const eda = shift.getByText("+9.9 pp");   // the EDA report's Urshifu shift
    expect([eda.getAttribute("title"), eda.nextElementSibling?.textContent])
      .toEqual(["Quoted from the generated EDA report", "EDA"]);
  });

  it("links each finding to the Meta Overview view the existing link builder gives", async () => {
    page();
    const root = await findings();
    const hrefs = (id: string) => [...root.querySelectorAll(`section#${id} a`)].map((a) => a.getAttribute("href"));
    expect(hrefs("band-shift")).toEqual([overviewLink(REG_F, "below_1200"), overviewLink(REG_F, "1500_plus")]);
    expect(hrefs("lift")).toEqual([overviewLink(REG_F, "all", DONDOZO), overviewLink(REG_F, "all", PELIPPER)]);
    expect(hrefs("popularity")).toEqual([overviewLink(REG_F, "all"), overviewLink(REG_F, "1500_plus")]);
  });

  it("says so when Dondozo's partners are not in the export", async () => {
    const partners = { ...(FILES[`${BASE}partners_all.json`] as object), rows: [] };
    page(fixtureFetcher({ ...FILES, [`${BASE}partners_all.json`]: partners }));
    const lift = (await findings()).querySelector("section#lift") as HTMLElement;
    expect(within(lift).getByText("Dondozo's partners are not in this export.")).toBeTruthy();
    expect(lift.textContent).toContain("Fact. Dondozo and Tatsugiri are not in this export.");
  });
});

describe("InsightsPage duo teaser", () => {
  it("carries the duos anchor and links to the Duo counters page; no duo picker or duo file on Insights", async () => {
    const fetcher = page();
    await findings();
    const teaser = document.getElementById("duos")!;
    expect(within(teaser).getByRole("link", { name: "Open Duo counters →" }).getAttribute("href")).toBe("./duos.html");
    expect(screen.queryAllByRole("combobox")).toEqual([]);
    expect(fetcher.calls.filter((u) => u.includes("duo"))).toEqual([]);
  });

  it("is there while the findings load and when they fail", async () => {
    page(fixtureFetcher({}));
    expect(document.getElementById("duos")).not.toBeNull();
    await screen.findByRole("alert");
    expect(document.getElementById("duos")).not.toBeNull();
  });

  it("scrolls to the teaser once loaded when the page was opened on #duos", async () => {
    const scroll = vi.fn();
    Element.prototype.scrollIntoView = scroll;
    try {
      page(fixtureFetcher(), "#duos");
      await findings();
      await vi.waitFor(() => expect(scroll).toHaveBeenCalled());
      expect((scroll.mock.contexts[0] as Element).id).toBe("duos");
    } finally {
      delete (Element.prototype as Partial<Element>).scrollIntoView;
    }
  });
});

describe("InsightsPage loading and errors", () => {
  it("shows Loading… until the data arrives, then the findings", async () => {
    page();
    expect(screen.getByRole("status").textContent).toBe("Loading…");
    await findings();
    expect(screen.queryByText("Loading…")).toBeNull();
  });

  it("reports a manifest that cannot be loaded", async () => {
    page(fixtureFetcher({}));
    expect((await screen.findByRole("alert")).textContent).toBe("Could not load the insights data: /data/manifest.json: HTTP 404");
    expect(screen.queryByTestId("findings")).toBeNull();
  });

  it("reports a finding file that cannot be loaded", async () => {
    const { [`${BASE}tera_all.json`]: _gone, ...rest } = FILES;
    page(fixtureFetcher(rest));
    expect((await screen.findByRole("alert")).textContent).toBe("Could not load the insights data: /data/tera_all.json: HTTP 404");
  });
});

describe("Insights page and the header's snapshot badge", () => {
  it("read manifest.json once between them", async () => {
    const fetcher = fixtureFetcher();
    const shared = sharedFetcher(fetcher.fetchJson);
    const theme = { setItem: () => {} };
    render(<><AppHeader page="insights" storage={theme} osScheme={null} fetchJson={shared} />
      <InsightsPage fetchJson={shared} base={BASE} /></>);
    await findings();
    expect(await screen.findByText(/Data snapshot 2026-10-14$/)).toBeTruthy();   // the badge
    expect(fetcher.calls.filter((u) => u.endsWith("manifest.json"))).toEqual([`${BASE}manifest.json`]);
  });
});
