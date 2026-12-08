/**
 * AgriShieldIntegrationLogger
 * Script Include (scoped: AgriShield Agricultural Operations)
 * Accessible from: This application scope only
 *
 * Writes one Integration Log record per inbound or outbound integration call.
 * Never pass credentials, authorization headers or full payloads to log().
 */
var AgriShieldIntegrationLogger = Class.create();

AgriShieldIntegrationLogger.prototype = {
    initialize: function (config) {
        this.config = config || new AgriShieldConfig();
    },

    /**
     * @param {Object} entry integrationName, direction (INBOUND|OUTBOUND), endpoint, httpMethod,
     *   requestStatus (SUCCESS|DUPLICATE|REJECTED|FAILED), responseStatus, correlationId, eventId,
     *   sourceSystem, authenticatedUser, durationMs, errorDetails
     * @returns {string|null} sys_id of the log record
     */
    log: function (entry) {
        try {
            var gr = new GlideRecord(this.config.table('integration_log'));
            gr.initialize();
            gr.setValue('integration_name', AgriShieldUtils.truncate(entry.integrationName, 100));
            gr.setValue('direction', entry.direction || 'INBOUND');
            gr.setValue('endpoint', AgriShieldUtils.truncate(entry.endpoint, 255));
            gr.setValue('http_method', entry.httpMethod || '');
            gr.setValue('request_status', entry.requestStatus || '');
            gr.setValue('response_status', entry.responseStatus || 0);
            gr.setValue('correlation_id', AgriShieldUtils.truncate(entry.correlationId, 64));
            gr.setValue('event_id', AgriShieldUtils.truncate(entry.eventId, 64));
            gr.setValue('source_system', AgriShieldUtils.truncate(entry.sourceSystem, 40));
            gr.setValue('authenticated_user', AgriShieldUtils.truncate(entry.authenticatedUser, 100));
            gr.setValue('duration_ms', entry.durationMs || 0);
            gr.setValue('logged_at', new GlideDateTime().getValue());
            gr.setValue('error_details', AgriShieldUtils.truncate(entry.errorDetails, 4000));
            var sysId = gr.insert();
            var line = 'AgriShield ' + entry.direction + ' ' + entry.httpMethod + ' ' + entry.endpoint +
                ' -> ' + entry.responseStatus + ' ' + entry.requestStatus +
                ' [event=' + (entry.eventId || '-') + '] [corr=' + (entry.correlationId || '-') + ']';
            if (entry.requestStatus === 'FAILED') {
                gs.error(line + ': ' + (entry.errorDetails || ''));
            } else {
                gs.info(line);
            }
            return sysId;
        } catch (e) {
            gs.error('AgriShield: could not write integration log: ' + e);
            return null;
        }
    },

    type: 'AgriShieldIntegrationLogger'
};
