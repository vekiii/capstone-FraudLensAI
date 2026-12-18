# Data model and invariants

All new storage is in dedicated pipeline SQLite and immutable local blobs. This document defines the design invariants. Scoped local migrations now exist and were exercised on isolated fixture databases/volumes; see execution evidence, not this design document, for verification scope. Closed schemas reject extra fields; DB foreign keys/unique constraints mirror application validation. Exact transaction fields follow [CSV contract](contracts/csv-and-quality-v1.md); API shapes follow [HTTP contract](contracts/api-v1.md).

## Shared scalar constraints

- **C1**: `id: UUID; digest: lowercase 64-hex SHA-256; timestamp: explicit UTC ISO; enum: closed; counts/attempts: nonnegative integers`.
- **C2**: `source bytes <=10485760; source records <=100000; decoded field UTF-8 bytes <=65536; one active execution lease; queue pending/running <=10`.
- **C3**: `event_id: ASCII [A-Za-z0-9._-]{1,64}; bank/account: nonempty <=128 characters, no controls/surrounding whitespace; currency/format: nonempty <=64 characters; amount: [0-9]{1,13}(\.[0-9]{1,6})?`.
- **C4**: `source_count = accepted_count + rejected_count + duplicate_count; record_number >=1; row page limit 1..500 default100`.
- **C5**: `raw/calibrated scores finite [0,1]; calibrated_score null iff calibration_status=unavailable; warm-up/incomplete rows have no Prediction; raw_threshold=0.2489517623052024`.
- **C6**: `coverage_start_utc <= every accepted timestamp <= coverage_end_utc; scoring requires continuous=true, rejected_count=0, accepted_count>0; warm-up ends first accepted instant+24h`.
- **C7**: `fit/eval each eligible rows >=1000, positive >=20, negative >=20; fit_end < eval_start; target ID sets disjoint from each other and base fitting/selection; finite calibration coefficients a>0,b; epsilon=1e-12`.
- **C8**: `reference and target eligible counts >=1000; histogram counts >=0; Jensen-Shannon distance finite [0,1]; unavailable metrics null with reason`.
- **C9**: `idempotency key 1..128 printable ASCII; singleton lease 60s; heartbeat10s; max attempts3; stage deadline120s; busy timeout5s`.

## Entities and ownership

| Entity | Required fields / relationships | Constraints and publication |
|---|---|---|
| SourceBlob | digest, bytes, relative storage key | C1/C2; raw bytes immutable, no caller path |
| Dataset | id, source_digest FK, schema_version, cleaning_version, config_digest, canonical_digest, quality_digest, counts | C1/C4; no active dataset until complete report/canonical hashes commit; empty dataset cannot prepare |
| RowOutcome | dataset_id FK, record_number, event_id nullable, outcome, primary_reason nullable, warnings | C3/C4; unique(dataset_id,record_number); accepted/rejected/duplicate exclusive; no raw cell echo |
| CanonicalEvent | dataset FK, record_number, event_id, UTC time, exact schema facts, canonical_digest | C3; unique(dataset,event_id) after normalization/dedup; facts in immutable canonical blob |
| Job/Attempt | id, kind, request_fingerprint, idempotency_key, status, stage, attempt, lease_generation, lease_until, reason nullable, result refs | C1/C2/C9; unique(kind,idempotency_key); fingerprint covers input/config/coverage/release as applicable; old fence cannot publish |
| PreparationRun | id, dataset FK, coverage declaration, code/environment/config digests, status, feature_blob_digest | C6; ordered accepted events only, incomplete results inspectable but never scored |
| FeatureRecord | preparation FK, event_id, source record/time, feature_version, ordered features, coverage/status, digest | Exactly FEATURE_ORDER's 11 features, 8 history/3 current; decimal sums text, counts nonnegative int, current log1p finite >=0, categories nonempty excluding reserved token; no label |
| PredictionRun/Prediction | run id, preparation FK, snapshotted release FK, event_id FK, scores/status, threshold/review_status, feature/input/config/code/environment digests | C5; unique(prediction_run,event_id); prediction blob/DB rows publish atomically; runtime-created time excluded from semantic digest |
| ArtifactVersion | id, kind model/calibration, model/manifest digests, immutable storage key, verified environment/config, parent model FK for calibration | One approved base detector; additive calibration versions; raw bundles read-only and integrity verified before parse; no arbitrary executable serialization |
| Release/Activation | id, base artifact FK, optional calibrator FK, verification/evaluation refs; activation prior/new/time/operator reference | Immutable release, transactional compare-and-swap active CSV pointer; old runs/releases preserved; no existing APP_MODE mutation |
| CalibrationProtocol | id, model/feature/environment/config digests, fit/eval/label/exclusion manifest digests, cutoffs, algorithm/bins/acceptance, authorization | C7; immutable before fitting; restricted file refs operator-only; one eval authorization/report per protocol |
| EvaluationReport | id, protocol FK, prediction digests, aggregate metrics/bin counts/denominators, eligibility, limitations, semantic digest | C7, all undefined metrics null with reasons; record labels/IDs never in public aggregates |
| ReferenceProfile | id, approved source run FK, version tuple, numeric edges/categories/counts, policy_digest | Immutable explicit baseline, C8; data-only reference may omit model/calibrator, score reference cannot |
| MonitoringReport | id, target/reference FKs, status, sample counts, distances/rates/warnings, operational summary | C8; model-performance metrics absent/null without approved labels; references never silently changed |

## State transitions and recovery

Job: queued -> running -> succeeded / blocked / failed. Retryable failed/blocked -> queued by explicit request. Worker expiration -> queued if attempts remain, else failed. Nonretryable file errors cannot be retried against changed bytes; new bytes need a new upload/key. Successful jobs stay immutable. DB transition increments revision/fence. Job kind distinguishes quality, preparation, prediction, monitoring.

Preparation status: preparing -> complete (eligible or warm-up per row) / incomplete / failed. Prediction request creates a separate PredictionRun; preparation never changes because a release switches. No artifact => request 503 and safe readiness state; integrity mismatch never produces partial predictions.

Artifact: registered -> verified / invalid. Calibration: frozen -> fitted -> evaluated accepted/rejected -> explicit release activation only if accepted. Evaluation failure may recover an interrupted authorized execution, not authorize new tuning on observed results. Rollback chooses a prior verified immutable release for future runs.

## Semantic lineage

Source hash -> canonical/quality hashes -> coverage/preparation config and code/lock/runtime -> ordered feature digest -> pinned base model/manifest -> optional calibrator/protocol/report -> semantic prediction digest -> monitoring reference/report. Hash canonical UTF-8 JSON with sorted keys, normalized UTC, decimal strings and finite numbers; records sorted by stable event/source order. Manifest schema version identifies canonicalization. Exclude job UUIDs, wall-clock durations, retry IDs and creation times from semantic output digest. Include all value/identity/config/version fields so changed inputs cannot pass as reproducible.
