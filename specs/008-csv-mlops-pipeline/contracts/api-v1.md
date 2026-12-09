# CSV pipeline HTTP and operator interface v1

Additive prefix `/api/csv-pipeline/v1`. JSON objects are closed; reject unknown keys/query parameters. All errors use `{error:{code,message,retryable}}`, fixed safe text without source cell values or local paths. IDs are opaque server-issued UUIDs; SHA-256 is lowercase 64-hex. All public timestamps UTC. No label or arbitrary-path upload endpoint.

Feature off: routes return 404 `pipeline_disabled`; existing routes unchanged. Local operator only: host binding loopback; mutating browser requests require Origin in configured exact local frontend origins (default `http://127.0.0.1:5173`, container same-origin port 8000) and custom `X-FraudLens-Client: csv-ui-v1`. No wildcard CORS; reject missing/unapproved origin/header with 403. CLI supplies the same origin/header. Shared/remote hosting needs a separate authentication design.

| Method/path | Request | Response and semantics |
|---|---|---|
| POST `/uploads` | Raw bounded `text/csv` body; required `Idempotency-Key` (1..128 printable ASCII); `X-CSV-Schema: csv-transactions-v1`; `X-Synthetic-Data: true` | 202 `{job_id,status,dataset_id:null}` after durable bytes/job. Same key+source digest+schema+cleaning version returns original receipt 200. Different fingerprint =>409. No use of client filename as path |
| GET `/jobs/{id}` | None | 200 `{job_id,kind,status,stage,attempt,reason,dataset_id,run_id,counts,created_at,updated_at}`; totals null until committed |
| POST `/jobs/{id}/retry` | Empty object; idempotency key | 202 new attempt for failed/blocked stage, 200 if already queued/running/complete, 409 terminal nonretryable; no new logical dataset |
| GET `/datasets/{id}/quality` | None | 200 committed aggregate report from CSV contract; 409 not ready |
| GET `/datasets/{id}/rows` | `outcome` optional accepted/rejected/duplicate, `offset>=0`, `limit=1..500` default100 | 200 `{items,total,offset,limit}` row outcomes only |
| POST `/datasets/{id}/preparations` | Closed `{coverage_start_utc,coverage_end_utc,continuous,synthetic}` declaration; `synthetic` must be true; idempotency key | 202 `{job_id,run_id,status}`; snapshot canonical/config hashes; 409 empty/unready dataset; coverage that does not contain accepted timestamps fails without publishing partial features |
| GET `/runs/{id}` | None | 200 preparation status, dataset ID, coverage declaration, accepted/rejected/duplicate/feature/warm-up/scoreable counts, scoring eligibility, first scoreable instant, feature digest and safe failure reason |
| GET `/runs/{id}/features` | `offset>=0`, `limit=1..500` default100 | 200 `{items,total,offset,limit}` ordered by UTC/source record; each item includes event/source identity, timestamp, feature version, exact 11-feature object, warm-up and scoring eligibility; 409 until the complete feature stage publishes |
| POST `/runs/{id}/predictions` | `{release_id}`; idempotency key | 202 `{job_id,run_id,prediction_run_id,status}`; new immutable prediction run snapshots named release. 409 coverage/quality/not-ready; 503 model/runtime unavailable; no fake result |
| GET `/prediction-runs/{id}/predictions` | offset/limit as above | 200 `{items,total,offset,limit}` bounded prediction contract below; 409 unpublished |
| GET `/prediction-runs/{id}/lineage` | None | 200 resolved digests/versions, stage graph and unavailable links; no local absolute paths |
| POST `/prediction-runs/{id}/monitoring` | `{reference_id}`; idempotency key | 202 monitoring job or 409 incompatible reference |
| GET `/monitoring/{id}` | None | 200 aggregate drift/quality/operational report with comparability status |
| GET `/operations` | `limit=1..100` default20 | 200 recent safe jobs, error counts, queue size, durations, model readiness; no event/account metrics dimensions |
| GET `/releases` | None | 200 safe registry versions, active_csv_release_id and integrity status |
| GET `/evaluations/{id}` | None | 200 sanitized authorized aggregate report or 404; never labels, IDs or hidden partition membership |

Common: 404 unknown resource, 409 unavailable stage/conflict, 413 byte/row/field limit, 415 media, 422 invalid envelope/schema, 429 queue capacity10, 503 storage/runtime unavailable. Structural issues discovered asynchronously appear as failed job reason. Operational error bodies are not generic 500 debug traces. API distinguishes HTTP acceptance from quality success and model eligibility.

Prediction item: prediction_id, event_id, source_record_number, occurred_at_utc, raw_risk_score finite [0,1], calibrated_score null or finite [0,1], calibration_status unavailable/active, calibration_id nullable, raw_threshold exactly the selected model threshold, review_status below_threshold/review_recommended, model_id/model_sha256/manifest_sha256, feature_version/feature_digest, release_id, input/config/code/environment digests, synthetic_data=true. No label. Raw decision uses >= threshold regardless of calibrator. Warm-up/incomplete rows have feature outcome resources and no prediction item.

Planned operator interface: `python -m fraudlens.csv_pipeline.cli` with `worker`, `register-model --bundle <operator-path> --expected-manifest-sha256 <trusted-config>`, `activate-release --release <id>`, `rollback-release --release <prior-id>`, `reproduce --prediction-run <id>`, `freeze-calibration --protocol <file>`, `calibrate --protocol-id <id>`, `evaluate --protocol-id <id> --authorization <receipt>`, `register-reference --run <id>`, `performance --protocol-id <id> --authorization <receipt>`. Restricted label roots and model paths are operator configuration, never browser fields. These commands do not exist yet. Outputs are safe receipts. Calibrator activation is an explicit release activation after evaluation eligibility; original raw-only release is always rollback target.
