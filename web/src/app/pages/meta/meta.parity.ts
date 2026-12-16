// Test helper (#151): runs the live v1.0 Meta Overview (index.html + src/main.ts) in jsdom on a fetcher, and reads the
// usage section of either page into the same plain shape. Frozen to a JSON fixture in #153, before main.ts is removed.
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
  const m = (el as HTMLElement).dataset.vsBand ?? (el.classList.contains("up") ? "up" : el.classList.contains("down") ? "down" : "");
  return m as CellView["mark"];
};

const TYPE_COL = 2;
function cellView(td: Element, col: number): CellView {
  const badges = [...td.querySelectorAll("[data-testid=type-badge]")].map(text);
  return { text: col === TYPE_COL && badges.length ? badges.join(" / ") : text(td), title: td.getAttribute("title") ?? "",
    mark: markOf(td), href: td.querySelector("a")?.getAttribute("href") ?? "",
    tagTitle: td.querySelector("span[title]")?.getAttribute("title") ?? "" };
}

export function readUsage(root: ParentNode, sel: { table: string; context: string; notice: string }): UsageView {
  const table = root.querySelector(sel.table)!;
  const pager = root.querySelector('nav[aria-label="Team usage pages"]')!;
  const button = (name: string) => pager.querySelector<HTMLButtonElement>(`button[aria-label="${name}"]`)!;
  const numbers = [...pager.querySelectorAll("button:not([aria-label]), [data-gap], .pager-gap")];
  return {
    context: text(root.querySelector(sel.context)), notice: text(root.querySelector(sel.notice)),
    headers: [...table.querySelectorAll("thead th")].map((th) => [text(th), th.getAttribute("title") ?? ""]),
    rows: [...table.querySelectorAll("tbody tr")].map((tr) => [...tr.children].map(cellView)),
    pageInfo: text(pager.querySelector("[aria-live]")),
    pages: numbers.map((b) => text(b) + (b.getAttribute("aria-current") === "page" ? "*" : "")),
    prevDisabled: button("Previous page").disabled, nextDisabled: button("Next page").disabled,
  };
}

/** The v1.0 page's usage section for a query string, and the URL it leaves in the address bar. */
export async function v1Usage(search: string, fetchJson: FetchJson): Promise<{ view: UsageView; url: string }> {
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
      if (!document.querySelector("#context")!.textContent!.startsWith("Population")) throw new Error("v1.0 page not ready");
    });
    const view = readUsage(document, { table: "#usage", context: "#context", notice: "#unrated-note:not([hidden])" });
    return { view, url: window.location.search + window.location.hash };
  } finally {
    vi.unstubAllGlobals();
    document.body.innerHTML = "";
    window.history.replaceState(null, "", "/");
  }
}
