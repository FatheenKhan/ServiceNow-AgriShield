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

| Phase | Status |
|---|---|
| 1 Foundation | Done |
| 2 Drone Management → ServiceNow Crop Incident | Built and tested offline; **verify on your PDI** ([setup guide](docs/servicenow-setup.md)) |
| 3–6 | Not started |

## Quick start (Drone Management service)

Requires Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
```

### Configure

```bash
cp .env.example .env             # Windows: copy .env.example .env
python scripts/generate_api_key.py   # run twice: one key per client
```

Edit `.env`:

| Variable | Value |
|---|---|
| `DRONE_SERVICE_API_KEY` | first generated key (Postman / operator) |
| `DRONE_SERVICE_SERVICENOW_CLIENT_API_KEY` | second generated key (ServiceNow, later phases) |
| `SERVICENOW_INSTANCE_URL` | `https://devXXXXXX.service-now.com` |
| `SERVICENOW_USERNAME` / `SERVICENOW_PASSWORD` | the integration user from the [setup guide](docs/servicenow-setup.md#5-integration-user) |
| `SERVICENOW_EVENTS_PATH` | `/api/<scope>/agrishield/v1/events` |

`.env` is git-ignored. Never commit it.

### Run

```bash
./scripts/run_drone_service.sh
```

Or, on any OS, from the repository root:

```bash
python -m uvicorn services.drone_service.app.main:create_app --factory --port 8001
```

* Health: <http://localhost:8001/health>
* Interactive API docs: <http://localhost:8001/docs>

The SQLite database `data/drone_service.db` is created and seeded with simulated
drones on first start.

### Test

```bash
./scripts/run_tests.sh
```

This runs the Python tests and the offline ServiceNow script logic tests (Node.js 18+).

## End-to-end test with Postman

1. Complete the [ServiceNow setup](docs/servicenow-setup.md).
2. Import `postman/AgriShield.postman_collection.json` and
   `postman/AgriShield.local.postman_environment.example.json`.
3. Fill in the environment's secret values (keys from `.env`, ServiceNow integration password).
4. Run folders **01 → 04** in order. Folder **02** is the Phase 2 milestone: one
   anomaly creates exactly one ServiceNow Crop Incident, and resending it does not
   create another.

## Documentation

* [Architecture](docs/architecture.md)
* [API contracts](docs/api-contracts.md)
* [Data model](docs/data-model.md)
* [ServiceNow PDI setup](docs/servicenow-setup.md)
* [Demo guide](docs/demo-guide.md)
* [Implementation plan](docs/implementation-plan.md)

## Repository layout

```
services/drone_service/   Drone Management System (FastAPI) + tests
shared/                   common schemas, authentication, ServiceNow client, utilities
servicenow/               ServiceNow scoped-app scripts, table schema, offline tests
database/seed_data/       simulated seed data
postman/                  Postman collection and environment template
docs/                     documentation
scripts/                  run and test helpers
```
