# ServiceNow artefacts

Source for the **AgriShield Agricultural Operations** scoped application. Paste these
into your PDI by following [docs/servicenow-setup.md](../docs/servicenow-setup.md).

| Path | What |
|---|---|
| `tables/schema.json` | Phase 2 tables, columns, properties, roles (single source of truth) |
| `script_includes/*.js` | Script Includes (create one per file, same name) |
| `scripted_rest/events_post.js` | Resource script for `POST /api/<scope>/agrishield/v1/events` |
| `background_scripts/seed_demo_data.js` | Creates simulated FARM-101 and DRONE-001 |
| `background_scripts/verify_setup.js` | Read-only check of the Phase 2 setup |
| `background_scripts/create_columns.js` | Optional: adds all table columns and choices (dry run first; never changes existing ones). Generated from `tables/schema.json` by `tools/generate_create_columns.js` |
| `tests/` | Offline logic tests on **mock** ServiceNow APIs (`node --test servicenow/tests/*.test.js`) |

The scripts are ES5 and contain no instance-specific names: tables, roles and
properties are derived from the application scope at runtime (`AgriShieldConfig`).

The offline tests catch logic errors and field-name typos. They do not prove the
scripts behave identically on a real instance; Postman against the PDI does.
