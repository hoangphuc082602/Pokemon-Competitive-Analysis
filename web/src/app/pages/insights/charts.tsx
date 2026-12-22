// The four Insights charts (#138, #128 M5), ported from the v1.0 hand-built page (#15): the same SVG geometry, values
// and native tooltips (<title>), drawn in the design tokens so they follow the light / dark theme. No chart library.
// Each chart scrolls inside its box below its minimum width (720 px), so its text stays readable on a phone.
import type { ReactNode } from "react";
import { title, type Partner, type TeraRow } from "../../../data";
import { ScrollTable } from "../../../components/ui/ScrollTable";
import { textOn, typeColor, type PopularityPoint, type ShiftRow } from "../../../insights";
import { fmt, pct, pp } from "./format";

/** Text sizes of the v1.0 Insights charts (in viewBox units): axis 8, labels and values 9, segment labels 8. */
const AXIS = "fill-muted text-[8px]";
const LABEL = "fill-text text-[9px]";
const VALUE = "fill-text text-[9px] tabular-nums";
const GRID = "stroke-border stroke-1";
const REF = "stroke-muted stroke-1 [stroke-dasharray:4_3]";
const DOT = "fill-primary stroke-surface stroke-2";
const DOT_LOW = "fill-surface stroke-primary stroke-2";
const TONE = { up: "fill-up", down: "fill-down", muted: "fill-muted" } as const;

/** A chart's box: scrolls horizontally inside itself (focusable, named) when the page is narrower than the chart. */
function ChartBox({ label, legend, children }: { label: string; legend?: ReactNode; children: ReactNode }) {
  return (
    <div role="region" aria-label={label} tabIndex={0}
      className="max-w-[960px] overflow-x-auto rounded-r2 border border-border bg-surface p-2">
      {legend}
      {children}
    </div>
  );
}

const Svg = ({ w, h, aria, children }: { w: number; h: number; aria: string; children: ReactNode }) => (
  <svg viewBox={`0 0 ${w} ${h}`} role="img" aria-label={aria} className="block h-auto w-full min-w-[720px]">{children}</svg>
);

/** Dumbbell: usage of each form in the lower band (hollow) and the higher band (filled). */
export function Dumbbell({ rows, lowName, highName }: { rows: ShiftRow[]; lowName: string; highName: string }) {
  const W = 640, L = 96, R = 52, T = 22, rowH = 20, B = 18;
  const H = T + rows.length * rowH + B;
  const top = Math.max(...rows.flatMap((r) => [r.low, r.high]), 0.1);
  const xMax = Math.ceil(top * 10) / 10;
  const x = (v: number) => L + (v / xMax) * (W - L - R);
  const ticks: number[] = [];
  for (let v = 0; v <= xMax + 1e-9; v += 0.1) ticks.push(v);
  return (
    <ChartBox label={`Chart: usage share ${lowName} and ${highName}`}>
      <Svg w={W} h={H} aria={`Usage share ${lowName} and ${highName}: ` +
        rows.map((r) => `${r.label} ${pct(r.low)} to ${pct(r.high)}`).join("; ")}>
        {ticks.map((v) => [
          <line key={`g${v}`} x1={x(v)} x2={x(v)} y1={T - 6} y2={H - B} className={GRID} />,
          <text key={`t${v}`} x={x(v)} y={H - 6} textAnchor="middle" className={AXIS}>{pct(v, 0)}</text>,
        ])}
        <circle cx={L} cy={8} r={4} className={DOT_LOW} />
        <text x={L + 8} y={11} className={AXIS}>{lowName}</text>
        <circle cx={L + 100} cy={8} r={4} className={DOT} />
        <text x={L + 108} y={11} className={AXIS}>{highName}</text>
        {rows.map((r, i) => {
          const y = T + i * rowH + rowH / 2;
          return (
            <g key={r.species_id}>
              <text x={4} y={y + 3} textAnchor="start" className={LABEL}>{r.label}</text>
              <line x1={x(r.low)} x2={x(r.high)} y1={y} y2={y} className="stroke-muted stroke-2" />
              <circle cx={x(r.low)} cy={y} r={4} className={DOT_LOW} />
              <circle cx={x(r.high)} cy={y} r={4} className={DOT} />
              <text x={W - 4} y={y + 3} textAnchor="end" className={`${VALUE} ${r.shift >= 0 ? TONE.up : TONE.down}`}>{pp(r.shift)}</text>
              <title>{`${r.label}: ${pct(r.low)} of ${lowName} teams (n ${fmt.format(r.nLow)}), ` +
                `${pct(r.high)} of ${highName} teams (n ${fmt.format(r.nHigh)})`}</title>
            </g>
          );
        })}
      </Svg>
    </ChartBox>
  );
}

/** Horizontal bars of lift, with a line at 1 (chance) and the win rate vs band at the right. */
export function LiftBars({ list }: { list: Partner[] }) {
  const W = 640, L = 90, R = 64, T = 18, rowH = 20, B = 18;
  const H = T + list.length * rowH + B;
  const max = Math.max(...list.map((p) => p.lift), 2);
  const x = (v: number) => L + (v / max) * (W - L - R);
  return (
    <ChartBox label="Chart: lift of each partner">
      <Svg w={W} h={H} aria={"Lift of each partner: " + list.map((p) => `${p.species} ${p.lift.toFixed(1)}`).join("; ")}>
        <text x={W - 4} y={10} textAnchor="end" className={AXIS}>win rate vs band</text>
        <line x1={x(1)} x2={x(1)} y1={T - 4} y2={H - B} className={REF} />
        <text x={x(1) + 3} y={H - 6} className={AXIS}>1 = chance</text>
        {list.map((p, i) => {
          const y = T + i * rowH;
          const base = p.win_rate - p.win_rate_delta;
          const tone = p.win_ci_low > base ? TONE.up : p.win_ci_high < base ? TONE.down : TONE.muted;
          return (
            <g key={p.species_id}>
              <text x={L - 10} y={y + rowH / 2 + 3} textAnchor="end" className={LABEL}>{p.species}</text>
              <rect x={L} y={y + 6} width={Math.max(1, x(p.lift) - L)} height={rowH - 12} className="fill-primary" />
              <text x={x(p.lift) + 6} y={y + rowH / 2 + 3} className={VALUE}>{`${p.lift.toFixed(1)}×`}</text>
              <text x={W - 4} y={y + rowH / 2 + 3} textAnchor="end" className={`${VALUE} ${tone}`}>{pp(p.win_rate_delta)}</text>
              <title>{`${p.species}: on ${fmt.format(p.n)} teams together, lift ${p.lift.toFixed(2)}, ` +
                `win rate ${pct(p.win_rate)} (95% CI ${pct(p.win_ci_low)}–${pct(p.win_ci_high)})`}</title>
            </g>
          );
        })}
      </Svg>
    </ChartBox>
  );
}

/** One stacked bar per species: its three most used Tera types and the rest. Type colours are fixed (both themes);
 *  "other" (and a type without a colour) takes the border token. */
export function TeraStack({ rows }: { rows: TeraRow[] }) {
  const W = 640, L = 90, R = 8, T = 6, rowH = 22, B = 6;
  const H = T + rows.length * rowH + B;
  const x = (v: number) => L + v * (W - L - R);
  const seen = new Set<string>();
  const bars = rows.map((r, i) => {
    const y = T + i * rowH;
    const parts = r.types.slice(0, 3).map((t) => [t.tera_type, t.type_share] as const);
    const rest = 1 - parts.reduce((s, [, v]) => s + v, 0);
    let at = 0;
    const segments = [...parts, ["other", Math.max(0, rest)] as const].flatMap(([name, share]) => {
      if (share <= 0) return [];
      const color = typeColor(name);
      if (color) seen.add(name);
      const from = at;
      at += share;
      return [(
        <g key={name}>
          <rect x={x(from)} y={y + 5} width={x(from + share) - x(from)} height={rowH - 10}
            {...(color ? { fill: color } : { className: "fill-border" })} />
          {share >= 0.09 && (
            <text x={x(from) + 6} y={y + rowH / 2 + 3} {...(color ? { fill: textOn(color) } : {})}
              className={`text-[8px] font-semibold ${color ? "" : "fill-text"}`}>{`${name} ${pct(share, 0)}`}</text>
          )}
          <title>{`${r.species}: ${name} ${pct(share)} of ${fmt.format(r.tera_events)} Tera events`}</title>
        </g>
      )];
    });
    return [<text key={`l${r.species_id}`} x={L - 10} y={y + rowH / 2 + 3} textAnchor="end" className={LABEL}>{r.species}</text>,
      ...segments];
  });
  const legend = (
    <div className="mb-1.5 ml-1 flex flex-wrap gap-x-3 gap-y-1 text-label text-muted">
      {[...seen, "other"].map((name) => {
        const color = typeColor(name);
        return (
          <span key={name} data-legend-item className="inline-flex items-center gap-1">
            <span aria-hidden="true" className="inline-block size-2.5 rounded-[2px] bg-border"
              style={color ? { backgroundColor: color } : undefined} />
            {name === "other" ? "other types" : name}
          </span>
        );
      })}
    </div>
  );
  return (
    <ChartBox label="Chart: Tera types of the five species with the most Tera events" legend={legend}>
      <Svg w={W} h={H} aria={"Share of each species' Tera events by type: " + rows.map((r) =>
        `${r.species} ${r.types.slice(0, 3).map((t) => `${t.tera_type} ${pct(t.type_share, 0)}`).join(", ")}`).join("; ")}>
        {bars}
      </Svg>
    </ChartBox>
  );
}

/** Usage (log scale) against win rate minus the band baseline, one dot per form. */
export function Scatter({ points }: { points: PopularityPoint[] }) {
  const W = 640, H = 300, L = 40, R = 12, T = 10, B = 26;
  const lx = points.map((p) => Math.log10(p.usage));
  const x0 = Math.floor(Math.min(...lx)), x1 = Math.ceil(Math.max(...lx));
  const yAbs = Math.max(0.02, Math.ceil(Math.max(...points.map((p) => Math.abs(p.delta))) * 100) / 100);
  const x = (u: number) => L + ((Math.log10(u) - x0) / (x1 - x0)) * (W - L - R);
  const y = (d: number) => T + (1 - (d + yAbs) / (2 * yAbs)) * (H - T - B);
  const xTicks: number[] = [];
  for (let e = x0; e <= x1; e++) xTicks.push(e);
  const step = yAbs > 0.05 ? 0.02 : 0.01;
  const yTicks: number[] = [];
  for (let d = -Math.floor(yAbs / step) * step; d <= yAbs + 1e-9; d += step) yTicks.push(d);
  return (
    <ChartBox label="Chart: usage against win rate minus the band baseline">
      <Svg w={W} h={H} aria={`Usage against win rate minus the band baseline for ${points.length} forms`}>
        {xTicks.map((e) => [
          <line key={`g${e}`} x1={x(10 ** e)} x2={x(10 ** e)} y1={T} y2={H - B} className={GRID} />,
          <text key={`t${e}`} x={x(10 ** e)} y={H - 13} textAnchor="middle" className={AXIS}>{pct(10 ** e, e < -2 ? 1 : 0)}</text>,
        ])}
        {yTicks.map((d) => {
          const zero = Math.abs(d) < 1e-9;
          return [
            <line key={`g${d}`} x1={L} x2={W - R} y1={y(d)} y2={y(d)} className={zero ? REF : GRID} />,
            <text key={`t${d}`} x={L - 6} y={y(d) + 3} textAnchor="end" className={AXIS}>{zero ? "0" : pp(d)}</text>,
          ];
        })}
        <text x={(L + W - R) / 2} y={H - 3} textAnchor="middle" className={AXIS}>usage share (log scale)</text>
        <text x={W - R} y={y(0) - 5} textAnchor="end" className={AXIS}>band baseline</text>
        {points.map((p) => (
          <circle key={`${p.species_id}-${p.label}`} cx={x(p.usage)} cy={y(p.delta)} r={3.5} className={p.delta > 0 ? DOT : DOT_LOW}>
            <title>{`${p.label}: usage ${pct(p.usage)} (n ${fmt.format(p.n)}), win rate ${pp(p.delta)} vs band`}</title>
          </circle>
        ))}
      </Svg>
    </ChartBox>
  );
}

// Table views (#181, UX-10): each chart's values as a table, for screen readers and for reading exact figures.
const NUMCELL = "text-right tabular-nums";

function ValueTable({ label, head, rows }: { label: string; head: string[]; rows: (string | number)[][] }) {
  return (
    <ScrollTable label={label}>
      <thead><tr>{head.map((h, i) => <th key={h} scope="col" className={i ? "text-right!" : undefined}>{h}</th>)}</tr></thead>
      <tbody className="text-text">{rows.map((r) => <tr key={String(r[0])}>{r.map((v, i) => i === 0
        ? <th key={i} scope="row">{v}</th> : <td key={i} className={NUMCELL}>{v}</td>)}</tr>)}</tbody>
    </ScrollTable>
  );
}

export const DumbbellTable = ({ rows, lowName, highName }: { rows: ShiftRow[]; lowName: string; highName: string }) =>
  <ValueTable label="Usage by band, table view" head={["Pokémon (form)", `Usage ${lowName}`, `n ${lowName}`, `Usage ${highName}`, `n ${highName}`, "Difference"]}
    rows={rows.map((r) => [r.label, pct(r.low), fmt.format(r.nLow), pct(r.high), fmt.format(r.nHigh), pp(r.shift)])} />;

export const LiftTable = ({ list }: { list: Partner[] }) =>
  <ValueTable label="Partners, table view" head={["Partner", "Teams together (n)", "Lift", "Win rate", "95% CI", "vs band"]}
    rows={list.map((p) => [p.species, fmt.format(p.n), `${p.lift.toFixed(2)}×`, pct(p.win_rate), `${pct(p.win_ci_low)}–${pct(p.win_ci_high)}`, pp(p.win_rate_delta)])} />;

export const TeraTable = ({ rows }: { rows: TeraRow[] }) =>
  <ValueTable label="Tera types, table view" head={["Pokémon", "Tera events", "1st type", "2nd type", "3rd type", "Other"]}
    rows={rows.map((r) => {
      const top = r.types.slice(0, 3);
      const cell = (i: number) => top[i] ? `${title(top[i].tera_type)} ${pct(top[i].type_share)}` : "—";
      return [r.species, fmt.format(r.tera_events), cell(0), cell(1), cell(2), pct(Math.max(0, 1 - top.reduce((s, t) => s + t.type_share, 0)))];
    })} />;

export const ScatterTable = ({ points }: { points: PopularityPoint[] }) =>
  <ValueTable label="Usage and win rate, table view" head={["Pokémon (form)", "n", "Usage", "Win rate vs band"]}
    rows={[...points].sort((a, b) => b.usage - a.usage).map((p) => [p.label, fmt.format(p.n), pct(p.usage), pp(p.delta)])} />;
