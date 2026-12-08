# AgriShield Data Model

All farm, drone and event data is **simulated** for the demonstration.

## ServiceNow (scoped application)

Phase 2 tables. Full names are `<scope>_<suffix>`, for example
`x_123456_agrishield_crop_incident`. The machine-readable source is
[`servicenow/tables/schema.json`](../servicenow/tables/schema.json).

```mermaid
erDiagram
    FARM ||--o{ DRONE : "farm"
    FARM ||--o{ CROP_INCIDENT : "farm"
    FARM ||--o{ EXTERNAL_EVENT : "farm"
    DRONE ||--o{ CROP_INCIDENT : "reporting_drone"
    EXTERNAL_EVENT ||--o| CROP_INCIDENT : "crop_incident / source_event"
```

Relationships use reference fields, never copied names. Integration Log rows carry
`event_id` and `correlation_id` so they can be traced to events and incidents.

#### Farm (`<scope>_farm`)

| Column label | Column name | Type | Details |
|---|---|---|---|
| Farm ID | `farm_id` | String | max length 40; **mandatory**; **unique**; **display value** |
| Farm Name | `farm_name` | String | max length 100; **mandatory** |
| Location | `location` | String | max length 200 |
| Crop Type | `crop_type` | String | max length 60 |
| Total Area (acres) | `total_area_acres` | Decimal | **mandatory** |
| Farmer Name | `farmer_name` | String | max length 100 |
| Status | `status` | Choice | choices: `ACTIVE`, `INACTIVE`; default `ACTIVE`; **mandatory** |

#### Drone (`<scope>_drone`)

| Column label | Column name | Type | Details |
|---|---|---|---|
| Drone ID | `drone_id` | String | max length 40; **mandatory**; **unique**; **display value** |
| Farm | `farm` | Reference | references `<scope>_farm`; **mandatory** |
| Battery Level (%) | `battery_level` | Integer |  |
| Current Location | `current_location` | String | max length 100 |
| Availability | `availability` | Choice | choices: `AVAILABLE`, `ASSIGNED`, `IN_FLIGHT`, `CHARGING`, `OFFLINE` |
| Maintenance Status | `maintenance_status` | Choice | choices: `OPERATIONAL`, `MAINTENANCE_DUE`, `IN_MAINTENANCE` |
| Last Updated | `last_updated` | Date/Time |  |

#### Crop Incident (`<scope>_crop_incident`) — extends **Task**, auto-number prefix **AGRI**

Extends Task, which provides number, short_description, description, priority, assigned_to, work_notes and approvals. 'Incident Number' is task.number with prefix AGRI.

| Column label | Column name | Type | Details |
|---|---|---|---|
| Farm | `farm` | Reference | references `<scope>_farm`; **mandatory** |
| Incident Type | `incident_type` | Choice | choices: `CROP_HEALTH_ANOMALY`, `SOIL_MOISTURE`, `DRONE_FAILURE`, `RESOURCE_SHORTAGE` |
| Anomaly Type | `anomaly_type` | Choice | choices: `POSSIBLE_CROP_DISEASE`, `POSSIBLE_INSECT_INFESTATION`, `POSSIBLE_PEST_DAMAGE`, `POSSIBLE_NUTRIENT_DEFICIENCY`, `POSSIBLE_WATER_STRESS`, `POSSIBLE_WEED_INFESTATION`, `UNKNOWN` |
| Detection Confidence | `detection_confidence` | Decimal |  |
| Affected Area (acres) | `affected_area_acres` | Decimal |  |
| Reporting Drone | `reporting_drone` | Reference | references `<scope>_drone` |
| Evidence Summary | `evidence_summary` | String | max length 4000 |
| Investigation Result | `investigation_result` | String | max length 4000 |
| Status | `incident_status` | Choice | choices: `NEW`, `INVESTIGATING`, `AWAITING_APPROVAL`, `RESPONSE_IN_PROGRESS`, `RESOLVED`, `CLOSED`; default `NEW` |
| Resolution Notes | `resolution_notes` | String | max length 4000 |
| Correlation ID | `correlation_id` | String | **inherited from Task, do not add** (ServiceNow refuses a second `correlation_id`) |
| Scenario ID | `scenario_id` | String | max length 64 |
| Source Event | `source_event` | Reference | references `<scope>_external_event` |

#### External Event (`<scope>_external_event`)

| Column label | Column name | Type | Details |
|---|---|---|---|
| Event ID | `event_id` | String | max length 64; **mandatory**; **unique**; **display value** |
| Source System | `source_system` | Choice | choices: `DRONE_MANAGEMENT`, `IOT_MONITORING`, `WEATHER_MONITORING`, `RESOURCE_MANAGEMENT` |
| Event Type | `event_type` | String | max length 64 |
| Event Version | `event_version` | String | max length 10 |
| Farm | `farm` | Reference | references `<scope>_farm` |
| Correlation ID | `correlation_id` | String | max length 64 |
| Scenario ID | `scenario_id` | String | max length 64 |
| Occurred At | `occurred_at` | Date/Time |  |
| Payload | `payload` | String | max length 16000 |
| Payload Hash | `payload_hash` | String | max length 64 |
| Processing Status | `processing_status` | Choice | choices: `RECEIVED`, `PROCESSED`, `FAILED`; default `RECEIVED` |
| Processing Result | `processing_result` | Choice | choices: `CREATED`, `CORRELATED` |
| Received At | `received_at` | Date/Time |  |
| Processed At | `processed_at` | Date/Time |  |
| Crop Incident | `crop_incident` | Reference | references `<scope>_crop_incident` |
| Error Details | `error_details` | String | max length 4000 |

#### Integration Log (`<scope>_integration_log`)

| Column label | Column name | Type | Details |
|---|---|---|---|
| Integration Name | `integration_name` | String | max length 100 |
| Direction | `direction` | Choice | choices: `INBOUND`, `OUTBOUND` |
| Endpoint | `endpoint` | String | max length 255 |
| HTTP Method | `http_method` | String | max length 10 |
| Request Status | `request_status` | Choice | choices: `SUCCESS`, `DUPLICATE`, `REJECTED`, `FAILED` |
| Response Status | `response_status` | Integer |  |
| Correlation ID | `correlation_id` | String | max length 64 |
| Event ID | `event_id` | String | max length 64 |
| Source System | `source_system` | String | max length 40 |
| Authenticated User | `authenticated_user` | String | max length 100 |
| Duration (ms) | `duration_ms` | Integer |  |
| Timestamp | `logged_at` | Date/Time |  |
| Error Details | `error_details` | String | max length 4000 |
### Planned tables (later phases)

| Table | Phase | Notes |
|---|---|---|
| Sensor, Sensor Reading | 3 | IoT evidence linked to Farm and Crop Incident |
| Drone Mission | 4 | Extends Task (approvals), references Farm, Drone, Crop Incident |
| Field Task | 4 | Extends Task, references Farm, Crop Incident |
| Resource Request | 4 | Extends Task, references Farm, Crop Incident |

## Drone Management service (SQLite)

Database file: `data/drone_service.db` (git-ignored; created and seeded on startup
from [`database/seed_data/drone_service.json`](../database/seed_data/drone_service.json)).

| Table | Key | Purpose |
|---|---|---|
| `drones` | `drone_id` | Registry: farm, model, battery, GPS, availability, maintenance |
| `missions` | `mission_id` (`MSN-…`); unique `servicenow_mission_number` | Missions and the verified approval evidence |
| `published_events` | `event_id` | Outbox of events sent to ServiceNow with delivery status, attempts and ServiceNow's response |
| `integration_logs` | `id` | One row per outbound HTTP attempt (no bodies, no credentials) |

Seeded simulated drones (all on `FARM-101`):

| Drone | Battery | Availability | Maintenance | Mission-eligible |
|---|---|---|---|---|
| `DRONE-001` | 86% | AVAILABLE | OPERATIONAL | yes |
| `DRONE-002` | 22% | CHARGING | OPERATIONAL | no (battery, charging) |
| `DRONE-003` | 95% | AVAILABLE | MAINTENANCE_DUE | no (maintenance) |

To reset local data, stop the service and delete `data/drone_service.db`.
