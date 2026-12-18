# T027 release readiness discovery follow-up

Implement the missing read-only `GET /api/csv-pipeline/v1/releases` contract so
the Data page can discover an approved active CSV release. Verify independent
original pins, content-addressed blobs, and runtime metadata without loading or
deserializing a model at startup or in the readiness route. Return only safe
registry metadata and explicit unavailable reasons, wire a closed frontend
decoder and blocked UI, add intended-RED/GREEN API and UI tests, document the
work and add/update its task in Feature 008. Preserve the actual-model blocker
and do not invent scores. Commit the completed work locally.
