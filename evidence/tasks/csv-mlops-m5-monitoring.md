# Feature 008 M5 monitoring evidence

## T045 intended RED — 2026-12-09

Read root AGENTS/next_work, feature plan, FR-012/013, SC-005, C8/data model,
calibration-and-monitoring contract and existing scoped repository migrations.
Request: [original T045/T046 prompt](../../prompts/development/2026-12-09-csv-mlops-t045-t046.md).

Added 38 invented-fixture acceptance cases in `test_monitoring.py`: independent
linear-decile and constant Decimal bin goldens; base-2 Jensen-Shannon goldens
(identical 0, disjoint 1, proportional counts and an intermediate analytical
value); invalid counts; frozen target bins; all nine numeric features; explicit
categorical vocabulary including absent categories/unknown; missing/unknown/
rejection rates; strict warning boundaries; both 1000-row sample gates; absent
reference and incompatible versions; fixed score bins including score 1;
model/calibrator identity; deterministic content/config digests; nonfinite/label
rejection; immutable explicit registration/report storage, restart, refresh
conflicts, clean/sufficient source checks, injected commit failure and tampering.
No production monitoring code is present in this commit.

```powershell
$env:UV_CACHE_DIR='.cache/uv'
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t045-red backend/tests/csv_pipeline/test_monitoring.py -q --tb=short
# 38 intended failures in 1.42s: missing monitoring module or repository
# reference-registration method. Collection succeeded.
uv run --locked ruff check backend/tests/csv_pipeline/test_monitoring.py
# All checks passed after separating four multi-statement test lines.
```

Additionally invoked the seed helper against a temporary scoped SQLite database
for complete/1000, incomplete/1000, complete/999 and complete/1000/rejected1.
All four satisfy the existing database constraints, so later storage RED cases
are not concealing broken relational fixtures. This standalone fixture sanity
command needed `PYTHONPATH=backend/src` (pytest already configures it); its first
attempt lacked that variable, then passed after setting it. No migration or
application database was accessed outside temporary ignored `.cache` storage.

T045 is complete as a test-writing unit, with T046 still unimplemented. No actual
model, labels, calibration data, predictive performance or browser result is
claimed. No tests were skipped to manufacture completion. Human review remains
pending. Next: implement T046 and run the acceptance and related regressions.
