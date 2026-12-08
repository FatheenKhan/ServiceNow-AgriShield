/**
 * AgriShield - seed simulated demonstration data (Phase 2)
 *
 * Run in: System Definition > Scripts - Background
 * Scope : select the AgriShield application scope (x_<code>_agrishield) in the scope picker.
 *
 * Creates Vetri Paddy Farm (FARM-101) and drone DRONE-001 if they do not exist.
 * Safe to run more than once. All data is SIMULATED.
 */
(function seedAgriShieldDemoData() {
    var config = new AgriShieldConfig();

    function upsert(tableSuffix, keyField, keyValue, values) {
        var gr = new GlideRecord(config.table(tableSuffix));
        gr.addQuery(keyField, keyValue);
        gr.query();
        var exists = gr.next();
        if (!exists) {
            gr.initialize();
            gr.setValue(keyField, keyValue);
        }
        for (var field in values) {
            if (values.hasOwnProperty(field)) {
                gr.setValue(field, values[field]);
            }
        }
        var sysId = exists ? gr.update() : gr.insert();
        gs.info('AgriShield seed: ' + (exists ? 'updated ' : 'created ') + config.table(tableSuffix) + ' ' + keyValue + ' (' + sysId + ')');
        return sysId;
    }

    var farmSysId = upsert('farm', 'farm_id', 'FARM-101', {
        farm_name: 'Vetri Paddy Farm',
        location: 'Trichy, Tamil Nadu, India',
        crop_type: 'Paddy',
        total_area_acres: '50',
        farmer_name: 'Simulated farmer (demo)',
        status: 'ACTIVE'
    });

    upsert('drone', 'drone_id', 'DRONE-001', {
        farm: farmSysId,
        battery_level: '86',
        current_location: '10.8481, 78.6894 (simulated)',
        availability: 'AVAILABLE',
        maintenance_status: 'OPERATIONAL',
        last_updated: new GlideDateTime().getValue()
    });

    gs.info('AgriShield seed complete. All seeded records are simulated demonstration data.');
})();
