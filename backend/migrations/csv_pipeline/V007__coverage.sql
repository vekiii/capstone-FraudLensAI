CREATE TABLE coverage_upload_metadata (
    job_id TEXT PRIMARY KEY REFERENCES jobs(id),
    filename TEXT CHECK(filename IS NULL OR length(filename) BETWEEN 1 AND 180),
    user_id TEXT CHECK(user_id IS NULL OR length(user_id) BETWEEN 1 AND 80),
    actor_kind TEXT NOT NULL CHECK(actor_kind IN ('unknown','human','system'))
);
CREATE TABLE coverage_associations (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL,
    entity TEXT NOT NULL CHECK(length(entity) BETWEEN 1 AND 80),
    source TEXT NOT NULL CHECK(length(source) BETWEEN 1 AND 80),
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    linked_at TEXT NOT NULL,
    CHECK(period_start < period_end),
    UNIQUE(document_id,entity,source,period_start,period_end)
);
CREATE INDEX coverage_associations_scope ON coverage_associations(entity,source,period_start,period_end,document_id);
CREATE INDEX coverage_associations_document ON coverage_associations(document_id);
CREATE TABLE coverage_expectations (
    id TEXT PRIMARY KEY,
    entity TEXT NOT NULL,
    label TEXT NOT NULL,
    frequency TEXT NOT NULL CHECK(frequency IN ('monthly','quarterly','yearly')),
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    required_sources TEXT NOT NULL,
    operations TEXT NOT NULL,
    created_at TEXT NOT NULL,
    CHECK(period_start < period_end),
    UNIQUE(entity,period_start,period_end)
);
CREATE INDEX coverage_expectations_scope ON coverage_expectations(entity,period_start,period_end);
CREATE TABLE coverage_audit_events (
    id INTEGER PRIMARY KEY,
    document_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    previous_status TEXT,
    new_status TEXT,
    user_id TEXT,
    actor_kind TEXT NOT NULL,
    reason TEXT,
    entity TEXT,
    source TEXT,
    period_start TEXT,
    period_end TEXT
);
CREATE INDEX coverage_audit_document ON coverage_audit_events(document_id,id);
CREATE TRIGGER coverage_upload_event AFTER INSERT ON jobs WHEN NEW.kind='quality'
BEGIN
    INSERT INTO coverage_audit_events(document_id,event_type,occurred_at,new_status,actor_kind)
    VALUES('csv:' || NEW.id,'upload_received',NEW.created_at_utc,NEW.status,'unknown');
END;
CREATE TRIGGER coverage_processing_event AFTER UPDATE OF status ON jobs
WHEN NEW.kind='quality' AND NEW.status<>OLD.status
BEGIN
    INSERT INTO coverage_audit_events(document_id,event_type,occurred_at,previous_status,new_status,actor_kind,reason)
    VALUES('csv:' || NEW.id,'processing_status',NEW.updated_at_utc,OLD.status,NEW.status,'system',NEW.reason);
END;
CREATE TRIGGER coverage_audit_no_update BEFORE UPDATE ON coverage_audit_events
BEGIN SELECT RAISE(ABORT,'immutable coverage audit'); END;
CREATE TRIGGER coverage_audit_no_delete BEFORE DELETE ON coverage_audit_events
BEGIN SELECT RAISE(ABORT,'immutable coverage audit'); END;
CREATE TRIGGER coverage_metadata_no_update BEFORE UPDATE ON coverage_upload_metadata
BEGIN SELECT RAISE(ABORT,'immutable upload metadata'); END;
CREATE TRIGGER coverage_metadata_no_delete BEFORE DELETE ON coverage_upload_metadata
BEGIN SELECT RAISE(ABORT,'immutable upload metadata'); END;
CREATE TRIGGER coverage_associations_no_update BEFORE UPDATE ON coverage_associations
BEGIN SELECT RAISE(ABORT,'immutable coverage association'); END;
CREATE TRIGGER coverage_associations_no_delete BEFORE DELETE ON coverage_associations
BEGIN SELECT RAISE(ABORT,'immutable coverage association'); END;
