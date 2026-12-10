// Site navigation (#128, M4; Gate 02: Meta Overview · Insights · Tools ▾). Relative URLs: the site lives under
// https://<user>.github.io/<repo>/ (vite base "./"); every page stays its own HTML file (ADR-023, no router).

export const PAGE_IDS = ["meta", "insights", "calc", "team"] as const;
export type PageId = (typeof PAGE_IDS)[number];

export interface NavLink { page: PageId | null; label: string; href: string; hint?: string }

export const PRIMARY: NavLink[] = [
  { page: "meta", label: "Meta Overview", href: "./" },
  { page: "insights", label: "Insights", href: "./insights.html" },
];

/** Tools ▾. Duo counters: the Insights section until its own page (duos.html, Gate 02 Q2) lands in M5. */
export const TOOLS: NavLink[] = [
  { page: "calc", label: "Damage calc", href: "./calc.html", hint: "One attack: damage range, OHKO (one-hit KO) and 2HKO (2-hit KO)" },
  { page: "team", label: "Team builder", href: "./team.html", hint: "Six members, analysis, suggestions" },
  { page: null, label: "Duo counters", href: "./insights.html#duos", hint: "Top opposing duos and what beats them" },
];

/** Pages that read manifest.json anyway (the badge's own read is then a browser-cache hit at most). */
export const SHOWS_SNAPSHOT: Record<PageId, boolean> = { meta: true, insights: true, calc: false, team: false };

export const isPageId = (v: unknown): v is PageId => (PAGE_IDS as readonly unknown[]).includes(v);
