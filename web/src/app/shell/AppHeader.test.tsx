// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { manifestFixture } from "../../services/manifest.fixtures";
import { AppHeader } from "./AppHeader";
import { THEME_KEY } from "./theme";
import type { PageId } from "./nav";

afterEach(() => {
  cleanup();
  delete document.documentElement.dataset.theme;
});

const memory = () => {
  const data: Record<string, string> = {};
  return { data, setItem: (k: string, v: string) => { data[k] = v; } };
};
/** A matchMedia("(prefers-color-scheme: dark)") stand-in whose OS scheme the test can switch. */
function osScheme(matches: boolean) {
  const listeners = new Set<(e: { matches: boolean }) => void>();
  return {
    matches,
    addEventListener: (_: "change", l: (e: { matches: boolean }) => void) => { listeners.add(l); },
    removeEventListener: (_: "change", l: (e: { matches: boolean }) => void) => { listeners.delete(l); },
    switchTo(dark: boolean) { this.matches = dark; listeners.forEach((l) => l({ matches: dark })); },
  };
}
const header = (page: PageId, over: Partial<Parameters<typeof AppHeader>[0]> = {}) =>
  render(<AppHeader page={page} storage={memory()} osScheme={osScheme(false)} fetchJson={async () => manifestFixture()} {...over} />);

describe("AppHeader", () => {
  it("links every page with relative URLs and marks the current one", () => {
    header("insights");
    const nav = screen.getByRole("navigation", { name: "Pages" });
    expect(within(nav).getByRole("link", { name: "Meta Overview" }).getAttribute("href")).toBe("./");
    const current = within(nav).getByRole("link", { name: "Insights" });
    expect([current.getAttribute("href"), current.getAttribute("aria-current")]).toEqual(["./insights.html", "page"]);
    expect(within(nav).getByRole("link", { name: "Meta Overview" }).hasAttribute("aria-current")).toBe(false);
  });

  it("opens the Tools menu with the three tools, each on its own page", () => {
    header("meta");
    const tools = screen.getByRole("button", { name: /Tools/ });
    expect([tools.getAttribute("aria-haspopup"), tools.getAttribute("aria-expanded")]).toEqual(["true", "false"]);
    fireEvent.click(tools);
    expect(tools.getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByRole("link", { name: /Damage calc/ }).getAttribute("href")).toBe("./calc.html");
    expect(screen.getByRole("link", { name: /Damage calc/ }).textContent).toContain("OHKO (one-hit KO) and 2HKO (2-hit KO)");
    expect(screen.getByRole("link", { name: /Team builder/ }).getAttribute("href")).toBe("./team.html");
    expect(screen.getByRole("link", { name: /Duo counters/ }).getAttribute("href")).toBe("./duos.html");
  });

  it("closes the Tools menu on Escape (focus back on the button) and on a click outside", () => {
    header("meta");
    const tools = screen.getByRole("button", { name: /Tools/ });
    fireEvent.click(tools);
    fireEvent.keyDown(document, { key: "Escape" });
    expect(tools.getAttribute("aria-expanded")).toBe("false");
    expect(document.activeElement).toBe(tools);
    fireEvent.click(tools);
    fireEvent.mouseDown(document.body);
    expect(tools.getAttribute("aria-expanded")).toBe("false");
  });

  it("marks the Tools button current on a tool page and the tool link inside", () => {
    header("calc");
    const tools = screen.getByRole("button", { name: /Tools/ });
    expect(tools.dataset.current).toBe("true");
    fireEvent.click(tools);
    expect(screen.getByRole("link", { name: /Damage calc/ }).getAttribute("aria-current")).toBe("page");
  });


  it("marks Duo counters current on the duo page and shows the snapshot date there", async () => {
    header("duos");
    expect(await screen.findByText("Data snapshot 2026-10-14")).toBeTruthy();
    const tools = screen.getByRole("button", { name: /Tools/ });
    expect(tools.dataset.current).toBe("true");
    fireEvent.click(tools);
    const duos = screen.getByRole("link", { name: /Duo counters/ });
    expect([duos.getAttribute("href"), duos.getAttribute("aria-current")]).toEqual(["./duos.html", "page"]);
  });
  it("toggles light / dark on <html>, remembers it, and names the next theme", () => {
    const storage = memory();
    header("team", { storage, osScheme: osScheme(true) });
    const button = screen.getByRole("button", { name: "Switch to light theme" });
    fireEvent.click(button);
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(storage.data[THEME_KEY]).toBe("light");
    expect(screen.getByRole("button", { name: "Switch to dark theme" })).toBeTruthy();
  });

  it("follows the OS scheme while no choice is made, not after one", () => {
    const os = osScheme(false);
    header("meta", { osScheme: os });
    act(() => os.switchTo(true));
    expect(screen.getByRole("button", { name: "Switch to light theme" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Switch to light theme" }));
    act(() => os.switchTo(false));
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(screen.getByRole("button", { name: "Switch to dark theme" })).toBeTruthy();
  });

  it("has a menu button for small screens that shows and hides the page links", () => {
    header("meta");
    const menu = screen.getByRole("button", { name: "Menu" });
    expect(menu.getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(menu);
    expect(menu.getAttribute("aria-expanded")).toBe("true");
    expect(document.getElementById(menu.getAttribute("aria-controls")!)?.dataset.open).toBe("true");
  });

  it("shows the snapshot date on the data pages once the manifest is read, nothing on an error", async () => {
    header("meta");
    expect(await screen.findByText("Data snapshot 2026-10-14")).toBeTruthy();
    cleanup();
    header("insights", { fetchJson: async () => { throw new Error("HTTP 404"); } });
    await act(async () => {});
    expect(screen.queryByText(/Data snapshot/)).toBeNull();
  });

  it("does not read the manifest on the calc and team pages", async () => {
    let calls = 0;
    header("calc", { fetchJson: async () => { calls++; return manifestFixture(); } });
    await act(async () => {});
    expect(calls).toBe(0);
    expect(screen.queryByText(/Data snapshot/)).toBeNull();
  });
});
