# AgriShield Scenario Control Centre

A local web page that sets up **one scenario across all four simulated systems** and
sends the resulting events to ServiceNow. It replaces hand-editing four databases or
sending a dozen Postman requests before each demo.

> Everything the Control Centre creates is **simulated data** for a technical
> demonstration. The ServiceNow side (records, rules, approvals) is real once the
> ServiceNow phase is set up on your PDI.

## Components

```mermaid
flowchart LR
    UI[Control Centre UI<br/>React, served by the orchestrator] --> ORC
    ORC[Scenario Orchestrator<br/>FastAPI :8000, 127.0.0.1 only] -->|optional| CL[Claude API<br/>drafts input data]
    ORC -->|X-API-Key orchestrator| DR[Drone :8001]
    ORC --> IOT[IoT :8002]
    ORC --> WX[Weather :8003]
    ORC --> RES[Resource :8004]
    DR -->|events| SN[ServiceNow PDI]
    IOT -->|events| SN
    WX -->|events| SN
    SN -.->|later phase, through the tunnel| RES & DR
```

| Component | Role | Does not |
|---|---|---|
| UI (`ui/`) | Choose or draft a scenario, preview the four payloads, run, watch, reset | Talk to the systems directly |
| Orchestrator (`services/orchestrator`) | Validates one config, gives every system the same `scenario_id`, `farm_id` and `correlation_id`, then asks the systems to send their events | Compute outcomes or call ServiceNow itself |
| Drone / IoT / Weather / Resource | Store the scenario's input data, derive outcomes with their own deterministic rules, send events to ServiceNow | Trust outcome values from the config or from AI |
| Claude (optional) | Drafts **input data** from a plain-language description, shown for review | Decide outcomes, priorities or approvals |

## Run it

Requires Python 3.11+ and Node.js 20.19+ or 22.12+ (for building the UI).

```bash
pip install -r requirements-dev.txt
```

```bash
python scripts/init_env.py
```

`init_env.py` creates `.env` and generates every API key. Fill in the
`SERVICENOW_*` settings and passwords yourself. `ANTHROPIC_API_KEY` is optional.

```bash
(cd ui && npm install && npm run build)
```

```bash
./scripts/run_all.sh
```

Open <http://127.0.0.1:8000>. Each component can also be started on its own:
`./scripts/run_service.sh drone|iot|weather|resource|orchestrator`.

### Rehearsing without the PDI

`scripts/local_servicenow_stub.py` imitates the *shape* of the AgriShield events
endpoint so you can rehearse the whole flow offline. It is **not ServiceNow**: it
runs no rules, workflows or approvals. Its incident numbers start with `STUB`
(never `AGRI`) and every response carries `"stub": true`.

```bash
python scripts/local_servicenow_stub.py
```

Then set `SERVICENOW_INSTANCE_URL=http://127.0.0.1:8090`,
`SERVICENOW_EVENTS_PATH=/api/x_stub/agrishield/v1/events` and any non-empty
`SERVICENOW_PASSWORD`, `IOT_SERVICE_SERVICENOW_PASSWORD` and
`WEATHER_SERVICE_SERVICENOW_PASSWORD` in `.env`.

## What happens in a run

1. **Choose**: a preset, or a Claude draft, loaded into the editor. Nothing runs yet.
2. **Preview and validate**: the orchestrator checks the config (farm area vs
   affected area, unique IDs, value ranges) and shows the exact activation payload
   for each system plus the events that may follow.
3. **Run** (`POST /api/runs`, answered 202; the UI polls every second):
   1. Any earlier live run on the same farm is reset first (status `SUPERSEDED`).
   2. Each system is activated with `POST /api/v1/scenario-runs`. Each system
      snapshots the farm's current data, then applies the scenario. If any
      activation fails, the systems already activated are rolled back and the run
      is `FAILED`.
   3. Events are sent through the systems' own endpoints:
      * Drone: always one event, `CROP_ANOMALY_DETECTED` or `CROP_SURVEY_COMPLETED`
        (`event_id` = `<scenario_id>-drone`).
      * IoT: one `SENSOR_THRESHOLD_BREACHED` per breached reading, if the IoT
        thresholds say so (`<scenario_id>-iot-<READING_TYPE>`).
      * Weather: one `WEATHER_ALERT` if flight suitability is not `SUITABLE`
        (`<scenario_id>-weather`).
      * Resource: sends no events. ServiceNow will ask it later (treatment plan,
        resource requests).
   4. Status becomes `ACTIVE`, or `ACTIVE_WITH_ERRORS` if any event was not
      delivered. Undelivered events stay in that system's outbox and can be
      redelivered.
4. **Results**: the UI shows what each system *decided* (drone eligibility, sensor
   breaches, flight suitability, stock shortfall) and the ServiceNow incident
   number returned. Every step shows its real HTTP method, path, status, duration,
   request and response. No step is filled in by the orchestrator.
5. **Reset**: restores the farm in all four systems to the snapshot taken at
   activation.

## Isolation and reset rules

* **One live run per farm.** Runs on different farms (FARM-101 and FARM-102) do not
  touch each other's data. A new run on the same farm supersedes the old one.
* **Same IDs everywhere**: one `scenario_id` (`SCN-…`) and one `correlation_id`
  (`corr-…`) per run, stored by all four systems and carried in every event, so
  ServiceNow groups the run's events under one incident.
* **Reset restores, it never deletes history**:
  * Drone, IoT and Weather put the farm's data back as it was. IoT readings
    added by the run are removed.
  * Resource requests opened during the run are **cancelled**, with a note naming
    the run. They are not deleted.
  * **ServiceNow records stay** for audit. Old incidents do not affect new runs,
    because every run has a new correlation ID. Marking them as "from a reset
    run" is part of the ServiceNow phase.
* Each run records who started it (`started_by`, from the "Your name" field), and
  `GET /api/runs?started_by=…` filters by person.

## Presets

| Preset | Farm | Systems decide (verified against live services and the local stub) | Events |
|---|---|---|---|
| Normal conditions | FARM-101 | Drone eligible, no sensor breach, flight `SUITABLE` | `CROP_SURVEY_COMPLETED`, recorded with no incident |
| Insect infestation | FARM-102 Green Valley, 15 ac | Neem needed 9 L (2 L/ac × 4.5 ac), 3 L in stock → `INSUFFICIENT`, short 6 L; flight `SUITABLE` | `CROP_ANOMALY_DETECTED` → one incident |
| Drone safety | FARM-101 | Soil moisture 18% below 25% → breach; wind 28 km/h, rain 75% → flight `UNSUITABLE`; fungicide `INSUFFICIENT` | Anomaly creates the incident, IoT and weather alerts correlate to it |

The "What this scenario is designed to show" card in the UI is design intent only.
The results panel always shows what the systems actually computed.

## Claude scenario drafting

* Off until `ANTHROPIC_API_KEY` is set in `.env`. Without it the box is disabled
  and says so. Presets still work.
* Claude returns **input data only** in the scenario config format. It is validated
  (one repair attempt) and loaded into the editor. Nothing runs until a person
  presses Run.
* Claude never sets priorities, outcomes or approvals: the systems' rules and
  people in ServiceNow do.

## Security

* The orchestrator binds to `127.0.0.1` and has no login. **Do not expose port
  8000 through the tunnel.** Only the four systems need to be reachable from
  ServiceNow (in a later phase).
* The orchestrator presents `AGRISHIELD_ORCHESTRATOR_API_KEY` to the systems. Only
  that key can activate or reset scenario runs.
* API responses, logs and the UI never show keys or passwords.

## Still needed on the ServiceNow side

The Python side is complete and tested. The ServiceNow scripts currently on the PDI
are the Phase 2 version, which rejects unknown fields. Until the ServiceNow phase
updates them, **every scenario event is refused with HTTP 400**, including the
drone event, and the run shows `ACTIVE_WITH_ERRORS`. Plain Phase 2 events sent
from Postman are not affected: `scenario_id` and empty optional fields are left
out of their payloads.

The ServiceNow phase must:

* Accept `scenario_id` in the envelope, and store it on External Event and Crop
  Incident.
* Accept `vegetation_index` in crop-anomaly data, and add the anomaly type
  `POSSIBLE_INSECT_INFESTATION`.
* Handle `CROP_SURVEY_COMPLETED` (record only, no incident),
  `SENSOR_THRESHOLD_BREACHED` and `WEATHER_ALERT`.
* Add integration users and source-user properties for `IOT_MONITORING` and
  `WEATHER_MONITORING`.
* Add FARM-102 (Green Valley Farm, 15 acres) to the Farm table.
* Change the Crop Incident number prefix from `CINC` to `AGRI`.
* Mark records that came from a run that was later reset.

## Orchestrator API (`http://127.0.0.1:8000/api`, OpenAPI at `/docs`)

| Method | Path | Purpose |
|---|---|---|
| GET | `/systems` | Reachability of the four systems and whether each can reach ServiceNow |
| GET | `/scenarios` | Preset configs |
| GET | `/generator` | Whether Claude drafting is configured |
| POST | `/scenarios/generate` | Claude draft (`503 CLAUDE_NOT_CONFIGURED` without a key) |
| POST | `/scenarios/preview` | Validate a config and show the four payloads |
| POST | `/runs` | Start a run (202; `409 RUN_IN_PROGRESS` if that farm is busy) |
| GET | `/runs`, `/runs/{scenario_id}` | Runs (filters `farm_id`, `started_by`) and one run with its step timeline |
| POST | `/runs/{scenario_id}/reset` | Reset (202) |
| GET | `/farms/{farm_id}/state` | What each system currently holds for a farm |
