# AgriShield Implementation Plan

## Repository inspection (start of Phase 1)

The repository was empty: no code, configuration or dependencies to preserve.
The structure follows CLAUDE.md §12, with two additions: `servicenow/` holds the
ServiceNow artefacts as source files, and `shared/integrations/` holds the outbound
ServiceNow client.

## Status

| Phase | Status |
|---|---|
| 1 Foundation | **Done**: structure, configuration via `.env`, shared envelope schemas, API-key auth, correlation IDs, error format, logging, SQLite |
| 2 First end-to-end integration | **Built, waiting for PDI verification**: drone service complete with tests; ServiceNow scripts written and tested offline; Postman collection ready. Milestone is met only when Postman folder 02 passes against the real PDI |
| Scenario Control Centre | **Built** (branch `claude/scenario-control-centre`): IoT, Weather and Resource services, Scenario Orchestrator with presets and optional Claude drafting, React UI. Rehearsed end to end against a local ServiceNow stub. See [scenario-control-centre.md](scenario-control-centre.md) |
| 3 IoT, Weather, Resource in ServiceNow | Not started: event processor, farm, users, AGRI numbering ([list](scenario-control-centre.md#still-needed-on-the-servicenow-side)) |
| 4 Flow Designer orchestration | Not started |
| 5 Investigation service | Not started |
| 6 Dashboard and demo | Not started |

## How Phase 2 was verified

| Check | Result | What it proves |
|---|---|---|
| `pytest` (drone service, ServiceNow mocked with `httpx.MockTransport`) | passing | Validation, auth, idempotency, retries, logging, mission safety checks |
| `node --test servicenow/tests/*.test.js` (ServiceNow APIs mocked) | passing | Event processor logic and field names; **not** platform behaviour |
| ES5 parse of all ServiceNow scripts | passing | Scripts load in either JavaScript mode |
| Local rehearsal: Postman collection run with newman against the drone service and the ServiceNow scripts on mocks | passing | Collection, drone service and script logic work together |
| **Postman against the real PDI** | **pending: needs your PDI** | The actual milestone |

## How the Scenario Control Centre was verified

| Check | Result | What it proves |
|---|---|---|
| `pytest` (all five services; ServiceNow mocked) | passing | Each system's rules, auth, outbox, scenario activation, reset and rollback |
| Orchestrator end-to-end tests (the four real apps in-process, simulated ServiceNow) | passing | Same IDs across systems, all three presets, supersede, rollback, ServiceNow down |
| Live rehearsal: all services on localhost, `scripts/local_servicenow_stub.py`, UI driven with Playwright | passing | UI, polling, run timeline, reset dialog and live state work against running services |
| **Real PDI** | **pending: ServiceNow phase** | ServiceNow accepts the new event types |

## Decisions and assumptions

1. **ServiceNow artefacts are delivered as source files plus a step-by-step guide**
   (`docs/servicenow-setup.md`), not an update set. A hand-written update set that
   was never loaded on a real instance would be risky. Once the app exists on your
   PDI, link it to this repository with ServiceNow source control so later phases
   can be committed from the instance.
2. **No hardcoded scope**: scripts derive table, role and property names from the
   running scope, so they work with whatever vendor prefix your PDI assigns.
3. **Crop Incident extends Task**: number (`AGRI…`), priority, assignment, work
   notes and approvals come from the platform, which Phase 4 approvals need.
4. **Inbound authentication**: Basic auth with a dedicated web-service-only user,
   plus a source-system-to-user mapping. Universally available on PDIs; the API-key
   plugin is not assumed.
5. **Missions fail closed until Phase 4**: the drone service already verifies
   approvals with ServiceNow; until the ServiceNow authorization endpoint exists,
   no mission can be created.
6. **Correlation**: same correlation ID + same farm + open incident → evidence is
   added to the existing incident instead of opening a new one.

## Next: ServiceNow phase

* IoT, Weather and Resource services reusing `shared/` (auth, envelope, client).
* ServiceNow: Sensor and Sensor Reading tables; new event types
  (`SOIL_MOISTURE_LOW`, `WEATHER_ALERT`), each with a validator in the event processor.
* Outbound RESTMessageV2 definitions for evidence retrieval. ServiceNow must reach
  the local services: needs a tunnel (e.g. ngrok or Cloudflare Tunnel) or a MID Server.
