import type { StepStatus } from "../types";

// Status is always shown as an icon AND text, never colour alone.
const STEP: Record<StepStatus, { icon: string; label: string }> = {
  OK: { icon: "✓", label: "Done" },
  WARNING: { icon: "!", label: "Warning" },
  FAILED: { icon: "✕", label: "Failed" },
  SKIPPED: { icon: "–", label: "Skipped" },
};

export function StepBadge({ status }: { status: StepStatus }) {
  const s = STEP[status];
  return (
    <span className={`badge step-${status.toLowerCase()}`}>
      <span aria-hidden="true">{s.icon}</span> {s.label}
    </span>
  );
}

const RUN_LABELS: Record<string, [string, string]> = {
  PENDING: ["Starting", "info"],
  ACTIVATING: ["Activating systems", "info"],
  SENDING_EVENTS: ["Sending events", "info"],
  ACTIVE: ["Active", "good"],
  ACTIVE_WITH_ERRORS: ["Active - with delivery problems", "warn"],
  FAILED: ["Failed - rolled back", "bad"],
  RESETTING: ["Resetting", "info"],
  RESET: ["Reset", "muted"],
  RESET_INCOMPLETE: ["Reset incomplete", "warn"],
  SUPERSEDED: ["Superseded by a newer run", "muted"],
};

export function RunBadge({ status }: { status: string }) {
  const [label, tone] = RUN_LABELS[status] ?? [status, "muted"];
  return <span className={`badge tone-${tone}`}>{label}</span>;
}

export function Tone({ tone, children }: { tone: "good" | "warn" | "bad" | "muted" | "info"; children: React.ReactNode }) {
  return <span className={`badge tone-${tone}`}>{children}</span>;
}

export const pretty = (value: string | null | undefined) => (value ?? "").replace(/_/g, " ").toLowerCase().replace(/^\w/, (c) => c.toUpperCase());
