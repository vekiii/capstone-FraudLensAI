# Proposed architecture and stage lifecycle

This architecture was designed on 2026-12-07. As of 2026-12-10, operational fixture slices exist; the diagram remains the intended lifecycle, not proof that every capability is complete. See tasks.md and the final review for implemented boundaries and outstanding operator, actual-model/calibration and human gates.

```mermaid
flowchart LR
  UI[Existing React Data page] --> API[FastAPI CSV router]
  API --> DB[(Dedicated SQLite pipeline DB)]
  API --> RAW[Immutable local upload bytes]
  DB --> W[One leased Python worker]
  RAW --> W
  W --> DQ[Parse and quality report]
  DQ --> CLEAN[Canonical accepted records]
  CLEAN --> F[Existing temporal kernel and frozen preprocessing]
  REG[Verified local artifact registry] --> M[Shared native-model vector predictor]
  F --> M
  M --> P[Immutable raw and optional calibrated predictions]
  P --> DB
  DQ --> DB
  DB --> API
  P --> MON[Version-matched drift and operational summaries]
  MON --> DB
  LABEL[Restricted offline labels] --> CAL[Operator calibration and evaluation CLI]
  P --> CAL
  CAL --> REG
```

Use `backend/src/fraudlens/csv_pipeline/` for additive contracts, API, repository, blobs, ingestion, quality, preparation, inference, registry, calibration, evaluation, monitoring and worker. Reuse app factory via injected optional service. `CSV_PIPELINE_ENABLED` defaults false; enabling this feature never requires `APP_MODE=model` or changes existing fixture behavior.

Dedicated `data/processed/csv-mlops/pipeline.sqlite` and content-addressed source/stage blobs stay separate from investigation SQLite. Bounded standard-library SQLite migration runner owns only this new DB. Raw data, predictions, model/calibration bytes and runtime receipts remain ignored; only reviewed small label-free fixtures and sanitized aggregate evidence enter Git.

API accepts raw CSV body, streams to staging while enforcing hard bytes, computes digest, validates submission envelope and creates a durable quality job. A separate worker performs parsing and per-record checks. Do not use an in-memory background queue or add multipart dependencies. Accepted rows are canonical JSONL; feature and prediction JSONL are stage blobs; DB stores indexed row outcomes/predictions for paginated UI. Store exact decimals as strings; JSON canonicalization sorts keys and forbids NaN. Runtime timestamps/attempt UUIDs are excluded from semantic result digests.

One application worker holds a DB-enforced singleton execution lease (60 seconds, heartbeat 10 seconds) and a stage revision/fencing token. A crashed process releases by expiry; after three execution attempts the stage fails. Retry creates a new attempt, not a second logical stage. Operator can retry failed or blocked stages only after explicit action; idempotent successful retries return existing results. All publication is fence-checked.

Write immutable stage files in a unique staging directory, hash and flush, atomically rename within the same local volume and commit DB references/counts in a transaction. DB success is authoritative for readers. Crash before DB commit can leave an unreferenced complete blob; safe retry reuses verified bytes. Never mark complete before all file hashes verify. No automatic destructive cleanup; an operator dry-run orphan inventory can be documented later. SQLite uses foreign keys, WAL and 5-second busy timeout; transactions are short and all handles close before rename/deletion (Windows compatibility).

Quality stage can finish with rejected records and remain useful. Preparation may publish incomplete features for inspection, but scoring is blocked unless rejected_count=0, accepted_count>0 and declared continuous coverage is valid. Exact duplicates can be suppressed without losing distinct history. All accepted events in the declaration must be present by the operator's attestation; excluded/rejected records cannot be treated as nonexistent transfers.

Raw scoring snapshots one verified base-model release and optional calibrator at request creation. Extract `scoring/vector_predictor.py` from the existing verified load/preprocessing/predict logic, retaining old `ModelScorer.score` IBM ID checks and old FeatureStore behavior. New upload adapter uses `csv:<dataset_sha256>:event:<event_id>`; it does not enter existing model-case/RAG publication. No training helper, label reader or frozen research FeatureStore runs in the upload pipeline.

At 10 MiB/100k records, a bounded local sort is appropriate; benchmark total worker peak <=1 GiB including the model, with 120-second stage deadlines and preflight free space >=512 MiB. Supervisor kills/marks timed-out work without publication. Resource limits are release checks, not measured claims. Queue cap is 10 pending/running jobs; API status/health remain responsive while worker is busy.

Release registry and calibration are local operator CLI actions, never browser arbitrary-path uploads. New calibration requires restricted dataset manifests and labels, frozen protocol and evaluation receipts. Public endpoints expose only aggregate quality/evaluation, never label rows or filesystem paths. Model selection and rollback affect only new CSV runs.

Delivery target: one built image serves compiled React assets and FastAPI; the same image starts the worker with a different command. Optional Compose has just app and worker sharing a local named volume and read-only model mount. Host publishes only `127.0.0.1`; app and worker use one worker process, fixed UID, bounded resources and no embedded credentials. Investigation remains a separately configured existing capability.
