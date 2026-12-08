import type { ReactNode } from "react";
import type { ScenarioConfig } from "../types";
import { pretty } from "./Status";

const READING_LABEL: Record<string, [string, string]> = {
  SOIL_MOISTURE: ["Soil moisture", "%"],
  TEMPERATURE: ["Temperature", " °C"],
  HUMIDITY: ["Humidity", "%"],
  WATER_LEVEL: ["Water level", "%"],
};

function Row({ term, children }: { term: ReactNode; children: ReactNode }) {
  return (
    <div>
      <dt>{term}</dt>
      <dd>{children}</dd>
    </div>
  );
}

// Plain-language view of what each system will be set to. Outcomes are NOT shown here:
// the systems compute them when the run starts.
export function ScenarioOverview({ config }: { config: ScenarioConfig }) {
  const { farm, drone, observation: obs, weather, resources } = config;
  return (
    <div className="overview">
      <section className="card" aria-labelledby="ov-farm">
        <h3 id="ov-farm">Farm</h3>
        <dl className="facts">
          <Row term={<>Farm</>}>{farm.farm_name} <code>{farm.farm_id}</code></Row>
          <Row term={<>Farmer</>}>{farm.farmer_name}</Row>
          <Row term={<>Location</>}>{farm.location}</Row>
          <Row term={<>Crop / area</>}>{farm.crop_type}, {farm.total_area_acres} acres</Row>
        </dl>
      </section>

      <section className="card" aria-labelledby="ov-drone">
        <h3 id="ov-drone"><span className="sys-dot sys-drone" aria-hidden="true" />Drone Management</h3>
        <dl className="facts">
          <Row term={<>Drone</>}><code>{drone.drone_id}</code>, battery {drone.battery_level}%</Row>
          <Row term={<>Status</>}>{pretty(drone.availability ?? "AVAILABLE")}, {pretty(drone.maintenance_status ?? "OPERATIONAL")}</Row>
          <Row term="Observation">
            {obs.kind === "SURVEY"
              ? `Routine survey, no anomaly${obs.surveyed_area_acres ? ` (${obs.surveyed_area_acres} ac)` : ""}`
              : `${pretty(obs.anomaly_type)} on ${obs.affected_area_acres} ac (confidence ${Math.round((obs.confidence ?? 0) * 100)}%)`}
          </Row>
          {obs.vegetation_index != null && (<><Row term={<>Vegetation index</>}>{obs.vegetation_index}</Row></>)}
        </dl>
      </section>

      <section className="card" aria-labelledby="ov-iot">
        <h3 id="ov-iot"><span className="sys-dot sys-iot" aria-hidden="true" />IoT Monitoring</h3>
        {config.sensors.map((s) => (
          <dl className="facts" key={s.sensor_id}>
            <Row term={<>Sensor</>}><code>{s.sensor_id}</code></Row>
            {Object.entries(s.readings).map(([type, value]) => (
              <Row key={type} term={READING_LABEL[type]?.[0] ?? pretty(type)}>{value}{READING_LABEL[type]?.[1] ?? ""}</Row>
            ))}
          </dl>
        ))}
      </section>

      <section className="card" aria-labelledby="ov-weather">
        <h3 id="ov-weather"><span className="sys-dot sys-weather" aria-hidden="true" />Weather Monitoring</h3>
        <dl className="facts">
          <Row term="Now">{pretty(weather.current.condition)}, {weather.current.temperature_c} °C</Row>
          <Row term="Wind / rain">{weather.current.wind_speed_kmph} km/h, {weather.current.rainfall_probability_pct}% chance of rain</Row>
          {(weather.forecast ?? []).map((f, i) => (
            <Row key={i} term={`In ${f.starts_in_hours} h`}>{pretty(f.condition)}, wind {f.wind_speed_kmph} km/h, rain {f.rainfall_probability_pct}%</Row>
          ))}
        </dl>
      </section>

      <section className="card" aria-labelledby="ov-res">
        <h3 id="ov-res"><span className="sys-dot sys-resource" aria-hidden="true" />Resource Management</h3>
        <ul className="plain">
          {resources.inventory.map((i) => (
            <li key={i.resource_id}>
              {i.name}: <strong>{i.quantity_available} {i.unit}</strong>
              {i.application_rate_per_acre ? <span className="muted"> ({i.application_rate_per_acre} {i.unit}/ac)</span> : null}
            </li>
          ))}
          {resources.officers.map((o) => (
            <li key={o.officer_id}>{o.name}, {pretty(o.specialisation)} - {o.available === false ? "unavailable" : "available"}</li>
          ))}
          {resources.inventory.length + resources.officers.length === 0 && <li className="muted">Uses the depot's existing stock.</li>}
        </ul>
      </section>

      {config.expected_outcome && config.expected_outcome.length > 0 && (
        <section className="card expected" aria-labelledby="ov-exp">
          <h3 id="ov-exp">What this scenario is designed to show</h3>
          <ul>
            {config.expected_outcome.map((line) => <li key={line}>{line}</li>)}
          </ul>
          <p className="muted small">Design intent only. The actual results below come from the systems' own rules and ServiceNow.</p>
        </section>
      )}
    </div>
  );
}
