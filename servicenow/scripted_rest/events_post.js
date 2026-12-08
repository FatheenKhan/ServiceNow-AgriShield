/**
 * Scripted REST API : AgriShield Integration API (API ID: agrishield)
 * Resource          : Receive external event
 * HTTP method       : POST
 * Relative path     : /events
 * Full path         : /api/<scope>/agrishield/v1/events
 * Requires authentication: true
 *
 * All logic lives in the AgriShieldEventProcessor Script Include.
 * The response body is wrapped by ServiceNow as {"result": { ... }}.
 */
(function process(/*RESTAPIRequest*/ request, /*RESTAPIResponse*/ response) {
    var config = new AgriShieldConfig();

    var rawBody = '';
    try {
        rawBody = request.body ? String(request.body.dataString || '') : '';
    } catch (bodyError) {
        rawBody = '';
    }

    var outcome = new AgriShieldEventProcessor().processInbound({
        rawBody: rawBody,
        authenticatedUser: gs.getUserName(),
        hasIntegrationRole: gs.hasRole(config.role('integration')),
        headerCorrelationId: String(request.getHeader('x-correlation-id') || ''),
        endpoint: String(request.uri || '/agrishield/v1/events')
    });

    response.setStatus(outcome.httpStatus);
    response.setContentType('application/json');
    if (outcome.body.correlation_id) {
        response.setHeader('X-Correlation-ID', outcome.body.correlation_id);
    }
    response.setBody(outcome.body);
})(request, response);
