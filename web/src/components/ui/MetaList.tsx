import type { ReactNode } from "react";

/** The figure's context block (population, regulation, band, n, baseline): term / description pairs. */
export function MetaList({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="my-3 grid grid-cols-1 gap-x-4 gap-y-1.5 text-table md:grid-cols-[max-content_1fr]">
      {rows.map(([term, value]) => (
        <div key={term} className="contents">
          <dt className="font-semibold text-muted">{term}</dt>
          <dd className="m-0 mb-1.5 md:mb-0">{value}</dd>
        </div>
      ))}
    </dl>
  );
}
