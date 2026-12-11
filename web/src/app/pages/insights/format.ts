// Number formats of the Insights page (#138), as in the v1.0 page (#15).
export const fmt = new Intl.NumberFormat("en");
export const pct = (v: number, d = 1) => `${(100 * v).toFixed(d)}%`;
export const pp = (v: number) => `${v >= 0 ? "+" : "−"}${Math.abs(100 * v).toFixed(1)} pp`;
export const signed = (v: number) => `${v >= 0 ? "" : "−"}${Math.abs(v).toFixed(2)}`;
