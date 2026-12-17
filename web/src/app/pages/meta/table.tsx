// Table pieces and link helpers shared by the usage table (#151) and the species detail (#152) of the Meta Overview.
import type { MouseEvent, ReactNode } from "react";
import { BAND_LABEL } from "../../../data";
import { pct, pp } from "../insights/format";

export const bandName = (b: string) => BAND_LABEL[b] ?? b;

/** A link the page follows itself, without loading; Ctrl / Cmd / Shift-click stays the browser's (new tab or window). */
export const follow = (go: () => void) => (e: MouseEvent) => {
  if (e.ctrlKey || e.metaKey || e.shiftKey) return;
  e.preventDefault();
  go();
};

export const NUM = "text-right tabular-nums";

/** A v1.0 column: header text, tooltip, right-aligned number. */
export type Column = [text: string, tip: string | undefined, num: boolean];

export function HeadRow({ columns }: { columns: Column[] }) {
  return (
    <thead className="whitespace-nowrap">
      {/* text-right! goes over the left alignment ScrollTable gives every header */}
      <tr>{columns.map(([h, tip, num]) => <th key={h} scope="col" title={tip} className={num ? "text-right!" : undefined}>{h}</th>)}</tr>
    </thead>
  );
}

export type Mark = "up" | "down" | undefined;
const MARK = { up: "text-up", down: "text-down" };

/** Marked only when the 95% interval excludes the reference (a baseline). */
export const ciMark = (r: { win_ci_low: number; win_ci_high: number }, reference: number): Mark =>
  r.win_ci_low > reference ? "up" : r.win_ci_high < reference ? "down" : undefined;

export function MarkCell({ mark, muted = false, children }: { mark: Mark; muted?: boolean; children: ReactNode }) {
  return <td className={`${NUM} ${mark ? MARK[mark] : muted ? "text-muted" : ""}`} data-mark={mark}>{children}</td>;
}

/** A gap in percentage points, marked by the 95% interval. */
export const GapCell = ({ gap, mark }: { gap: number; mark: Mark }) => <MarkCell mark={mark}>{pp(gap)}</MarkCell>;

export const CiCell = ({ of }: { of: { win_ci_low: number; win_ci_high: number } }) =>
  <td className={`${NUM} text-muted`}>{`${pct(of.win_ci_low)}–${pct(of.win_ci_high)}`}</td>;

export const EmptyRow = ({ columns, children }: { columns: Column[]; children: ReactNode }) =>
  <tr><td colSpan={columns.length} className="text-muted">{children}</td></tr>;
