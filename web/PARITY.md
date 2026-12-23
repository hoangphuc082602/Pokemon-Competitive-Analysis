# Feature parity with v1.0 (#183)

The redesigned app (React, #128) against the v1.0 site (tag `v1.0`). Each v1.0 feature is **passed** (kept, with the
evidence that checks it) or a **difference** (named, with the ticket where it was decided). "Parity test" = a Vitest test
that compares the new page with readings or engine answers frozen from v1.0 before its code was removed.

## Features

| v1.0 feature | Status | Evidence |
|---|---|---|
| Meta Overview: team usage per regulation × band, 15 rows a page, `p=` | passed | `MetaOverviewPage.test.tsx` (parity `v1-meta.json`); e2e `regression.e2e.ts` (`p=`) |
| Meta Overview: search (`q=`), typing and BST columns, form notes | passed | `MetaOverviewPage.test.tsx`; e2e (`q=`) |
| Meta Overview: species detail (`sp=`, `#detail`): partners, matchups, trend, Tera | passed | parity `v1-meta.json` (every block, 8 cases); e2e v1.0 README link |
| Meta Overview: unrated-share notice, regulation labels | passed | `MetaOverviewPage.test.tsx` |
| Meta Overview: method notes | difference | Moved to `method.html`, verbatim but for the "Click a Pokémon…" instruction (#212, owner decision), an ⓘ links to each; `MethodPage.test.tsx` compares the text |
| Trend chart tooltips | difference | Approved #152: HTML tooltip kept; #181: chart roles changed for screen readers (`withChartRoles` in the parity test) |
| Insights: four findings, figures, charts, tooltips, links | passed | `InsightsPage.test.tsx` (parity `v1-insights.json`) |
| Insights: duo counters section | difference | Moved to `duos.html`, Insights keeps a teaser (UX-14, #136 / #138) |
| Duo counters: duos, counters, n, scope note | passed | `DuosPage.test.tsx` (`v1-duo-notes.txt`) |
| Damage calc: every v1.0 scenario's figures | passed | `CalcPage.test.tsx` (parity `v1-calc.json`, real engine answers); e2e default attack = Python |
| Damage calc: notes and banner | difference | Short notes (UX-02, #163); the method text moved to `method.html#damage-calc`, reached through ⓘ, one caveat line and one rules line stay (#214, owner decisions); `MethodPage.test.tsx` checks every v1.0 limit and mechanic is still named |
| Damage calc: fill a side from a saved team, `#attacker=` / `#defender=` links | passed | `CalcPage.test.tsx`; e2e `regression.e2e.ts` |
| Team builder: six members, set editor, item clause | passed | `TeamPage.test.tsx` |
| Team builder: save / open / delete named teams (`vgc-teams-v2`, v1 teams read) | passed | `team.test.ts`; e2e v1 and v2 saved teams |
| Team builder: share link `#team=2.…` | passed | `TeamPage.test.tsx` (parity link and paste); e2e |
| Team builder: share links made by v1.0 (`#team=1.…`, `LINK_VERSION = 1`) | difference | Refused with a message ("made before Tera types were stored"): the Tera type was added to the link format after v1.0; teams **saved** by v1.0 (`vgc-teams-v1`) still open. e2e checks the refusal with a synthetic v1 link, not one recorded from v1.0 |
| Team builder: Showdown paste | passed | `TeamPage.test.tsx` (same paste as v1.0); `showdown.test.ts` |
| Team builder: analysis (speed tiers, roles, type table, synergy) | passed | `TeamEngine.test.tsx` (parity `v1-team.json` on real engine answers) |
| Team builder: suggestions and swaps | passed | `TeamEngine.test.tsx`, `Suggestions.test.tsx` (parity `v1-team.json`) |
| Team builder: meta duos panel | passed | `DuoPanel.test.tsx` (parity `v1-team.json`) |
| Team builder: explanatory notes | difference | One scope line and one caveat per block; the notes moved to `method.html` (`#team-analysis`, `#suggestions`, `#team-duos`), reached through ⓘ (#213, owner decision); `MethodPage.test.tsx` checks the v1.0 texts |
| Team builder: one engine load for analysis and suggestions | difference | One "Analyse and suggest" button (UX-06, #169) |
| Footers (sources, licences, Pyodide) | passed | `AppFooter.test.tsx` (v1.0 text word for word; a sprite credit line added on calc and team, #215) |
| Light pages never load Pyodide | passed | `check:bundle`; e2e `pages.e2e.ts` (no Pyodide request) |

New since v1.0 (no v1.0 counterpart): header with Tools menu and theme toggle, calc swap (#173), searchable picker
(#174), Pokémon explorer (#175, #176), Speed analyzer (#177), Team comparison (#178), cross-page links (#171), Method & data page and ⓘ tips (#212),
Pokémon sprites in the set editor of the calc, team builder and Speed analyzer (#215, `sprites.e2e.ts`).

## Visual and state checks (e2e `regression.e2e.ts`)

- Every page at 360×800 and 1280×800, light and dark: the theme applies, the page itself never scrolls sideways (wide
  tables scroll in their own box), screenshots attached to the Playwright report for review.
- Loading (data delayed), error (a data file answering 500) and empty states shown on every page.
- Found and fixed here: the Pokémon explorer scrolled sideways at 360 px (its stats table widened the grid).

## UX backlog review

| Item | Status |
|---|---|
| UX-01 … UX-04, UX-06, UX-07, UX-09, UX-10, UX-12, UX-13, UX-14 | done (M4–M7) |
| UX-05 searchable modelled / not modelled list | ticketed #198 (owner to decide) |
| UX-08 skeleton loading states | ticketed #199 (text loading states exist; owner to decide) |
| UX-11 sticky first column, column priority | ticketed #200 (sticky header done; owner to decide) |
