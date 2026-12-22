# Web app performance baseline and targets (#182)

Measured 2026-12-22 with `cd web && npm run build && npm run perf` (Playwright, `e2e/perf.e2e.ts`).

**Setup.** Windows 11 laptop, Chromium (Playwright 1.66.1), built site served by `vite preview` on the loopback under
`/Pokemon-Competitive-Analysis/`; Pyodide 0.26.4 from the jsDelivr CDN over the real network. *Cold* = a new browser
context (empty cache), *warm* = the same page reloaded. No throttling unless stated. Times are from the navigation start.
"Data in" = when the last data file (calc: the last Pyodide file) arrived, after the network went idle with no
"Loading…" left. The JS heap comes from Chromium's `performance.memory`, which is rounded (coarse: ±1 MB buckets).

## Baseline

| Page | Cache | DOMContentLoaded (ms) | Data in (ms) | JS transferred (KB) | Data transferred (KB) | JS heap (MB) |
|---|---|---:|---:|---:|---:|---:|
| index.html (Meta Overview) | cold / warm | 70 / 18 | 152 / 36 | 93 / 4 | 148 / 2 | 10 |
| insights.html | cold / warm | 47 / 14 | 133 / 36 | 87 / 3 | 219 / 2 | 11 |
| duos.html | cold / warm | 48 / 14 | 103 / 34 | 81 / 2 | 30 / 1 | 10 |
| pokemon.html (Incineroar, Reg I) | cold / warm | 51 / 25 | 156 / 63 | 90 / 4 | 112 / 1 | 10 |
| team.html | cold / warm | 56 / 27 | 148 / 64 | 137 / 4 | 87 / 1 | 10 |
| speed.html (engine not loaded) | cold / warm | 38 / 20 | 91 / 30 | 127 / 4 | 81 / 0 | 10 |
| compare.html (engine not loaded) | cold / warm | 40 / 17 | 94 / 28 | 124 / 3 | 81 / 0 | 10 |
| calc.html (engine loads on open) | cold / warm | 50 / 21 | 663 / 140 | 364 / 4 | 81 / 0 | 23 |

Throttled (Fast 3G: 1.6 Mbit/s down, 750 kbit/s up, 150 ms RTT; CPU ×4; one context, so the shared JS of the first page
is cached for the next two):

| Page | DOMContentLoaded (ms) | Data in (ms) |
|---|---:|---:|
| index.html | 1,008 | 2,346 |
| insights.html | 567 | 2,089 |
| pokemon.html | 755 | 1,830 |

Engine and interaction:

| Measure | Value |
|---|---:|
| calc.html: open to first result, cold (Pyodide download + start-up + one calculation) | 2,589 ms |
| calc.html: one recalculation (swap attacker and defender) | 69 ms |
| speed.html: "Compare Speed" to result, Pyodide in the HTTP cache | 1,463 ms |
| JS heap after the engine ran | 36 MB |
| Meta Overview: type in the search, table filtered (all rows of a band) | 30 ms |

Bundle budgets (gzip JS per page, `npm run check:bundle`, enforced in CI): light pages 90 KB (index 88.0, insights 83.9,
duos 78.3, pokemon 85.0); engine pages 130 KB (calc 123.5, speed 121.3, compare 120.0) and team 135 KB (131.8). The
Pyodide runtime itself is downloaded from the CDN and is not part of the budget.

## Targets (set from this baseline, #182; approved by the AI under the owner's delegation for the M6–M8 batch, owner to confirm)

Checked by `npm run perf` (`PERF_TARGETS` in `e2e/perf.e2e.ts`), on the setup above:

| Target | Value | Baseline margin |
|---|---:|---|
| Data in, cold, every light page | < 3,000 ms | worst 156 ms |
| Data in, cold, Fast 3G + CPU ×4 | < 8,000 ms | worst 2,346 ms |
| JS heap after load (light pages) | < 60 MB | 10–11 MB |
| Engine ready + first result, cold | < 30,000 ms | 2,589 ms |
| One calculation | < 1,500 ms | 69 ms |
| Bundle budgets | as above | index.html has the least room (88.0 of 90 KB) |

No page misses a target, so nothing is fixed here. Watch item: index.html is within 2 KB of its budget; the next feature
on a light page should first move shared code out of its initial chunks.

Not measured: a real mobile device, Safari / Firefox, the GitHub Pages CDN itself (the site was served locally), and a
precise heap profile (Chromium rounds `performance.memory`).
