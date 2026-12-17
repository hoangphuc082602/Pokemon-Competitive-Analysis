// @vitest-environment jsdom
// The real index.html with its entry (#153): what an old link opens, and what the page does with the address bar.
import { act, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import indexHtml from "../../../../index.html?raw";
import { DATA_BASE } from "../../../services/manifest";
import { BASE, fixtureFetcher } from "./meta.fixtures";

const scrolled: Element[] = [];
beforeEach(() => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  scrolled.length = 0;
  Element.prototype.scrollIntoView = function (this: Element) { scrolled.push(this); };
});
afterEach(() => { vi.unstubAllGlobals(); window.history.replaceState(null, "", "/"); });

async function open(url: string) {
  vi.resetModules();
  document.body.innerHTML = new DOMParser().parseFromString(indexHtml, "text/html").body.innerHTML;
  window.history.replaceState(null, "", url);
  const { fetchJson, calls } = fixtureFetcher();
  vi.stubGlobal("fetch", async (u: string) => ({ ok: true, status: 200, json: () => fetchJson(BASE + u.slice(DATA_BASE.length)) }));
  await act(async () => { await import("./main"); });
  await screen.findByRole("region", { name: "Team usage table" });
  return calls;
}

it("an old link opens its view and lands on the detail; header, page and footer are there; the manifest is read once", async () => {
  const calls = await open("/?reg=r1&band=all&p=2&sp=1#detail");
  expect(within(screen.getByRole("navigation", { name: "Team usage pages" })).getByRole("button", { current: "page" }).textContent).toBe("2");
  await waitFor(() => expect(scrolled.map((e) => e.id)).toEqual(["detail"]));
  expect(window.location.search + window.location.hash).toBe("?reg=r1&band=all&p=2&sp=1#detail");
  expect(document.querySelector("#app-header nav")).toBeTruthy();
  expect(document.querySelector("#app-footer")!.textContent).toContain("Non-commercial fan project");
  expect(calls.filter((u) => u === `${BASE}manifest.json`)).toHaveLength(1);
});

it("keeps a fragment the visitor types, even one the page had already left", async () => {
  await open("/?reg=r1&band=all&sp=1#detail");
  await waitFor(() => expect(scrolled).toHaveLength(1));
  act(() => screen.getByRole("link", { name: "Tera" }).click());
  await waitFor(() => expect(window.location.hash).toBe("#d-tera"));
  await act(async () => {
    window.location.hash = "#detail";
    await new Promise((r) => window.addEventListener("hashchange", r, { once: true }));
  });
  act(() => screen.getByRole("button", { name: "Next page" }).click());
  await waitFor(() => expect(window.location.search + window.location.hash).toBe("?reg=r1&band=all&p=2&sp=1#detail"));
});
