/**
 * AgriShieldIncidentRules
 * Script Include (scoped: AgriShield Agricultural Operations)
 * Accessible from: This application scope only
 *
 * Deterministic business rules for Crop Incidents. These are demonstration
 * rules, not agronomic guidance, and they never depend on AI output.
 */
var AgriShieldIncidentRules = Class.create();

AgriShieldIncidentRules.prototype = {
    initialize: function () {},

    /**
     * Initial Task priority (1 = Critical ... 4 = Low) for a crop anomaly.
     * share = affected area / farm area.
     *   1 Critical: confidence >= 0.90 and share >= 25%
     *   2 High:     confidence >= 0.80 and share >= 5%
     *   3 Moderate: confidence >= 0.60
     *   4 Low:      otherwise
     */
    calculateInitialPriority: function (confidence, affectedAcres, farmAcres) {
        var share = farmAcres > 0 ? affectedAcres / farmAcres : 0;
        if (confidence >= 0.9 && share >= 0.25) {
            return 1;
        }
        if (confidence >= 0.8 && share >= 0.05) {
            return 2;
        }
        if (confidence >= 0.6) {
            return 3;
        }
        return 4;
    },

    type: 'AgriShieldIncidentRules'
};
