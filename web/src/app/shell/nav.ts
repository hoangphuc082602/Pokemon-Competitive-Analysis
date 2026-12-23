// Site navigation (#128, M4; Gate 02: Meta Overview · Insights · Tools ▾). Relative URLs: the site lives under
// https://<user>.github.io/<repo>/ (vite base "./"); every page stays its own HTML file (ADR-023, no router).

export const PAGE_IDS = ["meta", "insights", "calc", "team", "duos", "pokemon", "speed", "compare", "method"] as const;
export type PageId = (typeof PAGE_IDS)[number];

export interface NavLink { page: PageId | null; label: string; href: string; hint?: string }

export const PRIMARY: NavLink[] = [
  { page: "meta", label: "Meta Overview", href: "./" },
  { page: "insights", label: "Insights", href: "./insights.html" },
];

/** Tools ▾. Duo counters has its own page since M5 (duos.html, Gate 02 Q2, #136). */
export const TOOLS: NavLink[] = [
  { page: "calc", label: "Damage calc", href: "./calc.html", hint: "One attack: damage range, OHKO (one-hit KO) and 2HKO (2-hit KO)" },
  { page: "team", label: "Team builder", href: "./team.html", hint: "Six members, analysis, suggestions" },
  { page: "duos", label: "Duo counters", href: "./duos.html", hint: "Top opposing duos and what beats them" },
  { page: "pokemon", label: "Pokémon explorer", href: "./pokemon.html", hint: "One form: typing, stats, abilities, moves, observed usage" },
  { page: "speed", label: "Speed analyzer", href: "./speed.html", hint: "One set's Speed against a regulation" },
  { page: "compare", label: "Team comparison", href: "./compare.html", hint: "Two teams side by side" },
  { page: "method", label: "Method & data", href: "./method.html", hint: "How the figures are computed, data sources" },
];

/** Pages that show the data snapshot date. All but the method page read manifest.json anyway (the badge's own read is then
 *  a browser-cache hit at most). */
export const SHOWS_SNAPSHOT: Record<PageId, boolean> = { meta: true, insights: true, calc: false, team: false, duos: true, pokemon: true, speed: false, compare: false, method: true };

export const isPageId = (v: unknown): v is PageId => (PAGE_IDS as readonly unknown[]).includes(v);
