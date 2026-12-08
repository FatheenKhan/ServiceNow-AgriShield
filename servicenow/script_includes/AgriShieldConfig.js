/**
 * AgriShieldConfig
 * Script Include (scoped: AgriShield Agricultural Operations)
 * Accessible from: This application scope only
 *
 * Resolves table names, role names and system properties from the
 * application's own scope name, so no instance-specific vendor prefix
 * (x_<company code>_...) is hardcoded anywhere in the AgriShield scripts.
 *
 * Tables must be named <scope>_<suffix>, e.g. x_123456_agrishield_farm.
 */
var AgriShieldConfig = Class.create();

AgriShieldConfig.prototype = {
    initialize: function () {
        this.scope = String(gs.getCurrentScopeName());
        if (this.scope.indexOf('x_') !== 0) {
            throw new Error('AgriShield scripts must run in the AgriShield application scope (current scope: ' + this.scope + ').');
        }
    },

    /** Full table name for a table suffix, e.g. table('farm'). */
    table: function (suffix) {
        return this.scope + '_' + suffix;
    },

    /** Full role name for a role suffix, e.g. role('integration'). */
    role: function (suffix) {
        return this.scope + '.' + suffix;
    },

    /** Value of the system property <scope>.<suffix>. */
    property: function (suffix, defaultValue) {
        return gs.getProperty(this.scope + '.' + suffix, defaultValue);
    },

    integerProperty: function (suffix, defaultValue) {
        var value = parseInt(this.property(suffix, String(defaultValue)), 10);
        return isNaN(value) ? defaultValue : value;
    },

    /** User ID of the integration user allowed to publish events for a source system. */
    sourceUser: function (sourceSystem) {
        return String(this.property('source_user.' + sourceSystem, '') || '');
    },

    type: 'AgriShieldConfig'
};
