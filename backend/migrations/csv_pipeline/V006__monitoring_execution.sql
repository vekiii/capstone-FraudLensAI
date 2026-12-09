CREATE TABLE monitoring_requests (
    id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL UNIQUE REFERENCES jobs(id),
    preparation_id TEXT NOT NULL REFERENCES preparation_runs(id),
    prediction_run_id TEXT REFERENCES prediction_runs(id),
    reference_id TEXT,
    reference_digest TEXT CHECK (reference_digest IS NULL OR
        (length(reference_digest)=64 AND reference_digest NOT GLOB '*[^0-9a-f]*')),
    target_digest TEXT NOT NULL CHECK (length(target_digest)=64 AND target_digest NOT GLOB '*[^0-9a-f]*'),
    request_fingerprint TEXT NOT NULL CHECK (length(request_fingerprint)=64 AND request_fingerprint NOT GLOB '*[^0-9a-f]*')
);
CREATE TRIGGER monitoring_requests_no_update BEFORE UPDATE ON monitoring_requests
BEGIN SELECT RAISE(ABORT,'monitoring request is immutable'); END;
CREATE TRIGGER monitoring_requests_no_delete BEFORE DELETE ON monitoring_requests
BEGIN SELECT RAISE(ABORT,'monitoring request is immutable'); END;

-- New attempts only: historical stage duration is unavailable, never inferred
-- from upload creation time or heartbeat update timestamps.
CREATE TABLE stage_attempts (
    job_id TEXT NOT NULL REFERENCES jobs(id),
    attempt INTEGER NOT NULL CHECK (attempt BETWEEN 1 AND 3),
    stage TEXT NOT NULL CHECK (stage IN ('quality','preparation','prediction','monitoring')),
    started_at_utc TEXT NOT NULL,
    finished_at_utc TEXT,
    outcome TEXT CHECK (outcome IN ('succeeded','failed','blocked','expired')),
    reason TEXT,
    PRIMARY KEY(job_id,attempt)
);
CREATE TRIGGER stage_attempt_started AFTER UPDATE OF status ON jobs
WHEN NEW.status='running' AND OLD.status<>'running'
BEGIN
    INSERT INTO stage_attempts(job_id,attempt,stage,started_at_utc)
    VALUES(NEW.id,NEW.attempt,NEW.stage,NEW.updated_at_utc);
END;
CREATE TRIGGER stage_attempt_finished AFTER UPDATE OF status ON jobs
WHEN OLD.status='running' AND NEW.status<>'running'
BEGIN
    UPDATE stage_attempts SET finished_at_utc=NEW.updated_at_utc,
        outcome=CASE WHEN NEW.status='queued' THEN 'expired' ELSE NEW.status END,
        reason=CASE WHEN NEW.status='queued' THEN 'LEASE_EXPIRED' ELSE NEW.reason END
    WHERE job_id=NEW.id AND attempt=OLD.attempt AND finished_at_utc IS NULL;
END;
CREATE INDEX stage_attempts_stage_outcome ON stage_attempts(stage,outcome);
