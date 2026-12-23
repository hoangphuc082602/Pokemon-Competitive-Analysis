import type { ReactNode } from "react";

/** The key caveat of a page or block, always visible (M2 inventory). `className` sets its margins and width. */
export function CaveatStrip({ className, testId, children }: { className: string; testId?: string; children: ReactNode }) {
  return (
    <p data-testid={testId} className={`border-0 border-l-4 border-solid border-primary bg-primary-soft px-3 py-1.5 text-label text-text ${className}`}>{children}</p>
  );
}
