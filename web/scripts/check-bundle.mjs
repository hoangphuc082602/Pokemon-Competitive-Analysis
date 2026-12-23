// Bundle budget per page (#128, M3; master plan "Recorded decisions — M3 plan"). Run after `npm run build`.
// For every dist/*.html: follow its scripts and every chunk they import (static, dynamic, Vite's preload map),
// sum the gzip size, compare with the page's budget, and check that no light page reaches the Python engine
// (ADR-014 / ADR-018). A built page without a budget below fails, so a new entry cannot skip the check.
import { readFileSync, readdirSync, existsSync } from "node:fs";
import { gzipSync } from "node:zlib";
import { join, dirname, normalize } from "node:path";
import { fileURLToPath } from "node:url";

const KB = 1024;
/** Budget (gzip bytes of JS) and whether the page may load the Python engine (calc, team: ADR-014 / ADR-018; speed, compare: ADR-025). */
export const BUDGETS = {
  "index.html": { maxGzipBytes: 90 * KB, mayLoadEngine: false },
  "insights.html": { maxGzipBytes: 90 * KB, mayLoadEngine: false },
  "duos.html": { maxGzipBytes: 90 * KB, mayLoadEngine: false },
  "pokemon.html": { maxGzipBytes: 90 * KB, mayLoadEngine: false },
  "method.html": { maxGzipBytes: 90 * KB, mayLoadEngine: false },
  "speed.html": { maxGzipBytes: 130 * KB, mayLoadEngine: true },   // engine on request (ADR-025)
  "compare.html": { maxGzipBytes: 130 * KB, mayLoadEngine: true },   // engine on request (ADR-025)
  "calc.html": { maxGzipBytes: 130 * KB, mayLoadEngine: true },
  // 135 KB since #177: the shared header and footer list two more pages; team code unchanged (owner auto-approval, #177)
  "team.html": { maxGzipBytes: 135 * KB, mayLoadEngine: true },
};
/** A chunk holding either is the engine: engine.ts's Pyodide URL, or the bundled façade source (ENGINE_FILES). */
export const ENGINE_MARKERS = ["cdn.jsdelivr.net/pyodide", "def calculate_json("];

const asPosix = (p) => normalize(p).replace(/\\/g, "/");

/** Every .js file (path under dist/) a page loads: its <script src> / modulepreload, then the chunks they
 *  import ("./x.js", static or dynamic) and Vite's preload map ("assets/x.js"), transitively, each once. */
export function pageChunks(html, read) {
  const seen = new Set();
  const queue = [...html.matchAll(/(?:src|href)="\.\/(assets\/[^"]+\.js)"/g)].map((m) => m[1]);
  while (queue.length) {
    const file = queue.pop();
    if (seen.has(file)) continue;
    seen.add(file);
    const code = read(file);
    for (const [, rel] of code.matchAll(/["'`]\.\/([\w.-]+\.js)["'`]/g)) queue.push(asPosix(join(dirname(file), rel)));
    for (const [, fromRoot] of code.matchAll(/["'`](assets\/[\w.-]+\.js)["'`]/g)) queue.push(fromRoot);
  }
  return [...seen];
}

/** One result per built page: gzip size, engine reached, and why it fails (null = ok). */
export function checkPages(pages, read, gzipBytes) {
  return pages.map((page) => {
    const budget = BUDGETS[page];
    const chunks = pageChunks(read(page), read);
    const size = chunks.reduce((sum, f) => sum + gzipBytes(f), 0);
    const engine = chunks.some((f) => ENGINE_MARKERS.some((marker) => read(f).includes(marker)));
    const failure = !budget ? "no budget in scripts/check-bundle.mjs BUDGETS"
      : size > budget.maxGzipBytes ? `over budget (${budget.maxGzipBytes / KB} KB)`
      : engine && !budget.mayLoadEngine ? "light page must not load the Python engine"
      : null;
    return { page, size, chunks: chunks.length, engine, budget, failure };
  });
}

function main() {
  const dist = join(dirname(fileURLToPath(import.meta.url)), "..", "dist");
  if (!existsSync(dist)) { console.error("dist/ not found: run `npm run build` first"); process.exit(2); }
  const read = (f) => readFileSync(join(dist, f), "utf8");
  const gzipBytes = (f) => gzipSync(readFileSync(join(dist, f))).length;
  const pages = readdirSync(dist).filter((f) => f.endsWith(".html")).sort();
  const missing = Object.keys(BUDGETS).filter((p) => !pages.includes(p));
  const results = checkPages(pages, read, gzipBytes);
  for (const r of results) {
    console.log(`${r.failure ? "FAIL" : "ok  "} ${r.page.padEnd(16)} ${(r.size / KB).toFixed(1).padStart(6)} KB gzip JS` +
      `${r.budget ? ` / budget ${r.budget.maxGzipBytes / KB} KB` : ""} · ${r.chunks} chunks · engine ${r.engine ? "yes" : "no"}` +
      `${r.failure ? ` — ${r.failure}` : ""}`);
  }
  for (const p of missing) console.log(`FAIL ${p.padEnd(16)} listed in BUDGETS but not built`);
  process.exit(results.some((r) => r.failure) || missing.length ? 1 : 0);
}

if (process.argv[1] && fileURLToPath(import.meta.url) === normalize(process.argv[1])) main();
