// Entry of compare.html (#178): the shell header, the Team comparison and the shell footer, one React root each. The
// Python engine is downloaded only when the visitor asks for the comparison (ADR-025). Saved teams are only read.
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "../../../styles/shell.css";
import { loadEngine } from "../../../engine";
import { DATA_BASE, sharedFetcher } from "../../../services/manifest";
import { browserStorage, createTeamStore } from "../../../team";
import { AppFooter } from "../../shell/AppFooter";
import { AppHeader } from "../../shell/AppHeader";
import type { ThemeStorage } from "../../shell/theme";
import { ComparePage } from "./ComparePage";

const storage: ThemeStorage = { setItem: (k, v) => window.localStorage.setItem(k, v) };
const shared = sharedFetcher();
const teams = createTeamStore(browserStorage);

const header = document.getElementById("app-header");
const root = document.getElementById("app-root");
const footer = document.getElementById("app-footer");
if (!header || !root || !footer) {
  console.error("[compare] missing #app-header / #app-root / #app-footer");
} else {
  const osScheme = window.matchMedia?.("(prefers-color-scheme: dark)") ?? null;
  createRoot(header).render(<StrictMode><AppHeader page="compare" storage={storage} osScheme={osScheme} fetchJson={shared} /></StrictMode>);
  createRoot(root).render(<StrictMode><ComparePage fetchJson={shared} base={DATA_BASE} store={{ list: () => teams.list() }} loadEngine={loadEngine} /></StrictMode>);
  createRoot(footer).render(
    <StrictMode>
      <div className="mx-auto max-w-content px-4 pb-10 pt-6 text-label text-muted [&_a]:text-primary"><AppFooter page="compare" /></div>
    </StrictMode>);
}
