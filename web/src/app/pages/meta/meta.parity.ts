// Test helper (#151): runs the live v1.0 Meta Overview (index.html + src/main.ts) in jsdom on a fetcher, and reads the
// usage section and the species detail (#152) of either page into the same plain shape. Frozen to a JSON fixture in #153, before main.ts is removed.
import { vi } from "vitest";
import indexHtml from "../../../../index.html?raw";
import { DataError, type FetchJson } from "../../../data";
import { BASE } from "./meta.fixtures";

export interface UsageView {
  context: string; notice: string; headers: [string, string][]; rows: CellView[][]; pageInfo: string; pages: string[];
  prevDisabled: boolean; nextDisabled: boolean;
}
/** `types` replaces the text in the Type column (badges vs "Fighting / Water", the one intended difference). */
interface CellView { text: string; title: string; mark: "up" | "down" | ""; href: string; tagTitle: string }

const text = (el: Element | null | undefined) => (el?.textContent ?? "").replace(/\s+/g, " ").trim();
const markOf = (el: Element): CellView["mark"] => {
  const m = (el as HTMLElement).dataset.mark ?? (el.classList.contains("up") ? "up" : el.classList.contains("down") ? "down" : "");
  return m as CellView["mark"];
};

const TYPE_COL = 2;
function cellView(td: Element, col: number): CellView {
  const badges = [...td.querySelectorAll("[data-testid=type-badge]")].map(text);
  return { text: col === TYPE_COL && badges.length ? badges.join(" / ") : text(td), title: td.getAttribute("title") ?? "",
    mark: markOf(td), href: td.querySelector("a")?.getAttribute("href") ?? "",
    tagTitle: td.querySelector("span[title]")?.getAttribute("title") ?? "" };
}

const headersOf = (table: Element): [string, string][] =>
  [...table.querySelectorAll("thead th")].map((th) => [text(th), th.getAttribute("title") ?? ""]);
const rowsOf = (table: Element) => [...table.querySelectorAll("tbody tr")].map((tr) => [...tr.children].map(cellView));

export function readUsage(root: ParentNode, sel: { table: string; context: string; notice: string }): UsageView {
  const table = root.querySelector(sel.table)!;
  const pager = root.querySelector('nav[aria-label="Team usage pages"]')!;
  const button = (name: string) => pager.querySelector<HTMLButtonElement>(`button[aria-label="${name}"]`)!;
  const numbers = [...pager.querySelectorAll("button:not([aria-label]), [data-gap], .pager-gap")];
  return {
    context: text(root.querySelector(sel.context)), notice: text(root.querySelector(sel.notice)),
    headers: headersOf(table), rows: rowsOf(table),
    pageInfo: text(pager.querySelector("[aria-live]")),
    pages: numbers.map((b) => text(b) + (b.getAttribute("aria-current") === "page" ? "*" : "")),
    prevDisabled: button("Previous page").disabled, nextDisabled: button("Next page").disabled,
  };
}

export interface DetailView {
  context: string; species: [string, string][]; selected: string;
  /** null while the detail is closed (no species, or nothing exported). */
  blocks: null | { tables: { headers: [string, string][]; rows: CellView[][] }[]; trend: string; chart: string[]; trendNote: string; tera: string };
}

/** A chart element: tag, attributes but the class, text; a hollow point is named by what its class encodes. */
function shape(e: Element): string {
  const attrs = [...e.attributes].filter((a) => !["class", "data-thin"].includes(a.name)).map((a) => `${a.name}=${a.value}`).sort();
  const thin = e.classList.contains("thin") || e.hasAttribute("data-thin") ? " thin" : "";
  return `${e.tagName}${thin} ${attrs.join(" ")} ${e.children.length ? "" : text(e)}`.trim();
}

export function readDetail(root: ParentNode, sel: { context: string; body: string; trend: string; chart: string; note: string; tera: string }): DetailView {
  const select = root.querySelector<HTMLSelectElement>("#detail select")!;
  const body = root.querySelector(sel.body);
  return {
    context: text(root.querySelector(sel.context)),
    species: [...select.options].map((o) => [o.value, o.text]), selected: select.value,
    blocks: !body ? null : {
      // v1.0 keeps an empty, rowless month table when the trend file is not exported; that is not content
      tables: [...body.querySelectorAll("table")].filter((t) => t.querySelector("tbody tr")).map((t) => ({ headers: headersOf(t), rows: rowsOf(t) })),
      trend: text(body.querySelector(sel.trend)), chart: [...body.querySelectorAll(`${sel.chart} svg, ${sel.chart} svg *`)].map(shape),
      trendNote: text(body.querySelector(sel.note)), tera: text(body.querySelector(sel.tera)),
    },
  };
}

/** The one intended text difference: v1.0 lacks a space in "battles,rating band" and "/All players". */
const spaced = (v: DetailView): DetailView => ({ ...v,
  context: v.context.replace("battles,rating band", "battles, rating band").replace(/ \/(?=\S)/, " / ") });

/** The v1.0 page's usage section and species detail for a query string, and the URL it leaves in the address bar. */
export async function v1Page(search: string, fetchJson: FetchJson): Promise<{ view: UsageView; detail: DetailView; url: string }> {
  vi.resetModules();
  document.body.innerHTML = new DOMParser().parseFromString(indexHtml, "text/html").body.innerHTML;
  window.history.replaceState(null, "", `/${search}`);
  vi.stubGlobal("fetch", async (url: string) => {
    const path = url.slice(url.indexOf("data/") + "data/".length);
    try {
      const json = await fetchJson(BASE + path);
      return { ok: true, status: 200, json: async () => json };
    } catch (e) {
      if (e instanceof DataError) throw e;
      return { ok: false, status: 404, json: async () => null };
    }
  });
  try {
    await import("../../../main");
    await vi.waitFor(() => {
      if (!document.querySelector("#context")!.textContent!.startsWith("Population")
        || ["", "Loading…"].includes(document.querySelector("#detail-context")!.textContent!)) throw new Error("v1.0 page not ready");
    });
    const view = readUsage(document, { table: "#usage", context: "#context", notice: "#unrated-note:not([hidden])" });
    const detail = spaced(readDetail(document, { context: "#detail-context", body: "#detail-body:not([hidden])", trend: "#trend-context",
      chart: "#trend-chart", note: "#trend-tail", tera: "#tera-context" }));
    return { view, detail, url: window.location.search + window.location.hash };
  } finally {
    vi.unstubAllGlobals();
    document.body.innerHTML = "";
    window.history.replaceState(null, "", "/");
  }
}
