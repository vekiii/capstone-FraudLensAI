# Feature 008 CSV and MLOps pipeline: current data engineering review

**Review date:** 2026-12-19 (Europe/Budapest)  
**Implementation reviewed:** local `feature/csv-mlops-pipeline` at `6e171e5` (`fix(ci): skip optional model flow without frozen inputs`)  
**Document branch:** `docs/feature-008-pipeline-review`, created from `origin/main` at `bee6ff9`  
**Scope:** read-only review of existing Feature 008 behavior. No application code, contract, or database schema was changed.

## Evidence status and review method

This review separates three kinds of claims:

- **Documented** means a specification, contract, handoff, or operator guide describes the behavior.
- **Implemented** means the inspected source or migration contains the behavior.
- **Verified** means a cited test or execution receipt reports it actually ran. A test assertion verifies the tested path; fixture verification does not establish production scale, cross-user operation, or model effectiveness.

The Feature 008 source and evidence were inspected on the feature branch, not `main`: `origin/main` does not contain Feature 008 or the local PR #13 merge. The new review branch is based on `origin/main`; therefore implementation links below identify the source tree reviewed and become navigable in a checkout that contains that feature. The root `next_work.md`, project constitution, Feature 008 spec/plan/tasks/contracts, API and implementation modules, migrations, tests, CI/evidence and PR #13 integration receipts were consulted.

## 1. Architecture and data flow

Feature 008 is a **bounded, local, asynchronous batch pipeline**. It accepts synthetic transaction CSVs through an opt-in FastAPI API, stores source bytes in a local content-addressed blob directory, records work and metadata in SQLite, and processes each stage through a single leased worker. The web UI submits requests and reads paginated reports; it does not parse or persist the authoritative dataset itself.

```text
Browser / CLI
  POST bounded CSV + schema/synthetic/idempotency headers
       │
       ├── validate request envelope and byte limit (API)
       ├── SHA-256 source bytes; atomically store immutable blob
       └── SQLite job + source reference + upload metadata (short transaction)
                         │
                  singleton worker lease
                         │
       strict CSV parse → deterministic normalization/quality
                         │
          atomic dataset metadata + row outcome publication
                         │
       optional coverage declaration → temporal feature snapshot
                         │
       optional verified frozen-model release → prediction snapshot
                         │
       lineage/replay, monitoring, calibration/evaluation receipts
```

`POST /uploads` acknowledges durable job creation, not successful parsing or quality. The worker later completes or safely fails the job. Subsequent preparation and prediction requests create new jobs and immutable stage/run records that reference prior dataset/run IDs. This is batch-oriented: one request describes one complete CSV source and one independent quality pass.

**Evidence:** documented in `specs/008-csv-mlops-pipeline/spec.md`, `plan.md` and `contracts/api-v1.md`; implemented in `backend/src/fraudlens/csv_pipeline/api.py`, `worker.py`, `ingestion.py` and `repository.py`; upload/job/recovery behavior is covered by `backend/tests/csv_pipeline/test_upload_api.py`, `test_worker.py` and `test_storage.py`.

## 2. Data engineering concepts: meaning, current implementation, need, limits

| Concept | Meaning and why it matters | Current implementation | Current limitation / evidence |
|---|---|---|---|
| **CSV upload and validation** | An ingestion boundary checks bytes, encoding, structure and a declared schema before data enters downstream processing. Limits and stable errors bound resource use and make failures explainable. | Strict UTF-8 (optional BOM), exact 11-column header, CSV quoting/newline parsing, forbidden label-like columns, 10 MiB / 100,000 record / 64 KiB field caps, explicit-offset timestamp and Decimal amount validation. Structural failures fail the job and publish no dataset. | Contract deliberately supports only the synthetic `csv-transactions-v1` export. IBM raw CSV is explicitly unsupported without a separately reviewed exporter. No large-file streaming parser: request bytes and parsed records are materialized in memory within fixed caps. See `ingestion.py`, `quality.py`, `contracts.py`, `api.py`; `specs/008-csv-mlops-pipeline/contracts/csv-and-quality-v1.md`; `backend/tests/csv_pipeline/test_quality.py`, `test_upload_api.py`. These tests verify local bounded cases, not arbitrary source compatibility. |
| **Data contract and schema versioning** | A versioned contract freezes field names, meanings, validation and normalization so producers/consumers can coordinate changes and old data remains interpretable. | Exact header and closed API contracts; each dataset stores `schema_version`, `cleaning_version`, and `config_digest`. Quality/preparation/prediction records also bind feature, model, manifest, code and environment versions/digests where applicable. SQL migrations under `backend/migrations/csv_pipeline/` evolve storage. | Dataset schema/cleaning identifiers are strings, not a full historical schema registry or compatibility/migration policy. The contract accepts one schema; no automatic schema inference or evolution. Migration files are additive, but no general rollback/data migration governance is documented. See `contracts.py`, `V001__ingestion.sql`, `V002__features_predictions.sql`, `V003__artifact_lineage.sql`, `V004`–`V008`, `test_contracts.py`, `test_storage.py`. |
| **Normalization and data quality** | Canonicalization makes equivalent values deterministic; quality rules detect unusable/conflicting records and report a complete, reconcilable outcome ledger. This prevents silent transformation and gives downstream stages explicit eligibility. | UTC timestamps normalized to microseconds; amounts parsed as exact `Decimal`; only specified text fields are trimmed; accepted records get canonical payload hashes. Deterministic first-error order, stable reason codes and count invariant `source = accepted + rejected + duplicate`. Rejects prevent scoring; warnings/reason totals are safe and paginated. | There is no imputation, currency conversion, broad repair, or semantic business validation beyond the contract. Quality runs are whole-file, and the duplicate identity rule is event-ID-based, not fuzzy matching. Normalized accepted records are constructed in worker memory; storage keeps source bytes, dataset summary, outcomes and later feature records rather than a general queryable canonical transaction table. See `quality.py`, `ingestion.py`, `repository.py`, `V001__ingestion.sql`; `test_quality.py`, `test_storage.py`. |
| **Job IDs, run IDs and dataset IDs** | Separate identifiers distinguish a submitted operation, its produced dataset and later transformations. This supports retries, lineage and independent stage lifecycles. | Server-generated UUIDs. Upload response gives `job_id`; successful quality publication gives `dataset_id`; preparation returns job/run IDs (preparation run ID currently uses the job ID); prediction has a distinct prediction-run ID. Foreign keys and stage records tie them together. | IDs identify single requests/stages, not a source-wide evolving dataset or a multi-file ingestion session. Preparation/run ID aliasing is a current API convention. No cross-file watermark/checkpoint identity exists. See `api.py`, `repository.py`, migration SQL; `test_upload_api.py`, `test_preparation_api.py`, `test_prediction_api.py`. |
| **Source hashes and record fingerprints** | Content hashes detect byte changes and protect immutable artifacts; canonical fingerprints support integrity/reproduction after normalization. | SHA-256 of exact uploaded bytes is retained and used as blob address. Canonical accepted row payloads have hashes; a canonical dataset digest and quality digest are calculated. Preparation/prediction bind relevant digests and model/release metadata. Blobs are verified when read/replayed. | The accepted-record canonical hash is not a persisted cross-dataset key/index; row outcome table has no fingerprint column. Exact-byte source hash differs when line endings/order/formatting changes even if logical rows are equivalent. A digest proves byte equality/integrity, not source authenticity. See `blobs.py`, `quality.py`, `ingestion.py`, `lineage.py`, `V001__ingestion.sql`; `test_quality.py`, `test_lineage.py`, `test_storage.py`. |
| **Idempotency and duplicate detection** | Idempotency makes retries of the same operation safe. Duplicate detection defines when records already seen are counted or suppressed; the scope (request, file, dataset, or history) must be explicit. | Upload idempotency key is unique per quality job; its fingerprint binds source SHA-256 plus schema and cleaning versions. Reusing key with same request returns the prior job; changed request conflicts. Retry operations are separately keyed. Within one file, the first valid event ID is accepted, same canonical content under that ID is counted `DUPLICATE_IDENTICAL`, and differing content under it is rejected `EVENT_ID_CONFLICT`. Content-addressed blob storage also reuses bytes for two different upload keys. | **Row-level duplicate detection does not run across uploads or prior datasets.** Each `assess_records` call starts a fresh in-memory identity map. Identical bytes submitted with a different idempotency key create a second job and an independent dataset quality pass, although the physical source blob is shared. Different files with repeated event IDs are not compared. Content-addressed blob reuse is storage deduplication, not business-record deduplication. Different event IDs with identical facts are explicitly distinct. Evidence: `quality.py`; `repository.py::submit_upload`; `blobs.py`; `backend/tests/csv_pipeline/test_quality.py::test_duplicate_conflict_and_repeat_determinism`; `test_worker.py::test_duplicate_blob_uploads_do_not_duplicate_content` (proves one blob but two jobs); `specs/008-csv-mlops-pipeline/contracts/csv-and-quality-v1.md`. |
| **SQLite storage and transaction boundaries** | Transactions make related metadata changes all-or-nothing; immutable blobs plus database references support durable local recovery. | SQLite stores jobs, leases, datasets, row outcomes, preparation/features/predictions, releases, monitoring and execution receipts. Source/artifact bytes live in separate SHA-addressed blobs, staged then atomically renamed. Submission and stage publication use short transactions (`BEGIN IMMEDIATE` in critical paths); quality dataset + row ledger + job completion publish together after integrity/fencing checks. | Blob filesystem and SQLite are not one atomic resource: a crash can leave an unreferenced blob (orphan cleanup is not general incremental bookkeeping). SQLite is a single-file local store, busy timeout is bounded, and the worker is singleton; this is not multi-node/distributed storage. Feature rows persist; normalized accepted source rows are not a general-purpose query layer. See `repository.py`, `blobs.py`, `V001`–`V008`; `test_storage.py`, `test_worker.py` (orphan blob and atomic publish cases), `test_delivery_harness.py`; `docs/csv-mlops-delivery.md`. |
| **Worker execution, retry and failure recovery** | A durable queue separates request acceptance from work. Leases/fencing prevent stale workers from publishing after recovery; retries need bounded attempts and explicit terminal reasons. | SQLite jobs, one global execution lease, generation fencing, heartbeat/expiry, maximum three attempts, stage deadline, queue limit 10, storage preflight, subprocess isolation and explicit retry endpoint. Expired work can be reclaimed; publication checks the current lease. Structural/source errors fail without partial dataset publication. | Single local worker / SQLite queue only. No horizontal scaling, distributed coordination, dead-letter service or independent scheduler. Retry re-executes the stage from its frozen input; it is not incremental row checkpointing. Some machine/container/trusted-runner gates remain open. See `worker.py`, `repository.py`, `contracts.py`, `V001__ingestion.sql`; `test_worker.py`, `test_operations.py`, `test_delivery_harness.py`; `evidence/tasks/csv-remaining-implementation-2026-12-11.md`. |
| **Lineage and auditability** | Lineage records which inputs, transformations, code/config and artifacts produced an output; audit trails make changes/retries/activation reviewable. | Immutable source digest, schema/cleaning/config digests, coverage declaration, feature digest/version, model and manifest digests, release ID, code/environment digests, semantic prediction snapshot and append-only release activation history. APIs resolve path-free lineage; safe job receipts expose attempts/status/reasons. | The lineage graph is bounded to a local pipeline run and stored snapshots. A semantic replay recomputes a digest from the stored prediction snapshot and verifies referenced blobs; it does **not** rerun the original model/scoring computation. Filesystem+database are not a tamper-evident external audit system; local operators/admins control both. See `lineage.py`, `repository.py`, `V003__artifact_lineage.sql`, `V005__calibration_releases.sql`; `test_lineage.py`, `test_lineage_resolution.py`, `test_release_api.py`. |
| **Replay and reproduction** | Replay should clarify whether it re-executes computation or merely checks a stored result, since those establish different properties. | `/replay` and CLI `reproduce` verify semantic digest and content-addressed blobs. Evidence separately reports actual frozen-model native parity and restart checks on invented label-free inputs. | Replay is stored-output integrity/reproduction, not automatic ingestion replay from source or bitwise worker re-execution. Native model parity needs its separate original artifact/runtime lane; fixture checks are not model evaluation. See `lineage.py::reproduce_prediction`, `api.py`, `test_lineage.py`, `test_actual_model.py`, `evidence/tasks/original-lightgbm-transfer-2026-12-11.md`, `evidence/tasks/csv-remaining-implementation-2026-12-11.md`. |

## 3. Storage model and responsibilities

- **Blob store (`source_blobs` and filesystem):** exact original CSV bytes and other immutable artifacts, addressed by SHA-256; byte verification on reads. A repeated source hash shares the blob.
- **Jobs and execution lease:** request fingerprint, idempotency key, stage/status/attempt, lease generation, safe failure reason and dataset association. This is the durable local work queue and fencing state.
- **Datasets and row outcomes:** source/schema/cleaning/config/canonical/quality digests; reconciled counts; one outcome per logical data-record ordinal with safe primary reason/warnings. They do not store a canonical event master table or a global event-ID index.
- **Preparation/features:** dataset reference, caller-declared coverage, feature/config digests and eligibility/count metadata; prepared feature records persist for later scoring and lineage.
- **Prediction/release/lineage:** immutable prediction run, selected verified release/model/manifest snapshots, prediction records and semantic receipt; release registration and activation history are separately recorded.
- **Monitoring/calibration/evaluation/operator receipts:** version-bound aggregate results and authorization/execution state, subject to their own restrictions and open data gates.

SQLite migrations `V001__ingestion.sql` through `V008__operator_execution.sql` define this storage. The `V002` and `V003` prefixes each have multiple migration filenames. The migration runner sorts filenames and explicitly places `V003__model_registry_predictions.sql` before the other V003 migration so the artifact-lineage migration can depend on those tables; it records full filenames as applied migration identities. This custom ordering is important when reviewing schema evolution. The table `schema_version` is a data-contract identifier; it is distinct from database migration versions.

## 4. Implemented functionality and evidence

**Implemented, with fixture/local verification reported:** strict bounded upload and deterministic quality; safe error reporting; idempotent request submission; exact-byte blob reuse; atomic quality publication; worker leases/retry/crash recovery; preparation and frozen temporal feature storage; verified-release prediction boundary; immutable lineage and stored semantic digest replay; data-only monitoring; bounded local packaging/operations.

Supporting implementation and tests include `backend/src/fraudlens/csv_pipeline/`, `backend/tests/csv_pipeline/`, `backend/migrations/csv_pipeline/`, and the front-end `web/src/csv-pipeline/` with `web/tests/csv-pipeline-*`. Feature evidence includes `evidence/tasks/csv-mlops-final-review.md`, `csv-remaining-implementation-2026-12-11.md`, `csv-mlops-m6-reproduction.md`, `csv-mlops-m6-browser.json`, `csv-mlops-m6-delivery.json`, and `original-lightgbm-transfer-2026-12-11.md`.

The recorded local checks include fixture backend/frontend regressions, build/typecheck/lint, native parity with the supplied original artifact, isolated browser/container drills at their recorded revisions, and restart/lease recovery. Each receipt is limited to its command, commit, fixture/artifact and environment. Hosted CI/trusted runner, second-contributor reproduction and human browser/resource review are not implied by those local results.

## 5. Incremental ingestion assessment

**The pipeline supports independent batch processing, not incremental ingestion.** Each CSV is parsed and assessed as a complete source. `assess_records` builds an identity map only for the current call; the dataset ID is created per successful quality job; row outcomes are scoped by `(dataset_id, record_number)`. There is no source partition/offset, event-time watermark, merge/upsert policy, persistent global natural-key registry, append operation against a prior dataset, change-data capture, late-arrival policy, or checkpoint that resumes partway through a CSV.

Duplicate behavior across multiple uploads is therefore:

1. **Same key + same upload request:** idempotency returns the existing job; no second ingestion attempt.
2. **Same bytes + different key:** new job/dataset is created; physical blob is deduplicated by SHA-256; rows are assessed again independently.
3. **Different bytes with repeated event IDs:** no cross-upload row comparison occurs; each batch can accept its first valid occurrence.
4. **Within one file:** repeated event ID + same normalized event is a duplicate; repeated ID + changed normalized event is a conflict; different IDs are distinct even if other values match.

The `test_duplicate_blob_uploads_do_not_duplicate_content` test name can be misread: its assertions explicitly expect one source blob and two jobs. It verifies storage-level byte reuse, not global record suppression.

## 6. Technical limitations and review blockers

- Scope is synthetic, local, single-operator use. The API explicitly requires synthetic data; this is not a general customer CSV ingestion service.
- Complete files are bounded but buffered and processed as batches; no streaming/large-scale or multi-file dataset assembly exists.
- There is no persistent cross-upload record identity/deduplication policy. Event ID uniqueness is enforced only within a file and only after normalization/validity checks.
- No incremental offset/watermark, upsert, late-arrival or correction semantics are defined. Adding any requires a reviewed data contract and retention/identity decision.
- SQLite plus local filesystem blobs are single-host persistence. The two stores do not share a transaction; orphan blob cleanup is not a comprehensive lifecycle workflow.
- Row outcomes and stage metadata provide auditability but do not constitute tamper-evident or externally administered audit storage.
- Semantic replay validates stored snapshots and blobs; it does not rerun CSV quality, feature generation or inference by itself.
- The operator-supplied coverage declaration is an assertion. It does not prove the source actually contains continuous history.
- Actual independent calibration/evaluation remains blocked on approved new fit/evaluation data, complete historical identity/exclusion mapping and one-time authorization (T074/T075). Human review, true second-contributor reproduction, and protected trusted hosted runner/model lane remain open (T076–T078 / T067–T069).

## 7. PR #13 local integration state

**Local integration exists; remote integration and merge readiness are not established by this review.** The feature branch has two-parent merge commit `b9baf9679105cfa4cca56488e630e820b32eac8d`, with parents `7df8323` (Feature 008 candidate) and `bee6ff9` (`origin/main` at integration). The feature branch tip inspected is `6e171e5`, two commits after the merge. `origin/main` is an ancestor of the feature branch. At review time, local `main` was `156e25b`, 34 commits behind `origin/main`; the new review branch was created from `origin/main` at `bee6ff9`.

The merge commit and its local verification receipt establish that the feature branch incorporated that main snapshot and records resolved conflicts. They do not prove GitHub PR #13 is remotely merged or merge-ready. `evidence/tasks/pr13_release_readiness.md` records **NO GO**: integrated Chrome and Edge CDP closed before the first browser check; desktop/mobile/accessibility/resource review is incomplete; hosted CI and Docker verification are unverified in that integration; protected model runner provisioning remains; human and peer gates remain. The latest CI repair at `6e171e5` has not had a fresh hosted Actions result according to `next_work.md`. No remote PR state was queried here.

Key local receipts on the Feature 008 branch: `evidence/tasks/pr13_integration_report.md`, `pr13_verification_report.md`, `pr13_release_readiness.md`, and `evidence/tasks/pr13-ci-failure-2026-12-18.md`. The handoff reports backend 1,945 passed / 34 skipped and frontend 386 passed on the earlier merge candidate, but those counts do not close the browser/hosted gates or automatically verify the later CI patch.

## 8. Recommended next steps

1. **Confirm local/remote PR state from the maintainer's GitHub view** before describing PR #13 as merged, closed, or merge-ready. Inspect a fresh Actions run for `6e171e5`; prior failures predate the fixture guard.
2. **Close PR #13's existing integration gates**: stable desktop/mobile browser journey and human accessibility/resource review; maintainer-provisioned protected trusted runner and hosted checks; second-contributor reproduction. Preserve the separate calibration-data/authorization blockers.
3. **Decide the required ingestion semantics before designing incremental work.** Specify whether repeated event IDs across batches mean duplicate, correction, conflict, or source-scoped identity; define source/system namespace, retention, replay and late-arrival behavior. Do not infer this from current within-file policy.
4. **If incremental ingestion is approved, write a separate specification first.** Define stable cross-batch identity, a persistent dedupe/index strategy, batch membership, atomic publication/checkpoints, backfill and correction policy, schema evolution, concurrency and recovery. Add cross-upload contract tests that distinguish same bytes, same event ID/same facts, same ID/changed facts, reordered rows and changed formatting.
5. **Keep the current idempotency contract distinct from record deduplication.** A repeated request key protects operation retry; a source digest reuses stored bytes; neither creates a cumulative dataset or suppresses a repeated event across batches.


