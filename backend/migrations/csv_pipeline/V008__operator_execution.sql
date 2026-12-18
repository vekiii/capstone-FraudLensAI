-- Restricted offline plans contain hashes/provenance/exclusions, never labels.
CREATE TABLE operator_execution_plans (
    protocol_id TEXT PRIMARY KEY REFERENCES calibration_protocols(protocol_id),
    plan_digest TEXT NOT NULL CHECK(length(plan_digest)=64),
    plan_json TEXT NOT NULL CHECK(json_valid(plan_json))
);
CREATE TABLE operator_execution_attempts (
    protocol_id TEXT NOT NULL REFERENCES operator_execution_plans(protocol_id),
    phase TEXT NOT NULL CHECK(phase IN ('calibrate','evaluate','performance')),
    authorization_sha256 TEXT NOT NULL CHECK(length(authorization_sha256)=64),
    result_json TEXT CHECK(result_json IS NULL OR json_valid(result_json)),
    PRIMARY KEY(protocol_id,phase)
);
CREATE TRIGGER operator_plans_no_update BEFORE UPDATE ON operator_execution_plans
BEGIN SELECT RAISE(ABORT,'operator plan is immutable'); END;
CREATE TRIGGER operator_plans_no_delete BEFORE DELETE ON operator_execution_plans
BEGIN SELECT RAISE(ABORT,'operator plan is immutable'); END;
CREATE TRIGGER operator_attempt_snapshot_no_update
BEFORE UPDATE OF protocol_id,phase,authorization_sha256 ON operator_execution_attempts
BEGIN SELECT RAISE(ABORT,'operator attempt snapshot is immutable'); END;
CREATE TRIGGER operator_result_once BEFORE UPDATE OF result_json ON operator_execution_attempts
WHEN OLD.result_json IS NOT NULL
BEGIN SELECT RAISE(ABORT,'operator result is immutable'); END;
CREATE TRIGGER operator_attempts_no_delete BEFORE DELETE ON operator_execution_attempts
BEGIN SELECT RAISE(ABORT,'operator attempt is immutable'); END;
