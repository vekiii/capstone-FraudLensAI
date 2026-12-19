CREATE TABLE ingestion_collections (
    collection_id TEXT PRIMARY KEY,
    active_generation_no INTEGER,
    created_at_utc TEXT NOT NULL CHECK (substr(created_at_utc, -1) = 'Z'),
    FOREIGN KEY (collection_id, active_generation_no)
        REFERENCES collection_generations(collection_id, generation_no)
        DEFERRABLE INITIALLY DEFERRED
);

CREATE TABLE collection_generations (
    collection_id TEXT NOT NULL REFERENCES ingestion_collections(collection_id),
    generation_no INTEGER NOT NULL CHECK (generation_no >= 1),
    status TEXT NOT NULL CHECK (status IN ('active', 'building', 'retired', 'failed')),
    policy_digest TEXT NOT NULL
        CHECK (length(policy_digest) = 64 AND policy_digest NOT GLOB '*[^0-9a-f]*'),
    last_committed_sequence INTEGER NOT NULL DEFAULT 0 CHECK (last_committed_sequence >= 0),
    result_digest TEXT
        CHECK (result_digest IS NULL OR
            (length(result_digest) = 64 AND result_digest NOT GLOB '*[^0-9a-f]*')),
    rebuild_of_generation_no INTEGER,
    created_at_utc TEXT NOT NULL CHECK (substr(created_at_utc, -1) = 'Z'),
    completed_at_utc TEXT CHECK (completed_at_utc IS NULL OR substr(completed_at_utc, -1) = 'Z'),
    PRIMARY KEY (collection_id, generation_no),
    FOREIGN KEY (collection_id, rebuild_of_generation_no)
        REFERENCES collection_generations(collection_id, generation_no)
);

CREATE TABLE ingestion_runs (
    run_id TEXT PRIMARY KEY,
    collection_id TEXT NOT NULL,
    generation_no INTEGER NOT NULL,
    mode TEXT NOT NULL CHECK (mode IN ('append', 'rebuild', 'verify_replay')),
    idempotency_key TEXT NOT NULL CHECK (length(idempotency_key) BETWEEN 1 AND 128),
    request_digest TEXT NOT NULL
        CHECK (length(request_digest) = 64 AND request_digest NOT GLOB '*[^0-9a-f]*'),
    manifest_digest TEXT NOT NULL
        CHECK (length(manifest_digest) = 64 AND manifest_digest NOT GLOB '*[^0-9a-f]*'),
    manifest_json TEXT NOT NULL CHECK (json_valid(manifest_json)),
    replay_of_run_id TEXT REFERENCES ingestion_runs(run_id),
    status TEXT NOT NULL CHECK (status IN (
        'queued', 'running', 'failed_retryable', 'blocked', 'succeeded',
        'succeeded_with_conflicts', 'failed_terminal', 'cancelled'
    )),
    safe_error_code TEXT CHECK (safe_error_code IS NULL OR length(safe_error_code) <= 64),
    created_at_utc TEXT NOT NULL CHECK (substr(created_at_utc, -1) = 'Z'),
    updated_at_utc TEXT NOT NULL CHECK (substr(updated_at_utc, -1) = 'Z'),
    completed_at_utc TEXT CHECK (completed_at_utc IS NULL OR substr(completed_at_utc, -1) = 'Z'),
    FOREIGN KEY (collection_id, generation_no)
        REFERENCES collection_generations(collection_id, generation_no),
    UNIQUE (collection_id, idempotency_key),
    UNIQUE (run_id, collection_id, generation_no)
);

CREATE UNIQUE INDEX collection_generations_one_active
    ON collection_generations(collection_id) WHERE status='active';

CREATE UNIQUE INDEX ingestion_runs_one_mutation_per_collection
    ON ingestion_runs(collection_id)
    WHERE status IN ('queued', 'running', 'failed_retryable', 'blocked');
CREATE INDEX ingestion_runs_collection_generation_status
    ON ingestion_runs(collection_id, generation_no, status, created_at_utc);

CREATE TABLE run_sources (
    run_id TEXT NOT NULL,
    ordinal INTEGER NOT NULL CHECK (ordinal >= 1),
    collection_id TEXT NOT NULL,
    generation_no INTEGER NOT NULL,
    generation_sequence INTEGER NOT NULL CHECK (generation_sequence >= 1),
    source_identity TEXT NOT NULL CHECK (length(source_identity) BETWEEN 1 AND 128),
    source_sha256 TEXT NOT NULL REFERENCES source_blobs(digest),
    quality_job_id TEXT REFERENCES jobs(id),
    status TEXT NOT NULL CHECK (status IN ('pending', 'queued', 'running', 'committed', 'blocked')),
    source_disposition TEXT CHECK (source_disposition IS NULL OR source_disposition IN (
        'processed', 'duplicate_source'
    )),
    safe_error_code TEXT CHECK (safe_error_code IS NULL OR length(safe_error_code) <= 64),
    committed_at_utc TEXT CHECK (committed_at_utc IS NULL OR substr(committed_at_utc, -1) = 'Z'),
    PRIMARY KEY (run_id, ordinal),
    UNIQUE (collection_id, generation_no, generation_sequence),
    UNIQUE (run_id, ordinal, collection_id, generation_no),
    FOREIGN KEY (run_id, collection_id, generation_no)
        REFERENCES ingestion_runs(run_id, collection_id, generation_no)
);
CREATE INDEX run_sources_run_status_order ON run_sources(run_id, status, ordinal);
CREATE INDEX run_sources_quality_job ON run_sources(quality_job_id);
CREATE INDEX run_sources_source_bytes ON run_sources(collection_id, generation_no, source_sha256);
CREATE INDEX run_sources_source_identity ON run_sources(collection_id, generation_no, source_identity);

CREATE TABLE event_registry (
    collection_id TEXT NOT NULL,
    generation_no INTEGER NOT NULL,
    event_id TEXT NOT NULL CHECK (length(event_id) BETWEEN 1 AND 64),
    canonical_fingerprint TEXT NOT NULL
        CHECK (length(canonical_fingerprint) = 64 AND canonical_fingerprint NOT GLOB '*[^0-9a-f]*'),
    first_run_id TEXT NOT NULL,
    first_source_ordinal INTEGER NOT NULL,
    first_record_number INTEGER NOT NULL CHECK (first_record_number >= 1),
    created_at_utc TEXT NOT NULL CHECK (substr(created_at_utc, -1) = 'Z'),
    PRIMARY KEY (collection_id, generation_no, event_id),
    FOREIGN KEY (collection_id, generation_no)
        REFERENCES collection_generations(collection_id, generation_no),
    FOREIGN KEY (first_run_id, first_source_ordinal, collection_id, generation_no)
        REFERENCES run_sources(run_id, ordinal, collection_id, generation_no)
);
CREATE INDEX event_registry_first_seen
    ON event_registry(collection_id, generation_no, first_run_id, first_source_ordinal, first_record_number);

CREATE TRIGGER event_registry_no_update BEFORE UPDATE ON event_registry
BEGIN SELECT RAISE(ABORT, 'event registry rows are immutable'); END;
CREATE TRIGGER event_registry_no_delete BEFORE DELETE ON event_registry
BEGIN SELECT RAISE(ABORT, 'event registry rows are immutable'); END;

CREATE TABLE incremental_record_outcomes (
    run_id TEXT NOT NULL,
    source_ordinal INTEGER NOT NULL,
    collection_id TEXT NOT NULL,
    generation_no INTEGER NOT NULL,
    dataset_id TEXT NOT NULL,
    record_number INTEGER NOT NULL CHECK (record_number >= 1),
    disposition TEXT NOT NULL CHECK (disposition IN (
        'new', 'duplicate_prior', 'conflict_prior', 'duplicate_within_file', 'quality_rejected'
    )),
    event_id TEXT,
    canonical_fingerprint TEXT
        CHECK (canonical_fingerprint IS NULL OR
            (length(canonical_fingerprint) = 64 AND canonical_fingerprint NOT GLOB '*[^0-9a-f]*')),
    matched_first_run_id TEXT,
    matched_first_source_ordinal INTEGER,
    matched_first_record_number INTEGER,
    PRIMARY KEY (run_id, source_ordinal, record_number),
    FOREIGN KEY (run_id, source_ordinal, collection_id, generation_no)
        REFERENCES run_sources(run_id, ordinal, collection_id, generation_no),
    FOREIGN KEY (dataset_id, record_number) REFERENCES row_outcomes(dataset_id, record_number),
    FOREIGN KEY (matched_first_run_id, matched_first_source_ordinal, collection_id, generation_no)
        REFERENCES run_sources(run_id, ordinal, collection_id, generation_no),
    CHECK ((matched_first_run_id IS NULL) = (matched_first_source_ordinal IS NULL)),
    CHECK ((matched_first_run_id IS NULL) = (matched_first_record_number IS NULL)),
    CHECK (disposition <> 'new' OR (event_id IS NOT NULL AND canonical_fingerprint IS NOT NULL)),
    CHECK (disposition NOT IN ('duplicate_prior', 'conflict_prior') OR
        (event_id IS NOT NULL AND canonical_fingerprint IS NOT NULL AND matched_first_run_id IS NOT NULL))
);
CREATE INDEX incremental_record_outcomes_run_disposition
    ON incremental_record_outcomes(run_id, disposition, source_ordinal, record_number);
CREATE INDEX incremental_record_outcomes_event ON incremental_record_outcomes(event_id);
