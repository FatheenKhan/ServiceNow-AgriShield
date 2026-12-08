import type { RunStep } from "../types";
import { JsonBlock } from "./JsonBlock";
import { StepBadge } from "./Status";

const PHASE_LABEL: Record<string, string> = {
  SUPERSEDE: "Clear previous run",
  ACTIVATE: "Activate systems",
  ROLLBACK: "Roll back",
  EVENTS: "Send events",
  RESET: "Reset",
  ERROR: "Error",
};

// Every step is a real HTTP call (or an explicit skip) with its actual status and response.
export function RunTimeline({ steps }: { steps: RunStep[] }) {
  if (steps.length === 0) return <p className="muted">Waiting for the first step…</p>;
  return (
    <ol className="timeline">
      {steps.map((step) => (
        <li key={step.index} className={`step step-${step.status.toLowerCase()}`}>
          <div className="step-head">
            <StepBadge status={step.status} />
            <span className="phase">{PHASE_LABEL[step.phase] ?? step.phase}</span>
            <span className="step-title">{step.title}</span>
          </div>
          {(step.method || step.message) && (
            <div className="step-meta">
              {step.method && (
                <span>
                  <code>{step.method} {step.path}</code>
                  {step.http_status != null ? ` · HTTP ${step.http_status}` : " · no response"}
                  {step.duration_ms != null ? ` · ${step.duration_ms} ms` : ""}
                </span>
              )}
              {step.message && <span className="step-message">{step.message}</span>}
              {!step.message && step.error && step.status !== "OK" && <span className="step-message">{step.error}</span>}
            </div>
          )}
          {step.method && (
            <details>
              <summary>Request and response</summary>
              <div className="io">
                <div>
                  <h5>Request</h5>
                  {step.request != null ? <JsonBlock value={step.request} label={`Request of step ${step.index}`} /> : <p className="muted small">No body</p>}
                </div>
                <div>
                  <h5>Response</h5>
                  <JsonBlock value={step.response ?? null} label={`Response of step ${step.index}`} />
                </div>
              </div>
            </details>
          )}
        </li>
      ))}
    </ol>
  );
}
