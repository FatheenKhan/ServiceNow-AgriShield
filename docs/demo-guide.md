# AgriShield Demo Guide (Phase 2)

Covers demo steps 1–4 of CLAUDE.md §18. Later phases extend this guide.

**Say it clearly during the demo:** the drones, detections and farm data are
**simulated**. The ServiceNow platform behaviour (records, validation, duplicate
protection, logging) is real.

## Before the session

1. Wake the PDI and log in (it hibernates after inactivity).
2. Start the drone service: `./scripts/run_drone_service.sh` (or the `uvicorn`
   command in the README). Check `http://localhost:8001/health` shows
   `"servicenow_events_configured": true`.
3. In Postman select the **AgriShield Local** environment.
4. In ServiceNow open three tabs: *Crop Incidents*, *External Events*,
   *Integration Logs* (AgriShield Agricultural Operations menu).
5. Optional dry run: Postman folder 01, then 02.

## Script

| # | Show | Where | Point to make |
|---|---|---|---|
| 1 | Vetri Paddy Farm (FARM-101, 50 acres, paddy, Trichy) | ServiceNow → Farms | Same farm ID in every system |
| 2 | Registered drones | Postman *01 → List drones* | DRONE-001 eligible; DRONE-002 low battery; DRONE-003 maintenance due. Deterministic eligibility, not AI |
| 3 | Trigger a crop anomaly | Postman *02 → Publish crop anomaly* | Drone service validates, stores, forwards to ServiceNow; response carries the ServiceNow incident number |
| 4 | Incident created | ServiceNow → Crop Incidents | Priority from a deterministic rule (94% confidence, 9% of farm → High). Wording says *possible* anomaly, field verification needed. Linked External Event and Integration Log |
| 5 | Send the same event again | Postman *02 → Resend* | Same incident number, still one incident: duplicate protection |
| 6 | Bad data | Postman *02 → invalid event*, *03 → unknown farm* | Clear 400/404 errors, logged in ServiceNow |
| 7 | Safety preview | Postman *04* | Missions refused: wrong caller (403), approval flag in body (400), low battery (409), approval not verifiable (503) |

## Resetting between runs

Every Postman run generates new event IDs, so the demo repeats without cleanup.
To clear ServiceNow records, delete Crop Incidents and External Events for FARM-101
from their lists. To reset drone state, stop the service and delete
`data/drone_service.db` (re-seeded on start).
