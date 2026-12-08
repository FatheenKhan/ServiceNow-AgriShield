/*
 * Offline logic tests for the AgriShield inbound events API.
 * Run: node --test servicenow/tests/*.test.js
 *
 * Executes the real Scripted REST resource script and Script Includes against
 * the in-memory mocks in servicenow_mock.js. See that file for the limits of
 * what these tests prove.
 */
'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { createInstance, formatUtc } = require('./servicenow_mock');

const SCOPE = 'x_123456_agrishield';
const DRONE_USER = 'agrishield.drone.integration';

function isoMinutesAgo(minutes) {
    return formatUtc(Date.now() - minutes * 60000).replace(' ', 'T') + 'Z';
}

function setup(options) {
    const sn = createInstance(Object.assign({
        scope: SCOPE,
        properties: {
            [SCOPE + '.source_user.DRONE_MANAGEMENT']: DRONE_USER,
            [SCOPE + '.events.max_future_skew_minutes']: '10',
            [SCOPE + '.events.max_payload_length']: '16000'
        }
    }, options));
    const farmSysId = sn.insert('farm', {
        farm_id: 'FARM-101', farm_name: 'Vetri Paddy Farm', location: 'Trichy, Tamil Nadu, India',
        crop_type: 'Paddy', total_area_acres: '50', status: 'ACTIVE'
    });
    sn.insert('drone', { drone_id: 'DRONE-001', farm: farmSysId, battery_level: '86', availability: 'AVAILABLE' });
    return sn;
}

function anomalyEvent(overrides) {
    return Object.assign({
        event_id: '6f1c2b8e-8f0e-4b8c-9a55-0c8f3c1d2e01',
        event_type: 'CROP_ANOMALY_DETECTED',
        source_system: 'DRONE_MANAGEMENT',
        event_version: '1.0',
        occurred_at: isoMinutesAgo(5),
        farm_id: 'FARM-101',
        correlation_id: 'corr-10001',
        data: { drone_id: 'DRONE-001', anomaly_type: 'POSSIBLE_CROP_DISEASE', confidence: 0.94, affected_area_acres: 4.5 }
    }, overrides);
}

/** Calls the real Scripted REST resource script with a mock request/response. */
function post(sn, body, headers) {
    const response = {
        status: null, headers: {}, contentType: null, body: null,
        setStatus: function (s) { this.status = s; },
        setHeader: function (k, v) { this.headers[k] = v; },
        setContentType: function (c) { this.contentType = c; },
        setBody: function (b) { this.body = JSON.parse(JSON.stringify(b)); }
    };
    const request = {
        body: { dataString: typeof body === 'string' ? body : JSON.stringify(body) },
        uri: '/api/' + SCOPE + '/agrishield/v1/events',
        getHeader: function (name) { return (headers || {})[name.toLowerCase()] || null; }
    };
    sn.runScript('scripted_rest/events_post.js', { request: request, response: response });
    return response;
}

test('valid crop anomaly creates exactly one Crop Incident', () => {
    const sn = setup();
    const res = post(sn, anomalyEvent());

    assert.equal(res.status, 201);
    assert.equal(res.body.status, 'CREATED');
    assert.match(res.body.incident_number, /^AGRI\d{7}$/);
    assert.equal(res.headers['X-Correlation-ID'], 'corr-10001');

    const incidents = sn.rows('crop_incident');
    assert.equal(incidents.length, 1);
    const inc = incidents[0];
    assert.equal(inc.incident_type, 'CROP_HEALTH_ANOMALY');
    assert.equal(inc.anomaly_type, 'POSSIBLE_CROP_DISEASE');
    assert.equal(inc.affected_area_acres, '4.5');
    assert.equal(inc.detection_confidence, '0.94');
    assert.equal(inc.priority, '2');
    assert.equal(inc.incident_status, 'NEW');
    assert.equal(inc.farm, sn.rows('farm')[0].sys_id);
    assert.equal(inc.reporting_drone, sn.rows('drone')[0].sys_id);
    assert.match(inc.evidence_summary, /9\.0% of farm/);
    assert.match(inc.description, /not a confirmed diagnosis/);

    const events = sn.rows('external_event');
    assert.equal(events.length, 1);
    assert.equal(events[0].processing_status, 'PROCESSED');
    assert.equal(events[0].processing_result, 'CREATED');
    assert.equal(events[0].crop_incident, inc.sys_id);
    assert.equal(inc.source_event, events[0].sys_id);

    const logs = sn.rows('integration_log');
    assert.equal(logs.length, 1);
    assert.equal(logs[0].request_status, 'SUCCESS');
    assert.equal(logs[0].response_status, '201');
    assert.equal(logs[0].authenticated_user, DRONE_USER);
    assert.ok(sn.state.journal.some(j => /Created automatically from external event/.test(j.value)));
});

test('duplicate event returns DUPLICATE and creates nothing new', () => {
    const sn = setup();
    const event = anomalyEvent();
    const first = post(sn, event);
    const second = post(sn, event);

    assert.equal(second.status, 200);
    assert.equal(second.body.status, 'DUPLICATE');
    assert.equal(second.body.incident_number, first.body.incident_number);
    assert.equal(sn.rows('crop_incident').length, 1);
    assert.equal(sn.rows('external_event').length, 1);
    assert.equal(sn.rows('integration_log')[1].request_status, 'DUPLICATE');
});

test('duplicate is recognised even if JSON key order differs', () => {
    const sn = setup();
    const event = anomalyEvent();
    post(sn, event);
    const reordered = '{"data":' + JSON.stringify(event.data) + ',' + JSON.stringify(event).slice(1).replace(/,"data":\{[^}]*\}/, '');
    const res = post(sn, reordered);
    assert.equal(res.body.status, 'DUPLICATE');
});

test('same event_id with different content is rejected with 409', () => {
    const sn = setup();
    post(sn, anomalyEvent());
    const changed = anomalyEvent();
    changed.data = Object.assign({}, changed.data, { confidence: 0.5 });
    const res = post(sn, changed);
    assert.equal(res.status, 409);
    assert.equal(res.body.error_code, 'EVENT_ID_CONFLICT');
    assert.equal(sn.rows('crop_incident').length, 1);
});

test('new event with the same correlation ID is correlated, not duplicated', () => {
    const sn = setup();
    const first = post(sn, anomalyEvent());
    const res = post(sn, anomalyEvent({ event_id: 'evt-second-observation', data: { drone_id: 'DRONE-001', anomaly_type: 'POSSIBLE_CROP_DISEASE', confidence: 0.9, affected_area_acres: 5 } }));

    assert.equal(res.status, 200);
    assert.equal(res.body.status, 'CORRELATED');
    assert.equal(res.body.incident_number, first.body.incident_number);
    assert.equal(sn.rows('crop_incident').length, 1);
    assert.equal(sn.rows('external_event').length, 2);
    assert.match(sn.rows('crop_incident')[0].evidence_summary, /evt-second-observation/);
});

test('correlation ignores resolved incidents', () => {
    const sn = setup();
    post(sn, anomalyEvent());
    sn.rows('crop_incident')[0].incident_status = 'RESOLVED';
    const res = post(sn, anomalyEvent({ event_id: 'evt-after-resolution' }));
    assert.equal(res.status, 201);
    assert.equal(sn.rows('crop_incident').length, 2);
});

test('unknown farm is rejected with 404 and nothing is stored', () => {
    const sn = setup();
    const res = post(sn, anomalyEvent({ farm_id: 'FARM-999' }));
    assert.equal(res.status, 404);
    assert.equal(res.body.error_code, 'FARM_NOT_FOUND');
    assert.equal(sn.rows('external_event').length, 0);
    assert.equal(sn.rows('crop_incident').length, 0);
    assert.equal(sn.rows('integration_log')[0].request_status, 'REJECTED');
    assert.equal(sn.rows('integration_log')[0].response_status, '404');
});

test('inactive farm is rejected with 409', () => {
    const sn = setup();
    sn.rows('farm')[0].status = 'INACTIVE';
    assert.equal(post(sn, anomalyEvent()).status, 409);
});

test('invalid JSON is rejected with 400', () => {
    const sn = setup();
    const res = post(sn, '{"event_id": ');
    assert.equal(res.status, 400);
    assert.equal(res.body.error_code, 'INVALID_JSON');
});

test('empty body is rejected with 400', () => {
    const sn = setup();
    assert.equal(post(sn, '').status, 400);
});

test('envelope validation reports every problem', () => {
    const sn = setup();
    const event = anomalyEvent({ occurred_at: '2026-12-08 08:30:00', event_version: '2.0', unexpected: true });
    delete event.correlation_id;
    const res = post(sn, event);
    assert.equal(res.status, 400);
    const fields = res.body.details.map(d => d.field).sort();
    assert.deepEqual(fields, ['correlation_id', 'event_version', 'occurred_at', 'unexpected']);
});

test('impossible dates are rejected', () => {
    const sn = setup();
    const res = post(sn, anomalyEvent({ occurred_at: '2026-13-45T08:30:00Z' }));
    assert.equal(res.status, 400);
    assert.deepEqual(res.body.details.map(d => d.field), ['occurred_at']);
});

test('crop anomaly data validation', () => {
    const sn = setup();
    const res = post(sn, anomalyEvent({ data: { drone_id: 'D1', anomaly_type: 'CONFIRMED_BLAST', confidence: 1.5, affected_area_acres: 0, approval_status: 'APPROVED' } }));
    assert.equal(res.status, 400);
    const fields = res.body.details.map(d => d.field).sort();
    assert.deepEqual(fields, ['data.affected_area_acres', 'data.anomaly_type', 'data.approval_status', 'data.confidence', 'data.drone_id']);
});

test('affected area larger than the farm is rejected', () => {
    const sn = setup();
    const res = post(sn, anomalyEvent({ data: { drone_id: 'DRONE-001', anomaly_type: 'UNKNOWN', confidence: 0.7, affected_area_acres: 75 } }));
    assert.equal(res.status, 400);
    assert.equal(res.body.details[0].field, 'data.affected_area_acres');
});

test('occurred_at too far in the future is rejected', () => {
    const sn = setup();
    const future = formatUtc(Date.now() + 60 * 60000).replace(' ', 'T') + 'Z';
    const res = post(sn, anomalyEvent({ occurred_at: future }));
    assert.equal(res.status, 400);
    assert.equal(res.body.error_code, 'OCCURRED_AT_IN_FUTURE');
});

test('unsupported event type is rejected', () => {
    const sn = setup();
    const res = post(sn, anomalyEvent({ event_type: 'SOIL_MOISTURE_LOW' }));
    assert.equal(res.status, 400);
    assert.equal(res.body.error_code, 'UNSUPPORTED_EVENT_TYPE');
});

test('caller without the integration role gets 403', () => {
    const sn = setup({ roles: [] });
    const res = post(sn, anomalyEvent());
    assert.equal(res.status, 403);
    assert.equal(res.body.error_code, 'FORBIDDEN');
});

test('a user who is not the configured source user cannot claim the source (even admin)', () => {
    const sn = setup({ userName: 'admin', roles: ['admin'] });
    const res = post(sn, anomalyEvent());
    assert.equal(res.status, 403);
    assert.equal(res.body.error_code, 'SOURCE_NOT_AUTHORIZED');
    assert.equal(sn.rows('crop_incident').length, 0);
});

test('missing source user property fails closed', () => {
    const sn = setup();
    delete sn.properties[SCOPE + '.source_user.DRONE_MANAGEMENT'];
    const res = post(sn, anomalyEvent());
    assert.equal(res.status, 403);
    assert.equal(res.body.error_code, 'SOURCE_NOT_CONFIGURED');
});

test('failure while creating the incident marks the event FAILED; a retry then succeeds', () => {
    const sn = setup();
    sn.state.failNextInsert.crop_incident = true;
    const failed = post(sn, anomalyEvent());
    assert.equal(failed.status, 500);
    assert.equal(failed.body.status, 'FAILED');
    assert.equal(sn.rows('external_event')[0].processing_status, 'FAILED');
    assert.equal(sn.rows('integration_log')[0].request_status, 'FAILED');

    const retried = post(sn, anomalyEvent());
    assert.equal(retried.status, 201);
    assert.equal(retried.body.status, 'CREATED');
    assert.equal(sn.rows('external_event').length, 1);
    assert.equal(sn.rows('external_event')[0].processing_status, 'PROCESSED');
    assert.equal(sn.rows('crop_incident').length, 1);
});

test('drone not registered in ServiceNow still creates the incident, with a work note', () => {
    const sn = setup();
    sn.rows('drone').length = 0;
    const res = post(sn, anomalyEvent());
    assert.equal(res.status, 201);
    assert.equal(sn.rows('crop_incident')[0].reporting_drone, undefined);
    assert.ok(sn.state.journal.some(j => /DRONE-001 is not registered in ServiceNow/.test(j.value)));
});

test('header correlation ID is used when the body cannot be parsed', () => {
    const sn = setup();
    const res = post(sn, 'not json', { 'x-correlation-id': 'corr-from-header' });
    assert.equal(res.body.correlation_id, 'corr-from-header');
    assert.equal(sn.rows('integration_log')[0].correlation_id, 'corr-from-header');
});

test('priority rule boundaries', () => {
    const sn = setup();
    const rules = new sn.context.AgriShieldIncidentRules();
    assert.equal(rules.calculateInitialPriority(0.95, 15, 50), 1);
    assert.equal(rules.calculateInitialPriority(0.94, 4.5, 50), 2);
    assert.equal(rules.calculateInitialPriority(0.94, 1, 50), 3);
    assert.equal(rules.calculateInitialPriority(0.5, 40, 50), 4);
});

test('AgriShieldConfig refuses to run outside an application scope', () => {
    const sn = createInstance({ scope: SCOPE });
    sn.context.gs.getCurrentScopeName = () => 'global';
    assert.throws(() => sn.runScript('scripted_rest/events_post.js', { request: {}, response: {} }), /application scope/);
});

test('AgriShieldConfig.table maps a table created under another name via a property', () => {
    const plain = setup();
    assert.equal(vmEval(plain, "new AgriShieldConfig().table('integration_log')"), SCOPE + '_integration_log');
    const mapped = setup({
        properties: {
            [SCOPE + '.source_user.DRONE_MANAGEMENT']: DRONE_USER,
            [SCOPE + '.table_name.integration_log']: 'integraion_lo'
        }
    });
    assert.equal(vmEval(mapped, "new AgriShieldConfig().table('integration_log')"), SCOPE + '_integraion_lo');
    assert.equal(vmEval(mapped, "new AgriShieldConfig().table('farm')"), SCOPE + '_farm');
});

function vmEval(sn, expression) {
    return require('vm').runInContext(expression, sn.context);
}
