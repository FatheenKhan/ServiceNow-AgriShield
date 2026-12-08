# AgriShield API Contracts

Status: **Phase 2**. The Drone Management API and the ServiceNow inbound events API
are implemented. Contracts marked *planned* are for later phases.

All payloads are JSON. All timestamps are ISO 8601 UTC with second precision and a
`Z` suffix (`2026-12-08T08:30:00Z`). Identifiers are shared across systems:

| Identifier | Format | Example |
|---|---|---|
| Farm ID | `FARM-<3-6 digits>` | `FARM-101` |
| Drone ID | `DRONE-<3-6 digits>` | `DRONE-001` |
| Event ID | 1–64 chars `[A-Za-z0-9._:-]`, UUID recommended | `6f1c2b8e-8f0e-4b8c-9a55-0c8f3c1d2e01` |
| Correlation ID | 1–64 chars `[A-Za-z0-9._:-]` | `corr-10001` |

Correlation IDs travel in the body and in the `X-Correlation-ID` header. Every
service echoes `X-Correlation-ID` on its responses.

## 1. Common event envelope

Sent by every external system to ServiceNow.

```json
{
  "event_id": "6f1c2b8e-8f0e-4b8c-9a55-0c8f3c1d2e01",
  "event_type": "CROP_ANOMALY_DETECTED",
  "source_system": "DRONE_MANAGEMENT",
  "event_version": "1.0",
  "occurred_at": "2026-12-08T08:30:00Z",
  "farm_id": "FARM-101",
  "correlation_id": "corr-10001",
  "data": { }
}
```

| Field | Rules |
|---|---|
| `event_id` | Required, unique forever. Duplicate protection key. |
| `event_type` | Required. Supported: `CROP_ANOMALY_DETECTED` (Phase 2). |
| `source_system` | `DRONE_MANAGEMENT` \| `IOT_MONITORING` \| `WEATHER_MONITORING` \| `RESOURCE_MANAGEMENT`. Must belong to the authenticated integration user. |
| `event_version` | `"1.0"` |
| `occurred_at` | Required UTC timestamp, not more than 10 minutes in the future. |
| `farm_id` | Required, must exist and be `ACTIVE` in ServiceNow. |
| `correlation_id` | Required. Events with the same correlation ID on the same farm are attached to the same open incident. |
| `data` | Event-specific object; unknown fields are rejected. |

### `CROP_ANOMALY_DETECTED` data

| Field | Type | Rules |
|---|---|---|
| `drone_id` | string | Required, Drone ID format |
| `anomaly_type` | string | `POSSIBLE_CROP_DISEASE`, `POSSIBLE_PEST_DAMAGE`, `POSSIBLE_NUTRIENT_DEFICIENCY`, `POSSIBLE_WATER_STRESS`, `POSSIBLE_WEED_INFESTATION`, `UNKNOWN` |
| `confidence` | number | Required, 0–1 |
| `affected_area_acres` | number | Required, > 0, not larger than the farm (checked by ServiceNow) |
| `location` | object | Optional `{"latitude": -90..90, "longitude": -180..180}` |
| `image_reference` | string | Optional, ≤ 255 chars |
| `notes` | string | Optional, ≤ 1000 chars |

Anomaly types are deliberately phrased as *possible*: a drone detection is never a
confirmed diagnosis.

## 2. ServiceNow inbound events API

```
POST https://<instance>.service-now.com/api/<scope>/agrishield/v1/events
Authorization: Basic <integration user>
Content-Type: application/json
X-Correlation-ID: <optional>
```

Body: the common event envelope. ServiceNow wraps every response in `{"result": ...}`.

### Success

| HTTP | `result.status` | Meaning |
|---|---|---|
| 201 | `CREATED` | New Crop Incident created |
| 200 | `CORRELATED` | New event attached to the open incident with the same correlation ID |
| 200 | `DUPLICATE` | `event_id` already processed; nothing created |

```json
{
  "result": {
    "status": "CREATED",
    "message": "Crop Incident AGRI0001001 created.",
    "event_id": "6f1c2b8e-8f0e-4b8c-9a55-0c8f3c1d2e01",
    "correlation_id": "corr-10001",
    "external_event_sys_id": "…",
    "incident_number": "AGRI0001001",
    "incident_sys_id": "…",
    "incident_priority": "2"
  }
}
```

### Errors

```json
{
  "result": {
    "status": "REJECTED",
    "error_code": "FARM_NOT_FOUND",
    "message": "Farm FARM-999 is not registered in ServiceNow.",
    "event_id": "…",
    "correlation_id": "…",
    "details": [ {"field": "data.confidence", "message": "Required number between 0 and 1."} ]
  }
}
```

| HTTP | `error_code` |
|---|---|
| 400 | `INVALID_REQUEST`, `INVALID_JSON`, `INVALID_EVENT`, `UNSUPPORTED_EVENT_TYPE`, `INVALID_EVENT_SOURCE`, `OCCURRED_AT_IN_FUTURE` |
| 401 | (platform) missing or wrong credentials |
| 403 | `FORBIDDEN` (missing integration role), `SOURCE_NOT_AUTHORIZED`, `SOURCE_NOT_CONFIGURED` |
| 404 | `FARM_NOT_FOUND` |
| 409 | `EVENT_ID_CONFLICT` (same ID, different content), `FARM_INACTIVE`, `EVENT_IN_PROGRESS` |
| 413 | `PAYLOAD_TOO_LARGE` |
| 500 | `INTERNAL_ERROR` (`status: FAILED`); the External Event is marked `FAILED` and resending the same event reprocesses it |

Every call, accepted or not, writes an **Integration Log** record.

## 3. Drone Management API (simulated)

Base URL: `http://localhost:8001` · OpenAPI docs: `/docs` · Auth header: `X-API-Key`.

Clients:

* **operator** (`DRONE_SERVICE_API_KEY`): Postman, operators, the simulated fleet.
* **servicenow** (`DRONE_SERVICE_SERVICENOW_CLIENT_API_KEY`): the ServiceNow instance.

| Method | Path | Clients | Purpose |
|---|---|---|---|
| GET | `/health` | none | Health and integration configuration flags |
| GET | `/api/v1/drones?farm_id=` | both | List drones with eligibility |
| GET | `/api/v1/drones/available?farm_id=` | both | Drones eligible for a mission |
| GET | `/api/v1/drones/{drone_id}` | both | One drone |
| POST | `/api/v1/drones` | operator | Register a simulated drone |
| PATCH | `/api/v1/drones/{drone_id}` | operator | Simulated telemetry (battery, GPS, availability, maintenance) |
| POST | `/api/v1/events` | operator | Publish an event to ServiceNow |
| GET | `/api/v1/events?farm_id=&delivery_status=&limit=` | both | Outbox, newest first |
| GET | `/api/v1/events/{event_id}` | both | Delivery status of one event |
| POST | `/api/v1/events/{event_id}/redeliver` | operator | Retry delivery of an undelivered event |
| POST | `/api/v1/missions` | servicenow | Create a mission (approval verified with ServiceNow) |
| GET | `/api/v1/missions/{mission_id}` | both | Mission status |
| PATCH | `/api/v1/missions/{mission_id}` | both | Simulated status change |
| GET | `/api/v1/integration-logs?event_id=&correlation_id=` | both | Outbound call attempts |

### Drone eligibility (deterministic)

A drone can fly a mission only if `availability = AVAILABLE`,
`maintenance_status = OPERATIONAL` and `battery_level >= DRONE_SERVICE_MIN_MISSION_BATTERY_PERCENT`
(default 40, a demonstration value).

### `POST /api/v1/events`

Request: the envelope without `source_system` (always `DRONE_MANAGEMENT`).
`event_id`, `occurred_at` and `correlation_id` are optional and generated when
omitted. **Send your own `event_id` if you may retry.**

Checks before anything is sent: schema, unknown fields rejected, drone registered
(`404 DRONE_NOT_FOUND`), drone belongs to `farm_id` (`400 DRONE_FARM_MISMATCH`),
`occurred_at` not in the future (`400 OCCURRED_AT_IN_FUTURE`).

| HTTP | `delivery_status` | Meaning |
|---|---|---|
| 201 | `DELIVERED` | ServiceNow accepted it; see `servicenow.status` / `servicenow.incident_number` |
| 200 | (stored status) | Duplicate request: stored event returned, nothing resent (`duplicate_request: true`) |
| 409 | — | `EVENT_ID_CONFLICT`: same `event_id`, different content |
| 502 | `DELIVERY_FAILED` | ServiceNow unreachable / 5xx after retries. Stored; use `/redeliver` |
| 502 | `REJECTED` | ServiceNow returned 4xx (e.g. `FARM_NOT_FOUND`). Fix the cause, then `/redeliver` |
| 503 | `DELIVERY_FAILED` | ServiceNow integration not configured. Stored; use `/redeliver` |

Response body (all delivery outcomes):

```json
{
  "event_id": "…",
  "event_type": "CROP_ANOMALY_DETECTED",
  "farm_id": "FARM-101",
  "correlation_id": "corr-10001",
  "occurred_at": "2026-12-08T08:30:00Z",
  "delivery_status": "DELIVERED",
  "delivery_attempts": 1,
  "duplicate_request": false,
  "servicenow_http_status": 201,
  "servicenow": {"status": "CREATED", "incident_number": "AGRI0001001", "incident_sys_id": "…", "external_event_sys_id": "…", "message": "…"},
  "last_error": null,
  "envelope": { "...": "exact envelope sent to ServiceNow" },
  "created_at": "…",
  "delivered_at": "…"
}
```

Delivery: timeout `SERVICENOW_TIMEOUT_SECONDS` (10 s), up to `SERVICENOW_MAX_ATTEMPTS`
(3) attempts with exponential backoff for connection errors, timeouts, 429 and 5xx.
4xx responses are not retried. Every attempt is an integration log row.

### `POST /api/v1/missions`

```json
{
  "servicenow_mission_number": "DMSN0001001",
  "incident_number": "AGRI0001001",
  "farm_id": "FARM-101",
  "drone_id": "DRONE-001",
  "mission_type": "CROP_INSPECTION",
  "target_area_acres": 4.5,
  "scheduled_time": "2026-12-08T10:00:00Z",
  "correlation_id": "corr-10001"
}
```

There is no approval field, and unknown fields (e.g. `approval_status`) are rejected.
The service:

1. requires the **servicenow** client key (`403` otherwise);
2. checks the drone belongs to the farm and is eligible (`409 DRONE_NOT_ELIGIBLE` with reasons);
3. asks ServiceNow for the mission's authorization (contract 4 below) and requires
   `approval_status = APPROVED`, `weather_check = PASSED`, matching farm and drone,
   and a recorded approver and time (`403 MISSION_NOT_AUTHORIZED` otherwise);
4. fails closed: if ServiceNow cannot be asked, `503 APPROVAL_VERIFICATION_UNAVAILABLE`.

Repeating a request with the same `servicenow_mission_number` returns the existing
mission (`200`). Status transitions: `SCHEDULED → IN_PROGRESS | CANCELLED | FAILED`,
`IN_PROGRESS → COMPLETED | FAILED`.

### Error body (all Python services)

```json
{
  "error": {"code": "INVALID_REQUEST", "message": "The request failed validation.", "details": [{"field": "data.confidence", "message": "…"}]},
  "correlation_id": "corr-…"
}
```

Schema validation failures return **400** (not FastAPI's default 422).

## 4. ServiceNow mission authorization API (*planned, Phase 4*)

```
GET /api/<scope>/agrishield/v1/missions/{mission_number}/authorization
```

```json
{
  "result": {
    "mission_number": "DMSN0001001",
    "farm_id": "FARM-101",
    "drone_id": "DRONE-001",
    "approval_status": "APPROVED",
    "weather_check": "PASSED",
    "approved_by": "farm.supervisor",
    "approved_at": "2026-12-08T09:05:00Z"
  }
}
```

The drone service already implements the client side of this contract; until the
ServiceNow resource exists, every mission request is refused.

## 5. Scenario Control Centre additions

Each system's full contract is in its OpenAPI page (`http://127.0.0.1:800X/docs`).

### Envelope

Optional `scenario_id`: 1 to 64 letters, digits or `. _ : -`. The orchestrator uses `SCN-` followed by 12 hex characters. It is present only on events
from a scenario run. When present, the system checks that it is the farm's active
run and uses that run's correlation ID (`409 SCENARIO_NOT_ACTIVE`,
`400 CORRELATION_MISMATCH`). Empty optional fields are omitted from the JSON.

### New event types

| `event_type` | Source | `data` fields |
|---|---|---|
| `CROP_SURVEY_COMPLETED` | Drone | `drone_id`, `surveyed_area_acres`, `result` = `NO_ANOMALY_DETECTED`, `vegetation_index`?, `notes`? |
| `SENSOR_THRESHOLD_BREACHED` | IoT | `sensor_id`, `reading_type`, `value`, `unit`, `threshold`, `comparison` (`BELOW`/`ABOVE`), `recorded_at` |
| `WEATHER_ALERT` | Weather | `condition`, `temperature_c`, `wind_speed_kmph`, `rainfall_probability_pct`, `flight_suitability` (`MARGINAL`/`UNSUITABLE`), `reasons` |

`CROP_ANOMALY_DETECTED` gains the optional `vegetation_index` and the anomaly type
`POSSIBLE_INSECT_INFESTATION`.

### Scenario runs (all four systems)

| Method | Path | Caller | Result |
|---|---|---|---|
| POST | `/api/v1/scenario-runs` | orchestrator key only | `201` activated: the farm is snapshotted, then the scenario state is applied. `200` for an identical repeat. `409 SCENARIO_CONFLICT` for the same ID with different content. A farm's earlier active run becomes `SUPERSEDED` |
| POST | `/api/v1/scenario-runs/{id}/reset` | orchestrator key only | `200`: snapshot restored, status `RESET` |
| GET | `/api/v1/scenario-runs`, `/{id}` | any client | runs with their status and the applied state |

Body: `scenario_id`, `scenario_key`, `farm_id`, `correlation_id`, `started_by`?,
`state` (system-specific: drones / sensors / weather current and forecast / inventory,
officers and treatment check).

### Resource requests

`PATCH /api/v1/resource-requests/{id}` with `status: APPROVED` is accepted only from
the ServiceNow client key and needs `approval_reference`
(`403 APPROVAL_REQUIRES_SERVICENOW`, `400 APPROVAL_REFERENCE_REQUIRED`).
