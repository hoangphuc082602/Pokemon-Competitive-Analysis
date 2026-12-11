import type { ReactNode } from "react";

export type StatusKind = "loading" | "error" | "empty";

const TONE: Record<StatusKind, string> = {
  loading: "border-border bg-surface text-muted",
  empty: "border-border bg-surface-2 text-text",
  error: "border-down bg-err-soft text-text",
};

/** Loading / error / empty message of a data block: errors are announced at once (alert), the others politely. */
export function StatusBlock({ kind, children }: { kind: StatusKind; children: ReactNode }) {
  return (
    <p role={kind === "error" ? "alert" : "status"} data-status={kind}
      className={`my-3 rounded-r2 border px-3.5 py-2.5 text-table ${TONE[kind]}`}>
      {children}
    </p>
  );
}
