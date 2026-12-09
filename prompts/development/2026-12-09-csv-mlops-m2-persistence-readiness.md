# Feature 008 T020 and T021 implementation request

Date: 2026-12-09

Execute T020: add `backend/migrations/csv_pipeline/V002__features_predictions.sql`; persist preparation/feature resources; extend repository, preparation routes and worker stages; add intended-RED/GREEN HTTP, count and publication tests for empty, warm-up, incomplete and gap states (FR-005/008/014).

Execute T021: obtain the original model/manifest receipt and verify independently pinned hashes/runtime in `evidence/tasks/csv-mlops-model-readiness.md`; resolve B1/B3 or keep actual-model tasks open. Never load the mismatching local model or access labels.

Preserve existing work and branch. Keep model blockers explicit. Do not start later tasks.
