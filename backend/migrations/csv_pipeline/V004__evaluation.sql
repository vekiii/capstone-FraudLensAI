-- Restricted offline evaluation metadata only. No label rows are stored here.
-- The frozen, label-free prediction receipts must exist before an authorization
-- can be consumed for the single evaluation attempt.
CREATE TABLE calibration_protocols (
    protocol_id TEXT PRIMARY KEY CHECK (length(protocol_id) BETWEEN 1 AND 128),
    protocol_digest TEXT NOT NULL UNIQUE CHECK (
        length(protocol_digest) = 64 AND protocol_digest NOT GLOB '*[^0-9a-f]*'),
    protocol_json TEXT NOT NULL CHECK (json_valid(protocol_json)),
    fit_prediction_sha256 TEXT NOT NULL CHECK (
        length(fit_prediction_sha256) = 64 AND fit_prediction_sha256 NOT GLOB '*[^0-9a-f]*'),
    eval_prediction_sha256 TEXT NOT NULL CHECK (
        length(eval_prediction_sha256) = 64 AND eval_prediction_sha256 NOT GLOB '*[^0-9a-f]*'),
    fit_target_ids_sha256 TEXT NOT NULL CHECK (
        length(fit_target_ids_sha256) = 64 AND fit_target_ids_sha256 NOT GLOB '*[^0-9a-f]*'),
    eval_target_ids_sha256 TEXT NOT NULL CHECK (
        length(eval_target_ids_sha256) = 64 AND eval_target_ids_sha256 NOT GLOB '*[^0-9a-f]*'),
    base_exclusion_sha256 TEXT NOT NULL CHECK (
        length(base_exclusion_sha256) = 64 AND base_exclusion_sha256 NOT GLOB '*[^0-9a-f]*'),
    state TEXT NOT NULL CHECK (state IN ('frozen', 'authorized', 'evaluation_consumed')),
    created_at_utc TEXT NOT NULL CHECK (substr(created_at_utc, -1) = 'Z')
);

CREATE TABLE calibration_evaluation_authorizations (
    authorization_ref TEXT PRIMARY KEY CHECK (length(authorization_ref) BETWEEN 1 AND 256),
    protocol_id TEXT NOT NULL UNIQUE REFERENCES calibration_protocols(protocol_id),
    authorization_sha256 TEXT NOT NULL UNIQUE CHECK (
        length(authorization_sha256) = 64 AND authorization_sha256 NOT GLOB '*[^0-9a-f]*'),
    status TEXT NOT NULL CHECK (status IN ('authorized', 'consumed')),
    authorized_at_utc TEXT NOT NULL CHECK (substr(authorized_at_utc, -1) = 'Z'),
    consumed_at_utc TEXT CHECK (consumed_at_utc IS NULL OR substr(consumed_at_utc, -1) = 'Z'),
    CHECK ((status = 'authorized' AND consumed_at_utc IS NULL)
        OR (status = 'consumed' AND consumed_at_utc IS NOT NULL))
);

CREATE TABLE calibration_evaluation_attempts (
    attempt_id TEXT PRIMARY KEY,
    protocol_id TEXT NOT NULL UNIQUE REFERENCES calibration_protocols(protocol_id),
    authorization_ref TEXT NOT NULL UNIQUE REFERENCES calibration_evaluation_authorizations(authorization_ref),
    fit_prediction_sha256 TEXT NOT NULL CHECK (
        length(fit_prediction_sha256) = 64 AND fit_prediction_sha256 NOT GLOB '*[^0-9a-f]*'),
    eval_prediction_sha256 TEXT NOT NULL CHECK (
        length(eval_prediction_sha256) = 64 AND eval_prediction_sha256 NOT GLOB '*[^0-9a-f]*'),
    state TEXT NOT NULL CHECK (state IN ('started', 'completed', 'failed')),
    started_at_utc TEXT NOT NULL CHECK (substr(started_at_utc, -1) = 'Z'),
    finished_at_utc TEXT CHECK (finished_at_utc IS NULL OR substr(finished_at_utc, -1) = 'Z')
);

CREATE TRIGGER calibration_protocols_no_update
BEFORE UPDATE ON calibration_protocols
BEGIN
    SELECT RAISE(ABORT, 'calibration protocol is immutable');
END;
CREATE TRIGGER calibration_protocols_no_delete
BEFORE DELETE ON calibration_protocols
BEGIN
    SELECT RAISE(ABORT, 'calibration protocol is immutable');
END;
CREATE TRIGGER calibration_attempts_no_update
BEFORE UPDATE OF protocol_id,authorization_ref,fit_prediction_sha256,eval_prediction_sha256,started_at_utc
ON calibration_evaluation_attempts
BEGIN
    SELECT RAISE(ABORT, 'calibration evaluation attempt snapshot is immutable');
END;
CREATE TRIGGER calibration_attempts_no_delete
BEFORE DELETE ON calibration_evaluation_attempts
BEGIN
    SELECT RAISE(ABORT, 'calibration evaluation attempt is immutable');
END;
CREATE TRIGGER calibration_authorization_transition_only
BEFORE UPDATE ON calibration_evaluation_authorizations
WHEN NOT (
    OLD.status = 'authorized' AND NEW.status = 'consumed'
    AND NEW.authorization_ref = OLD.authorization_ref
    AND NEW.protocol_id = OLD.protocol_id
    AND NEW.authorization_sha256 = OLD.authorization_sha256
    AND NEW.authorized_at_utc = OLD.authorized_at_utc
    AND NEW.consumed_at_utc IS NOT NULL
)
BEGIN
    SELECT RAISE(ABORT, 'evaluation authorization is immutable except for one-time consumption');
END;
CREATE TRIGGER calibration_authorizations_no_delete
BEFORE DELETE ON calibration_evaluation_authorizations
BEGIN
    SELECT RAISE(ABORT, 'evaluation authorization is immutable');
END;
