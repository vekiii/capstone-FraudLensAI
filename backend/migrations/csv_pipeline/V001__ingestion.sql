CREATE TABLE source_blobs (
    digest TEXT PRIMARY KEY
        CHECK (length(digest) = 64 AND digest NOT GLOB '*[^0-9a-f]*'),
    size_bytes INTEGER NOT NULL CHECK (size_bytes BETWEEN 0 AND 10485760),
    relative_path TEXT NOT NULL UNIQUE,
    created_at_utc TEXT NOT NULL CHECK (substr(created_at_utc, -1) = 'Z')
);

CREATE TABLE datasets (
    id TEXT PRIMARY KEY,
    source_digest TEXT NOT NULL REFERENCES source_blobs(digest),
    schema_version TEXT NOT NULL,
    cleaning_version TEXT NOT NULL,
    config_digest TEXT NOT NULL
        CHECK (length(config_digest) = 64 AND config_digest NOT GLOB '*[^0-9a-f]*'),
    canonical_digest TEXT NOT NULL
        CHECK (length(canonical_digest) = 64 AND canonical_digest NOT GLOB '*[^0-9a-f]*'),
    quality_digest TEXT NOT NULL
        CHECK (length(quality_digest) = 64 AND quality_digest NOT GLOB '*[^0-9a-f]*'),
    source_count INTEGER NOT NULL CHECK (source_count >= 0),
    accepted_count INTEGER NOT NULL CHECK (accepted_count >= 0),
    rejected_count INTEGER NOT NULL CHECK (rejected_count >= 0),
    duplicate_count INTEGER NOT NULL CHECK (duplicate_count >= 0),
    empty INTEGER NOT NULL CHECK (empty IN (0, 1)),
    created_at_utc TEXT NOT NULL CHECK (substr(created_at_utc, -1) = 'Z'),
    CHECK (source_count = accepted_count + rejected_count + duplicate_count),
    CHECK (empty = (source_count = 0))
);

CREATE TABLE jobs (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('quality', 'preparation', 'prediction', 'monitoring')),
    request_fingerprint TEXT NOT NULL
        CHECK (length(request_fingerprint) = 64 AND request_fingerprint NOT GLOB '*[^0-9a-f]*'),
    idempotency_key TEXT NOT NULL CHECK (length(idempotency_key) BETWEEN 1 AND 128),
    source_digest TEXT NOT NULL REFERENCES source_blobs(digest),
    status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'succeeded', 'blocked', 'failed')),
    stage TEXT NOT NULL CHECK (stage IN ('quality', 'preparation', 'prediction', 'monitoring')),
    attempt INTEGER NOT NULL DEFAULT 0 CHECK (attempt >= 0 AND attempt <= 3),
    lease_generation INTEGER NOT NULL DEFAULT 0 CHECK (lease_generation >= 0),
    reason TEXT,
    dataset_id TEXT REFERENCES datasets(id),
    created_at_utc TEXT NOT NULL CHECK (substr(created_at_utc, -1) = 'Z'),
    updated_at_utc TEXT NOT NULL CHECK (substr(updated_at_utc, -1) = 'Z'),
    UNIQUE (kind, idempotency_key)
);

CREATE TABLE execution_lease (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    job_id TEXT NOT NULL UNIQUE REFERENCES jobs(id),
    generation INTEGER NOT NULL CHECK (generation >= 1),
    lease_until_utc TEXT NOT NULL CHECK (substr(lease_until_utc, -1) = 'Z')
);

CREATE TABLE row_outcomes (
    dataset_id TEXT NOT NULL REFERENCES datasets(id),
    record_number INTEGER NOT NULL CHECK (record_number >= 1),
    event_id TEXT,
    outcome TEXT NOT NULL CHECK (outcome IN ('accepted', 'rejected', 'duplicate')),
    primary_reason TEXT CHECK (primary_reason IS NULL OR primary_reason IN (
        'COLUMN_COUNT', 'INVALID_EVENT_ID', 'INVALID_TIMESTAMP', 'INVALID_SENDER_BANK',
        'INVALID_SENDER_ACCOUNT', 'INVALID_RECEIVER_BANK', 'INVALID_RECEIVER_ACCOUNT',
        'INVALID_AMOUNT_RECEIVED', 'INVALID_RECEIVING_CURRENCY', 'INVALID_AMOUNT_PAID',
        'INVALID_PAYMENT_CURRENCY', 'INVALID_PAYMENT_FORMAT', 'RESERVED_CATEGORY',
        'DUPLICATE_IDENTICAL', 'EVENT_ID_CONFLICT'
    )),
    warnings_json TEXT NOT NULL DEFAULT '[]',
    CHECK (
        (outcome = 'accepted' AND primary_reason IS NULL)
        OR (outcome = 'duplicate' AND primary_reason = 'DUPLICATE_IDENTICAL')
        OR (outcome = 'rejected' AND primary_reason IS NOT NULL AND primary_reason <> 'DUPLICATE_IDENTICAL')
    ),
    PRIMARY KEY (dataset_id, record_number)
);

CREATE INDEX jobs_status_created ON jobs(status, created_at_utc, id);
CREATE INDEX row_outcomes_dataset_outcome_record
    ON row_outcomes(dataset_id, outcome, record_number);
