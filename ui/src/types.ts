// Shapes returned by the Scenario Orchestrator API (services/orchestrator/app/routes.py).

export type Json = null | boolean | number | string | Json[] | { [key: string]: Json };

export interface ScenarioConfig {
  scenario_key: string;
  title: string;
  summary: string;
  source: "PRESET" | "CLAUDE" | "CUSTOM";
  farm: { farm_id: string; farm_name: string; farmer_name: string; location: string; crop_type: string; total_area_acres: number };
  drone: { drone_id: string; battery_level: number; availability?: string; maintenance_status?: string; latitude?: number | null; longitude?: number | null };
  observation: {
    kind: "SURVEY" | "ANOMALY";
    anomaly_type?: string | null;
    confidence?: number | null;
    affected_area_acres?: number | null;
    surveyed_area_acres?: number | null;
    vegetation_index?: number | null;
    notes?: string | null;
  };
  sensors: { sensor_id: string; name?: string | null; field_zone?: string | null; readings: Record<string, number> }[];
  weather: {
    current: { condition: string; temperature_c: number; wind_speed_kmph: number; rainfall_probability_pct: number; humidity_pct?: number };
    forecast?: { starts_in_hours: number; duration_hours?: number; condition: string; temperature_c: number; wind_speed_kmph: number; rainfall_probability_pct: number }[];
  };
  resources: {
    inventory: { resource_id: string; name: string; category: string; unit: string; quantity_available: number; treats?: string[]; application_rate_per_acre?: number | null }[];
    officers: { officer_id: string; name: string; specialisation: string; available?: boolean }[];
  };
  expected_outcome?: string[];
}

export interface FieldError {
  field: string;
  message: string;
}

export interface Preview {
  valid: boolean;
  errors: FieldError[];
  warnings: string[];
  payloads: Record<string, Json> | null;
  events: { system: string; path: string; condition: string; payload: Json }[] | null;
  note?: string;
}

export interface SystemStatus {
  system: string;
  label: string;
  url: string;
  reachable: boolean;
  latency_ms: number;
  servicenow_events_configured: boolean | null;
  error: string | null;
}

export type StepStatus = "OK" | "WARNING" | "FAILED" | "SKIPPED";

export interface RunStep {
  index: number;
  phase: string;
  title: string;
  at: string;
  status: StepStatus;
  message: string | null;
  system?: string;
  system_label?: string;
  method?: string;
  path?: string;
  http_status?: number | null;
  duration_ms?: number;
  request?: Json;
  response?: Json;
  error?: string | null;
}

export interface EventResult {
  system: string;
  event_id: string | null;
  event_type: string | null;
  delivery_status: string;
  servicenow_http_status: number | null;
  servicenow_status: string | null;
  incident_number: string | null;
}

export interface Derived {
  drone: { eligible_drones?: number; min_mission_battery_percent?: number; drones: { drone_id: string; battery_level: number; eligible_for_mission: boolean; eligibility_issues: string[] }[] };
  iot: { status?: string; breaches: { sensor_id: string; reading_type: string; value: number; unit: string; threshold: number; comparison: string }[] };
  weather: { flight_suitability?: string; reasons: string[] };
  resource: { stock_status: string; resource_id?: string; name?: string; required_quantity?: number; available_quantity?: number; shortfall?: number; unit?: string };
}

export interface Run {
  scenario_id: string;
  scenario_key: string;
  title: string;
  source: string;
  farm_id: string;
  correlation_id: string;
  status: string;
  busy: boolean;
  live: boolean;
  started_by: string | null;
  created_at: string;
  updated_at: string;
  reset_at: string | null;
  results: {
    derived?: Derived;
    events?: EventResult[];
    servicenow?: { incident_numbers: string[]; all_delivered: boolean };
    failure?: { system: string; error: string | null; error_code: string | null };
  };
  config?: ScenarioConfig;
  steps?: RunStep[];
}

export interface GeneratorStatus {
  configured: boolean;
  model: string | null;
  message: string | null;
}
