// Mounts the shared header and footer (#128, M4) as React islands on a page: <div id="app-header" data-page>
// and <footer id="app-footer">. The page's own script and content are untouched (M5 migrates them; a migrated page
// mounts the shell from its own entry).
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "../../styles/shell.css";
import { AppFooter } from "./AppFooter";
import { AppHeader } from "./AppHeader";
import { isPageId } from "./nav";
import type { ThemeStorage } from "./theme";

// localStorage itself can throw (blocked storage): read it inside the guarded calls of theme.ts.
// The remembered choice is applied before first paint by the inline head script (THEME_BOOT_SCRIPT).
const storage: ThemeStorage = { setItem: (k, v) => window.localStorage.setItem(k, v) };

const header = document.getElementById("app-header");
const footer = document.getElementById("app-footer");   // same page as the header
const page = header?.dataset.page;
if (!header || !footer || !isPageId(page)) {
  console.error(`[shell] missing #app-header / #app-footer or unknown data-page ${JSON.stringify(page)}`);
} else if (page !== "calc" && page !== "team") {
  // the React pages (M5: duos #136, insights #138, meta #153) mount the shell from their own entry, src/app/pages/<page>/main.tsx
  console.error(`[shell] ${page} mounts its shell from src/app/pages/${page}/main.tsx, not from mount.tsx`);
} else {
  const osScheme = window.matchMedia?.("(prefers-color-scheme: dark)") ?? null;
  createRoot(header).render(<StrictMode><AppHeader page={page} storage={storage} osScheme={osScheme} /></StrictMode>);
  createRoot(footer).render(<StrictMode><AppFooter page={page} /></StrictMode>);
}
