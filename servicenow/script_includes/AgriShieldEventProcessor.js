/**
 * AgriShieldEventProcessor
 * Script Include (scoped: AgriShield Agricultural Operations)
 * Accessible from: This application scope only
 *
 * Processes events received by the AgriShield Scripted REST API
 * (POST /api/<scope>/agrishield/v1/events):
 *
 *   1. Authorise the caller (integration role).
 *   2. Validate the common event envelope and the event-specific data.
 *   3. Authenticate the source: the claimed source_system must belong to the
 *      authenticated integration user (system property
 *      <scope>.source_user.<SOURCE_SYSTEM>).
 *   4. Duplicate protection on event_id (unique index + payload hash).
 *   5. Validate the farm.
 *   6. Save the External Event.
 *   7. Create a Crop Incident, or correlate with an open incident that has
 *      the same correlation ID on the same farm.
 *   8. Write an Integration Log record and return the HTTP status and body.
 *
 * Responses (the Scripted REST API wraps the body in {"result": ...}):
 *   201 CREATED     new Crop Incident created
 *   200 CORRELATED  event linked to an existing open incident
 *   200 DUPLICATE   event_id already processed; nothing created
 *   400 invalid request, 403 not authorised, 404 unknown farm,
 *   409 conflict, 413 payload too large, 500 unexpected error
 */
var AgriShieldEventProcessor = Class.create();

AgriShieldEventProcessor.INTEGRATION_NAME = 'AgriShield Inbound Events API';
AgriShieldEventProcessor.ENVELOPE_FIELDS = ['event_id', 'event_type', 'source_system', 'event_version', 'occurred_at', 'farm_id', 'correlation_id', 'data'];
AgriShieldEventProcessor.SOURCE_SYSTEMS = ['DRONE_MANAGEMENT', 'IOT_MONITORING', 'WEATHER_MONITORING', 'RESOURCE_MANAGEMENT'];
AgriShieldEventProcessor.EVENT_SOURCES = {
    CROP_ANOMALY_DETECTED: ['DRONE_MANAGEMENT']
};
AgriShieldEventProcessor.ANOMALY_TYPES = ['POSSIBLE_CROP_DISEASE', 'POSSIBLE_PEST_DAMAGE', 'POSSIBLE_NUTRIENT_DEFICIENCY', 'POSSIBLE_WATER_STRESS', 'POSSIBLE_WEED_INFESTATION', 'UNKNOWN'];
AgriShieldEventProcessor.CROP_ANOMALY_FIELDS = ['drone_id', 'anomaly_type', 'confidence', 'affected_area_acres', 'location', 'image_reference', 'notes'];
AgriShieldEventProcessor.CLOSED_INCIDENT_STATUSES = 'RESOLVED,CLOSED';

AgriShieldEventProcessor.prototype = {
    initialize: function () {
        this.config = new AgriShieldConfig();
        this.logger = new AgriShieldIntegrationLogger(this.config);
        this.rules = new AgriShieldIncidentRules();
    },

    /**
     * @param {Object} input
     *   rawBody            {string}  request body as received
     *   authenticatedUser  {string}  gs.getUserName() of the caller
     *   hasIntegrationRole {boolean} caller has <scope>.integration
     *   headerCorrelationId{string}  X-Correlation-ID header (optional)
     *   endpoint           {string}  request path, for the integration log
     * @returns {{httpStatus: number, body: Object}}
     */
    processInbound: function (input) {
        input = input || {};
        var startedMs = new GlideDateTime().getNumericValue();
        var context = {
            eventId: '',
            correlationId: this._validCorrelationId(input.headerCorrelationId) ? input.headerCorrelationId : '',
            sourceSystem: ''
        };
        var outcome;
        try {
            outcome = this._process(input, context);
        } catch (e) {
            gs.error('AgriShield: unexpected error processing event ' + (context.eventId || '-') +
                ' [corr=' + (context.correlationId || '-') + ']: ' + e);
            outcome = this._reject(500, 'INTERNAL_ERROR',
                'An unexpected error occurred while processing the event. Check the AgriShield Integration Log and system log.',
                null, context);
            outcome.logStatus = 'FAILED';
            outcome.logError = String(e);
        }

        this.logger.log({
            integrationName: AgriShieldEventProcessor.INTEGRATION_NAME,
            direction: 'INBOUND',
            endpoint: input.endpoint || '/agrishield/v1/events',
            httpMethod: 'POST',
            requestStatus: outcome.logStatus,
            responseStatus: outcome.httpStatus,
            correlationId: context.correlationId,
            eventId: context.eventId,
            sourceSystem: context.sourceSystem,
            authenticatedUser: input.authenticatedUser || '',
            durationMs: new GlideDateTime().getNumericValue() - startedMs,
            errorDetails: outcome.logError || ''
        });
        return { httpStatus: outcome.httpStatus, body: outcome.body };
    },

    // ------------------------------------------------------------------ steps

    _process: function (input, context) {
        // 1. Authorisation
        if (!input.hasIntegrationRole) {
            return this._reject(403, 'FORBIDDEN',
                'The authenticated user does not have the ' + this.config.role('integration') + ' role.', null, context);
        }

        // 2. Parse and validate
        var rawBody = input.rawBody ? String(input.rawBody) : '';
        if (!rawBody) {
            return this._reject(400, 'INVALID_REQUEST', 'The request body is empty.', null, context);
        }
        var maxLength = this.config.integerProperty('events.max_payload_length', 16000);
        if (rawBody.length > maxLength) {
            return this._reject(413, 'PAYLOAD_TOO_LARGE', 'The request body exceeds ' + maxLength + ' characters.', null, context);
        }
        var envelope;
        try {
            envelope = JSON.parse(rawBody);
        } catch (parseError) {
            return this._reject(400, 'INVALID_JSON', 'The request body is not valid JSON.', null, context);
        }
        if (!AgriShieldUtils.isPlainObject(envelope)) {
            return this._reject(400, 'INVALID_EVENT', 'The request body must be a JSON object.', null, context);
        }
        if (typeof envelope.event_id === 'string') {
            context.eventId = AgriShieldUtils.truncate(envelope.event_id, 64);
        }
        if (this._validCorrelationId(envelope.correlation_id)) {
            context.correlationId = envelope.correlation_id;
        }
        if (typeof envelope.source_system === 'string') {
            context.sourceSystem = AgriShieldUtils.truncate(envelope.source_system, 40);
        }

        var errors = this._validateEnvelope(envelope);
        if (errors.length) {
            return this._reject(400, 'INVALID_EVENT', 'The event failed validation.', errors, context);
        }

        // 3. Source authentication
        var expectedUser = this.config.sourceUser(envelope.source_system);
        if (!expectedUser) {
            return this._reject(403, 'SOURCE_NOT_CONFIGURED',
                'No integration user is configured for source system ' + envelope.source_system + '.', null, context);
        }
        if (expectedUser !== String(input.authenticatedUser || '')) {
            return this._reject(403, 'SOURCE_NOT_AUTHORIZED',
                'The authenticated user is not allowed to publish events for ' + envelope.source_system + '.', null, context);
        }

        var allowedSources = AgriShieldEventProcessor.EVENT_SOURCES[envelope.event_type];
        if (!allowedSources) {
            return this._reject(400, 'UNSUPPORTED_EVENT_TYPE',
                'Event type ' + envelope.event_type + ' is not supported.', null, context);
        }
        if (allowedSources.indexOf(envelope.source_system) < 0) {
            return this._reject(400, 'INVALID_EVENT_SOURCE',
                envelope.source_system + ' cannot publish ' + envelope.event_type + ' events.', null, context);
        }

        errors = this._validateCropAnomalyData(envelope.data);
        if (errors.length) {
            return this._reject(400, 'INVALID_EVENT', 'The event data failed validation.', errors, context);
        }

        var occurredAt = AgriShieldUtils.parseIsoUtc(envelope.occurred_at);
        var maxSkewMs = this.config.integerProperty('events.max_future_skew_minutes', 10) * 60000;
        if (occurredAt.getNumericValue() > new GlideDateTime().getNumericValue() + maxSkewMs) {
            return this._reject(400, 'OCCURRED_AT_IN_FUTURE', 'occurred_at is too far in the future.', null, context);
        }

        // 4. Duplicate protection (before farm checks, so a retried event always gets DUPLICATE)
        var payloadHash = AgriShieldUtils.sha256Hex(AgriShieldUtils.canonicalJson(envelope));
        var eventGr = this._findOne('external_event', 'event_id', envelope.event_id);
        if (eventGr) {
            var duplicate = this._checkExisting(eventGr, payloadHash, context);
            if (duplicate) {
                return duplicate;
            }
            // Previously received but not processed (e.g. failed): process it again.
        }

        // 5. Farm
        var farm = this._findOne('farm', 'farm_id', envelope.farm_id);
        if (!farm) {
            return this._reject(404, 'FARM_NOT_FOUND', 'Farm ' + envelope.farm_id + ' is not registered in ServiceNow.', null, context);
        }
        if (this._value(farm, 'status') !== 'ACTIVE') {
            return this._reject(409, 'FARM_INACTIVE', 'Farm ' + envelope.farm_id + ' is not active.', null, context);
        }
        var farmAcres = parseFloat(farm.getValue('total_area_acres')) || 0;
        if (farmAcres > 0 && envelope.data.affected_area_acres > farmAcres) {
            return this._reject(400, 'INVALID_EVENT', 'The event data failed validation.', [{
                field: 'data.affected_area_acres',
                message: 'Affected area ' + envelope.data.affected_area_acres + ' acres exceeds the farm area of ' + farmAcres + ' acres.'
            }], context);
        }

        // 6. Save the External Event
        if (!eventGr) {
            eventGr = this._insertEvent(envelope, farm, occurredAt, payloadHash);
            if (!eventGr) {
                // Lost a race with a concurrent request for the same event_id (unique index).
                var concurrent = this._findOne('external_event', 'event_id', envelope.event_id);
                if (!concurrent) {
                    throw new Error('Could not store External Event ' + envelope.event_id + '.');
                }
                return this._checkExisting(concurrent, payloadHash, context) ||
                    this._reject(409, 'EVENT_IN_PROGRESS', 'Event ' + envelope.event_id + ' is already being processed.', null, context);
            }
        }

        // 7. Crop Incident
        var handled;
        try {
            handled = this._handleCropAnomaly(envelope, farm, eventGr);
        } catch (handlerError) {
            eventGr.setValue('processing_status', 'FAILED');
            eventGr.setValue('error_details', AgriShieldUtils.truncate(String(handlerError), 4000));
            eventGr.update();
            throw handlerError;
        }

        eventGr.setValue('processing_status', 'PROCESSED');
        eventGr.setValue('processing_result', handled.status);
        eventGr.setValue('crop_incident', handled.incident.getUniqueValue());
        eventGr.setValue('processed_at', new GlideDateTime().getValue());
        eventGr.setValue('error_details', '');
        eventGr.update();

        var created = handled.status === 'CREATED';
        return this._accept(created ? 201 : 200, handled.status,
            created ? 'Crop Incident ' + handled.incident.getValue('number') + ' created.'
                : 'Event correlated with open Crop Incident ' + handled.incident.getValue('number') + '.',
            envelope, eventGr, handled.incident, 'SUCCESS');
    },

    _checkExisting: function (eventGr, payloadHash, context) {
        if (this._value(eventGr, 'payload_hash') !== payloadHash) {
            return this._reject(409, 'EVENT_ID_CONFLICT',
                'Event ' + eventGr.getValue('event_id') + ' was already received with different content.', null, context);
        }
        if (this._value(eventGr, 'processing_status') === 'PROCESSED') {
            var incident = this._getBySysId('crop_incident', eventGr.getValue('crop_incident'));
            var envelope = { event_id: eventGr.getValue('event_id'), correlation_id: eventGr.getValue('correlation_id') };
            return this._accept(200, 'DUPLICATE',
                'Event ' + envelope.event_id + ' was already processed. No new record was created.',
                envelope, eventGr, incident, 'DUPLICATE');
        }
        return null;
    },

    _insertEvent: function (envelope, farm, occurredAt, payloadHash) {
        var gr = new GlideRecord(this.config.table('external_event'));
        gr.initialize();
        gr.setValue('event_id', envelope.event_id);
        gr.setValue('source_system', envelope.source_system);
        gr.setValue('event_type', envelope.event_type);
        gr.setValue('event_version', envelope.event_version);
        gr.setValue('farm', farm.getUniqueValue());
        gr.setValue('correlation_id', envelope.correlation_id);
        gr.setValue('occurred_at', occurredAt.getValue());
        gr.setValue('payload', JSON.stringify(envelope, null, 2));
        gr.setValue('payload_hash', payloadHash);
        gr.setValue('processing_status', 'RECEIVED');
        gr.setValue('received_at', new GlideDateTime().getValue());
        var sysId = gr.insert();
        if (!sysId) {
            return null;
        }
        return this._getBySysId('external_event', sysId);
    },

    _handleCropAnomaly: function (envelope, farm, eventGr) {
        var data = envelope.data;
        var farmAcres = parseFloat(farm.getValue('total_area_acres')) || 0;
        var share = farmAcres > 0 ? data.affected_area_acres / farmAcres : 0;
        var evidence = '[' + envelope.occurred_at + '] ' + envelope.source_system + ' (simulated) event ' +
            envelope.event_id + ': ' + data.drone_id + ' reported ' + data.anomaly_type +
            ', confidence ' + data.confidence + ', affected area ' + data.affected_area_acres + ' acres (' +
            (share * 100).toFixed(1) + '% of farm).';

        var incident = this._findOpenIncident(envelope.correlation_id, farm.getUniqueValue());
        if (incident) {
            incident.setValue('evidence_summary', AgriShieldUtils.truncate(
                (incident.getValue('evidence_summary') || '') + '\n' + evidence, 4000));
            incident.setValue('work_notes', 'Additional evidence correlated from external event ' + envelope.event_id +
                ' (correlation ID ' + envelope.correlation_id + '):\n' + evidence);
            incident.update();
            return { status: 'CORRELATED', incident: incident };
        }

        var drone = this._findOne('drone', 'drone_id', data.drone_id);
        var priority = this.rules.calculateInitialPriority(data.confidence, data.affected_area_acres, farmAcres);
        var farmLabel = farm.getValue('farm_name') + ' (' + farm.getValue('farm_id') + ')';

        var gr = new GlideRecord(this.config.table('crop_incident'));
        gr.initialize();
        gr.setValue('short_description', AgriShieldUtils.truncate(
            'Possible crop-health anomaly (' + data.anomaly_type + ') on ' + farmLabel + ' - ' + data.affected_area_acres + ' acres', 160));
        gr.setValue('description', this._describe(envelope, farmLabel, farmAcres, share));
        gr.setValue('farm', farm.getUniqueValue());
        gr.setValue('incident_type', 'CROP_HEALTH_ANOMALY');
        gr.setValue('anomaly_type', data.anomaly_type);
        gr.setValue('detection_confidence', data.confidence);
        gr.setValue('affected_area_acres', data.affected_area_acres);
        if (drone) {
            gr.setValue('reporting_drone', drone.getUniqueValue());
        }
        gr.setValue('evidence_summary', evidence);
        gr.setValue('incident_status', 'NEW');
        gr.setValue('priority', String(priority));
        gr.setValue('correlation_id', envelope.correlation_id);
        gr.setValue('source_event', eventGr.getUniqueValue());
        gr.setValue('work_notes', 'Created automatically from external event ' + envelope.event_id + ' received from ' +
            envelope.source_system + ' via the ' + AgriShieldEventProcessor.INTEGRATION_NAME + '.\n' +
            'Initial priority ' + priority + ' set by the deterministic AgriShield rule (confidence ' + data.confidence +
            ', ' + (share * 100).toFixed(1) + '% of farm area).' +
            (drone ? '' : '\nReporting drone ' + data.drone_id + ' is not registered in ServiceNow.'));
        var sysId = gr.insert();
        if (!sysId) {
            throw new Error('Crop Incident could not be created for event ' + envelope.event_id + '.');
        }
        return { status: 'CREATED', incident: this._getBySysId('crop_incident', sysId) };
    },

    _describe: function (envelope, farmLabel, farmAcres, share) {
        var data = envelope.data;
        var lines = [
            'A possible crop-health anomaly was reported by the Drone Management System (simulated data).',
            'This is not a confirmed diagnosis: field verification is required.',
            '',
            'Farm: ' + farmLabel,
            'Reporting drone: ' + data.drone_id,
            'Anomaly type: ' + data.anomaly_type,
            'Detection confidence: ' + Math.round(data.confidence * 100) + '%',
            'Affected area: ' + data.affected_area_acres + ' acres of ' + farmAcres + ' acres (' + (share * 100).toFixed(1) + '%)'
        ];
        if (data.location) {
            lines.push('Approximate location: ' + data.location.latitude + ', ' + data.location.longitude);
        }
        if (data.image_reference) {
            lines.push('Image reference: ' + data.image_reference);
        }
        if (data.notes) {
            lines.push('Notes: ' + data.notes);
        }
        lines.push('Detected at: ' + envelope.occurred_at);
        lines.push('Event ID: ' + envelope.event_id);
        lines.push('Correlation ID: ' + envelope.correlation_id);
        return lines.join('\n');
    },

    // ------------------------------------------------------------ validation

    _validateEnvelope: function (env) {
        var errors = [];
        var fields = AgriShieldEventProcessor.ENVELOPE_FIELDS;
        for (var key in env) {
            if (AgriShieldUtils.hasOwn(env, key) && fields.indexOf(key) < 0) {
                errors.push({ field: key, message: 'Unknown field.' });
            }
        }
        if (!this._matches(env.event_id, AgriShieldUtils.EVENT_ID_PATTERN)) {
            errors.push({ field: 'event_id', message: 'Required; 1-64 characters: letters, digits, . _ : -' });
        }
        if (typeof env.event_type !== 'string' || !env.event_type) {
            errors.push({ field: 'event_type', message: 'Required.' });
        }
        if (AgriShieldEventProcessor.SOURCE_SYSTEMS.indexOf(env.source_system) < 0) {
            errors.push({ field: 'source_system', message: 'Must be one of ' + AgriShieldEventProcessor.SOURCE_SYSTEMS.join(', ') + '.' });
        }
        if (env.event_version !== '1.0') {
            errors.push({ field: 'event_version', message: 'Must be "1.0".' });
        }
        if (!AgriShieldUtils.parseIsoUtc(env.occurred_at)) {
            errors.push({ field: 'occurred_at', message: 'Required ISO 8601 UTC timestamp, e.g. 2026-12-08T08:30:00Z.' });
        }
        if (!this._matches(env.farm_id, AgriShieldUtils.FARM_ID_PATTERN)) {
            errors.push({ field: 'farm_id', message: 'Required; format FARM-<digits>, e.g. FARM-101.' });
        }
        if (!this._validCorrelationId(env.correlation_id)) {
            errors.push({ field: 'correlation_id', message: 'Required; 1-64 characters: letters, digits, . _ : -' });
        }
        if (!AgriShieldUtils.isPlainObject(env.data)) {
            errors.push({ field: 'data', message: 'Required JSON object.' });
        }
        return errors;
    },

    _validateCropAnomalyData: function (data) {
        var errors = [];
        var fields = AgriShieldEventProcessor.CROP_ANOMALY_FIELDS;
        for (var key in data) {
            if (AgriShieldUtils.hasOwn(data, key) && fields.indexOf(key) < 0) {
                errors.push({ field: 'data.' + key, message: 'Unknown field.' });
            }
        }
        if (!this._matches(data.drone_id, AgriShieldUtils.DRONE_ID_PATTERN)) {
            errors.push({ field: 'data.drone_id', message: 'Required; format DRONE-<digits>.' });
        }
        if (AgriShieldEventProcessor.ANOMALY_TYPES.indexOf(data.anomaly_type) < 0) {
            errors.push({ field: 'data.anomaly_type', message: 'Must be one of ' + AgriShieldEventProcessor.ANOMALY_TYPES.join(', ') + '.' });
        }
        if (!AgriShieldUtils.isFiniteNumber(data.confidence) || data.confidence < 0 || data.confidence > 1) {
            errors.push({ field: 'data.confidence', message: 'Required number between 0 and 1.' });
        }
        if (!AgriShieldUtils.isFiniteNumber(data.affected_area_acres) || data.affected_area_acres <= 0) {
            errors.push({ field: 'data.affected_area_acres', message: 'Required number greater than 0.' });
        }
        if (data.location !== undefined && data.location !== null) {
            var loc = data.location;
            if (!AgriShieldUtils.isPlainObject(loc) ||
                !AgriShieldUtils.isFiniteNumber(loc.latitude) || loc.latitude < -90 || loc.latitude > 90 ||
                !AgriShieldUtils.isFiniteNumber(loc.longitude) || loc.longitude < -180 || loc.longitude > 180) {
                errors.push({ field: 'data.location', message: 'Must be {"latitude": -90..90, "longitude": -180..180}.' });
            }
        }
        if (data.image_reference !== undefined && data.image_reference !== null &&
            (typeof data.image_reference !== 'string' || data.image_reference.length > 255)) {
            errors.push({ field: 'data.image_reference', message: 'Must be a string of at most 255 characters.' });
        }
        if (data.notes !== undefined && data.notes !== null &&
            (typeof data.notes !== 'string' || data.notes.length > 1000)) {
            errors.push({ field: 'data.notes', message: 'Must be a string of at most 1000 characters.' });
        }
        return errors;
    },

    /** Field value as a JavaScript string ('' when empty) for safe strict comparisons. */
    _value: function (gr, field) {
        var value = gr.getValue(field);
        return value === null || value === undefined ? '' : String(value);
    },

    _matches: function (value, pattern) {
        return typeof value === 'string' && pattern.test(value);
    },

    _validCorrelationId: function (value) {
        return this._matches(value, AgriShieldUtils.CORRELATION_ID_PATTERN);
    },

    // --------------------------------------------------------------- queries

    _findOne: function (tableSuffix, field, value) {
        var gr = new GlideRecord(this.config.table(tableSuffix));
        if (!gr.isValid()) {
            return null;
        }
        gr.addQuery(field, value);
        gr.setLimit(1);
        gr.query();
        return gr.next() ? gr : null;
    },

    _getBySysId: function (tableSuffix, sysId) {
        if (!sysId) {
            return null;
        }
        var gr = new GlideRecord(this.config.table(tableSuffix));
        return gr.get(sysId) ? gr : null;
    },

    _findOpenIncident: function (correlationId, farmSysId) {
        var gr = new GlideRecord(this.config.table('crop_incident'));
        gr.addQuery('correlation_id', correlationId);
        gr.addQuery('farm', farmSysId);
        gr.addQuery('incident_status', 'NOT IN', AgriShieldEventProcessor.CLOSED_INCIDENT_STATUSES);
        gr.orderByDesc('sys_created_on');
        gr.setLimit(1);
        gr.query();
        return gr.next() ? gr : null;
    },

    // ------------------------------------------------------------- responses

    _accept: function (httpStatus, status, message, envelope, eventGr, incident, logStatus) {
        return {
            httpStatus: httpStatus,
            logStatus: logStatus,
            body: {
                status: status,
                message: message,
                event_id: envelope.event_id,
                correlation_id: envelope.correlation_id,
                external_event_sys_id: eventGr ? eventGr.getUniqueValue() : '',
                incident_number: incident ? incident.getValue('number') : '',
                incident_sys_id: incident ? incident.getUniqueValue() : '',
                incident_priority: incident ? incident.getValue('priority') : ''
            }
        };
    },

    _reject: function (httpStatus, errorCode, message, details, context) {
        var body = {
            status: httpStatus >= 500 ? 'FAILED' : 'REJECTED',
            error_code: errorCode,
            message: message,
            event_id: context.eventId || '',
            correlation_id: context.correlationId || ''
        };
        if (details) {
            body.details = details;
        }
        return {
            httpStatus: httpStatus,
            logStatus: httpStatus >= 500 ? 'FAILED' : 'REJECTED',
            logError: errorCode + ': ' + message + (details ? ' ' + JSON.stringify(details) : ''),
            body: body
        };
    },

    type: 'AgriShieldEventProcessor'
};
