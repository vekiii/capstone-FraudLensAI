-- Scoped additive migration. V005__calibration_releases.sql remains immutable.
CREATE TABLE monitoring_references (
    id TEXT PRIMARY KEY CHECK (length(id) = 36),
    preparation_id TEXT NOT NULL REFERENCES preparation_runs(id),
    prediction_run_id TEXT REFERENCES prediction_runs(id),
    approval_ref TEXT NOT NULL CHECK (length(approval_ref) BETWEEN 1 AND 128),
    profile_digest TEXT NOT NULL CHECK (length(profile_digest)=64 AND profile_digest NOT GLOB '*[^0-9a-f]*'),
    blob_digest TEXT NOT NULL CHECK (length(blob_digest)=64 AND blob_digest NOT GLOB '*[^0-9a-f]*'),
    created_at_utc TEXT NOT NULL CHECK (substr(created_at_utc,-1)='Z')
);
CREATE TABLE monitoring_reports (
    id TEXT PRIMARY KEY CHECK (length(id) = 36),
    reference_id TEXT REFERENCES monitoring_references(id),
    requested_reference_id TEXT CHECK (requested_reference_id IS NULL OR length(requested_reference_id)=36),
    preparation_id TEXT NOT NULL REFERENCES preparation_runs(id),
    prediction_run_id TEXT REFERENCES prediction_runs(id),
    status TEXT NOT NULL CHECK (status IN ('complete','unavailable')),
    reason TEXT CHECK (reason IN ('reference_missing','version_mismatch','insufficient_sample')),
    semantic_digest TEXT NOT NULL CHECK (length(semantic_digest)=64 AND semantic_digest NOT GLOB '*[^0-9a-f]*'),
    blob_digest TEXT NOT NULL CHECK (length(blob_digest)=64 AND blob_digest NOT GLOB '*[^0-9a-f]*'),
    created_at_utc TEXT NOT NULL CHECK (substr(created_at_utc,-1)='Z'),
    CHECK ((status='complete' AND reason IS NULL AND reference_id IS NOT NULL)
        OR (status='unavailable' AND reason IS NOT NULL))
);
CREATE TRIGGER monitoring_reference_clean_source BEFORE INSERT ON monitoring_references
WHEN NOT EXISTS (SELECT 1 FROM preparation_runs WHERE id=NEW.preparation_id
    AND status='complete' AND rejected_count=0 AND scoreable_count>=1000)
BEGIN SELECT RAISE(ABORT,'monitoring reference requires a completed clean sufficient source'); END;
CREATE TRIGGER monitoring_reference_score_source BEFORE INSERT ON monitoring_references
WHEN NEW.prediction_run_id IS NOT NULL AND NOT EXISTS
    (SELECT 1 FROM prediction_runs WHERE id=NEW.prediction_run_id AND status='succeeded'
        AND preparation_id=NEW.preparation_id AND prediction_count>=1000)
BEGIN SELECT RAISE(ABORT,'monitoring reference prediction source is unavailable'); END;
CREATE TRIGGER monitoring_report_score_source BEFORE INSERT ON monitoring_reports
WHEN NEW.prediction_run_id IS NOT NULL AND NOT EXISTS
    (SELECT 1 FROM prediction_runs WHERE id=NEW.prediction_run_id AND status='succeeded'
        AND preparation_id=NEW.preparation_id)
BEGIN SELECT RAISE(ABORT,'monitoring target prediction source is unavailable'); END;
CREATE TRIGGER monitoring_references_no_update BEFORE UPDATE ON monitoring_references
BEGIN SELECT RAISE(ABORT,'monitoring reference is immutable'); END;
CREATE TRIGGER monitoring_references_no_delete BEFORE DELETE ON monitoring_references
BEGIN SELECT RAISE(ABORT,'monitoring reference is immutable'); END;
CREATE TRIGGER monitoring_reports_no_update BEFORE UPDATE ON monitoring_reports
BEGIN SELECT RAISE(ABORT,'monitoring report is immutable'); END;
CREATE TRIGGER monitoring_reports_no_delete BEFORE DELETE ON monitoring_reports
BEGIN SELECT RAISE(ABORT,'monitoring report is immutable'); END;
