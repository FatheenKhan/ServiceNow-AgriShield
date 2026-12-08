# AgriShield Demo Guide

Part A is the Phase 2 Postman demo. Part B uses the Scenario Control Centre.

**Say it clearly during the demo:** the drones, detections and farm data are
**simulated**. The ServiceNow platform behaviour (records, validation, duplicate
protection, logging) is real.

## Part A: Postman (Phase 2)

### Before the session

1. Wake the PDI and log in (it hibernates after inactivity).
2. Start the drone service: `./scripts/run_drone_service.sh` (or the `uvicorn`
   command in the README). Check `http://localhost:8001/health` shows
   `"servicenow_events_configured": true`.
3. In Postman select the **AgriShield Local** environment.
4. In ServiceNow open three tabs: *Crop Incidents*, *External Events*,
   *Integration Logs* (AgriShield Agricultural Operations menu).
5. Optional dry run: Postman folder 01, then 02.

### Script

| # | Show | Where | Point to make |
|---|---|---|---|
| 1 | Vetri Paddy Farm (FARM-101, 50 acres, paddy, Trichy) | ServiceNow → Farms | Same farm ID in every system |
| 2 | Registered drones | Postman *01 → List drones* | DRONE-001 eligible; DRONE-002 low battery; DRONE-003 maintenance due. Deterministic eligibility, not AI |
| 3 | Trigger a crop anomaly | Postman *02 → Publish crop anomaly* | Drone service validates, stores, forwards to ServiceNow; response carries the ServiceNow incident number |
| 4 | Incident created | ServiceNow → Crop Incidents | Priority from a deterministic rule (94% confidence, 9% of farm → High). Wording says *possible* anomaly, field verification needed. Linked External Event and Integration Log |
| 5 | Send the same event again | Postman *02 → Resend* | Same incident number, still one incident: duplicate protection |
| 6 | Bad data | Postman *02 → invalid event*, *03 → unknown farm* | Clear 400/404 errors, logged in ServiceNow |
| 7 | Safety preview | Postman *04* | Missions refused: wrong caller (403), approval flag in body (400), low battery (409), approval not verifiable (503) |

### Resetting between runs

Every Postman run generates new event IDs, so the demo repeats without cleanup.
To clear ServiceNow records, delete Crop Incidents and External Events for FARM-101
from their lists. To reset drone state, stop the service and delete
`data/drone_service.db` (re-seeded on start).

## Part B: Scenario Control Centre

Needs the ServiceNow phase on the PDI ([what is missing](scenario-control-centre.md#still-needed-on-the-servicenow-side)).
Until then, rehearse against `scripts/local_servicenow_stub.py`, and do not show its
`STUB…` numbers as ServiceNow incidents.

### Before the session

1. Wake the PDI. Run `./scripts/run_all.sh` and open <http://127.0.0.1:8000>.
2. The systems bar must show all four systems reachable, with no
   "ServiceNow not configured" badge.
3. Enter your name in "Your name".
4. Optional: reset any live runs left over from a rehearsal (Recent runs → Open → Reset).

### Script

| # | Do | Point to make |
|---|---|---|
| 1 | Choose **Normal conditions** → Overview | One scenario sets up four independent systems for FARM-101 |
| 2 | Payloads tab | The exact data each system receives. Same farm and placeholder IDs everywhere |
| 3 | Run | Steps appear live: four activations, then the survey event. No incident: nothing is wrong |
| 4 | Choose **Insect infestation** (FARM-102) → Run | The drone event creates an incident. The Resource system's own rule computes a 6 L neem shortfall |
| 5 | Open a step's "Request and response" | Real HTTP calls and responses, nothing filled in by the UI |
| 6 | Choose **Drone safety** (FARM-101) → Run | It supersedes the normal run on FARM-101. Soil-moisture and weather alerts correlate to the same incident. Flight is unsuitable, so no drone mission should be approved |
| 7 | Show the incident in ServiceNow | One incident per run, grouped by correlation ID |
| 8 | Reset FARM-102 → Check live state | The farm is back to its previous data. ServiceNow records stay for audit. FARM-101 is untouched |

Say it clearly: the farms, drones, sensors and weather are **simulated**. Outcomes come
from deterministic rules in each system; Claude (if enabled) only drafts input data.
