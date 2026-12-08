/*
 * Minimal in-memory stand-ins for the ServiceNow server-side APIs used by the
 * AgriShield scripts (GlideRecord, GlideDateTime, GlideDigest, gs, Class).
 *
 * PURPOSE: run the AgriShield Script Include logic offline (Node.js) to catch
 * logic errors and typos in field names before pasting the scripts into a PDI.
 * These mocks are NOT ServiceNow: passing these tests does not prove the
 * scripts behave identically on a real instance. Verify on the PDI with Postman.
 */
'use strict';

const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const SCHEMA = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'tables', 'schema.json'), 'utf8'));
const TASK_FIELDS = ['number', 'short_description', 'description', 'priority', 'state', 'active', 'assigned_to', 'work_notes'];
const SYSTEM_FIELDS = ['sys_id', 'sys_created_on', 'sys_updated_on'];

function pad(n, width) {
    let s = String(n);
    while (s.length < width) s = '0' + s;
    return s;
}

function formatUtc(ms) {
    const d = new Date(ms);
    return d.getUTCFullYear() + '-' + pad(d.getUTCMonth() + 1, 2) + '-' + pad(d.getUTCDate(), 2) + ' ' +
        pad(d.getUTCHours(), 2) + ':' + pad(d.getUTCMinutes(), 2) + ':' + pad(d.getUTCSeconds(), 2);
}

function createInstance(options) {
    options = options || {};
    const scope = options.scope || 'x_123456_agrishield';
    const state = {
        tables: {},     // full table name -> {fields, unique, defaults, numberPrefix}
        rows: {},       // full table name -> array of row objects
        journal: [],    // {table, sys_id, field, value}
        logs: [],       // {level, message}
        failNextInsert: {}, // table suffix -> true
        numberSeq: 1000,
        clock: 1
    };

    SCHEMA.tables.forEach(function (t) {
        const name = scope + '_' + t.suffix;
        const fields = SYSTEM_FIELDS.concat(t.fields.map(function (f) { return f.name; }));
        if (t.extends === 'task') Array.prototype.push.apply(fields, TASK_FIELDS);
        const defaults = {};
        t.fields.forEach(function (f) { if (f.default !== undefined) defaults[f.name] = f.default; });
        state.tables[name] = {
            suffix: t.suffix,
            fields: fields,
            unique: t.fields.filter(function (f) { return f.unique; }).map(function (f) { return f.name; }),
            defaults: defaults,
            numberPrefix: t.number_prefix || null
        };
        state.rows[name] = [];
    });

    function GlideRecord(table) {
        this._table = String(table);
        this._def = state.tables[this._table] || null;
        this._conditions = [];
        this._limit = null;
        this._orderDesc = null;
        this._results = [];
        this._index = -1;
        this._current = null;
    }
    GlideRecord.prototype = {
        isValid: function () { return this._def !== null; },
        isValidField: function (field) { return this._def !== null && this._def.fields.indexOf(field) >= 0; },
        _requireField: function (field) {
            if (!this.isValidField(field)) throw new Error('Mock GlideRecord: invalid field ' + this._table + '.' + field);
        },
        initialize: function () {
            if (!this._def) throw new Error('Mock GlideRecord: invalid table ' + this._table);
            this._current = Object.assign({}, this._def.defaults);
            if (this._def.numberPrefix) {
                state.numberSeq += 1;
                this._current.number = this._def.numberPrefix + pad(state.numberSeq, 7);
            }
        },
        setValue: function (field, value) {
            this._requireField(field);
            if (!this._current) this.initialize();
            this._current[field] = value === null || value === undefined ? '' : String(value);
        },
        getValue: function (field) {
            this._requireField(field);
            const value = this._current ? this._current[field] : undefined;
            return value === undefined || value === '' ? null : value;
        },
        getUniqueValue: function () { return this._current ? this._current.sys_id : null; },
        addQuery: function (field, op, value) {
            if (arguments.length === 2) { value = op; op = '='; }
            if (field.indexOf('.') < 0) this._requireField(field);
            this._conditions.push([field, op, String(value)]);
        },
        setLimit: function (n) { this._limit = n; },
        orderByDesc: function (field) { this._requireField(field); this._orderDesc = field; },
        query: function () {
            const conditions = this._conditions;
            let rows = state.rows[this._table].filter(function (row) {
                return conditions.every(function (c) {
                    const actual = row[c[0]] === undefined ? '' : row[c[0]];
                    if (c[1] === '=') return actual === c[2];
                    if (c[1] === '!=') return actual !== c[2];
                    if (c[1] === 'NOT IN') return c[2].split(',').indexOf(actual) < 0;
                    if (c[1] === 'IN') return c[2].split(',').indexOf(actual) >= 0;
                    throw new Error('Mock GlideRecord: unsupported operator ' + c[1]);
                });
            });
            if (this._orderDesc) {
                const f = this._orderDesc;
                rows = rows.slice().sort(function (a, b) { return a[f] < b[f] ? 1 : a[f] > b[f] ? -1 : 0; });
            }
            if (this._limit !== null) rows = rows.slice(0, this._limit);
            this._results = rows;
            this._index = -1;
        },
        next: function () {
            this._index += 1;
            if (this._index < this._results.length) {
                this._current = Object.assign({}, this._results[this._index]);
                return true;
            }
            return false;
        },
        hasNext: function () { return this._index + 1 < this._results.length; },
        get: function (sysId) {
            const row = state.rows[this._table].filter(function (r) { return r.sys_id === sysId; })[0];
            if (!row) return false;
            this._current = Object.assign({}, row);
            return true;
        },
        _flushJournal: function () {
            if (this._current.work_notes) {
                state.journal.push({ table: this._table, sys_id: this._current.sys_id, field: 'work_notes', value: this._current.work_notes });
                this._current.work_notes = '';
            }
        },
        insert: function () {
            if (!this._current) this.initialize();
            if (state.failNextInsert[this._def.suffix]) {
                delete state.failNextInsert[this._def.suffix];
                return null;
            }
            const current = this._current;
            const rows = state.rows[this._table];
            const violation = this._def.unique.some(function (f) {
                return rows.some(function (r) { return r[f] === current[f]; });
            });
            if (violation) return null; // unique index violation: ServiceNow insert() returns null
            current.sys_id = crypto.randomBytes(16).toString('hex');
            state.clock += 1;
            current.sys_created_on = pad(state.clock, 10);
            this._flushJournal();
            rows.push(Object.assign({}, current));
            return current.sys_id;
        },
        update: function () {
            const current = this._current;
            const rows = state.rows[this._table];
            const index = rows.findIndex(function (r) { return r.sys_id === current.sys_id; });
            if (index < 0) throw new Error('Mock GlideRecord: update() on a record that was never inserted');
            this._flushJournal();
            rows[index] = Object.assign({}, current);
            return current.sys_id;
        }
    };

    function GlideDateTime() { this._ms = Math.floor(Date.now() / 1000) * 1000; }
    GlideDateTime.prototype = {
        setValueUTC: function (value, format) {
            if (format !== 'yyyy-MM-dd HH:mm:ss') throw new Error('Mock GlideDateTime: unsupported format ' + format);
            const m = /^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2}):(\d{2})$/.exec(value);
            // Lenient like Java date parsing: out-of-range parts roll over.
            this._ms = m ? Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +m[6]) : NaN;
        },
        isValid: function () { return !isNaN(this._ms); },
        getValue: function () { return formatUtc(this._ms); },
        getNumericValue: function () { return this._ms; }
    };

    function GlideDigest() {}
    GlideDigest.prototype.getSHA256Hex = function (text) {
        return crypto.createHash('sha256').update(String(text), 'utf8').digest('hex').toUpperCase();
    };

    const properties = Object.assign({}, options.properties);
    const session = { userName: options.userName || 'agrishield.drone.integration', roles: options.roles || [scope + '.integration'] };

    const gs = {
        getCurrentScopeName: function () { return options.currentScope || scope; },
        getProperty: function (name, defaultValue) {
            return Object.prototype.hasOwnProperty.call(properties, name) ? properties[name] : defaultValue;
        },
        getUserName: function () { return session.userName; },
        hasRole: function (role) { return session.roles.indexOf(role) >= 0 || session.roles.indexOf('admin') >= 0; },
        info: function (m) { state.logs.push({ level: 'info', message: String(m) }); },
        warn: function (m) { state.logs.push({ level: 'warn', message: String(m) }); },
        error: function (m) { state.logs.push({ level: 'error', message: String(m) }); }
    };

    const Class = { create: function () { return function () { this.initialize.apply(this, arguments); }; } };

    const context = vm.createContext({ GlideRecord: GlideRecord, GlideDateTime: GlideDateTime, GlideDigest: GlideDigest, gs: gs, Class: Class });

    function load(relativePath) {
        const file = path.join(__dirname, '..', relativePath);
        vm.runInContext(fs.readFileSync(file, 'utf8'), context, { filename: file });
    }

    ['script_includes/AgriShieldConfig.js', 'script_includes/AgriShieldUtils.js',
        'script_includes/AgriShieldIntegrationLogger.js', 'script_includes/AgriShieldIncidentRules.js',
        'script_includes/AgriShieldEventProcessor.js'].forEach(load);

    return {
        scope: scope,
        state: state,
        session: session,
        properties: properties,
        context: context,
        table: function (suffix) { return scope + '_' + suffix; },
        rows: function (suffix) { return state.rows[scope + '_' + suffix]; },
        insert: function (suffix, values) {
            const gr = new GlideRecord(scope + '_' + suffix);
            gr.initialize();
            Object.keys(values).forEach(function (k) { gr.setValue(k, values[k]); });
            return gr.insert();
        },
        runScript: function (relativePath, globals) {
            Object.keys(globals || {}).forEach(function (k) { context[k] = globals[k]; });
            load(relativePath);
        }
    };
}

module.exports = { createInstance: createInstance, formatUtc: formatUtc };
