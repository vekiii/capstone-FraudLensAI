CREATE TABLE registered_models (
    model_id TEXT PRIMARY KEY,
    model_sha256 TEXT NOT NULL UNIQUE
        CHECK (length(model_sha256) = 64 AND model_sha256 NOT GLOB '*[^0-9a-f]*'),
    manifest_sha256 TEXT NOT NULL UNIQUE
        CHECK (length(manifest_sha256) = 64 AND manifest_sha256 NOT GLOB '*[^0-9a-f]*'),
    model_blob_digest TEXT NOT NULL
        CHECK (length(model_blob_digest) = 64 AND model_blob_digest NOT GLOB '*[^0-9a-f]*'),
    manifest_blob_digest TEXT NOT NULL
        CHECK (length(manifest_blob_digest) = 64 AND manifest_blob_digest NOT GLOB '*[^0-9a-f]*'),
    artifact_key TEXT NOT NULL UNIQUE
        CHECK (length(artifact_key) = 64 AND artifact_key NOT GLOB '*[^0-9a-f]*'),
    source_sha256 TEXT NOT NULL
        CHECK (length(source_sha256) = 64 AND source_sha256 NOT GLOB '*[^0-9a-f]*'),
    protocol_sha256 TEXT NOT NULL
        CHECK (length(protocol_sha256) = 64 AND protocol_sha256 NOT GLOB '*[^0-9a-f]*'),
    feature_version TEXT NOT NULL,
    feature_order_json TEXT NOT NULL,
    code_digest TEXT NOT NULL CHECK (length(code_digest)=64 AND code_digest NOT GLOB '*[^0-9a-f]*'),
    environment_digest TEXT NOT NULL CHECK (length(environment_digest)=64 AND environment_digest NOT GLOB '*[^0-9a-f]*'),
    threshold REAL NOT NULL CHECK (threshold = 0.2489517623052024),
    runtime_json TEXT NOT NULL,
    created_at_utc TEXT NOT NULL CHECK (substr(created_at_utc, -1) = 'Z')
);

CREATE TABLE model_releases (
    release_id TEXT PRIMARY KEY CHECK (length(release_id) BETWEEN 1 AND 128),
    model_id TEXT NOT NULL REFERENCES registered_models(model_id),
    status TEXT NOT NULL CHECK (status IN ('verified')),
    created_at_utc TEXT NOT NULL CHECK (substr(created_at_utc, -1) = 'Z')
);

CREATE TABLE active_csv_release (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    release_id TEXT NOT NULL REFERENCES model_releases(release_id),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    updated_at_utc TEXT NOT NULL CHECK (substr(updated_at_utc, -1) = 'Z')
);

CREATE TRIGGER registered_models_no_update
BEFORE UPDATE ON registered_models
BEGIN
    SELECT RAISE(ABORT, 'registered model is immutable');
END;

CREATE TRIGGER registered_models_no_delete
BEFORE DELETE ON registered_models
BEGIN
    SELECT RAISE(ABORT, 'registered model is immutable');
END;

CREATE TRIGGER model_releases_no_update
BEFORE UPDATE ON model_releases
BEGIN
    SELECT RAISE(ABORT, 'model release is immutable');
END;

CREATE TRIGGER model_releases_no_delete
BEFORE DELETE ON model_releases
BEGIN
    SELECT RAISE(ABORT, 'model release is immutable');
END;

CREATE TABLE prediction_runs (
    id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL UNIQUE REFERENCES jobs(id),
    preparation_id TEXT NOT NULL REFERENCES preparation_runs(id),
    release_id TEXT NOT NULL REFERENCES model_releases(release_id),
    model_id TEXT NOT NULL REFERENCES registered_models(model_id),
    model_sha256 TEXT NOT NULL CHECK (
        length(model_sha256) = 64 AND model_sha256 NOT GLOB '*[^0-9a-f]*'),
    manifest_sha256 TEXT NOT NULL CHECK (
        length(manifest_sha256) = 64 AND manifest_sha256 NOT GLOB '*[^0-9a-f]*'),
    feature_digest TEXT NOT NULL CHECK (
        length(feature_digest) = 64 AND feature_digest NOT GLOB '*[^0-9a-f]*'),
    request_fingerprint TEXT NOT NULL CHECK (
        length(request_fingerprint) = 64 AND request_fingerprint NOT GLOB '*[^0-9a-f]*'),
    idempotency_key TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'succeeded', 'failed', 'blocked')),
    prediction_count INTEGER NOT NULL DEFAULT 0 CHECK (prediction_count >= 0),
    predictions_blob_digest TEXT CHECK (predictions_blob_digest IS NULL OR
        (length(predictions_blob_digest) = 64 AND predictions_blob_digest NOT GLOB '*[^0-9a-f]*')),
    reason TEXT,
    created_at_utc TEXT NOT NULL CHECK (substr(created_at_utc, -1) = 'Z'),
    updated_at_utc TEXT NOT NULL CHECK (substr(updated_at_utc, -1) = 'Z'),
    UNIQUE (preparation_id, idempotency_key),
    CHECK (status <> 'succeeded' OR predictions_blob_digest IS NOT NULL)
);

CREATE TABLE predictions (
    prediction_id TEXT NOT NULL UNIQUE,
    prediction_run_id TEXT NOT NULL REFERENCES prediction_runs(id),
    event_id TEXT NOT NULL,
    record_number INTEGER NOT NULL CHECK (record_number >= 1),
    occurred_at_utc TEXT NOT NULL CHECK (substr(occurred_at_utc, -1) = 'Z'),
    transaction_id TEXT NOT NULL,
    raw_score REAL NOT NULL CHECK (raw_score >= 0 AND raw_score <= 1),
    calibrated_score REAL CHECK (calibrated_score IS NULL OR
        (calibrated_score >= 0 AND calibrated_score <= 1)),
    calibration_status TEXT NOT NULL CHECK (calibration_status IN ('unavailable', 'active')),
    raw_threshold REAL NOT NULL CHECK (raw_threshold = 0.2489517623052024),
    review_status TEXT NOT NULL CHECK (review_status IN ('below_threshold', 'review_recommended')),
    PRIMARY KEY (prediction_run_id, event_id),
    UNIQUE (prediction_run_id, record_number),
    CHECK ((calibration_status = 'unavailable' AND calibrated_score IS NULL)
        OR (calibration_status = 'active' AND calibrated_score IS NOT NULL)),
    CHECK ((raw_score >= raw_threshold AND review_status = 'review_recommended')
        OR (raw_score < raw_threshold AND review_status = 'below_threshold'))
);

CREATE INDEX prediction_runs_preparation ON prediction_runs(preparation_id, created_at_utc, id);
CREATE INDEX predictions_page ON predictions(prediction_run_id, occurred_at_utc, record_number);

CREATE TRIGGER predictions_insert_running_only
BEFORE INSERT ON predictions
WHEN (SELECT status FROM prediction_runs WHERE id=NEW.prediction_run_id) <> 'running'
BEGIN
    SELECT RAISE(ABORT, 'predictions can only be published by a running execution');
END;

CREATE TRIGGER predictions_no_update
BEFORE UPDATE ON predictions
BEGIN
    SELECT RAISE(ABORT, 'predictions are immutable');
END;

CREATE TRIGGER predictions_no_delete
BEFORE DELETE ON predictions
BEGIN
    SELECT RAISE(ABORT, 'predictions are immutable');
END;

CREATE TRIGGER prediction_snapshot_no_update
BEFORE UPDATE OF id,job_id,preparation_id,release_id,model_id,model_sha256,manifest_sha256,
                 feature_digest,request_fingerprint,idempotency_key ON prediction_runs
BEGIN
    SELECT RAISE(ABORT, 'prediction run snapshot is immutable');
END;
