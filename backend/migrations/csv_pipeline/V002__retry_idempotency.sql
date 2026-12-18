CREATE TABLE retry_operations (
    idempotency_key TEXT PRIMARY KEY CHECK (length(idempotency_key) BETWEEN 1 AND 128),
    job_id TEXT NOT NULL REFERENCES jobs(id),
    created_at_utc TEXT NOT NULL CHECK (substr(created_at_utc, -1) = 'Z')
);

CREATE INDEX retry_operations_job ON retry_operations(job_id, created_at_utc);
