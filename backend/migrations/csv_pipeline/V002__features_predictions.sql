CREATE TABLE preparation_runs (
    id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL REFERENCES datasets(id),
    coverage_start_utc TEXT NOT NULL CHECK (substr(coverage_start_utc, -1) = 'Z'),
    coverage_end_utc TEXT NOT NULL CHECK (substr(coverage_end_utc, -1) = 'Z'),
    continuous INTEGER NOT NULL CHECK (continuous IN (0, 1)),
    synthetic INTEGER NOT NULL CHECK (synthetic = 1),
    status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'complete', 'incomplete', 'failed')),
    scoring_eligible INTEGER NOT NULL DEFAULT 0 CHECK (scoring_eligible IN (0, 1)),
    accepted_count INTEGER NOT NULL CHECK (accepted_count >= 0),
    rejected_count INTEGER NOT NULL CHECK (rejected_count >= 0),
    duplicate_count INTEGER NOT NULL CHECK (duplicate_count >= 0),
    feature_count INTEGER NOT NULL DEFAULT 0 CHECK (feature_count >= 0),
    warmup_count INTEGER NOT NULL DEFAULT 0 CHECK (warmup_count >= 0),
    scoreable_count INTEGER NOT NULL DEFAULT 0 CHECK (scoreable_count >= 0),
    first_scoreable_at_utc TEXT CHECK (first_scoreable_at_utc IS NULL OR substr(first_scoreable_at_utc, -1) = 'Z'),
    feature_digest TEXT CHECK (feature_digest IS NULL OR
        (length(feature_digest) = 64 AND feature_digest NOT GLOB '*[^0-9a-f]*')),
    config_digest TEXT NOT NULL CHECK (
        length(config_digest) = 64 AND config_digest NOT GLOB '*[^0-9a-f]*'),
    reason TEXT,
    created_at_utc TEXT NOT NULL CHECK (substr(created_at_utc, -1) = 'Z'),
    updated_at_utc TEXT NOT NULL CHECK (substr(updated_at_utc, -1) = 'Z'),
    CHECK (coverage_start_utc <= coverage_end_utc),
    CHECK (feature_count <= accepted_count),
    CHECK (warmup_count <= feature_count),
    CHECK (scoreable_count <= feature_count),
    CHECK (status <> 'complete' OR feature_count = warmup_count + scoreable_count),
    CHECK (status <> 'complete' OR scoring_eligible = 1),
    CHECK (status <> 'incomplete' OR scoring_eligible = 0),
    CHECK (status NOT IN ('complete', 'incomplete') OR feature_digest IS NOT NULL)
);

CREATE TABLE feature_records (
    preparation_id TEXT NOT NULL REFERENCES preparation_runs(id),
    event_id TEXT NOT NULL,
    record_number INTEGER NOT NULL CHECK (record_number >= 1),
    occurred_at_utc TEXT NOT NULL CHECK (substr(occurred_at_utc, -1) = 'Z'),
    feature_version TEXT NOT NULL,
    feature_json TEXT NOT NULL,
    warmup INTEGER NOT NULL CHECK (warmup IN (0, 1)),
    is_scoreable INTEGER NOT NULL CHECK (is_scoreable IN (0, 1)),
    PRIMARY KEY (preparation_id, event_id),
    UNIQUE (preparation_id, record_number),
    CHECK (is_scoreable = 0 OR warmup = 0)
);

CREATE INDEX feature_records_preparation_order
    ON feature_records(preparation_id, occurred_at_utc, record_number);
