# AgriShield Architecture

ServiceNow is the central coordination platform. Each external agricultural system
is an independent, **simulated** FastAPI service with its own SQLite database, API,
validation and business logic. Systems integrate only through REST.

```mermaid
flowchart LR
    PM[Postman] -->|X-API-Key| DR

    subgraph EXT[Simulated external systems - Python FastAPI + SQLite]
        DR[Drone Management<br/>:8001 - Phase 2]
        IOT[IoT Monitoring<br/>Phase 3]
        WX[Weather Monitoring<br/>Phase 3]
        RES[Resource Management<br/>Phase 3]
        AI[Investigation service<br/>optional, Phase 5]
    end

    subgraph SN[ServiceNow PDI - scoped app]
        API[Scripted REST API<br/>/agrishield/v1/events]
        EP[AgriShieldEventProcessor]
        TBL[(Farm, Drone, Crop Incident,<br/>External Event, Integration Log)]
        FD[Flow Designer<br/>Phase 4]
    end

    DR -->|Basic auth, integration user| API
    API --> EP --> TBL
    FD -.->|RESTMessageV2, Phase 4| DR & IOT & WX & RES & AI
```

## Phase 2 flow: crop anomaly → Crop Incident

```mermaid
sequenceDiagram
    participant P as Postman
    participant D as Drone Management API
    participant DB as Drone SQLite
    participant S as ServiceNow Scripted REST
    participant T as ServiceNow tables

    P->>D: POST /api/v1/events (X-API-Key)
    D->>D: validate schema, drone, farm, timestamp
    D->>DB: store event in outbox (PENDING)
    D->>S: POST /api/<scope>/agrishield/v1/events (Basic auth, X-Correlation-ID)
    S->>S: role + source-user check, validate envelope
    S->>T: duplicate check on event_id
    S->>T: validate farm, insert External Event
    S->>T: create Crop Incident (or correlate)
    S->>T: Integration Log
    S-->>D: 201 {result: CREATED, incident_number}
    D->>DB: DELIVERED + ServiceNow response, integration log
    D-->>P: 201 {delivery_status: DELIVERED, servicenow: {...}}
```

## Scenario Control Centre

A local React UI and FastAPI orchestrator (port 8000, localhost only) set up one scenario
across all four systems with a shared `scenario_id`, `farm_id` and `correlation_id`, then
ask the systems to send their events. See [scenario-control-centre.md](scenario-control-centre.md).

## Responsibilities

| Component | Owns | Does not |
|---|---|---|
| Drone Management (simulated) | Drone registry, telemetry, mission records, publishing drone events | Decide on incidents, approve missions |
| ServiceNow | Farms, incidents, evidence, approvals, orchestration, audit | Simulate equipment |
| AI investigation (Phase 5, optional) | Structured analysis of supplied evidence | Approve, launch missions, override safety rules |

## Duplicate protection and idempotency

Two independent layers, so a retried event never creates a second incident:

1. **Drone service outbox**: `event_id` is the primary key of `published_events`.
   A repeated request with the same content returns the stored result without
   resending; different content returns `409`.
2. **ServiceNow**: the External Event `event_id` column has a unique index, and the
   processor compares a SHA-256 of the canonical payload. Already processed →
   `200 DUPLICATE`; different content → `409`; previously failed → reprocessed.

Events with a *new* `event_id` but the same `correlation_id` and farm are attached
to the open incident (`CORRELATED`) as additional evidence.

## Reliability

* Event is stored **before** delivery; nothing is lost if ServiceNow is down.
* Outbound timeout (10 s) and up to 3 attempts with exponential backoff, only for
  transient failures (connection errors, timeouts, 429, 5xx).
* Every attempt is logged in the drone service; every inbound call is logged in
  ServiceNow's Integration Log. Both carry the correlation ID.
* Failed deliveries are recovered with `POST /api/v1/events/{id}/redeliver`.
* A ServiceNow processing failure marks the External Event `FAILED`; resending the
  same event reprocesses it.

## Security

* **Drone API**: API keys per client (`operator`, `servicenow`) from environment
  variables, compared in constant time. Missing/invalid key → 401, wrong client → 403.
* **ServiceNow inbound**: Basic auth as a dedicated *web-service-only* integration
  user, role `<scope>.integration`, **and** a per-source mapping
  (`<scope>.source_user.<SOURCE>`) so a caller cannot claim another system's identity.
  Even `admin` is refused.
* **Mission safety** (already enforced by the drone service): missions only from the
  ServiceNow client, unknown fields such as `approval_status` rejected, deterministic
  drone eligibility checks, and approval verified by calling ServiceNow, failing closed.
* Secrets live only in `.env` (git-ignored) and Postman *secret* variables. Logs and
  integration records never contain credentials or request bodies.

## What is real and what is simulated

| Real | Simulated |
|---|---|
| ServiceNow platform: tables, scripts, REST API, records, logs | Drones, telemetry, anomaly detections, farm data |
| HTTP integration, authentication, retries, idempotency | Mission execution: no drone physically flies |

## Repository layout

```
services/drone_service/   FastAPI app (routes, models, schemas, services) + tests
services/iot_service/, weather_service/, resource_service/   the other simulated systems
services/orchestrator/    Scenario Orchestrator (presets, Claude drafting, runs)
ui/                       Scenario Control Centre (React)
shared/                   envelope schemas, API-key auth, ServiceNow client, utilities
servicenow/               Script Includes, Scripted REST script, background scripts,
                          table schema, offline logic tests (mocks)
database/seed_data/       simulated seed data
postman/                  collection + environment template
docs/                     architecture, contracts, data model, setup, demo guide
scripts/                  run/test helpers
```
