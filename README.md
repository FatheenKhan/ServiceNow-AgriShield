# AgriShield

**Intelligent Agricultural Operations Management Platform** built on ServiceNow.

ServiceNow coordinates independent agricultural systems (drones, IoT, weather,
resources) through REST APIs: it receives events, creates and tracks incidents,
gathers evidence, obtains human approval and manages the response.

> **Simulated data.** The external systems in this repository are simulations for a
> technical demonstration. No real drone, sensor or weather station is involved.

See [CLAUDE.md](CLAUDE.md) for the full specification and
[docs/implementation-plan.md](docs/implementation-plan.md) for progress.

## Status

| Part | Status |
|---|---|
| 1 Foundation | Done |
| 2 Drone Management → ServiceNow Crop Incident | Built and tested offline; **verify on your PDI** ([setup guide](docs/servicenow-setup.md)) |
| Scenario Control Centre: UI, orchestrator, IoT / Weather / Resource systems | Built; rehearsed end to end against a local ServiceNow stub ([guide](docs/scenario-control-centre.md)) |
| ServiceNow side for the new events, Flow Designer, approvals, workspace | Not started |

## Quick start

Requires Python 3.11+ (and Node.js 20.19+ or 22.12+ to build the UI).

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
```

### Configure

```bash
python scripts/init_env.py
```

This creates `.env` from `.env.example` and generates every API key (it never
overwrites existing values). Then edit `.env`:

| Variable | Value |
|---|---|
| `SERVICENOW_INSTANCE_URL` | `https://devXXXXXX.service-now.com` |
| `SERVICENOW_USERNAME` / `SERVICENOW_PASSWORD` | the drone integration user from the [setup guide](docs/servicenow-setup.md#5-integration-user) |
| `IOT_SERVICE_SERVICENOW_PASSWORD`, `WEATHER_SERVICE_SERVICENOW_PASSWORD` | their own integration users (ServiceNow phase) |
| `SERVICENOW_EVENTS_PATH` | `/api/<scope>/agrishield/v1/events` |
| `ANTHROPIC_API_KEY` | optional: enables "Draft with Claude" |

`.env` is git-ignored. Never commit it.

### Run

```bash
(cd ui && npm install && npm run build)
```

```bash
./scripts/run_all.sh
```

* Scenario Control Centre: <http://127.0.0.1:8000> (local only, never tunnel it)
* Drone, IoT, Weather and Resource systems on ports 8001 to 8004. Each one has `/health` and interactive docs at `/docs`.

One component at a time: `./scripts/run_service.sh drone|iot|weather|resource|orchestrator`.
SQLite databases are created under `data/` and seeded with simulated data on first start.

### Test

```bash
./scripts/run_tests.sh
```

This runs the Python tests (all five services, with ServiceNow mocked) and the
offline ServiceNow script logic tests (Node.js 18+).

## End-to-end test with Postman

1. Complete the [ServiceNow setup](docs/servicenow-setup.md).
2. Import `postman/AgriShield.postman_collection.json` and
   `postman/AgriShield.local.postman_environment.example.json`.
3. Fill in the environment's secret values (keys from `.env`, ServiceNow integration password).
4. Run folders **01 → 04** in order. Folder **02** is the Phase 2 milestone: one
   anomaly creates exactly one ServiceNow Crop Incident, and resending it does not
   create another.
5. Folder **05** drives the Scenario Control Centre through its API (insect
   infestation on FARM-102, then reset); folder **06** reads the IoT, Weather and
   Resource systems.

## Documentation

* [Scenario Control Centre](docs/scenario-control-centre.md)
* [Architecture](docs/architecture.md)
* [API contracts](docs/api-contracts.md)
* [Data model](docs/data-model.md)
* [ServiceNow PDI setup](docs/servicenow-setup.md)
* [Demo guide](docs/demo-guide.md)
* [Implementation plan](docs/implementation-plan.md)

## Repository layout

```
services/drone_service/   Drone Management System (FastAPI) + tests
services/iot_service/     IoT Monitoring System (FastAPI) + tests
services/weather_service/ Weather Monitoring System (FastAPI) + tests
services/resource_service/ Resource Management System (FastAPI) + tests
services/orchestrator/    Scenario Orchestrator, presets, Claude drafting + end-to-end tests
ui/                       Scenario Control Centre (React + Vite + TypeScript)
shared/                   common schemas, auth, ServiceNow client, outbox, scenario-run framework
servicenow/               ServiceNow scoped-app scripts, table schema, offline tests
database/seed_data/       simulated seed data
postman/                  Postman collection and environment template
docs/                     documentation
scripts/                  run and test helpers
```
