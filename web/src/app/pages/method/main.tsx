// Entry of method.html (#212): the shell header, the method page and the shell footer, one React root each.
// Only the header reads a data file (manifest.json, for the snapshot date).
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "../../../styles/shell.css";
import { AppFooter } from "../../shell/AppFooter";
import { AppHeader } from "../../shell/AppHeader";
import type { ThemeStorage } from "../../shell/theme";
import { MethodPage } from "./MethodPage";

const storage: ThemeStorage = { setItem: (k, v) => window.localStorage.setItem(k, v) };

const header = document.getElementById("app-header");
const root = document.getElementById("app-root");
const footer = document.getElementById("app-footer");
if (!header || !root || !footer) {
  console.error("[method] missing #app-header / #app-root / #app-footer");
} else {
  const osScheme = window.matchMedia?.("(prefers-color-scheme: dark)") ?? null;
  createRoot(header).render(<StrictMode><AppHeader page="method" storage={storage} osScheme={osScheme} /></StrictMode>);
  createRoot(root).render(<StrictMode><MethodPage hash={window.location.hash} /></StrictMode>);
  createRoot(footer).render(
    <StrictMode>
      <div className="mx-auto max-w-content px-4 pb-10 pt-6 text-label text-muted [&_a]:text-primary"><AppFooter page="method" /></div>
    </StrictMode>);
}
