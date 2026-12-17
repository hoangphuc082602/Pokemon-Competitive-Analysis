// Test helper (#151, #152): what a visitor sees of the usage section and the species detail, as plain data, so the React
// page can be compared with the v1.0 page (v1-meta.json, read from index.html + src/main.ts on the fixtures before #153
// removed them). The fixture has the v1.0 texts but two missing spaces ("battles,rating band", "/All players").

export interface UsageView {
  context: string; notice: string; headers: [string, string][]; rows: CellView[][]; pageInfo: string; pages: string[];
  prevDisabled: boolean; nextDisabled: boolean;
}
/** `types` replaces the text in the Type column (badges vs "Fighting / Water", the one intended difference). */
interface CellView { text: string; title?: string; mark?: string; href?: string; tagTitle?: string }

const text = (el: Element | null | undefined) => (el?.textContent ?? "").replace(/\s+/g, " ").trim();
const markOf = (el: Element) => (el as HTMLElement).dataset.mark;

const TYPE_COL = 2;
function cellView(td: Element, col: number): CellView {
  const badges = [...td.querySelectorAll("[data-testid=type-badge]")].map(text);
  return { text: col === TYPE_COL && badges.length ? badges.join(" / ") : text(td), title: td.getAttribute("title") || undefined,
    mark: markOf(td), href: td.querySelector("a")?.getAttribute("href") ?? undefined,
    tagTitle: td.querySelector("span[title]")?.getAttribute("title") ?? undefined };
}

const headersOf = (table: Element): [string, string][] =>
  [...table.querySelectorAll("thead th")].map((th) => [text(th), th.getAttribute("title") ?? ""]);
const rowsOf = (table: Element) => [...table.querySelectorAll("tbody tr")].map((tr) => [...tr.children].map(cellView));

export function readUsage(root: ParentNode, sel: { table: string; context: string; notice: string }): UsageView {
  const table = root.querySelector(sel.table)!;
  const pager = root.querySelector('nav[aria-label="Team usage pages"]')!;
  const button = (name: string) => pager.querySelector<HTMLButtonElement>(`button[aria-label="${name}"]`)!;
  const numbers = [...pager.querySelectorAll("button:not([aria-label]), [data-gap]")];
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

/** A chart element: tag, attributes but the class, text; a hollow point is named. */
function shape(e: Element): string {
  const attrs = [...e.attributes].filter((a) => !["class", "data-thin"].includes(a.name)).map((a) => `${a.name}=${a.value}`).sort();
  const thin = e.hasAttribute("data-thin") ? " thin" : "";
  return `${e.tagName}${thin} ${attrs.join(" ")} ${e.children.length ? "" : text(e)}`.trim();
}

export function readDetail(root: ParentNode, sel: { context: string; body: string; trend: string; chart: string; note: string; tera: string }): DetailView {
  const select = root.querySelector<HTMLSelectElement>("#detail select")!;
  const body = root.querySelector(sel.body);
  return {
    context: text(root.querySelector(sel.context)),
    species: [...select.options].map((o) => [o.value, o.text]), selected: select.value,
    blocks: !body ? null : {
      tables: [...body.querySelectorAll("table")].map((t) => ({ headers: headersOf(t), rows: rowsOf(t) })),
      trend: text(body.querySelector(sel.trend)), chart: [...body.querySelectorAll(`${sel.chart} svg, ${sel.chart} svg *`)].map(shape),
      trendNote: text(body.querySelector(sel.note)), tera: text(body.querySelector(sel.tera)),
    },
  };
}
