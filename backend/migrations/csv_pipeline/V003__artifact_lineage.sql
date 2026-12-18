-- V003 is already used by the shipped model/prediction schema. This additive
-- migration is ordered after V003__model_registry_predictions.sql by the
-- scoped runner and remains separately recorded for databases already using it.
ALTER TABLE registered_models
    ADD COLUMN artifact_kind TEXT NOT NULL DEFAULT 'base_detector'
    CHECK (artifact_kind IN ('base_detector', 'calibrator'));
ALTER TABLE registered_models
    ADD COLUMN parent_model_id TEXT REFERENCES registered_models(model_id);
CREATE UNIQUE INDEX one_csv_base_detector
    ON registered_models(artifact_kind) WHERE artifact_kind = 'base_detector';

ALTER TABLE prediction_runs ADD COLUMN semantic_digest TEXT CHECK (
    semantic_digest IS NULL OR
    (length(semantic_digest) = 64 AND semantic_digest NOT GLOB '*[^0-9a-f]*'));
ALTER TABLE prediction_runs ADD COLUMN semantic_json TEXT;

CREATE TABLE artifact_versions (
    artifact_id TEXT PRIMARY KEY CHECK (length(artifact_id) BETWEEN 1 AND 128),
    artifact_kind TEXT NOT NULL CHECK (artifact_kind IN ('base_detector', 'calibrator')),
    artifact_sha256 TEXT NOT NULL UNIQUE CHECK (
        length(artifact_sha256) = 64 AND artifact_sha256 NOT GLOB '*[^0-9a-f]*'),
    manifest_sha256 TEXT NOT NULL CHECK (
        length(manifest_sha256) = 64 AND manifest_sha256 NOT GLOB '*[^0-9a-f]*'),
    blob_digest TEXT NOT NULL CHECK (
        length(blob_digest) = 64 AND blob_digest NOT GLOB '*[^0-9a-f]*'),
    manifest_blob_digest TEXT NOT NULL CHECK (
        length(manifest_blob_digest) = 64 AND manifest_blob_digest NOT GLOB '*[^0-9a-f]*'),
    parent_artifact_id TEXT REFERENCES artifact_versions(artifact_id),
    metadata_json TEXT NOT NULL,
    created_at_utc TEXT NOT NULL CHECK (substr(created_at_utc, -1) = 'Z'),
    CHECK ((artifact_kind = 'base_detector' AND parent_artifact_id IS NULL)
        OR (artifact_kind = 'calibrator' AND parent_artifact_id IS NOT NULL))
);
CREATE UNIQUE INDEX one_registered_base_artifact
    ON artifact_versions(artifact_kind) WHERE artifact_kind = 'base_detector';
CREATE INDEX artifact_versions_parent ON artifact_versions(parent_artifact_id, created_at_utc);
INSERT INTO artifact_versions (
    artifact_id, artifact_kind, artifact_sha256, manifest_sha256, blob_digest,
    manifest_blob_digest, parent_artifact_id, metadata_json, created_at_utc
)
SELECT model_id, artifact_kind, model_sha256, manifest_sha256, model_blob_digest,
       manifest_blob_digest, parent_model_id,
       json_object('feature_version', feature_version, 'feature_order', feature_order_json,
                   'source_sha256', source_sha256, 'protocol_sha256', protocol_sha256,
                   'code_digest', code_digest, 'environment_digest', environment_digest,
                   'threshold', threshold, 'runtime_json', runtime_json),
       created_at_utc
FROM registered_models;

CREATE TABLE activation_history (
    revision INTEGER PRIMARY KEY CHECK (revision >= 1),
    prior_release_id TEXT REFERENCES model_releases(release_id),
    active_release_id TEXT NOT NULL REFERENCES model_releases(release_id),
    operation TEXT NOT NULL CHECK (operation IN ('activate', 'rollback')),
    created_at_utc TEXT NOT NULL CHECK (substr(created_at_utc, -1) = 'Z')
);
INSERT INTO activation_history (revision, prior_release_id, active_release_id, operation, created_at_utc)
SELECT revision, NULL, release_id, 'activate', updated_at_utc
FROM active_csv_release WHERE singleton = 1;

CREATE TRIGGER artifact_versions_no_update
BEFORE UPDATE ON artifact_versions
BEGIN
    SELECT RAISE(ABORT, 'artifact version is immutable');
END;
CREATE TRIGGER artifact_versions_no_delete
BEFORE DELETE ON artifact_versions
BEGIN
    SELECT RAISE(ABORT, 'artifact version is immutable');
END;
CREATE TRIGGER activation_history_no_update
BEFORE UPDATE ON activation_history
BEGIN
    SELECT RAISE(ABORT, 'activation history is immutable');
END;
CREATE TRIGGER activation_history_no_delete
BEFORE DELETE ON activation_history
BEGIN
    SELECT RAISE(ABORT, 'activation history is immutable');
END;
CREATE TRIGGER prediction_semantic_no_update
BEFORE UPDATE OF semantic_digest, semantic_json ON prediction_runs
WHEN OLD.semantic_digest IS NOT NULL
BEGIN
    SELECT RAISE(ABORT, 'prediction semantic snapshot is immutable');
END;
