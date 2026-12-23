// Entry of team.html (#170): the shell header, the Team builder and the shell footer, one React root each. Share links
// (#team=…) arrive in the fragment and leave it once opened; the Python engine loads only when the visitor asks.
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
import type { HashSource } from "../calc/CalcPage";
import { TeamPage } from "./TeamPage";

const storage: ThemeStorage = { setItem: (k, v) => window.localStorage.setItem(k, v) };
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
  console.error("[team] missing #app-header / #app-root / #app-footer");
} else {
  const osScheme = window.matchMedia?.("(prefers-color-scheme: dark)") ?? null;
  createRoot(header).render(<StrictMode><AppHeader page="team" storage={storage} osScheme={osScheme} /></StrictMode>);
  createRoot(root).render(
    <StrictMode>
      <TeamPage fetchJson={sharedFetcher()} base={DATA_BASE} storage={browserStorage} hash={hash} loadEngine={loadEngine}
        pageUrl={() => `${window.location.origin}${window.location.pathname}`} confirm={(m) => window.confirm(m)}
        copy={(text) => navigator.clipboard?.writeText(text)} calcUrl="./calc.html" query={browserQuery()} />
    </StrictMode>);
  createRoot(footer).render(
    <StrictMode>
      <div className="mx-auto max-w-content px-4 pb-10 pt-6 text-label text-muted [&_a]:text-primary"><AppFooter page="team" /></div>
    </StrictMode>);
}
