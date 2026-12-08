/**
 * AgriShield - verify Phase 2 ServiceNow setup
 *
 * Run in: System Definition > Scripts - Background
 * Scope : select the AgriShield application scope (x_<code>_agrishield) in the scope picker.
 *
 * Read-only: reports missing tables, fields, properties, roles, the source
 * integration user and the demo farm. Generated from servicenow/tables/schema.json.
 */
(function verifyAgriShieldSetup() {
    var config = new AgriShieldConfig();
    var REQUIRED_TABLES = {
        "farm": ["farm_id", "farm_name", "location", "crop_type", "total_area_acres", "farmer_name", "status"],
        "drone": ["drone_id", "farm", "battery_level", "current_location", "availability", "maintenance_status", "last_updated"],
        "crop_incident": ["farm", "incident_type", "anomaly_type", "detection_confidence", "affected_area_acres", "reporting_drone", "evidence_summary", "investigation_result", "incident_status", "resolution_notes", "correlation_id", "scenario_id", "source_event"],
        "external_event": ["event_id", "source_system", "event_type", "event_version", "farm", "correlation_id", "scenario_id", "occurred_at", "payload", "payload_hash", "processing_status", "processing_result", "received_at", "processed_at", "crop_incident", "error_details"],
        "integration_log": ["integration_name", "direction", "endpoint", "http_method", "request_status", "response_status", "correlation_id", "event_id", "source_system", "authenticated_user", "duration_ms", "logged_at", "error_details"]
    };
    var REQUIRED_PROPERTIES = ["source_user.DRONE_MANAGEMENT", "events.max_future_skew_minutes", "events.max_payload_length"];
    var REQUIRED_ROLES = ["integration", "admin"];
    var problems = [];

    gs.info('AgriShield verify: application scope is ' + config.scope);

    for (var suffix in REQUIRED_TABLES) {
        if (!REQUIRED_TABLES.hasOwnProperty(suffix)) {
            continue;
        }
        var tableName = config.table(suffix);
        var gr = new GlideRecord(tableName);
        if (!gr.isValid()) {
            problems.push('Missing table ' + tableName);
            continue;
        }
        var fields = REQUIRED_TABLES[suffix];
        for (var i = 0; i < fields.length; i++) {
            if (!gr.isValidField(fields[i])) {
                problems.push('Missing field ' + tableName + '.' + fields[i]);
            }
        }
    }
    if (!new GlideRecord(config.table('crop_incident')).isValidField('number')) {
        problems.push(config.table('crop_incident') + ' must extend Task (no number field found)');
    }

    for (var p = 0; p < REQUIRED_PROPERTIES.length; p++) {
        if (gs.getProperty(config.scope + '.' + REQUIRED_PROPERTIES[p], '') === '') {
            problems.push('Missing system property ' + config.scope + '.' + REQUIRED_PROPERTIES[p]);
        }
    }

    for (var r = 0; r < REQUIRED_ROLES.length; r++) {
        var role = new GlideRecord('sys_user_role');
        role.addQuery('name', config.role(REQUIRED_ROLES[r]));
        role.query();
        if (!role.hasNext()) {
            problems.push('Missing role ' + config.role(REQUIRED_ROLES[r]));
        }
    }

    var droneUser = config.sourceUser('DRONE_MANAGEMENT');
    try {
        var user = new GlideRecord('sys_user');
        user.addQuery('user_name', droneUser);
        user.query();
        if (!user.next()) {
            problems.push('Integration user ' + droneUser + ' does not exist');
        } else {
            var hasRole = new GlideRecord('sys_user_has_role');
            hasRole.addQuery('user', user.getUniqueValue());
            hasRole.addQuery('role.name', config.role('integration'));
            hasRole.query();
            if (!hasRole.hasNext()) {
                problems.push('Integration user ' + droneUser + ' does not have role ' + config.role('integration'));
            }
        }
    } catch (userCheckError) {
        gs.warn('AgriShield verify: could not check the integration user from this scope (' + userCheckError + '). Check it manually.');
    }

    var farm = new GlideRecord(config.table('farm'));
    if (farm.isValid()) {
        farm.addQuery('farm_id', 'FARM-101');
        farm.query();
        if (!farm.hasNext()) {
            problems.push('Demo farm FARM-101 not found (run seed_demo_data.js)');
        }
    }

    if (problems.length) {
        gs.error('AgriShield verify: ' + problems.length + ' problem(s):\n - ' + problems.join('\n - '));
    } else {
        gs.info('AgriShield verify: Phase 2 setup looks complete. Events endpoint: /api/' + config.scope + '/agrishield/v1/events');
    }
})();
