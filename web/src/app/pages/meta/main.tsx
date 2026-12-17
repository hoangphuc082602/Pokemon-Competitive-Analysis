// Entry of index.html (#153): the shell header, the Meta Overview and the shell footer, one React root each.
// Header and page share one fetcher that keeps each answer, so manifest.json is read once (M4 decision 2a).
// The page writes its view with replaceState (no history entries, as v1.0); a fragment the visitor types comes back in.
import { StrictMode, useCallback, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "../../../styles/shell.css";
import { sharedFetcher } from "../../../services/manifest";
import { AppFooter } from "../../shell/AppFooter";
import { AppHeader } from "../../shell/AppHeader";
import type { ThemeStorage } from "../../shell/theme";
import { MetaOverviewPage } from "./MetaOverviewPage";

const storage: ThemeStorage = { setItem: (k, v) => window.localStorage.setItem(k, v) };
const shared = sharedFetcher();

function MetaRoute() {
  const [hash, setHash] = useState(() => window.location.hash);
  useEffect(() => {
    const onHash = () => setHash(window.location.hash);
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);
  const replaceUrl = useCallback((url: string) => {
    window.history.replaceState(null, "", url);
    setHash(window.location.hash);   // replaceState fires no hashchange: keep the page's own moves too
  }, []);
  return <MetaOverviewPage fetchJson={shared} search={window.location.search} hash={hash} replaceUrl={replaceUrl} />;
}

const header = document.getElementById("app-header");
const root = document.getElementById("app-root");
const footer = document.getElementById("app-footer");
if (!header || !root || !footer) {
  console.error("[meta] missing #app-header / #app-root / #app-footer");
} else {
  const osScheme = window.matchMedia?.("(prefers-color-scheme: dark)") ?? null;
  createRoot(header).render(<StrictMode><AppHeader page="meta" storage={storage} osScheme={osScheme} fetchJson={shared} /></StrictMode>);
  createRoot(root).render(<StrictMode><MetaRoute /></StrictMode>);
  createRoot(footer).render(
    <StrictMode>
      <div className="mx-auto max-w-content px-4 pb-10 pt-6 text-label text-muted [&_a]:text-primary"><AppFooter page="meta" /></div>
    </StrictMode>);
}
