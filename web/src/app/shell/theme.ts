// Light / dark choice of the header button (#128, M4; UX-12). Default = the OS scheme (no data-theme);
// a choice is <html data-theme="light|dark"> + localStorage "vgc-theme" (never the team store's key).
// Every storage access is guarded: blocked storage only means the choice is not remembered.

export const THEME_KEY = "vgc-theme";
export type Theme = "light" | "dark";
export interface ThemeStorage { setItem(key: string, value: string): void }
interface ThemeRoot { dataset: DOMStringMap }

const isTheme = (v: unknown): v is Theme => v === "light" || v === "dark";

/** Inline <head> script of every page (copied verbatim, pages.test.ts checks it): a remembered choice becomes
 *  <html data-theme> before the first paint; anything else, or blocked storage, leaves the OS scheme. */
export const THEME_BOOT_SCRIPT = `try{var t=localStorage.getItem("${THEME_KEY}");` +
  `if(t==="light"||t==="dark")document.documentElement.dataset.theme=t}catch(e){}`;

/** Follows the OS scheme while no choice is made (UX-12 "defaults to system"). */
export interface OsScheme {
  matches: boolean;
  addEventListener(type: "change", listener: (e: { matches: boolean }) => void): void;
  removeEventListener(type: "change", listener: (e: { matches: boolean }) => void): void;
}

/** The theme on screen: the choice if any, else the OS scheme. */
export function effectiveTheme(root: ThemeRoot, osPrefersDark: boolean): Theme {
  const chosen = root.dataset.theme;
  return isTheme(chosen) ? chosen : osPrefersDark ? "dark" : "light";
}

/** Apply a choice now and remember it when storage allows. */
export function storeTheme(root: ThemeRoot, storage: ThemeStorage, theme: Theme): void {
  root.dataset.theme = theme;
  try {
    storage.setItem(THEME_KEY, theme);
  } catch (e) {
    console.warn("[theme] storage blocked: the light / dark choice holds for this page only", e);
  }
}
