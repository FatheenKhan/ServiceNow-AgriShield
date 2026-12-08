# CLAUDE.md — AgriShield

## 1. Project Overview

**Project Name:** AgriShield  
**Project Type:** Intelligent Agricultural Operations Management Platform  
**Primary Platform:** ServiceNow Personal Developer Instance (PDI)  
**External Backend:** Python FastAPI  
**External Database:** SQLite  
**API Testing:** Postman

### Project Objective

Build a working agricultural operations management platform using ServiceNow as the central enterprise workflow and orchestration platform.

AgriShield connects independent agricultural systems, including drone management, IoT monitoring, weather monitoring, and agricultural resource management.

When an agricultural issue occurs, ServiceNow receives the event, investigates the available information, coordinates the appropriate response, obtains human approval when necessary, and tracks the issue until resolution.

This must be a functional technical demonstration, not just a conceptual prototype.

### Core Principle

ServiceNow is the central coordination platform.

External systems are responsible for their own domain-specific operations. ServiceNow integrates with these systems through REST APIs and coordinates their activities using Flow Designer.

AI is an optional investigation capability. It must not replace deterministic business rules, safety checks, or human approvals.

---

## 2. Confirmed V1 Architecture

Build the following architecture.

### ServiceNow

ServiceNow PDI will contain:

- AgriShield scoped application.
- Custom tables and forms.
- Farm management.
- Drone fleet management.
- IoT monitoring.
- Weather monitoring.
- Crop incident management.
- Resource management.
- Integration monitoring.
- Flow Designer workflows.
- Business Rules.
- Script Includes.
- Scripted REST APIs.
- Outbound REST integrations.
- Human approval workflows.
- Operations dashboard.

### External Systems

Build four independent simulated systems using Python FastAPI.

1. Drone Management System.
2. IoT Monitoring System.
3. Weather Monitoring System.
4. Agricultural Resource Management System.

Each system must have its own API routes, data models, validation, and business logic.

### AI Investigation Service

Implement one optional AI investigation service.

Its responsibility is to analyse evidence collected from the external systems and return a structured investigation report.

It is NOT an autonomous agent.

It must not directly execute drone missions, approve resource requests, or bypass ServiceNow workflows.

If an AI provider or API key is unavailable, implement a deterministic rules-based investigation fallback so the demonstration remains functional.

### Orchestration

Use ServiceNow Flow Designer to coordinate the complete process.

Do not build separate Investigation Agents or Drone Operations Agents.

Do not make A2A or MCP a dependency of V1.

Use ordinary REST APIs for system integration.

---

## 3. Technology Stack

| Component | Technology |
|---|---|
| Enterprise platform | ServiceNow PDI |
| Backend services | Python |
| Backend framework | FastAPI |
| Database | SQLite |
| API format | REST / JSON |
| API testing | Postman |
| ServiceNow inbound integration | Scripted REST API |
| ServiceNow outbound integration | RESTMessageV2 |
| Workflow automation | Flow Designer |
| Business logic | ServiceNow Business Rules and Script Includes |
| AI investigation | Optional external Python service |
| Frontend | ServiceNow interface |
| Source control | Git |

### Important Platform Restrictions

Do not assume that the PDI includes:

- Now Assist.
- AI Agent Studio.
- AI Agent Fabric.
- Generative AI Controller.
- Paid Integration Hub capabilities.
- Premium AI functionality.

Check the actual instance, installed applications, plugins, release, and available entitlements before using any feature.

The application must remain functional without native ServiceNow AI features.

---

## 4. Main Business Scenario

Use the following simulated farm throughout the demonstration.

**Farm ID:** FARM-101  
**Farm Name:** Vetri Paddy Farm  
**Location:** Trichy, Tamil Nadu, India  
**Cultivation:** Paddy  
**Area:** 50 acres

### Registered Equipment

- Drone ID: DRONE-001
- Sensor ID: SENSOR-205

### Scenario

A drone detects a possible crop-health anomaly affecting 4.5 acres.

At approximately the same time:

- IoT reports low soil moisture.
- Weather monitoring reports possible heavy rainfall.
- Drone flight suitability is marked unsuitable.
- Agricultural inventory reports insufficient treatment supplies.

ServiceNow must correlate the evidence, create a crop incident, initiate investigation, coordinate resources, and manage the response.

The workflow must prevent an unsafe drone mission from being authorized.

All example readings, events, and farm data are simulated.

Do not present simulated data as actual live agricultural or weather observations.

---

## 5. External System Responsibilities

### 5.1 Drone Management System

Purpose:

Manage simulated agricultural drones and inspection missions.

Responsibilities:

- Register drones.
- Track battery levels.
- Track GPS locations.
- Track drone availability.
- Track maintenance status.
- Receive mission requests.
- Create missions.
- Update mission status.
- Publish anomaly and mission events.

Required API endpoints:

```
GET /api/v1/drones
GET /api/v1/drones/available
GET /api/v1/drones/{drone_id}
POST /api/v1/missions
GET /api/v1/missions/{mission_id}
POST /api/v1/events
```

The drone system must independently validate mission requests.

Never trust an approval status supplied only as an unverified request-body field.

Mission authorization must be based on a trusted ServiceNow approval process.

### 5.2 IoT Monitoring System

Purpose:

Simulate agricultural sensors and readings.

Responsibilities:

- Register sensors.
- Generate soil moisture readings.
- Generate temperature readings.
- Generate humidity readings.
- Monitor water levels.
- Identify threshold violations.
- Send alerts to ServiceNow.

Required API endpoints:

```
GET /api/v1/sensors
GET /api/v1/sensors/{sensor_id}
POST /api/v1/readings
GET /api/v1/farms/{farm_id}/readings/latest
POST /api/v1/alerts
```

Initial illustrative thresholds:

| Measurement | Example threshold |
|---|---|
| Soil moisture | Alert below 25% |
| Temperature | Alert above 38°C |
| Humidity | Alert below 30% |
| Water level | Alert below 20% |

These are demonstration thresholds only. Make them configurable. Do not treat them as universal agronomic recommendations.

### 5.3 Weather Monitoring System

Purpose:

Provide simulated weather conditions and flight suitability.

Responsibilities:

- Current weather.
- Temperature.
- Wind speed.
- Rainfall probability.
- Weather forecast.
- Drone flight suitability.
- Weather alerts.

Required API endpoints:

```
GET /api/v1/farms/{farm_id}/current
GET /api/v1/farms/{farm_id}/forecast
GET /api/v1/flight-suitability/{farm_id}
POST /api/v1/alerts
```

Example response:

```json
{
  "farm_id": "FARM-101",
  "temperature": 36,
  "wind_speed_kmph": 28,
  "rainfall_probability": 75,
  "condition": "POSSIBLE_HEAVY_RAIN",
  "flight_suitability": "UNSUITABLE"
}
```

The weather safety check must be enforced by deterministic application logic.

AI recommendations must never override an unsuitable flight condition.

### 5.4 Agricultural Resource Management System

Purpose:

Manage simulated agricultural inventory and operational resources.

Responsibilities:

- Inventory management.
- Available treatment supplies.
- Equipment availability.
- Field officer availability.
- Resource requests.
- Procurement requests.
- Request fulfilment tracking.

Required API endpoints:

```
GET /api/v1/inventory
GET /api/v1/inventory/{resource_id}
GET /api/v1/officers/available
POST /api/v1/resource-requests
GET /api/v1/resource-requests/{request_id}
PATCH /api/v1/resource-requests/{request_id}
```

---

## 6. Common API and Event Standards

All external services must follow a consistent integration contract.

### API Standards

- Use REST APIs.
- Use JSON request and response bodies.
- Use ISO 8601 UTC timestamps.
- Use unique UUIDs for events.
- Use consistent farm identifiers.
- Use correlation IDs to trace related operations.
- Validate every incoming request.
- Return appropriate HTTP status codes.
- Implement duplicate-event protection.
- Maintain integration logs.

### Common Event Structure

```json
{
  "event_id": "evt-10001",
  "event_type": "CROP_ANOMALY_DETECTED",
  "source_system": "DRONE_MANAGEMENT",
  "event_version": "1.0",
  "occurred_at": "2026-12-08T08:30:00Z",
  "farm_id": "FARM-101",
  "correlation_id": "corr-10001",
  "data": {
    "drone_id": "DRONE-001",
    "anomaly_type": "POSSIBLE_CROP_DISEASE",
    "confidence": 0.94,
    "affected_area_acres": 4.5
  }
}
```

The same farm ID must be used across ServiceNow and all external systems.

### Error Handling

| Situation | Expected response |
|---|---|
| Invalid request | HTTP 400 |
| Missing authentication | HTTP 401 |
| Unauthorized action | HTTP 403 |
| Unknown resource | HTTP 404 |
| Duplicate event | Idempotent response |
| Server failure | HTTP 500 |
| External system unavailable | Controlled retry and logging |

Use API authentication. Begin with API keys for the local prototype and keep secrets outside source control.

---

## 7. ServiceNow Application Design

Create a scoped application named:

**AgriShield Agricultural Operations**

### Required Tables

#### Farm

Suggested fields:

- Farm ID
- Farm Name
- Location
- Crop Type
- Total Area
- Farmer Name
- Status

#### Drone

Suggested fields:

- Drone ID
- Farm Reference
- Battery Level
- Current Location
- Availability
- Maintenance Status
- Last Updated

#### Sensor

Suggested fields:

- Sensor ID
- Farm Reference
- Sensor Type
- Status
- Installation Date

#### Sensor Reading

Suggested fields:

- Sensor Reference
- Reading Type
- Reading Value
- Unit
- Recorded At
- Alert Status

#### Crop Incident

Suggested fields:

- Incident Number
- Farm Reference
- Incident Type
- Description
- Priority
- Affected Area
- Evidence Summary
- Investigation Result
- Status
- Assigned Officer
- Resolution Notes

#### Drone Mission

Suggested fields:

- Mission ID
- Farm Reference
- Drone Reference
- Related Incident
- Mission Type
- Mission Status
- Approval Status
- Scheduled Time
- Completion Time

#### Field Task

Suggested fields:

- Task ID
- Farm Reference
- Related Incident
- Assigned Officer
- Task Description
- Priority
- Status

#### Resource Request

Suggested fields:

- Request ID
- Farm Reference
- Related Incident
- Resource Type
- Quantity Required
- Quantity Available
- Approval Status
- Fulfilment Status

#### External Event

Suggested fields:

- Event ID
- Source System
- Event Type
- Farm Reference
- Correlation ID
- Payload
- Processing Status
- Received At
- Error Details

#### Integration Log

Suggested fields:

- Integration Name
- Endpoint
- HTTP Method
- Request Status
- Response Status
- Correlation ID
- Timestamp
- Error Details

Use reference fields between related tables. Do not rely on manually copied names to connect records.

Add unique constraints or equivalent duplicate-protection logic for external event IDs.

---

## 8. ServiceNow Application Navigation

Create the following modules where supported by the PDI:

1. Operations Overview
2. Farm Management
3. Drone Fleet
4. IoT Monitoring
5. Weather Monitoring
6. Crop Incidents
7. Drone Missions
8. Field Operations
9. Resource Requests
10. Integration Monitoring

Provide useful list views, forms, related lists, and dashboard indicators.

Keep the interface clean and appropriate for an agricultural operations control centre.

---

## 9. Main Workflow — Crop Anomaly Investigation

This is the primary demonstration workflow.

### Step 1: Receive Drone Event

The Drone Management System sends a crop anomaly event to the ServiceNow Scripted REST API.

ServiceNow must:

- Validate the request.
- Authenticate the source.
- Check the event ID.
- Validate the farm.
- Save the external event.
- Create a Crop Incident.
- Return a successful response.

A duplicate event must not create a second incident.

### Step 2: Retrieve Additional Evidence

Flow Designer starts the investigation workflow.

Retrieve:

- Latest IoT readings.
- Current weather.
- Weather forecast.
- Drone status.
- Available agricultural resources.

Associate all evidence with the correct farm and incident.

### Step 3: Investigate

Pass the collected evidence to the optional AI Investigation Service.

The service should return a structured response.

Example:

```json
{
  "investigation_status": "COMPLETED",
  "risk_level": "HIGH",
  "findings": [
    "Possible crop-health anomaly detected",
    "Soil moisture below configured threshold",
    "Heavy rainfall risk identified"
  ],
  "recommendations": [
    "Perform field verification",
    "Postpone drone inspection until flight conditions are suitable",
    "Check treatment supply availability"
  ],
  "requires_human_review": true
}
```

The AI service must:

- Analyse only the supplied evidence.
- Return structured JSON.
- Distinguish observations from recommendations.
- Avoid claiming certainty about crop diseases.
- Never independently authorize operational actions.

If the AI service is unavailable, use deterministic rules and continue the workflow.

### Step 4: Weather and Safety Validation

Before requesting or executing a drone mission:

- Retrieve the latest flight suitability.
- Check configured weather safety rules.
- Reject or postpone unsafe missions.
- Record the reason.
- Escalate for alternative field inspection if needed.

These rules must execute independently of AI.

### Step 5: Human Approval

For actions requiring authorization:

- Create an approval request.
- Record the approver.
- Record the approval decision.
- Record the approval timestamp.
- Stop execution when approval is rejected.

No mission may be launched without the required authorization.

### Step 6: Coordinate Drone Mission

After approval and successful safety validation:

- Retrieve available drones.
- Check battery and operational status.
- Select an eligible drone.
- Submit a mission request through the Drone Management API.
- Save the external mission ID.
- Track mission status.

### Step 7: Coordinate Resources

Check treatment inventory.

If inventory is insufficient:

- Create a resource request.
- Request approval if required.
- Submit the request to the Resource Management API.
- Track fulfilment.
- Update the associated incident.

### Step 8: Complete and Resolve

When the drone mission or field task is completed:

- Receive the completion event.
- Update the ServiceNow mission.
- Record field verification.
- Update the incident.
- Record resolution details.
- Display the final state on the dashboard.

---

## 10. Optional AI Investigation Service

Implement one small independent Python service if an AI provider is available.

Suggested endpoint:

```
POST /api/v1/investigations
```

Input:

- Incident reference.
- Farm details.
- Drone anomaly.
- Sensor readings.
- Weather information.
- Resource availability.

Output:

- Investigation status.
- Risk level.
- Evidence summary.
- Findings.
- Recommendations.
- Human review requirement.

Keep the AI provider integration replaceable.

Do not place API keys in code or expose them in logs.

Do not implement:

- Independent autonomous agents.
- A2A agent discovery.
- Agent-to-agent task delegation.
- AI-controlled drone launches.
- AI-controlled approval decisions.

The AI service is an analysis component, not a workflow orchestrator.

---

## 11. Additional Workflows

After the main crop anomaly workflow is complete, implement the following.

### Workflow A: Low Soil Moisture

IoT reading exceeds a configured alert threshold.

1. Receive sensor event.
2. Validate the sensor and farm.
3. Create an alert or update an existing incident.
4. Retrieve weather conditions.
5. Check available field officers.
6. Create a field task.
7. Check resource availability.
8. Track task completion.

### Workflow B: Drone Mission Failure

1. Receive mission failure event.
2. Update mission status.
3. Create a maintenance incident.
4. Retrieve drone details.
5. Check available replacement drones.
6. Request authorization if required.
7. Update the original incident and mission records.

### Workflow C: Resource Shortage

1. Detect insufficient stock.
2. Create a resource request.
3. Obtain required approval.
4. Submit the request to the resource system.
5. Receive fulfilment updates.
6. Update the related incident.

---

## 12. Backend Repository Structure

Use a clean modular structure.

Suggested structure:

```
agri-shield/
│
├── CLAUDE.md
├── README.md
├── .gitignore
├── .env.example
├── requirements.txt
│
├── services/
│   ├── drone_service/
│   │   ├── app/
│   │   │   ├── main.py
│   │   │   ├── routes/
│   │   │   ├── models/
│   │   │   ├── schemas/
│   │   │   └── services/
│   │   └── tests/
│   │
│   ├── iot_service/
│   │   ├── app/
│   │   └── tests/
│   │
│   ├── weather_service/
│   │   ├── app/
│   │   └── tests/
│   │
│   ├── resource_service/
│   │   ├── app/
│   │   └── tests/
│   │
│   └── investigation_service/
│       ├── app/
│       └── tests/
│
├── shared/
│   ├── schemas/
│   ├── authentication/
│   └── utilities/
│
├── database/
│   └── seed_data/
│
├── postman/
│   └── AgriShield.postman_collection.json
│
├── docs/
│   ├── architecture.md
│   ├── api-contracts.md
│   ├── data-model.md
│   └── demo-guide.md
│
└── scripts/
```

This is a suggested structure. Inspect the existing repository before creating or moving files. Preserve existing conventions where practical.

---

## 13. Development Standards

Follow these standards throughout the project.

### Python

- Use Python 3.
- Use FastAPI.
- Use Pydantic request and response schemas.
- Separate routes, models, and business logic.
- Use environment variables for configuration.
- Use clear exception handling.
- Add useful API documentation.
- Write tests for important business logic.
- Use consistent naming conventions.

### ServiceNow

- Use scoped application development.
- Use Script Includes for reusable logic.
- Use Business Rules only where appropriate.
- Use Scripted REST APIs for inbound integrations.
- Use RESTMessageV2 for outbound REST calls.
- Use Flow Designer for orchestration.
- Keep credentials out of scripts.
- Avoid unnecessary synchronous external calls in user-facing transactions.
- Log errors and correlation IDs.
- Use references between records.

### General

- Do not hardcode production URLs.
- Do not hardcode API credentials.
- Do not create duplicate records.
- Do not ignore API failures.
- Do not fabricate integration responses.
- Document simulated data.
- Make all external service URLs configurable.
- Use consistent IDs across systems.

---

## 14. Security and Reliability

Implement:

- API authentication.
- Request validation.
- Authorization checks.
- Duplicate-event protection.
- Idempotency.
- Correlation IDs.
- Request timeouts.
- Controlled retries.
- Error logging.
- Audit history.
- Secret management.
- Human approval for sensitive operations.

Never allow an AI recommendation to bypass:

- Weather restrictions.
- Drone operational constraints.
- Required human approval.
- Resource authorization.

Never expose secrets in API responses, logs, screenshots, or Git commits.

---

## 15. Testing Strategy

Use Postman to test each external system independently and then test the complete integration.

### External API Tests

- Successful drone registration.
- Drone availability.
- Mission creation.
- IoT reading submission.
- IoT alert generation.
- Weather retrieval.
- Flight suitability.
- Inventory retrieval.
- Resource request creation.

### ServiceNow Tests

- Valid event received.
- Invalid event rejected.
- Unknown farm rejected.
- Duplicate event ignored.
- Incident created.
- Evidence retrieved.
- Flow Designer executes.
- Approval created.
- Mission request sent.
- Resource request sent.
- Mission completion received.

### Failure Tests

- External service unavailable.
- Invalid API key.
- Duplicate webhook.
- AI service unavailable.
- Unsuitable weather.
- Drone battery too low.
- Approval rejected.
- Mission creation failure.

Every failure must produce an understandable status and appropriate log.

---

## 16. Implementation Phases

Do not attempt to build everything at once.

### Phase 1 — Project Inspection and Foundation

- Inspect existing repository.
- Identify existing ServiceNow instance details.
- Prepare Python project structure.
- Configure environment variables.
- Create SQLite database.
- Establish common API schemas.

**Milestone:** Project foundation is ready.

### Phase 2 — First End-to-End Integration

Start with Drone Management.

- Build the Drone Management FastAPI service.
- Implement the crop anomaly event.
- Create the ServiceNow Scripted REST API.
- Test using Postman.
- Create a Crop Incident in ServiceNow.

**Milestone:** A drone anomaly submitted from Postman creates exactly one ServiceNow incident.

Do not proceed until this milestone works.

### Phase 3 — Other External Systems

Build:

- IoT service.
- Weather service.
- Resource service.

Integrate them with ServiceNow.

**Milestone:** ServiceNow retrieves and correlates information from all four external systems.

### Phase 4 — Workflow Automation

Implement:

- Flow Designer.
- Evidence retrieval.
- Incident prioritization.
- Weather safety validation.
- Human approval.
- Drone mission requests.
- Resource requests.

**Milestone:** Main agricultural response workflow works without manual backend intervention.

### Phase 5 — AI Investigation

Implement the optional AI Investigation Service.

Add:

- Evidence input.
- Structured investigation output.
- Recommendations.
- Error handling.
- Rules-based fallback.

**Milestone:** ServiceNow can display AI-assisted investigation results and continue its workflow.

### Phase 6 — Dashboard and Demonstration

Implement:

- Operations overview.
- Incident metrics.
- Drone status.
- Sensor alerts.
- Weather information.
- Mission status.
- Resource availability.
- Integration health.

Prepare Postman collections and test the entire demonstration.

**Milestone:** Complete AgriShield demonstration is repeatable.

---

## 17. Definition of Done

AgriShield V1 is complete when:

- [ ] Four external systems run independently.
- [ ] Each system has working REST APIs.
- [ ] SQLite persists external system data.
- [ ] ServiceNow receives external events.
- [ ] Crop anomaly creates exactly one incident.
- [ ] Duplicate events do not create duplicate incidents.
- [ ] IoT readings are correlated to the correct farm.
- [ ] Weather information is retrieved.
- [ ] Drone availability is retrieved.
- [ ] Resource availability is retrieved.
- [ ] Investigation results are recorded.
- [ ] Rules-based fallback works without AI.
- [ ] Unsafe weather prevents drone mission authorization.
- [ ] Human approval is recorded.
- [ ] Authorized mission requests reach the drone system.
- [ ] Mission completion updates ServiceNow.
- [ ] Resource requests are tracked.
- [ ] Dashboard reflects operational status.
- [ ] Integration failures are logged and recoverable.
- [ ] Postman collection demonstrates the major scenarios.

---

## 18. Meetup Demonstration Expectations

Presentation title:

**Beyond ITSM: Building an Intelligent Agricultural Operations Platform with ServiceNow**

Subtitle:

Connecting drones, IoT, external systems and intelligent workflows.

### Live Demonstration

1. Introduce Vetri Paddy Farm.
2. Show registered drones and sensors.
3. Trigger a crop anomaly using Postman.
4. Show the incident created in ServiceNow.
5. Retrieve IoT and weather evidence.
6. Show the investigation report.
7. Demonstrate weather safety restrictions.
8. Request human approval.
9. Create an authorized drone mission.
10. Check inventory and resource requests.
11. Simulate mission completion.
12. Show the resolved incident and dashboard.

The demonstration must clearly distinguish:

- Real ServiceNow platform functionality.
- Simulated external agricultural systems.
- Optional external AI investigation.
- Automated workflow actions.
- Human approval decisions.

Never claim that a simulated drone physically flew or that simulated sensor data came from real agricultural equipment.

---

## 19. Instructions for Claude Code

You are the technical implementation assistant for AgriShield.

Before writing code:

1. Inspect the existing repository.
2. Read this CLAUDE.md completely.
3. Identify existing code, configuration, and dependencies.
4. Do not overwrite existing working code without understanding it.
5. Identify missing implementation components.
6. Propose the smallest practical implementation step.

During development:

- Follow the agreed architecture.
- Build working features rather than placeholder screens.
- Keep the backend modular.
- Keep ServiceNow integration contracts consistent.
- Provide clear setup and execution instructions.
- Test each feature before moving forward.
- Maintain documentation.
- Explain which parts require manual configuration in ServiceNow PDI.
- Do not assume access to the user's ServiceNow instance.
- Do not fabricate successful API calls or test results.

### Important Architecture Restrictions

Do not introduce separate AI agents.

Do not implement A2A or MCP as V1 dependencies.

Do not assume AI Agent Studio is available in the PDI.

Do not replace REST integrations with unnecessary agent infrastructure.

Do not allow AI to approve or execute safety-sensitive operations.

Keep the system simple, modular, reliable, and suitable for a live technical meetup demonstration.

### Current Task

Sections 20-21 supersede earlier sections where they conflict (development order,
interfaces, scenarios). Follow the development order in section 20.6.

---

## 20. Architecture Update — Scenario Control Centre (December 2026)

The final project has **two connected interfaces**:

1. **AgriShield Scenario Control Centre** — a separate React web application where the
   presenter selects scenarios, describes situations to Claude, previews generated
   data, validates, runs and resets simulations.
2. **AgriShield Operations Workspace in ServiceNow** — where incidents, farms, drone
   missions, sensor alerts, approvals, resource requests and outcomes are managed.

ServiceNow must not merely receive payloads: it is the operational platform where the
agricultural workflow is managed (records, flows, approvals, dashboard).

### 20.1 Components

| Layer | Technology | Local port |
|---|---|---|
| Scenario Control Centre | React (Vite, TypeScript), served by the orchestrator | 8000 |
| Scenario Orchestrator | Python FastAPI + SQLite | 8000 |
| Drone Management (simulated) | FastAPI + SQLite | 8001 |
| IoT Monitoring (simulated) | FastAPI + SQLite | 8002 |
| Weather Monitoring (simulated) | FastAPI + SQLite | 8003 |
| Resource Management (simulated) | FastAPI + SQLite | 8004 |
| Enterprise platform | ServiceNow PDI scoped app | — |

### 20.2 One scenario configuration

A scenario is **one configuration** (farm and farmer, area and crop, drone condition,
IoT readings, weather, resource inventory). The orchestrator validates it as a whole and
distributes the relevant part to each system. All four systems and every event use the
same `scenario_id` (one per run), `farm_id` and `correlation_id`, so the systems can
never contradict each other. Derived values (flight suitability, threshold breaches,
stock shortages) are computed by the owning system's deterministic rules, never taken
from the configuration or from AI.

Execution sequence: generate → preview the four payloads → validate → activate in all
four systems → send events to ServiceNow → ServiceNow workflows run → results shown in
both interfaces.

### 20.3 Scenario generation

* Three preset scenarios (section 21) work without any AI.
* Claude API generation of custom scenarios is a pluggable generator. **No Anthropic API
  key is available yet**: the UI shows Claude generation as not configured until
  `ANTHROPIC_API_KEY` is set. Claude output must pass the same validation as presets.
* Claude generates simulated input data only. It never approves, never launches
  missions, never overrides deterministic rules.

### 20.4 Isolation and reset

* Each run has its own `scenario_id` and `correlation_id`; ServiceNow correlates events
  only within the same run, so records from other runs never affect a new run.
* Only one active run per farm. Starting a new run on a farm resets the previous one.
* **Reset never deletes ServiceNow records.** Records stay for audit, are marked as
  belonging to a reset run, are excluded from active counts and dashboards, and pending
  approvals of a reset run are cancelled.
* Each external system restores the farm's state captured when the run was activated.

### 20.5 Connectivity

ServiceNow reaches the local services through a tunnel (Cloudflare Tunnel or ngrok) on
the presenter's laptop. All external service URLs in ServiceNow are configurable.

### 20.6 Development order

1. React Scenario Control Centre UI.
2. FastAPI Scenario Orchestrator.
3. Claude API scenario generation (when a key is available).
4. The four external systems.
5. Scenario activation, payload validation and reset.
6. ServiceNow scoped application and data model.
7. Connect all external APIs to ServiceNow.
8. Flow Designer workflows and approval logic.
9. ServiceNow Operations Workspace and dashboard.
10. Test all three scenarios end to end.

Do not polish dashboards before the first end-to-end scenario works: first prove that
selecting a scenario changes all four external systems and creates the correct incident
in ServiceNow.

## 21. Demonstration Scenarios

All values are simulated.

| # | Key | Farm | Situation | Expected ServiceNow outcome |
|---|---|---|---|---|
| 1 | `NORMAL_CONDITIONS` | FARM-101 Vetri Paddy Farm (50 ac) | Routine drone survey finds no anomaly; sensors normal; weather suitable; stock sufficient | Survey recorded, no incident |
| 2 | `INSECT_INFESTATION` | FARM-102 Green Valley Farm (15 ac, paddy) | Possible insect infestation on 4.5 ac; drone available; weather suitable; treatment stock insufficient | High-priority Crop Incident, inspection mission awaiting approval, resource request |
| 3 | `DRONE_SAFETY` | FARM-101 Vetri Paddy Farm | Possible crop disease on 4.5 ac; low soil moisture; possible heavy rain makes flight unsuitable | Crop Incident; drone mission blocked by weather rule; field inspection task instead |

Crop Incident numbers use the prefix `AGRI` (e.g. `AGRI0001002`).
