// Entry of pokemon.html (#175): the shell header, the Pokémon explorer and the shell footer, one React root each. The
// view lives in the URL (?form=&reg=&band=): each pick adds a history entry; Back / Forward show that entry's view.
import { StrictMode, useCallback, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "../../../styles/shell.css";
import { DATA_BASE, sharedFetcher } from "../../../services/manifest";
import { AppFooter } from "../../shell/AppFooter";
import { AppHeader } from "../../shell/AppHeader";
import type { ThemeStorage } from "../../shell/theme";
import { PokemonPage } from "./PokemonPage";

const storage: ThemeStorage = { setItem: (k, v) => window.localStorage.setItem(k, v) };
const shared = sharedFetcher();

function PokemonRoute() {
  const [search, setSearch] = useState(() => window.location.search);
  useEffect(() => {
    const onPop = () => setSearch(window.location.search);
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);
  const navigate = useCallback((next: string) => {
    window.history.pushState(null, "", next);
    setSearch(window.location.search);
  }, []);
  return <PokemonPage fetchJson={shared} base={DATA_BASE} search={search} navigate={navigate} />;
}

const header = document.getElementById("app-header");
const root = document.getElementById("app-root");
const footer = document.getElementById("app-footer");
if (!header || !root || !footer) {
  console.error("[pokemon] missing #app-header / #app-root / #app-footer");
} else {
  const osScheme = window.matchMedia?.("(prefers-color-scheme: dark)") ?? null;
  createRoot(header).render(<StrictMode><AppHeader page="pokemon" storage={storage} osScheme={osScheme} fetchJson={shared} /></StrictMode>);
  createRoot(root).render(<StrictMode><PokemonRoute /></StrictMode>);
  createRoot(footer).render(
    <StrictMode>
      <div className="mx-auto max-w-content px-4 pb-10 pt-6 text-label text-muted [&_a]:text-primary"><AppFooter page="pokemon" /></div>
    </StrictMode>);
}
