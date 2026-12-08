# ServiceNow PDI Setup — Phase 2

This guide sets up the ServiceNow side of the first end-to-end integration:

**Postman → Drone Management API → ServiceNow Scripted REST API → Crop Incident → response**

Everything here is **manual configuration in your PDI**. The scripts are in
[`servicenow/`](../servicenow); you paste them into the instance. They have been
tested offline against mock ServiceNow APIs (`servicenow/tests`), **not yet on a
real instance**. The Postman steps at the end are the real verification.

> Estimated time: 45–60 minutes.

## 0. Before you start

1. Wake your PDI at <https://developer.servicenow.com> and log in as `admin`.
2. Note your **release** (e.g. Xanadu, Yokohama, Zurich): *Help (?) menu → About*, or
   `System Diagnostics > Stats`. Phase 2 uses only platform features available in
   every PDI: scoped apps, tables, Script Includes, Scripted REST APIs, system properties.
   No Now Assist, AI Agent Studio or Integration Hub is needed.
3. Nothing in Phase 2 calls your laptop from ServiceNow, so no tunnel (ngrok etc.)
   is needed yet. That changes in Phase 4.

## 1. Create the scoped application

Use **ServiceNow Studio** (newer releases: `All > ServiceNow Studio`) or the classic
**Studio** (`System Applications > Studio`) → *Create Application* → start from scratch.

| Setting | Value |
|---|---|
| Name | `AgriShield Agricultural Operations` |
| Scope | Accept the generated one, e.g. `x_123456_agrishield` |

**Write down the exact scope name** (shown as *Scope* on the application record). It
is called `<scope>` below. ServiceNow limits scope names to 18 characters, so it may
be truncated (e.g. `x_1234567_agrishie`); that is fine, the scripts read it at runtime.

Make sure the application picker (globe icon in the banner) is set to
**AgriShield Agricultural Operations** for every following step.

## 2. Roles

`User Administration > Roles > New` (in the AgriShield scope):

| Name | Description |
|---|---|
| `<scope>.integration` | External AgriShield systems calling the AgriShield Scripted REST API. |
| `<scope>.admin` | AgriShield application administrators. |

(When you type the suffix, ServiceNow prefixes the scope automatically.)

## 3. Tables

Create five tables (`System Definition > Tables > New`, or *Create → Table* in Studio).
**Create all five tables first, then add the columns**, because some tables reference
each other.

For every table:

* **Name** must be exactly `<scope>_<suffix>` (the suffix is in brackets below). ServiceNow
  generates the name from the label; check it before saving.
* Leave **Create module** and **Create access controls** ticked. The menu is
  *AgriShield Agricultural Operations*.
* **Crop Incident only:** set **Extends table** = `Task`, and on the *Controls* tab tick
  **Auto-number** with prefix `AGRI` and 7 digits.

**Faster option for the columns:** once the five tables exist, run
[`servicenow/background_scripts/create_columns.js`](../servicenow/background_scripts/create_columns.js)
in *Scripts - Background*:

1. Set the application picker (globe icon) to **AgriShield Agricultural Operations**.
2. On the Scripts - Background page, set **in scope** to **global**.
3. Check that `SCOPE` at the top of the script is your scope.
4. Run with `DRY_RUN = true` and read the list.
5. Set `DRY_RUN = false` and run again.

If the output starts with `x_..._agrish_0:` instead of `*** Script:` and shows
"Security restricted ... refused", it ran in the app scope: switch **in scope** to
**global** and run again (nothing was created by the refused run).

It creates only the missing columns and choices. It never changes existing ones, but
reports any difference (type, length, Mandatory, Unique, Display) for you to fix by
hand. Crop Incident's `correlation_id` comes from Task, so the script reports it as
`inherited` and does not create it. Check the result in Studio and with
`verify_setup.js` (step 8).

Otherwise add the columns by hand. For **Choice** columns, add each choice with the same text for
label and value. For columns marked **unique**, open the column's dictionary entry
(*Advanced view*) and tick **Unique**. For columns marked **display value**, tick
**Display** so reference fields show the ID instead of a sys_id.

The **unique** flag on *External Event → Event ID* is the database-level duplicate
protection. Do not skip it.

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

## 4. System properties

`System Properties > All Properties > New` (in the AgriShield scope). Full names start
with `<scope>.`:

| Name | Type | Value | Purpose |
|---|---|---|---|
| `<scope>.source_user.DRONE_MANAGEMENT` | string | `agrishield.drone.integration` | Only this user may publish events with `source_system = DRONE_MANAGEMENT`. Anyone else, including `admin`, gets **403**. |
| `<scope>.events.max_future_skew_minutes` | integer | `10` | Reject events dated too far in the future. |
| `<scope>.events.max_payload_length` | integer | `16000` | Maximum request body size. |
| `<scope>.table_name.<suffix>` *(optional)* | string | e.g. `integration_logs` | Only if a table was created under a different name and you don't want to recreate it: the part of the actual name after `<scope>_`, e.g. `<scope>.table_name.integration_log`. Also set `TABLE_NAMES` in `create_columns.js`. |

## 5. Integration user

`User Administration > Users > New`:

| Field | Value |
|---|---|
| User ID | `agrishield.drone.integration` |
| First / Last name | `AgriShield` / `Drone Integration` |
| Web service access only | ✔ (cannot log in to the UI) |
| Password needs reset | ✘ |

Save, then **Set Password** and store the password only in your local `.env` and your
Postman environment (never in Git). On the *Roles* related list add `<scope>.integration`.

## 6. Script Includes

`System Definition > Script Includes > New`, five times. For each: **Name** exactly as
below, **Accessible from** = *This application scope only*, **Client callable** off,
**Active** on, and paste the whole file as the script.

| Name | File |
|---|---|
| `AgriShieldConfig` | [`servicenow/script_includes/AgriShieldConfig.js`](../servicenow/script_includes/AgriShieldConfig.js) |
| `AgriShieldUtils` | [`servicenow/script_includes/AgriShieldUtils.js`](../servicenow/script_includes/AgriShieldUtils.js) |
| `AgriShieldIntegrationLogger` | [`servicenow/script_includes/AgriShieldIntegrationLogger.js`](../servicenow/script_includes/AgriShieldIntegrationLogger.js) |
| `AgriShieldIncidentRules` | [`servicenow/script_includes/AgriShieldIncidentRules.js`](../servicenow/script_includes/AgriShieldIncidentRules.js) |
| `AgriShieldEventProcessor` | [`servicenow/script_includes/AgriShieldEventProcessor.js`](../servicenow/script_includes/AgriShieldEventProcessor.js) |

The scripts are ES5, so they work whichever JavaScript mode the application uses.

## 7. Scripted REST API

`System Web Services > Scripted Web Services > Scripted REST APIs > New`:

| Field | Value |
|---|---|
| Name | `AgriShield Integration API` |
| API ID | `agrishield` |

Save. The *Base API path* becomes `/api/<scope>/agrishield`. Open *Versioning*
(related link **Enable versioning**) and keep version **v1** as the default.

In the **Resources** related list → **New**:

| Field | Value |
|---|---|
| Name | `Receive external event` |
| HTTP method | `POST` |
| Relative path | `/events` |
| Script | paste [`servicenow/scripted_rest/events_post.js`](../servicenow/scripted_rest/events_post.js) |
| Security tab → Requires authentication | ✔ |
| Content negotiation → Supported request formats | `application/json` |
| Content negotiation → Supported response formats | `application/json` |

The resulting endpoint is:

```
POST https://<instance>.service-now.com/api/<scope>/agrishield/v1/events
```

Authorisation is enforced in the script (role `<scope>.integration` **and** the
source-user property). You can additionally set a REST_Endpoint ACL requiring
`<scope>.integration` on the resource's *Security* tab.

## 8. Seed the demo farm and verify

`System Definition > Scripts - Background`. In the **scope picker** above the script
box choose the AgriShield scope (important: the scripts refuse to run in `global`).

1. Paste and run [`servicenow/background_scripts/seed_demo_data.js`](../servicenow/background_scripts/seed_demo_data.js).
   It creates *Vetri Paddy Farm* (`FARM-101`, 50 acres, simulated) and drone `DRONE-001`.
2. Paste and run [`servicenow/background_scripts/verify_setup.js`](../servicenow/background_scripts/verify_setup.js).
   It lists any missing table, column, property, role or user. Expect
   `AgriShield verify: Phase 2 setup looks complete.`
   If it asks for cross-scope access to `sys_user` / `sys_user_has_role`, you can allow it
   or check the integration user by hand.

## 9. Test ServiceNow on its own (Postman folder 03)

1. Import `postman/AgriShield.postman_collection.json` and
   `postman/AgriShield.local.postman_environment.example.json` into Postman.
2. In the environment set `sn_instance_url`, `sn_scope` and `sn_integration_password`
   (mark it *secret*; Postman keeps current values local).
3. Run folder **03 ServiceNow Scripted REST API (direct)**. Expected:

| Request | Expected |
|---|---|
| Valid event | `201`, `result.status = CREATED`, `result.incident_number = AGRI...` |
| Same event again | `200`, `result.status = DUPLICATE`, same incident number |
| Unknown farm | `404`, `FARM_NOT_FOUND` |
| Invalid event | `400`, `INVALID_EVENT` with field details |
| Wrong password | `401` (from the platform) |

4. In ServiceNow open **AgriShield Agricultural Operations → Crop Incidents**,
   **External Events** and **Integration Logs** to see the records.

## 10. Connect the Drone Management service (Postman folder 02)

Fill in `.env` (see the [README](../README.md#configure)) with
`SERVICENOW_INSTANCE_URL`, `SERVICENOW_PASSWORD` and
`SERVICENOW_EVENTS_PATH=/api/<scope>/agrishield/v1/events`, restart the drone
service, and run Postman folder **02**. The first request must return `201` with
`servicenow.status = CREATED`; the resend must return the **same** incident number.
That is the Phase 2 milestone.

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| `401` from ServiceNow | Wrong user/password, or the PDI is hibernating (open it in a browser). |
| `403` `FORBIDDEN` | Integration user lacks `<scope>.integration`. |
| `403` `SOURCE_NOT_AUTHORIZED` | You called as a different user (e.g. `admin`); property `<scope>.source_user.DRONE_MANAGEMENT` must equal the caller's User ID. |
| `403` `SOURCE_NOT_CONFIGURED` | Property missing or in the wrong scope. |
| `400` "Requested URI does not represent any resource" | Wrong path: check the scope name, `agrishield` API ID and `/v1/events`. |
| `500` `INTERNAL_ERROR` | See *AgriShield → Integration Logs* (`error_details`) and `System Logs > Script Log Statements`. A message *"must run in the AgriShield application scope"* means a Script Include was created in `global`. |
| `Missing field ...` from verify script | Column name differs from the table above (names are case-sensitive). |
| Incident number is not `AGRI...` | Auto-number not configured on the Crop Incident table (step 3). |
