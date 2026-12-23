# Release v2.0: the redesigned web app (#128, M8 #184)

## Release notes

**New**
- One header on every page: page links, a Tools menu, a light / dark theme toggle (default: the system's; kept under `vgc-theme`).
- **Duo counters** (`duos.html`): the most frequent opposing duos of a regulation and band with their top counters (moved out of Insights, which keeps a teaser).
- **Pokémon Explorer** (`pokemon.html?form=&reg=&band=`): one form's mechanics (typing, base stats, abilities, moves) and, apart from them, what was observed for it (usage, win rate vs band, n); partners, matchups, Tera and the trend are a link to the Meta Overview.
- **Speed Analyzer** (`speed.html`): a set's level-50 Speed against every Pokémon of a regulation under named spreads (Pyodide, ADR-025).
- **Team Comparison** (`compare.html`): two saved or shared teams side by side.
- Damage calc: swap attacker and defender; searchable Pokémon picker (also in the team builder).
- Links between pages: species → calc / team, team member → Meta detail, `?add=` to the team builder.

**Changed**
- All pages in React + Tailwind (ADR-023); every figure and saved team of v1.0 kept (see `PARITY.md`). Team share links made by v1.0 (`#team=1.…`) are refused with a message: the format changed when Tera types were added.
- Damage calc notes shortened, the full list under "Method & caveats".
- Team builder: one "Analyse and suggest" button loads the engine once for analysis and suggestions.
- Charts have a table view; keyboard and screen-reader fixes (axe: no violations on any page, light and dark).

**Checks**
- Vitest (430), Playwright e2e (journeys, accessibility, regression at 360 / 1280 px), pytest, bundle budgets, performance targets (`PERFORMANCE.md`).
- After each deployment: `npm run smoke:live` against the live site (job `smoke` in `pages.yml`).

**Known limits**: no test with a real screen reader; the team page budget is 135 KB gzip (raised from 130 for the speed façade); UX-05, UX-08 and UX-11 are open (#198–#200); the data snapshot is still 2026-10-14.

## Release steps (owner)

1. Merge the stacked PRs into `main` in order (#185 … this one); the Pages workflow builds, deploys and runs the smoke test.
2. Check the `smoke` job is green and open the site once.
3. Tag: `git tag -a v2.0 -m "Redesigned web app" && git push origin v2.0`, then a GitHub release with the notes above.

## Rollback

The site is a static build: rolling back means deploying an older commit. Nothing in the browser is deleted, but v1.0
reads only `vgc-teams-v1` and `#team=1.…` links: teams saved or shared after the Tera change (`vgc-teams-v2`,
`#team=2.…`) do not show in v1.0 and come back when the new version is deployed again. Say so when rolling back.

1. Actions → "Deploy web app to GitHub Pages" → **Run workflow**, branch / tag **`v1.0`** (the workflow has
   `workflow_dispatch` in v1.0 too; if the `github-pages` environment only allows `main`, add the tag under
   Settings → Environments first). Or, from a clone: `git revert -m 1 <merge commit>` on `main` and push.
2. Wait for the deploy job; open the site and the calc page once (the smoke test of v2.0 is not in v1.0's workflow).
3. Open an issue with what failed; fix on a branch; release again.

Tried locally on 2026-12-22: `v1.0` checked out in a worktree, `npm ci && npm run build`, served with `vite preview`
under `/Pokemon-Competitive-Analysis/`: every page and data file answered 200, no console error, the calc page computed.
The rollback itself on GitHub Pages was not run.
