import type { SystemStatus } from "../types";

export function SystemsBar({ systems, error, onRefresh }: { systems: SystemStatus[] | null; error: string | null; onRefresh: () => void }) {
  return (
    <section className="systems-bar" aria-labelledby="systems-heading">
      <h2 id="systems-heading" className="visually-hidden">System connectivity</h2>
      {error && <span className="badge tone-bad">{error}</span>}
      <ul className="plain systems-list">
        {(systems ?? []).map((s) => (
          <li key={s.system} className={s.reachable ? "up" : "down"} title={s.error ?? s.url}>
            <span className="conn-icon" aria-hidden="true">{s.reachable ? "●" : "○"}</span>
            <span>{s.label}</span>
            <span className="visually-hidden">{s.reachable ? "reachable" : "unreachable"}</span>
            {s.reachable && s.servicenow_events_configured === false && <span className="badge tone-warn">ServiceNow not configured</span>}
          </li>
        ))}
      </ul>
      <button type="button" className="button ghost small" onClick={onRefresh}>
        Check again
      </button>
    </section>
  );
}
