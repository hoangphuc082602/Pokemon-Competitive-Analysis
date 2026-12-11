import type { ReactNode } from "react";

/** A table that scrolls horizontally inside its own box on narrow screens instead of widening the page. The box is
 *  focusable and named, so a keyboard user can scroll it with the arrow keys. */
export function ScrollTable({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div role="region" aria-label={label} tabIndex={0} className="max-w-full overflow-x-auto rounded-r2 border border-border">
      <table className="w-full min-w-[36rem] border-collapse text-table [&_td]:border-t [&_td]:border-border [&_td]:px-2.5 [&_td]:py-1.5 [&_th]:bg-surface-2 [&_th]:px-2.5 [&_th]:py-1.5 [&_th]:text-left [&_th]:text-label [&_th]:font-semibold [&_th]:text-muted">
        {children}
      </table>
    </div>
  );
}
