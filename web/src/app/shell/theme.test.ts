import { describe, expect, it, vi } from "vitest";
import { THEME_BOOT_SCRIPT, THEME_KEY, effectiveTheme, storeTheme, type ThemeStorage } from "./theme";

const memory = (): ThemeStorage & { data: Record<string, string> } => {
  const data: Record<string, string> = {};
  return { data, setItem: (k, v) => { data[k] = v; } };
};
const blocked: ThemeStorage = { setItem: () => { throw new Error("SecurityError"); } };
const root = () => ({ dataset: {} as DOMStringMap });

/** Runs the inline head script against a fake localStorage and <html>. */
function boot(getItem: (k: string) => string | null) {
  const html = root();
  new Function("localStorage", "document", THEME_BOOT_SCRIPT)({ getItem }, { documentElement: html });
  return html.dataset.theme;
}

describe("theme", () => {
  it("uses the key vgc-theme, never the team store's key", () => {
    expect(THEME_KEY).toBe("vgc-theme");
  });

  it("boot script: a stored light / dark choice becomes <html data-theme>, anything else leaves the OS scheme", () => {
    expect(boot((k) => (k === THEME_KEY ? "dark" : null))).toBe("dark");
    expect(boot((k) => (k === THEME_KEY ? "light" : null))).toBe("light");
    expect(boot(() => "purple")).toBeUndefined();
    expect(boot(() => null)).toBeUndefined();
    expect(boot(() => { throw new Error("SecurityError"); })).toBeUndefined();
  });

  it("follows the OS when no choice is set, the choice otherwise", () => {
    expect(effectiveTheme(root(), true)).toBe("dark");
    expect(effectiveTheme(root(), false)).toBe("light");
    expect(effectiveTheme({ dataset: { theme: "light" } }, true)).toBe("light");
  });

  it("stores and applies a choice", () => {
    const r = root(), s = memory();
    storeTheme(r, s, "dark");
    expect([r.dataset.theme, s.data[THEME_KEY]]).toEqual(["dark", "dark"]);
  });

  it("keeps working when storage is blocked: the choice still applies for this page, with a warning", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    const r = root();
    expect(() => storeTheme(r, blocked, "dark")).not.toThrow();
    expect(r.dataset.theme).toBe("dark");
    expect(warn).toHaveBeenCalledOnce();
    warn.mockRestore();
  });
});
