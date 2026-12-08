import type { Run } from "../types";
import { pretty, Tone } from "./Status";

// "What the systems decided": values computed by each system's deterministic rules.
export function RunResults({ run }: { run: Run }) {
  const d = run.results.derived;
  const events = run.results.events ?? [];
  const sn = run.results.servicenow;
  if (!d) return null;
  const res = d.resource;
  const weatherTone = d.weather.flight_suitability === "SUITABLE" ? "good" : d.weather.flight_suitability === "MARGINAL" ? "warn" : "bad";
  return (
    <div className="results">
      <section className="card" aria-labelledby="r-drone">
        <h4 id="r-drone"><span className="sys-dot sys-drone" aria-hidden="true" />Drone</h4>
        {d.drone.drones.map((dr) => (
          <p key={dr.drone_id}>
            <code>{dr.drone_id}</code> {dr.battery_level}%{" "}
            {dr.eligible_for_mission ? <Tone tone="good">Eligible for missions</Tone> : <Tone tone="bad">Not eligible</Tone>}
            {dr.eligibility_issues.length > 0 && <span className="muted small"> {dr.eligibility_issues.join("; ")}</span>}
          </p>
        ))}
      </section>
      <section className="card" aria-labelledby="r-iot">
        <h4 id="r-iot"><span className="sys-dot sys-iot" aria-hidden="true" />IoT</h4>
        {d.iot.breaches.length === 0 ? (
          <p><Tone tone="good">All readings within thresholds</Tone></p>
        ) : (
          <ul className="plain">
            {d.iot.breaches.map((b) => (
              <li key={b.sensor_id + b.reading_type}>
                <Tone tone="bad">Breach</Tone> {pretty(b.reading_type)} {b.value}{b.unit} is {b.comparison.toLowerCase()} {b.threshold}{b.unit}
              </li>
            ))}
          </ul>
        )}
      </section>
      <section className="card" aria-labelledby="r-weather">
        <h4 id="r-weather"><span className="sys-dot sys-weather" aria-hidden="true" />Weather</h4>
        <p><Tone tone={weatherTone}>Flight {d.weather.flight_suitability ?? "unknown"}</Tone></p>
        {d.weather.reasons.length > 0 && (
          <ul className="plain small">{d.weather.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
        )}
      </section>
      <section className="card" aria-labelledby="r-res">
        <h4 id="r-res"><span className="sys-dot sys-resource" aria-hidden="true" />Resources</h4>
        {res.stock_status === "NOT_EVALUATED" ? (
          <p className="muted">No treatment needed for a survey.</p>
        ) : res.stock_status === "NO_TREATMENT_IN_STOCK" ? (
          <p><Tone tone="bad">No suitable treatment in stock</Tone></p>
        ) : (
          <p>
            <Tone tone={res.stock_status === "SUFFICIENT" ? "good" : "bad"}>{pretty(res.stock_status)}</Tone>{" "}
            {res.name}: needs {res.required_quantity} {res.unit}, has {res.available_quantity} {res.unit}
            {res.shortfall ? <> - <strong>short {res.shortfall} {res.unit}</strong></> : null}
          </p>
        )}
      </section>
      <section className="card servicenow" aria-labelledby="r-sn">
        <h4 id="r-sn">ServiceNow</h4>
        {sn && sn.incident_numbers.length > 0 && (
          <p>Crop Incident {sn.incident_numbers.map((n) => <strong key={n} className="incident">{n}</strong>)}</p>
        )}
        <ul className="plain small">
          {events.map((e) => (
            <li key={e.event_id ?? e.system}>
              {pretty(e.event_type)}:{" "}
              {e.delivery_status === "DELIVERED" ? (
                <Tone tone="good">{pretty(e.servicenow_status) || "Delivered"}</Tone>
              ) : (
                <Tone tone="warn">{pretty(e.delivery_status)}</Tone>
              )}
            </li>
          ))}
        </ul>
        {sn && sn.incident_numbers.length === 0 && sn.all_delivered && <p className="muted small">No incident was created.</p>}
      </section>
    </div>
  );
}
