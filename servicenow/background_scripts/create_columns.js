/**
 * AgriShield - create the table columns (one-time setup helper)
 *
 * GENERATED from servicenow/tables/schema.json by servicenow/tools/generate_create_columns.js.
 * Do not edit the SPEC block by hand; edit schema.json and regenerate.
 *
 * Run in: System Definition > Scripts - Background
 *   1. Application picker (globe icon in the banner) = AgriShield Agricultural Operations,
 *      so every column is saved in the AgriShield application.
 *   2. "in scope" selector on the Scripts - Background page = global
 *      (column definitions are system records; the script checks step 1 and stops if wrong).
 *   3. Set SCOPE below to your application scope.
 *   4. Run with DRY_RUN = true and read the output. Then set DRY_RUN = false and run again.
 *
 * Creates only missing columns and choice values. It never changes or deletes anything
 * that already exists: differences in existing columns are reported for you to fix in
 * Studio. Safe to run more than once. The five tables must already exist.
 */
(function createAgriShieldColumns() {
    var DRY_RUN = true;
    var SCOPE = 'x_2326407_agrish_0';
    // Only if a table was created under a different name: suffix -> actual name after "<scope>_".
    // Also set the system property <scope>.table_name.<suffix> so the AgriShield scripts find it.
    var TABLE_NAMES = {};

    var SPEC = {
        "tables": [
            {
                "suffix": "farm",
                "label": "Farm",
                "extends": "",
                "fields": [
                    {
                        "name": "farm_id",
                        "label": "Farm ID",
                        "type": "String",
                        "max_length": 40,
                        "mandatory": true,
                        "unique": true,
                        "display": true
                    },
                    {
                        "name": "farm_name",
                        "label": "Farm Name",
                        "type": "String",
                        "max_length": 100,
                        "mandatory": true
                    },
                    {
                        "name": "location",
                        "label": "Location",
                        "type": "String",
                        "max_length": 200
                    },
                    {
                        "name": "crop_type",
                        "label": "Crop Type",
                        "type": "String",
                        "max_length": 60
                    },
                    {
                        "name": "total_area_acres",
                        "label": "Total Area (acres)",
                        "type": "Decimal",
                        "mandatory": true
                    },
                    {
                        "name": "farmer_name",
                        "label": "Farmer Name",
                        "type": "String",
                        "max_length": 100
                    },
                    {
                        "name": "status",
                        "label": "Status",
                        "type": "Choice",
                        "mandatory": true,
                        "choices": [
                            "ACTIVE",
                            "INACTIVE"
                        ],
                        "default": "ACTIVE"
                    }
                ]
            },
            {
                "suffix": "drone",
                "label": "Drone",
                "extends": "",
                "fields": [
                    {
                        "name": "drone_id",
                        "label": "Drone ID",
                        "type": "String",
                        "max_length": 40,
                        "mandatory": true,
                        "unique": true,
                        "display": true
                    },
                    {
                        "name": "farm",
                        "label": "Farm",
                        "type": "Reference",
                        "mandatory": true,
                        "reference": "farm"
                    },
                    {
                        "name": "battery_level",
                        "label": "Battery Level (%)",
                        "type": "Integer"
                    },
                    {
                        "name": "current_location",
                        "label": "Current Location",
                        "type": "String",
                        "max_length": 100
                    },
                    {
                        "name": "availability",
                        "label": "Availability",
                        "type": "Choice",
                        "choices": [
                            "AVAILABLE",
                            "ASSIGNED",
                            "IN_FLIGHT",
                            "CHARGING",
                            "OFFLINE"
                        ]
                    },
                    {
                        "name": "maintenance_status",
                        "label": "Maintenance Status",
                        "type": "Choice",
                        "choices": [
                            "OPERATIONAL",
                            "MAINTENANCE_DUE",
                            "IN_MAINTENANCE"
                        ]
                    },
                    {
                        "name": "last_updated",
                        "label": "Last Updated",
                        "type": "Date/Time"
                    }
                ]
            },
            {
                "suffix": "crop_incident",
                "label": "Crop Incident",
                "extends": "task",
                "number_prefix": "AGRI",
                "fields": [
                    {
                        "name": "farm",
                        "label": "Farm",
                        "type": "Reference",
                        "mandatory": true,
                        "reference": "farm"
                    },
                    {
                        "name": "incident_type",
                        "label": "Incident Type",
                        "type": "Choice",
                        "choices": [
                            "CROP_HEALTH_ANOMALY",
                            "SOIL_MOISTURE",
                            "DRONE_FAILURE",
                            "RESOURCE_SHORTAGE"
                        ]
                    },
                    {
                        "name": "anomaly_type",
                        "label": "Anomaly Type",
                        "type": "Choice",
                        "choices": [
                            "POSSIBLE_CROP_DISEASE",
                            "POSSIBLE_INSECT_INFESTATION",
                            "POSSIBLE_PEST_DAMAGE",
                            "POSSIBLE_NUTRIENT_DEFICIENCY",
                            "POSSIBLE_WATER_STRESS",
                            "POSSIBLE_WEED_INFESTATION",
                            "UNKNOWN"
                        ]
                    },
                    {
                        "name": "detection_confidence",
                        "label": "Detection Confidence",
                        "type": "Decimal"
                    },
                    {
                        "name": "affected_area_acres",
                        "label": "Affected Area (acres)",
                        "type": "Decimal"
                    },
                    {
                        "name": "reporting_drone",
                        "label": "Reporting Drone",
                        "type": "Reference",
                        "reference": "drone"
                    },
                    {
                        "name": "evidence_summary",
                        "label": "Evidence Summary",
                        "type": "String",
                        "max_length": 4000
                    },
                    {
                        "name": "investigation_result",
                        "label": "Investigation Result",
                        "type": "String",
                        "max_length": 4000
                    },
                    {
                        "name": "incident_status",
                        "label": "Status",
                        "type": "Choice",
                        "choices": [
                            "NEW",
                            "INVESTIGATING",
                            "AWAITING_APPROVAL",
                            "RESPONSE_IN_PROGRESS",
                            "RESOLVED",
                            "CLOSED"
                        ],
                        "default": "NEW"
                    },
                    {
                        "name": "resolution_notes",
                        "label": "Resolution Notes",
                        "type": "String",
                        "max_length": 4000
                    },
                    {
                        "name": "correlation_id",
                        "label": "Correlation ID",
                        "type": "String",
                        "inherited_from": "task"
                    },
                    {
                        "name": "scenario_id",
                        "label": "Scenario ID",
                        "type": "String",
                        "max_length": 64
                    },
                    {
                        "name": "source_event",
                        "label": "Source Event",
                        "type": "Reference",
                        "reference": "external_event"
                    }
                ]
            },
            {
                "suffix": "external_event",
                "label": "External Event",
                "extends": "",
                "fields": [
                    {
                        "name": "event_id",
                        "label": "Event ID",
                        "type": "String",
                        "max_length": 64,
                        "mandatory": true,
                        "unique": true,
                        "display": true
                    },
                    {
                        "name": "source_system",
                        "label": "Source System",
                        "type": "Choice",
                        "choices": [
                            "DRONE_MANAGEMENT",
                            "IOT_MONITORING",
                            "WEATHER_MONITORING",
                            "RESOURCE_MANAGEMENT"
                        ]
                    },
                    {
                        "name": "event_type",
                        "label": "Event Type",
                        "type": "String",
                        "max_length": 64
                    },
                    {
                        "name": "event_version",
                        "label": "Event Version",
                        "type": "String",
                        "max_length": 10
                    },
                    {
                        "name": "farm",
                        "label": "Farm",
                        "type": "Reference",
                        "reference": "farm"
                    },
                    {
                        "name": "correlation_id",
                        "label": "Correlation ID",
                        "type": "String",
                        "max_length": 64
                    },
                    {
                        "name": "scenario_id",
                        "label": "Scenario ID",
                        "type": "String",
                        "max_length": 64
                    },
                    {
                        "name": "occurred_at",
                        "label": "Occurred At",
                        "type": "Date/Time"
                    },
                    {
                        "name": "payload",
                        "label": "Payload",
                        "type": "String",
                        "max_length": 16000
                    },
                    {
                        "name": "payload_hash",
                        "label": "Payload Hash",
                        "type": "String",
                        "max_length": 64
                    },
                    {
                        "name": "processing_status",
                        "label": "Processing Status",
                        "type": "Choice",
                        "choices": [
                            "RECEIVED",
                            "PROCESSED",
                            "FAILED"
                        ],
                        "default": "RECEIVED"
                    },
                    {
                        "name": "processing_result",
                        "label": "Processing Result",
                        "type": "Choice",
                        "choices": [
                            "CREATED",
                            "CORRELATED"
                        ]
                    },
                    {
                        "name": "received_at",
                        "label": "Received At",
                        "type": "Date/Time"
                    },
                    {
                        "name": "processed_at",
                        "label": "Processed At",
                        "type": "Date/Time"
                    },
                    {
                        "name": "crop_incident",
                        "label": "Crop Incident",
                        "type": "Reference",
                        "reference": "crop_incident"
                    },
                    {
                        "name": "error_details",
                        "label": "Error Details",
                        "type": "String",
                        "max_length": 4000
                    }
                ]
            },
            {
                "suffix": "integration_log",
                "label": "Integration Log",
                "extends": "",
                "fields": [
                    {
                        "name": "integration_name",
                        "label": "Integration Name",
                        "type": "String",
                        "max_length": 100
                    },
                    {
                        "name": "direction",
                        "label": "Direction",
                        "type": "Choice",
                        "choices": [
                            "INBOUND",
                            "OUTBOUND"
                        ]
                    },
                    {
                        "name": "endpoint",
                        "label": "Endpoint",
                        "type": "String",
                        "max_length": 255
                    },
                    {
                        "name": "http_method",
                        "label": "HTTP Method",
                        "type": "String",
                        "max_length": 10
                    },
                    {
                        "name": "request_status",
                        "label": "Request Status",
                        "type": "Choice",
                        "choices": [
                            "SUCCESS",
                            "DUPLICATE",
                            "REJECTED",
                            "FAILED"
                        ]
                    },
                    {
                        "name": "response_status",
                        "label": "Response Status",
                        "type": "Integer"
                    },
                    {
                        "name": "correlation_id",
                        "label": "Correlation ID",
                        "type": "String",
                        "max_length": 64
                    },
                    {
                        "name": "event_id",
                        "label": "Event ID",
                        "type": "String",
                        "max_length": 64
                    },
                    {
                        "name": "source_system",
                        "label": "Source System",
                        "type": "String",
                        "max_length": 40
                    },
                    {
                        "name": "authenticated_user",
                        "label": "Authenticated User",
                        "type": "String",
                        "max_length": 100
                    },
                    {
                        "name": "duration_ms",
                        "label": "Duration (ms)",
                        "type": "Integer"
                    },
                    {
                        "name": "logged_at",
                        "label": "Timestamp",
                        "type": "Date/Time"
                    },
                    {
                        "name": "error_details",
                        "label": "Error Details",
                        "type": "String",
                        "max_length": 4000
                    }
                ]
            }
        ]
    };

    var TYPES = { 'String': 'string', 'Decimal': 'decimal', 'Integer': 'integer', 'Date/Time': 'glide_date_time', 'Reference': 'reference', 'Choice': 'choice' };
    var lines = [];
    var problems = [];
    var counts = { created: 0, planned: 0, existing: 0, choices: 0 };

    function say(message) { lines.push(message); }
    function flag(value) { return value === true || value === '1' || value === 'true'; }
    function finish() {
        var mode = DRY_RUN ? 'DRY RUN - nothing was changed' : 'CHANGES APPLIED';
        gs.info('AgriShield create columns: ' + mode + '\n' + lines.join('\n') +
            '\n\nSummary: ' + counts.existing + ' existing column(s), ' +
            (DRY_RUN ? counts.planned + ' column(s) would be created' : counts.created + ' column(s) created') +
            ', ' + counts.choices + ' choice value(s) ' + (DRY_RUN ? 'would be added' : 'added') + '.' +
            (problems.length ? '\n\nPLEASE CHECK (' + problems.length + '):\n- ' + problems.join('\n- ') : '\n\nNo problems found.'));
    }

    // 1. Records must be saved in the AgriShield application.
    var appId = gs.getCurrentApplicationId();
    var app = new GlideRecord('sys_scope');
    if (!app.get(appId) || app.getValue('scope') !== SCOPE) {
        gs.error('AgriShield create columns: STOPPED. Set the application picker (globe icon) to ' +
            'AgriShield Agricultural Operations and check SCOPE = ' + SCOPE + ' at the top of this script. ' +
            'Current application: ' + (app.isValidRecord() ? app.getValue('scope') : 'unknown') + '.');
        return;
    }

    // 2. Newer releases have a dedicated Choice type; older ones use String with a choice list.
    var choiceType = 'choice';
    var glideType = new GlideRecord('sys_glide_object');
    glideType.addQuery('name', 'choice');
    glideType.query();
    if (!glideType.hasNext()) {
        choiceType = 'string';
    }

    function referenceTable(field) {
        return SCOPE + '_' + (TABLE_NAMES[field.reference] || field.reference);
    }

    function expectedType(field) {
        return field.type === 'Choice' ? choiceType : TYPES[field.type];
    }

    function tableRecord(name) {
        var t = new GlideRecord('sys_db_object');
        t.addQuery('name', name);
        t.query();
        return t.next() ? t : null;
    }

    function checkTable(table, tableName, record) {
        var parentName = '';
        var parentId = record.getValue('super_class');
        if (parentId) {
            var parent = new GlideRecord('sys_db_object');
            if (parent.get(parentId)) {
                parentName = parent.getValue('name');
            }
        }
        var expectedParent = table['extends'] || '';
        if (parentName !== expectedParent) {
            problems.push(tableName + ' extends "' + (parentName || 'nothing') + '" but should extend "' +
                (expectedParent || 'nothing') + '". Recreate the table before adding columns.');
        }
        if (table.number_prefix) {
            var number = new GlideRecord('sys_number');
            number.addQuery('category', tableName);
            number.query();
            if (!number.next()) {
                problems.push(tableName + ' has no auto-number. In Studio: table settings > Auto number, prefix ' +
                    table.number_prefix + ', 7 digits.');
            } else if (number.getValue('prefix') !== table.number_prefix) {
                problems.push(tableName + ' number prefix is ' + number.getValue('prefix') + ', expected ' + table.number_prefix + '.');
            }
        }
    }

    function compare(tableName, field, d) {
        var where = tableName + '.' + field.name;
        var type = d.getValue('internal_type');
        var typeOk = type === expectedType(field) || (field.type === 'Choice' && type === 'string' && parseInt(d.getValue('choice'), 10) > 0);
        if (!typeOk) {
            problems.push(where + ' has type ' + type + ', expected ' + field.type + '.');
        }
        if (field.type === 'String' && field.max_length && parseInt(d.getValue('max_length'), 10) !== field.max_length) {
            problems.push(where + ' max length is ' + d.getValue('max_length') + ', expected ' + field.max_length + '.');
        }
        if (field.type === 'Reference' && d.getValue('reference') !== referenceTable(field)) {
            problems.push(where + ' references ' + d.getValue('reference') + ', expected ' + referenceTable(field) + '.');
        }
        if (!!field.mandatory !== flag(d.getValue('mandatory'))) {
            problems.push(where + (field.mandatory ? ' should be Mandatory.' : ' should not be Mandatory.'));
        }
        if (!!field.unique !== flag(d.getValue('unique'))) {
            problems.push(where + (field.unique ? ' should be Unique (dictionary entry, Advanced view).' : ' should not be Unique.'));
        }
        if (!!field.display !== flag(d.getValue('display'))) {
            problems.push(where + (field.display ? ' should be the Display field.' : ' should not be a Display field.'));
        }
    }

    function ensureChoices(tableName, field) {
        if (!field.choices) {
            return;
        }
        for (var i = 0; i < field.choices.length; i++) {
            var value = field.choices[i];
            var c = new GlideRecord('sys_choice');
            c.addQuery('name', tableName);
            c.addQuery('element', field.name);
            c.addQuery('value', value);
            c.query();
            if (c.hasNext()) {
                continue;
            }
            counts.choices++;
            if (DRY_RUN) {
                say('    would add choice ' + value);
                continue;
            }
            c = new GlideRecord('sys_choice');
            c.initialize();
            c.setValue('name', tableName);
            c.setValue('element', field.name);
            c.setValue('value', value);
            c.setValue('label', value);
            c.setValue('language', 'en');
            c.setValue('sequence', (i + 1) * 10);
            c.setValue('inactive', false);
            if (!c.insert()) {
                problems.push('Could not add choice ' + value + ' to ' + tableName + '.' + field.name + '.');
            }
        }
    }

    function createColumn(tableName, field) {
        var d = new GlideRecord('sys_dictionary');
        d.initialize();
        d.setValue('name', tableName);
        d.setValue('element', field.name);
        d.setValue('column_label', field.label);
        d.setValue('internal_type', expectedType(field));
        if (field.max_length) {
            d.setValue('max_length', field.max_length);
        } else if (field.type === 'Choice') {
            d.setValue('max_length', 40);
        }
        if (field.type === 'Reference') {
            d.setValue('reference', referenceTable(field));
        }
        if (field.type === 'Choice') {
            d.setValue('choice', 1);
        }
        if (field['default'] !== undefined) {
            d.setValue('default_value', field['default']);
        }
        d.setValue('mandatory', !!field.mandatory);
        d.setValue('unique', !!field.unique);
        d.setValue('display', !!field.display);
        d.setValue('active', true);
        var id = d.insert();
        if (!id) {
            problems.push('Could not create ' + tableName + '.' + field.name + '. See System Logs for the reason.');
            return false;
        }
        var saved = new GlideRecord('sys_dictionary');
        if (saved.get(id) && saved.getValue('sys_scope') !== appId) {
            problems.push(tableName + '.' + field.name + ' was saved outside the AgriShield application (sys_scope ' +
                saved.getValue('sys_scope') + ').');
        }
        return true;
    }

    for (var t = 0; t < SPEC.tables.length; t++) {
        var table = SPEC.tables[t];
        var tableName = SCOPE + '_' + (TABLE_NAMES[table.suffix] || table.suffix);
        var record = tableRecord(tableName);
        say('\n' + table.label + ' (' + tableName + ')');
        if (!record) {
            problems.push('Table ' + tableName + ' does not exist. Create it in Studio, then run this script again.');
            say('  table missing - skipped');
            continue;
        }
        checkTable(table, tableName, record);
        for (var f = 0; f < table.fields.length; f++) {
            var field = table.fields[f];
            if (field.inherited_from) {
                // The parent table already provides this column; ServiceNow refuses a second one.
                var inherited = new GlideRecord('sys_dictionary');
                inherited.addQuery('name', field.inherited_from);
                inherited.addQuery('element', field.name);
                inherited.query();
                if (inherited.next()) {
                    counts.existing++;
                    say('  inherited    ' + field.name + ' (from ' + field.inherited_from + ')');
                } else {
                    problems.push(tableName + '.' + field.name + ' should come from ' + field.inherited_from +
                        ', but ' + field.inherited_from + ' has no such column.');
                }
                continue;
            }
            var d = new GlideRecord('sys_dictionary');
            d.addQuery('name', tableName);
            d.addQuery('element', field.name);
            d.query();
            if (d.next()) {
                counts.existing++;
                say('  exists       ' + field.name);
                compare(tableName, field, d);
                ensureChoices(tableName, field);
                continue;
            }
            if (DRY_RUN) {
                counts.planned++;
                say('  would create ' + field.name + ' (' + field.type + ')');
                ensureChoices(tableName, field);
                continue;
            }
            if (createColumn(tableName, field)) {
                counts.created++;
                say('  created      ' + field.name + ' (' + field.type + ')');
                ensureChoices(tableName, field);
            }
        }
    }
    finish();
})();
