// Entry of duos.html (#136): the shell header and the Duo counters page, one React root each, no footer.
// Header and page share one fetcher that keeps each answer, so manifest.json is read once (M4 decision 2a).
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "../../../styles/shell.css";
import type { FetchJson } from "../../../data";
import { fetchJson } from "../../../services/manifest";
import { AppHeader } from "../../shell/AppHeader";
import type { ThemeStorage } from "../../shell/theme";
import { DuosPage } from "./DuosPage";

const storage: ThemeStorage = { setItem: (k, v) => window.localStorage.setItem(k, v) };
const answers = new Map<string, Promise<unknown>>();
const shared: FetchJson = (url) => {
  if (!answers.has(url)) answers.set(url, fetchJson(url).catch((e: unknown) => { answers.delete(url); throw e; }));
  return answers.get(url)!;
};

const header = document.getElementById("app-header");
const root = document.getElementById("app-root");
if (!header || !root) {
  console.error("[duos] missing #app-header / #app-root");
} else {
  const osScheme = window.matchMedia?.("(prefers-color-scheme: dark)") ?? null;
  createRoot(header).render(<StrictMode><AppHeader page="duos" storage={storage} osScheme={osScheme} fetchJson={shared} /></StrictMode>);
  createRoot(root).render(<StrictMode><DuosPage fetchJson={shared} /></StrictMode>);
}
