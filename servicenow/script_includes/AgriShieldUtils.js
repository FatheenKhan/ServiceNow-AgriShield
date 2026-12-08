/**
 * AgriShieldUtils
 * Script Include (scoped: AgriShield Agricultural Operations)
 * Accessible from: This application scope only
 *
 * Stateless helpers: identifier formats (identical to the Python services),
 * ISO 8601 UTC parsing/formatting, canonical JSON and hashing.
 */
var AgriShieldUtils = Class.create();

AgriShieldUtils.EVENT_ID_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$/;
AgriShieldUtils.CORRELATION_ID_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$/;
AgriShieldUtils.FARM_ID_PATTERN = /^FARM-[0-9]{3,6}$/;
AgriShieldUtils.DRONE_ID_PATTERN = /^DRONE-[0-9]{3,6}$/;
AgriShieldUtils.ISO_UTC_PATTERN = /^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2}:\d{2})(\.\d{1,9})?(Z|\+00:00)$/;

/**
 * Parse an ISO 8601 UTC timestamp such as 2026-12-08T08:30:00Z.
 * Returns a GlideDateTime, or null when the value is not a valid UTC timestamp.
 */
AgriShieldUtils.parseIsoUtc = function (value) {
    if (typeof value !== 'string') {
        return null;
    }
    var match = AgriShieldUtils.ISO_UTC_PATTERN.exec(value);
    if (!match) {
        return null;
    }
    var internal = match[1] + ' ' + match[2];
    var gdt = new GlideDateTime();
    gdt.setValueUTC(internal, 'yyyy-MM-dd HH:mm:ss');
    // Round-trip check rejects impossible dates such as 2026-13-45.
    if (!gdt.isValid() || String(gdt.getValue()) !== internal) {
        return null;
    }
    return gdt;
};

/** Format a GlideDateTime as YYYY-MM-DDTHH:MM:SSZ (UTC). */
AgriShieldUtils.toIsoUtc = function (gdt) {
    if (!gdt) {
        return '';
    }
    return String(gdt.getValue()).replace(' ', 'T') + 'Z';
};

AgriShieldUtils.isPlainObject = function (value) {
    return value !== null && typeof value === 'object' && Object.prototype.toString.call(value) === '[object Object]';
};

AgriShieldUtils.isFiniteNumber = function (value) {
    return typeof value === 'number' && isFinite(value);
};

AgriShieldUtils.hasOwn = function (obj, key) {
    return Object.prototype.hasOwnProperty.call(obj, key);
};

/** JSON with object keys sorted recursively, so equal payloads hash equally. */
AgriShieldUtils.canonicalJson = function (value) {
    if (Object.prototype.toString.call(value) === '[object Array]') {
        var items = [];
        for (var i = 0; i < value.length; i++) {
            items.push(AgriShieldUtils.canonicalJson(value[i]));
        }
        return '[' + items.join(',') + ']';
    }
    if (AgriShieldUtils.isPlainObject(value)) {
        var keys = [];
        for (var key in value) {
            if (AgriShieldUtils.hasOwn(value, key)) {
                keys.push(key);
            }
        }
        keys.sort();
        var parts = [];
        for (var k = 0; k < keys.length; k++) {
            parts.push(JSON.stringify(keys[k]) + ':' + AgriShieldUtils.canonicalJson(value[keys[k]]));
        }
        return '{' + parts.join(',') + '}';
    }
    return JSON.stringify(value);
};

AgriShieldUtils.sha256Hex = function (text) {
    return String(new GlideDigest().getSHA256Hex(text));
};

AgriShieldUtils.truncate = function (text, maxLength) {
    text = text === null || text === undefined ? '' : String(text);
    return text.length > maxLength ? text.substring(0, maxLength - 3) + '...' : text;
};

AgriShieldUtils.prototype = {
    initialize: function () {},
    type: 'AgriShieldUtils'
};
