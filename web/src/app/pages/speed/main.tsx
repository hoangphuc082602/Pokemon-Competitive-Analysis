// Entry of speed.html (#177): the shell header, the Speed analyzer and the shell footer, one React root each. The Python
// engine is downloaded only when the visitor asks for the comparison (ADR-025).
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "../../../styles/shell.css";
import { loadSpeedEngine } from "../../../speed-engine";
import { DATA_BASE, sharedFetcher } from "../../../services/manifest";
import { AppFooter } from "../../shell/AppFooter";
import { AppHeader } from "../../shell/AppHeader";
import type { ThemeStorage } from "../../shell/theme";
import { SpeedPage } from "./SpeedPage";

const storage: ThemeStorage = { setItem: (k, v) => window.localStorage.setItem(k, v) };
const shared = sharedFetcher();

const header = document.getElementById("app-header");
const root = document.getElementById("app-root");
const footer = document.getElementById("app-footer");
if (!header || !root || !footer) {
  console.error("[speed] missing #app-header / #app-root / #app-footer");
} else {
  const osScheme = window.matchMedia?.("(prefers-color-scheme: dark)") ?? null;
  createRoot(header).render(<StrictMode><AppHeader page="speed" storage={storage} osScheme={osScheme} fetchJson={shared} /></StrictMode>);
  createRoot(root).render(<StrictMode><SpeedPage fetchJson={shared} base={DATA_BASE} loadEngine={loadSpeedEngine} /></StrictMode>);
  createRoot(footer).render(
    <StrictMode>
      <div className="mx-auto max-w-content px-4 pb-10 pt-6 text-label text-muted [&_a]:text-primary"><AppFooter page="speed" /></div>
    </StrictMode>);
}
