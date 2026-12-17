import type { ReactNode } from "react";

/** Content a visitor opens on request (native <details>: keyboard and screen reader support come with it). */
export function Disclosure({ summary, children }: { summary: string; children: ReactNode }) {
  return (
    <details className="my-2 text-label text-muted">
      <summary className="min-h-10 cursor-pointer py-2.5 font-semibold text-primary">{summary}</summary>
      {children}
    </details>
  );
}
