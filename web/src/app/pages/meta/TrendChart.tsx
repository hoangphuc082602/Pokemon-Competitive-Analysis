// Monthly usage chart of the species detail (#152), ported from the v1.0 page (drawTrend): same SVG geometry,
// gaps, hollow points and HTML tooltip (mouse, touch and keyboard focus), drawn in the design tokens. No chart library.
import { useRef, useState, type CSSProperties } from "react";
import type { ChartSeries, TrendPoint } from "../../../data";
import { fmt, pct, pp } from "../insights/format";

const W = 640, H = 220, L = 48, R = 16, T = 12, B = 28;
const TIP_WIDTH = 290;
const AXIS = "fill-muted text-[11px]";

/** The tooltip's rows: label, value (the highlighted figure), detail. */
function tipRows(c: ChartSeries, p: TrendPoint): [string, string, string][] {
  const battles = c.monthBattles[p.month], baseline = c.monthBaseline[p.month];
  return [
    ["Usage", pct(p.usage_share), `${fmt.format(p.n)} of ${battles === undefined ? "?" : fmt.format(battles)} teams`],
    ["Win rate", pct(p.win_rate), `95% CI ${pct(p.win_ci_low)}–${pct(p.win_ci_high)}`],
    ["vs band", pp(p.win_rate_delta), baseline === undefined ? "" : `band baseline ${pct(baseline)}`],
  ];
}

/** Always dark, as in v1.0 (same in the light and dark theme). */
function Tooltip({ head, rows, warn, style }: { head: string; rows: [string, string, string][]; warn: string; style: CSSProperties }) {
  return (
    <div role="status" style={{ ...style, width: TIP_WIDTH }}
      className="pointer-events-none absolute z-5 box-border max-w-full rounded-r2 border border-(--tip-line) bg-(--tip-bg) px-2.5 py-2 text-label tabular-nums text-(--tip-text) shadow-menu">
      <div className="mb-1.5 border-b border-(--tip-line) pb-1.5 font-semibold">{head}</div>
      {rows.map(([label, value, detail]) => (
        <div key={label} className="flex items-baseline gap-2">
          <span className="w-14 text-(--tip-muted)">{label}</span>
          <span className="text-sub font-bold text-(--tip-value)">{value}</span>
          <span className="ml-auto whitespace-nowrap text-(--tip-muted)">{detail}</span>
        </div>
      ))}
      {warn && <div className="mt-1.5 border-t border-(--tip-line) pt-1.5">⚠ {warn}</div>}
    </div>
  );
}

/** Line chart of monthly usage share: non-tail months on x, gaps where n < min_n, a tooltip per point. Months with few
 *  battles in this band stay charted, drawn hollow and named in the tooltip. */
export function TrendChart({ series, band }: { series: ChartSeries; band: string }) {
  const { months, points } = series;
  const box = useRef<HTMLDivElement>(null);
  const shownPoint = useRef<Element | null>(null);
  const [tip, setTip] = useState<{ month: string; left: number; top: number; below: boolean } | null>(null);

  const thin = new Set(series.thinMonths);
  const top = Math.max(...points.map((p) => p.usage_share), 0.01);
  const step = top > 0.4 ? 0.1 : top > 0.2 ? 0.05 : top > 0.08 ? 0.02 : 0.01;
  const yMax = Math.ceil((top * 1.05) / step) * step;
  const x = (i: number) => L + (months.length > 1 ? (i * (W - L - R)) / (months.length - 1) : (W - L - R) / 2);
  const y = (v: number) => T + (1 - v / yMax) * (H - T - B);
  const ticks: number[] = [];
  for (let v = 0; v <= yMax + 1e-9; v += step) ticks.push(v);

  // every k-th month plus the last; a regular label too close to the last is skipped so labels never overlap,
  // and the end labels are anchored inside the chart so they are not clipped
  const every = Math.ceil(months.length / 6), last = months.length - 1;
  const labelled = months.map((month, i) => ({ month, i })).filter(({ i }) => i === last || !(i % every || last - i < every));
  const anchor = (i: number) => months.length === 1 ? "middle" : i === 0 ? "start" : i === last ? "end" : "middle";

  const at = new Map(points.map((p) => [p.month, p]));
  const runs: string[][] = [[]];   // a month without a point ends the line: a gap, not a zero
  months.forEach((m, i) => {
    const p = at.get(m);
    if (p) runs[runs.length - 1].push(`${x(i)},${y(p.usage_share)}`);
    else runs.push([]);
  });

  /** Beside the point and inside the chart's width; placed on the page side of the scroll box, so the box cannot clip it. */
  const place = (el: Element, month: string) => {
    const outer = box.current!.getBoundingClientRect(), dot = el.getBoundingClientRect();
    const centre = dot.left + dot.width / 2 - outer.left;
    shownPoint.current = el;
    setTip({ month, left: Math.max(0, Math.min(centre - TIP_WIDTH / 2, outer.width - TIP_WIDTH)),
      top: dot.top + dot.height / 2 - outer.top, below: y(at.get(month)!.usage_share) < H * 0.4 });   // below high points
  };
  const hide = () => setTip(null);
  const head = (month: string) => `${month} · ${band}`;
  const warning = (month: string) =>
    thin.has(month) ? "Few battles in this band this month (< 5% of its busiest month): read with care." : "";
  const shown = tip && at.get(tip.month);

  return (
    <div ref={box} data-testid="trend-chart" className="relative max-w-[960px]">
      <div role="region" aria-label="Chart: monthly usage share" tabIndex={0}
        onScroll={() => { if (tip && shownPoint.current) place(shownPoint.current, tip.month); }}
        className="overflow-x-auto rounded-r2 border border-border bg-surface p-2">
        <svg viewBox={`0 0 ${W} ${H}`} role="group" aria-label="Monthly usage share; values in the table view below"
          className="block h-auto w-full min-w-[560px]">
          {ticks.map((v) => [
            <line key={`g${v}`} x1={L} x2={W - R} y1={y(v)} y2={y(v)} className="stroke-border stroke-1" />,
            <text key={`t${v}`} x={L - 6} y={y(v) + 4} textAnchor="end" className={AXIS}>{pct(v, 0)}</text>,
          ])}
          {labelled.map(({ month, i }) => <text key={month} x={x(i)} y={H - 8} textAnchor={anchor(i)} className={AXIS}>{month}</text>)}
          {runs.filter((r) => r.length > 1).map((r) => <polyline key={r[0]} points={r.join(" ")}
            className="fill-none stroke-primary stroke-2 [stroke-linecap:round] [stroke-linejoin:round]" />)}
          {months.map((month, i) => {
            const p = at.get(month);
            if (!p) return null;
            const show = (e: { currentTarget: Element }) => place(e.currentTarget, month);
            return (
              <g key={month} role="img" tabIndex={0} onPointerEnter={show} onFocus={show} onPointerLeave={hide} onBlur={hide}
                className="group outline-none!"
                aria-label={[head(month), ...tipRows(series, p).map((r) => r.join(" ")), warning(month)].filter(Boolean).join("; ")}>
                <circle cx={x(i)} cy={y(p.usage_share)} r={12} className="fill-transparent" />
                <circle cx={x(i)} cy={y(p.usage_share)} r={4} data-thin={thin.has(month) || undefined}
                  className={`stroke-2 group-hover:[r:6px] group-focus:[r:6px] ${thin.has(month) ? "fill-surface stroke-primary" : "fill-primary stroke-surface"}`} />
              </g>
            );
          })}
        </svg>
      </div>
      {tip && shown && <Tooltip head={head(tip.month)} rows={tipRows(series, shown)} warn={warning(tip.month)}
        style={{ left: tip.left, top: tip.top, transform: tip.below ? "translateY(12px)" : "translateY(calc(-100% - 12px))" }} />}
    </div>
  );
}
