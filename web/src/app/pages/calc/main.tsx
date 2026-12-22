// Entry of calc.html (#163): the shell header, the damage calc and the shell footer, one React root each. The page loads
// the Python engine as it opens (ADR-014). A Team builder link arrives in the fragment and leaves it once opened.
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "../../../styles/shell.css";
import { loadEngine } from "../../../engine";
import { DATA_BASE, sharedFetcher } from "../../../services/manifest";
import { browserStorage } from "../../../team";
import { browserQuery } from "../../links";
import { AppFooter } from "../../shell/AppFooter";
import { AppHeader } from "../../shell/AppHeader";
import type { ThemeStorage } from "../../shell/theme";
import { CalcPage, type HashSource } from "./CalcPage";

const storage: ThemeStorage = { setItem: (k, v) => window.localStorage.setItem(k, v) };
const shared = sharedFetcher();
const hash: HashSource = {
  read: () => window.location.hash,
  clear: () => window.history.replaceState(null, "", window.location.pathname + window.location.search),
  subscribe: (onChange) => {
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  },
};

const header = document.getElementById("app-header");
const root = document.getElementById("app-root");
const footer = document.getElementById("app-footer");
if (!header || !root || !footer) {
  console.error("[calc] missing #app-header / #app-root / #app-footer");
} else {
  const osScheme = window.matchMedia?.("(prefers-color-scheme: dark)") ?? null;
  createRoot(header).render(<StrictMode><AppHeader page="calc" storage={storage} osScheme={osScheme} /></StrictMode>);
  createRoot(root).render(
    <StrictMode><CalcPage fetchJson={shared} base={DATA_BASE} loadEngine={loadEngine} storage={browserStorage} hash={hash} query={browserQuery()} /></StrictMode>);
  createRoot(footer).render(
    <StrictMode>
      <div className="mx-auto max-w-content px-4 pb-10 pt-6 text-label text-muted [&_a]:text-primary"><AppFooter page="calc" /></div>
    </StrictMode>);
}
