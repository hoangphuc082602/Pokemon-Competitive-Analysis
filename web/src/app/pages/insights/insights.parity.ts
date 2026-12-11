// Test helper (#138): what a visitor sees of each Insights finding, as plain data, so the React page can be compared
// with the v1.0 page (v1-insights.json, taken from the hand-built page on the fixtures before it was removed).
// Text is compared with whitespace squashed; chart geometry element by element (tag, attributes, text, fill). Class
// names differ (v1.0 CSS classes, Tailwind tokens now), so only what they encode is compared: a hollow dot, and the
// tone (up / down / muted) of a value.

export interface FindingSnapshot {
  id: string;
  title: string;
  meta: [string, string][];
  how: string;
  parts: string[];
  links: [string, string][];
  chart: { aria: string | null; viewBox: string | null; legend: string[]; shapes: string[] } | { empty: string };
}

const squash = (s: string | null | undefined) => (s ?? "").replace(/\s+/g, " ").trim();
const SKIP = new Set(["class", "style", "fill"]);

function shape(e: Element): string {
  const attrs = [...e.attributes].filter((a) => !SKIP.has(a.name)).map((a) => `${a.name}=${a.value}`).sort();
  // a colour set as an attribute or as an inline style counts the same
  const fill = (e.getAttribute("fill") ?? /fill:\s*([^;]+)/.exec(e.getAttribute("style") ?? "")?.[1] ?? "").trim().toLowerCase();
  const cls = e.getAttribute("class") ?? "";
  const hollow = e.tagName === "circle" && /\b(low|fill-surface)\b/.test(cls) ? " hollow" : "";
  // v1.0: "value up|down|muted"; now: the value classes (tabular-nums) with fill-up / fill-down / fill-muted
  const tone = e.tagName !== "text" ? null : /\bvalue\b/.test(cls) ? /\b(up|down|muted)\b/.exec(cls)?.[1]
    : /tabular-nums/.test(cls) ? /\bfill-(up|down|muted)\b/.exec(cls)?.[1] : null;
  const own = e.tagName === "text" || e.tagName === "title" ? ` "${squash(e.textContent)}"` : "";
  return `${e.tagName}${attrs.length ? ` ${attrs.join(" ")}` : ""}${fill ? ` fill=${fill}` : ""}${hollow}${tone ? ` tone=${tone}` : ""}${own}`;
}

/** The finding sections of a page (each a <section> with an id and an <h2>), in order. */
export function snapshotFindings(root: ParentNode, ids: string[]): FindingSnapshot[] {
  return ids.map((id) => {
    const sec = root.querySelector(`section#${id}`);
    if (!sec) throw new Error(`no section #${id}`);
    const dts = [...sec.querySelectorAll("dt")], dds = [...sec.querySelectorAll("dd")];
    const svg = sec.querySelector("svg");
    const how = [...sec.querySelectorAll("p")].find((p) => p.textContent?.startsWith("How to read:"));
    const parts = [...sec.querySelectorAll("p")].filter((p) => /^(Fact|Calculation|Interpretation|Caution)\./.test(p.textContent ?? ""));
    const links = [...sec.querySelectorAll("a")].map((a): [string, string] => [squash(a.textContent), a.getAttribute("href") ?? ""]);
    return {
      id,
      title: squash(sec.querySelector("h2")?.textContent),
      meta: dts.map((dt, i): [string, string] => [squash(dt.textContent), squash(dds[i]?.textContent)]),
      how: squash(how?.textContent),
      parts: parts.map((p) => squash(p.textContent)),
      links,
      chart: svg ? {
        aria: svg.getAttribute("aria-label"),
        viewBox: svg.getAttribute("viewBox"),
        legend: [...sec.querySelectorAll("[data-legend-item]")].map((x) => squash(x.textContent)),
        shapes: [...svg.querySelectorAll("*")].map(shape),
      } : { empty: squash(sec.querySelector("p")?.textContent) },
    };
  });
}

export const FINDING_IDS = ["band-shift", "lift", "tera", "popularity"];
