import type { Run } from "../types";
import { RunBadge } from "./Status";

const time = (iso: string) => new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });

export function RecentRuns({ runs, currentId, onOpen }: { runs: Run[]; currentId: string | null; onOpen: (id: string) => void }) {
  if (runs.length === 0) return <p className="muted">No runs yet.</p>;
  return (
    <div className="table-wrap">
      <table>
        <caption className="visually-hidden">Recent scenario runs, newest first</caption>
        <thead>
          <tr>
            <th scope="col">Started</th>
            <th scope="col">Scenario</th>
            <th scope="col">Farm</th>
            <th scope="col">By</th>
            <th scope="col">Status</th>
            <th scope="col">Incident</th>
            <th scope="col"><span className="visually-hidden">Actions</span></th>
          </tr>
        </thead>
        <tbody>
          {runs.map((r) => (
            <tr key={r.scenario_id} aria-current={r.scenario_id === currentId ? "true" : undefined}>
              <td>{time(r.created_at)}</td>
              <td>{r.title}<br /><code className="small">{r.scenario_id}</code></td>
              <td>{r.farm_id}</td>
              <td>{r.started_by ?? "-"}</td>
              <td><RunBadge status={r.status} /></td>
              <td>{r.results.servicenow?.incident_numbers.join(", ") || "-"}</td>
              <td>
                <button type="button" className="button ghost small" onClick={() => onOpen(r.scenario_id)}>
                  Open<span className="visually-hidden"> run {r.scenario_id}</span>
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
