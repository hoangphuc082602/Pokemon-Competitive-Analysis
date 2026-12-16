import { pageList } from "../../data";
import { Button } from "./Button";

const fmt = new Intl.NumberFormat("en");
const SQUARE = "min-w-10 font-sans";

/** M2 pager: "Showing 1–15 of 40 forms" (announced politely), previous / next, first · current ±1 · last page (pageList).
 *  `range` comes from data.ts paginate; an empty list shows no text and no page numbers, as in v1.0. */
export function Pager({ label, unit, total, range, onPage }: {
  label: string; unit: string; total: number; range: { page: number; pages: number; from: number; to: number };
  onPage: (page: number) => void;
}) {
  const { page, pages, from, to } = range;
  return (
    <nav aria-label={label} className="mt-3 flex flex-wrap items-center justify-between gap-2 text-label text-muted">
      <span aria-live="polite">
        {total > 0 && <>Showing <strong className="text-text">{`${from}–${to}`}</strong> of{" "}
          <strong className="text-text">{fmt.format(total)}</strong> {unit}</>}
      </span>
      <div className="flex flex-wrap items-center gap-1">
        <Button aria-label="Previous page" disabled={page <= 1} onClick={() => onPage(page - 1)} className={SQUARE}>‹</Button>
        {pages > 1 && pageList(page, pages).map((p, i) => p === "…"
          ? <span key={`gap${i}`} data-gap className="px-1">…</span>
          : <Button key={p} variant={p === page ? "primary" : "secondary"} aria-current={p === page ? "page" : undefined}
              onClick={() => onPage(p)} className={SQUARE}>{p}</Button>)}
        <Button aria-label="Next page" disabled={page >= pages} onClick={() => onPage(page + 1)} className={SQUARE}>›</Button>
      </div>
    </nav>
  );
}
