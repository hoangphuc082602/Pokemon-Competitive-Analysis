// Shared site header (#128, M4; M2 §6): brand, primary nav, Tools ▾ menu, snapshot badge, light / dark button,
// and a menu button under 768 px. Mounted by each page's entry (src/app/pages/<page>/main.tsx).
import { useEffect, useId, useRef, useState } from "react";
import type { FetchJson } from "../../data";
import { useManifest } from "../../services/manifest";
import { PRIMARY, SHOWS_SNAPSHOT, TOOLS, type PageId } from "./nav";
import { effectiveTheme, storeTheme, type OsScheme, type ThemeStorage } from "./theme";

export interface AppHeaderProps {
  page: PageId;
  storage: ThemeStorage;
  osScheme: OsScheme | null;   // matchMedia("(prefers-color-scheme: dark)"), null where unavailable
  root?: HTMLElement;          // where data-theme goes (default <html>)
  fetchJson?: FetchJson;
}

const linkClass = "block min-h-10 rounded-r2 px-3 py-2 text-table text-text no-underline hover:bg-surface-2 " +
  "aria-[current=page]:bg-primary-soft aria-[current=page]:font-semibold aria-[current=page]:text-primary";

function SnapshotBadge({ fetchJson }: { fetchJson?: FetchJson }) {
  const state = useManifest(fetchJson);
  // loading: nothing yet; error: nothing (the page itself reports data errors)
  if (state.status !== "ready") return null;
  return (
    <span className="hidden whitespace-nowrap rounded-full border border-border px-2.5 py-0.5 text-label text-muted md:inline">
      Data snapshot {state.manifest.snapshot_date}
    </span>
  );
}

function ToolsMenu({ page }: { page: PageId }) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const listId = useId();
  const onToolPage = TOOLS.some((t) => t.page === page);

  useEffect(() => {
    if (!open) return;
    const outside = (e: MouseEvent) => { if (!root.current?.contains(e.target as Node)) setOpen(false); };
    const escape = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); button.current?.focus(); } };
    document.addEventListener("mousedown", outside);
    document.addEventListener("keydown", escape);
    return () => { document.removeEventListener("mousedown", outside); document.removeEventListener("keydown", escape); };
  }, [open]);

  return (
    <div ref={root} className="relative">
      {/* under 768 px the ☰ menu lists the tools directly, indented under a plain label (M2 §6) */}
      <span className="block px-3 pt-2 text-label text-muted md:hidden">Tools</span>
      <button ref={button} type="button" aria-haspopup="true" aria-expanded={open} aria-controls={listId}
        data-current={onToolPage} onClick={() => setOpen((o) => !o)}
        className={`hidden min-h-10 cursor-pointer rounded-r2 border-0 px-3 py-2 text-left font-sans text-table hover:bg-surface-2 md:block ${
          onToolPage ? "bg-primary-soft font-semibold text-primary" : "bg-transparent text-text"}`}>
        Tools <span aria-hidden="true">▾</span>
      </button>
      <ul id={listId}
        className={`z-30 m-0 list-none pl-3 md:absolute md:right-0 md:top-11 md:min-w-56 md:rounded-r2 md:border md:border-border md:bg-surface md:p-1.5 md:shadow-menu ${
          open ? "md:block" : "md:hidden"}`}>
        {TOOLS.map((t) => (
          <li key={t.label}>
            <a href={t.href} aria-current={t.page === page ? "page" : undefined} className={linkClass}>
              {t.label}
              {t.hint && <span className="block text-label text-muted">{t.hint}</span>}
            </a>
          </li>
        ))}
      </ul>
    </div>
  );
}

function ThemeToggle({ storage, osScheme, root }: { storage: ThemeStorage; osScheme: OsScheme | null; root: HTMLElement }) {
  const [theme, setTheme] = useState(() => effectiveTheme(root, osScheme?.matches ?? false));
  const next = theme === "dark" ? "light" : "dark";
  useEffect(() => {   // no choice yet: follow the OS when it switches while the page is open
    if (!osScheme) return;
    const follow = (e: { matches: boolean }) => setTheme(effectiveTheme(root, e.matches));
    osScheme.addEventListener("change", follow);
    return () => osScheme.removeEventListener("change", follow);
  }, [osScheme, root]);
  return (
    <button type="button" aria-label={`Switch to ${next} theme`} title="Light / dark"
      onClick={() => { storeTheme(root, storage, next); setTheme(next); }}
      className="flex size-10 cursor-pointer items-center justify-center rounded-r2 border border-border bg-surface text-text hover:bg-surface-2">
      <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
        {theme === "dark"
          ? <><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></>
          : <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />}
      </svg>
    </button>
  );
}

export function AppHeader({ page, storage, osScheme, root = document.documentElement, fetchJson }: AppHeaderProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const navId = useId();
  return (
    <div className="vgc-ui sticky top-0 z-20 border-b border-border bg-surface">
      <div className="mx-auto flex min-h-14 max-w-content flex-wrap items-center gap-3 px-4">
        <a href="./" className="mr-auto flex items-center gap-2 font-bold text-text no-underline">
          <span aria-hidden="true" className="size-5 rounded-full border-2 border-primary bg-[conic-gradient(var(--primary)_0_50%,var(--surface-2)_0)]" />
          VGC Analytics
        </a>
        <button type="button" aria-label="Menu" aria-expanded={menuOpen} aria-controls={navId}
          onClick={() => setMenuOpen((o) => !o)}
          className="flex size-10 cursor-pointer items-center justify-center rounded-r2 border border-border bg-surface text-text md:hidden">
          <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M4 6h16M4 12h16M4 18h16" />
          </svg>
        </button>
        <nav id={navId} aria-label="Pages" data-open={menuOpen}
          className="order-last hidden w-full flex-col gap-0.5 pb-2 data-[open=true]:flex md:order-none md:flex md:w-auto md:flex-row md:items-center md:pb-0">
          {PRIMARY.map((l) => (
            <a key={l.label} href={l.href} aria-current={l.page === page ? "page" : undefined} className={linkClass}>{l.label}</a>
          ))}
          <ToolsMenu page={page} />
        </nav>
        {SHOWS_SNAPSHOT[page] && <SnapshotBadge fetchJson={fetchJson} />}
        <ThemeToggle storage={storage} osScheme={osScheme} root={root} />
      </div>
    </div>
  );
}
