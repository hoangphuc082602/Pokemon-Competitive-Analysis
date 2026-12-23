// Shared e2e helpers (#180): every page is opened with a console and network watch; a test fails on a console error,
// a page error or a failed same-site request, and can assert that no Pyodide file was requested.
import { test as base, expect, type Page, type Request } from "@playwright/test";
import { SPRITE_HOST } from "../src/components/pokemon-editor/Sprite";

export const PYODIDE = "cdn.jsdelivr.net/pyodide";

/** The e2e project answers the sprite host (#215) with this empty image, so CI does not depend on it. */
export const SPRITE_RESPONSE = { contentType: "image/svg+xml", body: '<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96"/>' };

export interface Watch {
  errors: string[];
  pyodideRequests: string[];
  /** Same-site requests under way: wait for none before leaving a page, or the browser cancels them (a watch error). */
  pending: Set<Request>;
}

export const test = base.extend<{ watch: Watch }>({
  context: async ({ context }, use, info) => {
    if (info.project.name === "e2e") await context.route(`${SPRITE_HOST}**`, (route) => route.fulfill(SPRITE_RESPONSE));
    await use(context);   // perf and the live smoke test load the real images
  },
  watch: async ({ page, baseURL }, use) => {
    const watch: Watch = { errors: [], pyodideRequests: [], pending: new Set() };
    const site = new URL(baseURL ?? "http://127.0.0.1").origin;   // the site under test: local preview or the live site (#184)
    page.on("console", (m) => { if (m.type() === "error") watch.errors.push(`console: ${m.text()}`); });
    page.on("pageerror", (e) => watch.errors.push(`page: ${e.message}`));
    page.on("request", (r) => { if (r.url().includes(PYODIDE)) watch.pyodideRequests.push(r.url()); });
    page.on("request", (r) => { if (r.url().startsWith(site)) watch.pending.add(r); });
    page.on("requestfinished", (r) => watch.pending.delete(r));
    page.on("requestfailed", (r) => { watch.pending.delete(r); if (r.url().startsWith(site)) watch.errors.push(`request failed: ${r.url()}`); });
    page.on("response", (r) => { if (r.url().startsWith(site) && r.status() >= 400) watch.errors.push(`HTTP ${r.status()}: ${r.url()}`); });
    await use(watch);
    expect(watch.errors, "console / page / request errors").toEqual([]);
  },
});

export { expect };

/** The page's main content, once its first heading is shown. */
export async function open(page: Page, path: string, heading: string | RegExp) {
  await page.goto(path);
  await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
}
