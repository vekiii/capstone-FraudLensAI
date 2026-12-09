-- Additive calibration snapshots. Existing releases and predictions remain raw-only.
ALTER TABLE model_releases ADD COLUMN calibration_artifact_id TEXT
    REFERENCES artifact_versions(artifact_id);
ALTER TABLE prediction_runs ADD COLUMN calibration_artifact_id TEXT
    REFERENCES artifact_versions(artifact_id);
ALTER TABLE predictions ADD COLUMN calibration_id TEXT;

CREATE TABLE calibration_evaluation_reports (
    evaluation_id TEXT PRIMARY KEY CHECK (length(evaluation_id) BETWEEN 1 AND 128),
    protocol_id TEXT NOT NULL REFERENCES calibration_protocols(protocol_id),
    authorization_ref TEXT NOT NULL UNIQUE
        REFERENCES calibration_evaluation_authorizations(authorization_ref),
    report_sha256 TEXT NOT NULL UNIQUE CHECK (
        length(report_sha256) = 64 AND report_sha256 NOT GLOB '*[^0-9a-f]*'),
    report_json TEXT NOT NULL CHECK (json_valid(report_json)),
    candidate_eligible INTEGER NOT NULL CHECK (candidate_eligible IN (0,1)),
    status TEXT NOT NULL CHECK (status = 'completed'),
    created_at_utc TEXT NOT NULL CHECK (substr(created_at_utc, -1) = 'Z')
);

CREATE TABLE calibration_candidates (
    artifact_id TEXT PRIMARY KEY REFERENCES artifact_versions(artifact_id),
    protocol_id TEXT NOT NULL REFERENCES calibration_protocols(protocol_id),
    fit_report_sha256 TEXT NOT NULL CHECK (
        length(fit_report_sha256) = 64 AND fit_report_sha256 NOT GLOB '*[^0-9a-f]*'),
    created_at_utc TEXT NOT NULL CHECK (substr(created_at_utc, -1) = 'Z')
);

CREATE TRIGGER evaluation_reports_no_update
BEFORE UPDATE ON calibration_evaluation_reports
BEGIN
    SELECT RAISE(ABORT, 'calibration evaluation report is immutable');
END;
CREATE TRIGGER evaluation_reports_no_delete
BEFORE DELETE ON calibration_evaluation_reports
BEGIN
    SELECT RAISE(ABORT, 'calibration evaluation report is immutable');
END;
CREATE TRIGGER calibration_candidates_no_update
BEFORE UPDATE ON calibration_candidates
BEGIN
    SELECT RAISE(ABORT, 'calibration candidate is immutable');
END;
CREATE TRIGGER calibration_candidates_no_delete
BEFORE DELETE ON calibration_candidates
BEGIN
    SELECT RAISE(ABORT, 'calibration candidate is immutable');
END;
CREATE TRIGGER prediction_snapshot_calibration_no_update
BEFORE UPDATE OF calibration_artifact_id ON prediction_runs
WHEN OLD.calibration_artifact_id IS NOT NULL
BEGIN
    SELECT RAISE(ABORT, 'prediction calibration snapshot is immutable');
END;
