/*
 * Offline test of background_scripts/create_columns.js against an in-memory stand-in for
 * the ServiceNow system tables it touches. Proves the script logic and that the file is
 * up to date with schema.json; it does NOT prove the platform accepts the records.
 */
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const { build } = require('../tools/generate_create_columns');

const SCRIPT_PATH = path.join(__dirname, '..', 'background_scripts', 'create_columns.js');
const SCHEMA = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'tables', 'schema.json'), 'utf8'));
const SCOPE = 'x_test_agri';
const APP = 'app-sys-id';

function platform(options) {
    options = options || {};
    let seq = 0;
    const rows = {
        sys_scope: [{ sys_id: APP, scope: SCOPE }, { sys_id: 'global-id', scope: 'global' }],
        sys_glide_object: [{ sys_id: 'g1', name: 'choice' }],
        sys_db_object: [{ sys_id: 'task-id', name: 'task' }],
        sys_number: [],
        sys_dictionary: [{ sys_id: 'task-corr', name: 'task', element: 'correlation_id', internal_type: 'string', max_length: '100' }],
        sys_choice: [],
    };
    SCHEMA.tables.forEach((t) => {
        if (options.missingTable === t.suffix) return;
        const parent = options.farmExtendsTask && t.suffix === 'farm' ? 'task-id' : t.extends === 'task' ? 'task-id' : '';
        rows.sys_db_object.push({ sys_id: 'tbl-' + t.suffix, name: SCOPE + '_' + t.suffix, super_class: parent });
        if (t.number_prefix) rows.sys_number.push({ sys_id: 'n1', category: SCOPE + '_' + t.suffix, prefix: options.prefix || t.number_prefix });
    });
    (options.existing || []).forEach((r) => rows.sys_dictionary.push(Object.assign({ sys_id: 'd' + ++seq, sys_scope: APP }, r)));
    const inserts = [];

    function GlideRecord(table) {
        this._t = table; this._q = []; this._res = []; this._i = -1; this._cur = null;
    }
    GlideRecord.prototype = {
        addQuery(f, v) { this._q.push([f, String(v)]); },
        query() { this._res = rows[this._t].filter((r) => this._q.every(([f, v]) => String(r[f] === undefined ? '' : r[f]) === v)); this._i = -1; },
        next() { this._i++; this._cur = this._res[this._i] || null; return !!this._cur; },
        hasNext() { return this._i + 1 < this._res.length; },
        get(id) { this._cur = rows[this._t].find((r) => r.sys_id === id) || null; return !!this._cur; },
        isValidRecord() { return !!this._cur; },
        getValue(f) { const v = this._cur && this._cur[f]; return v === undefined || v === '' ? null : String(v); },
        initialize() { this._cur = {}; },
        setValue(f, v) { this._cur[f] = typeof v === 'boolean' ? (v ? '1' : '0') : String(v); },
        insert() {
            const row = Object.assign({ sys_id: 'new' + ++seq, sys_scope: options.saveScope || APP }, this._cur);
            rows[this._t].push(row); inserts.push([this._t, row]); return row.sys_id;
        },
    };
    const logs = { info: [], error: [] };
    const gs = {
        getCurrentApplicationId: () => options.currentApp || APP,
        info: (m) => logs.info.push(String(m)),
        error: (m) => logs.error.push(String(m)),
    };
    return { rows, inserts, logs, context: vm.createContext({ GlideRecord, gs }) };
}

function run(p, dryRun) {
    const source = fs.readFileSync(SCRIPT_PATH, 'utf8')
        .replace("var DRY_RUN = true;", 'var DRY_RUN = ' + dryRun + ';')
        .replace(/var SCOPE = '[^']*';/, "var SCOPE = '" + SCOPE + "';");
    vm.runInContext(source, p.context, { filename: SCRIPT_PATH });
    return p.logs.info.join('\n');
}

const allFields = SCHEMA.tables.reduce((n, t) => n + t.fields.length, 0);
const inheritedCount = SCHEMA.tables.reduce((n, t) => n + t.fields.filter((f) => f.inherited_from).length, 0);
const fieldCount = allFields - inheritedCount;
const choiceCount = SCHEMA.tables.reduce((n, t) => n + t.fields.reduce((m, f) => m + (f.choices ? f.choices.length : 0), 0), 0);

test('generated script is up to date with schema.json', () => {
    assert.strictEqual(fs.readFileSync(SCRIPT_PATH, 'utf8'), build(), 'run: node servicenow/tools/generate_create_columns.js');
});

test('dry run changes nothing and lists every missing column', () => {
    const p = platform();
    const out = run(p, true);
    assert.strictEqual(p.inserts.length, 0);
    assert.match(out, /DRY RUN/);
    assert.match(out, new RegExp(fieldCount + ' column\\(s\\) would be created'));
    assert.match(out, /No problems found/);
});

test('real run creates columns with the right definitions, choices and scope', () => {
    const p = platform();
    const out = run(p, false);
    const dict = p.rows.sys_dictionary.filter((d) => d.name.startsWith(SCOPE + '_'));
    assert.strictEqual(dict.length, fieldCount);
    assert.ok(!dict.some((d) => d.name === SCOPE + '_crop_incident' && d.element === 'correlation_id'), 'inherited column must not be created');
    assert.match(out, /inherited {4}correlation_id \(from task\)/);
    assert.strictEqual(p.rows.sys_choice.length, choiceCount);
    const get = (s, e) => dict.find((d) => d.name === SCOPE + '_' + s && d.element === e);
    assert.deepStrictEqual(
        [get('external_event', 'event_id').unique, get('external_event', 'event_id').display, get('external_event', 'event_id').mandatory],
        ['1', '1', '1']);
    assert.strictEqual(get('crop_incident', 'source_event').internal_type, 'reference');
    assert.strictEqual(get('crop_incident', 'source_event').reference, SCOPE + '_external_event');
    assert.strictEqual(get('crop_incident', 'incident_status').internal_type, 'choice');
    assert.strictEqual(get('crop_incident', 'incident_status').default_value, 'NEW');
    assert.strictEqual(get('crop_incident', 'scenario_id').max_length, '64');
    assert.strictEqual(get('integration_log', 'logged_at').internal_type, 'glide_date_time');
    assert.strictEqual(get('crop_incident', 'detection_confidence').display, '0');
    assert.ok(p.rows.sys_choice.some((c) => c.element === 'anomaly_type' && c.value === 'POSSIBLE_INSECT_INFESTATION'));
    assert.match(out, /No problems found/);

    // Second run: nothing new.
    p.logs.info.length = 0;
    const again = run(p, false);
    assert.match(again, new RegExp(allFields + ' existing column\\(s\\), 0 column\\(s\\) created, 0 choice'));
});

test('existing columns are kept and their differences reported', () => {
    const farm = SCOPE + '_farm';
    const p = platform({
        existing: [
            { name: farm, element: 'farm_id', internal_type: 'string', max_length: '40', mandatory: '1', unique: '0', display: '1' },
            { name: farm, element: 'farm_name', internal_type: 'string', max_length: '100', mandatory: '1', unique: '0', display: '1' },
        ],
    });
    const out = run(p, false);
    assert.match(out, /x_test_agri_farm\.farm_id should be Unique/);
    assert.match(out, /x_test_agri_farm\.farm_name should not be a Display field/);
    const farmId = p.rows.sys_dictionary.find((d) => d.name === farm && d.element === 'farm_id');
    assert.strictEqual(farmId.unique, '0', 'existing column must not be modified');
});

test('stops when the application picker is not AgriShield', () => {
    const p = platform({ currentApp: 'global-id' });
    run(p, false);
    assert.strictEqual(p.inserts.length, 0);
    assert.match(p.logs.error.join(), /STOPPED/);
});

test('reports a table that extends the wrong parent, a missing table and a wrong prefix', () => {
    const p = platform({ farmExtendsTask: true, missingTable: 'integration_log', prefix: 'CINC' });
    const out = run(p, true);
    assert.match(out, /x_test_agri_farm extends "task" but should extend "nothing"/);
    assert.match(out, /Table x_test_agri_integration_log does not exist/);
    assert.match(out, /number prefix is CINC, expected AGRI/);
});

test('TABLE_NAMES maps a table created under another name', () => {
    const p = platform({ missingTable: 'integration_log' });
    p.rows.sys_db_object.push({ sys_id: 'tbl-odd', name: SCOPE + '_integraion_lo', super_class: '' });
    const source = fs.readFileSync(SCRIPT_PATH, 'utf8')
        .replace('var DRY_RUN = true;', 'var DRY_RUN = false;')
        .replace(/var SCOPE = '[^']*';/, "var SCOPE = '" + SCOPE + "';")
        .replace('var TABLE_NAMES = {};', "var TABLE_NAMES = { integration_log: 'integraion_lo' };");
    vm.runInContext(source, p.context);
    const out = p.logs.info.join('\n');
    assert.match(out, /No problems found/);
    assert.ok(p.rows.sys_dictionary.some((d) => d.name === SCOPE + '_integraion_lo' && d.element === 'logged_at'));
});

test('reports columns saved outside the application', () => {
    const p = platform({ saveScope: 'global-id' });
    const out = run(p, false);
    assert.match(out, /was saved outside the AgriShield application/);
});

test('reports an inherited column the parent table does not have', () => {
    const p = platform();
    p.rows.sys_dictionary.length = 0;
    const out = run(p, true);
    assert.match(out, /crop_incident\.correlation_id should come from task, but task has no such column/);
});
