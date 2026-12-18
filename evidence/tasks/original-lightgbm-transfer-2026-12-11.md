# Original LightGBM transfer verification - 2026-12-11

[Request](../../prompts/development/2026-12-11-original-model-and-remaining-tasks.md).
Feature 008 selected explicitly; spec-quality checklist: 12/12 checked; no extension
hooks present. Read current handoff, spec, plan, tasks, contracts and constitution.

## Archive integrity and installation

Both supplied archive digests match their supplied sidecars:

| Archive | SHA-256 |
|---|---|
| original-lightgbm-priority.zip | `49f87ecc9c9b3601803d1d5db940426fbdd53447d678a15e9a3a30e0acb8ae34` |
| original-lightgbm-supporting.zip | `049070cfad2e958b00168a2bebd60563e2f589491102f932242dc47ac91881d3` |

Validated archive members for traversal/absolute paths, symlinks and member-size
bounds. Extracted only under ignored `.cache/original-lightgbm-transfer/priority`
and `/supporting`; verified all SHA256SUMS entries and inventory sizes/hashes.
Copied only `data/` members to original repository-relative ignored paths. Existing
files had to match before being retained; no differing file was overwritten.
Root README/inventory/checksum files did not overwrite repository documents.

Installed original model pair under
`data/eval/ibm-day-lightgbm-unweighted-freeze-001/artifacts/selected-unweighted-lightgbm/`:

- `model.txt`: 492907 bytes, SHA-256
  `3b4e4019312d60610dd0094c6697897a061611a60e7777ed7be35e133af9451c`.
- `manifest.json`: 2465 bytes, SHA-256
  `c766e90159a70eff2d1f29d5ff425029af20ff123f1fad08e45f9fc416076d45`.

Both independently pinned hashes match unchanged application constants. The old
`aml_lgbm_model.txt` was not substituted or changed. Installed feature manifest
at `data/processed/t219-ibm-day-60-20-20-v1/manifest.json` matches the pinned **file
byte** digest `63873b79a1ff875c5702a62c40c7a9cb3faef6bb7e0bb658739abac35274c05f`.
Supporting experiment/freeze-lineage and historical sealed predictions copied to
their existing `data/eval/...` paths. Prediction digest matches historical
`99727d426f78698ee9a0f37ec50c1c900dc848f13bed6ef0756544f76c3f04f7`;
no prediction rows or labels were evaluated. These are consumed historical test
probability scores, not new calibration data or saved native margins.

Exclusions and their manifest remain in ignored transfer storage. Measured counts
and uniqueness within each file match its manifest:

| Partition | Rows and unique IDs | List SHA-256 |
|---|---:|---|
| train | 1169261 | `dc67a380b4827eb6115387f98b5ce789b4a340681a3f4070773b2d74de603d60` |
| validation | 482650 | `9481308a72bf92154ca5bdcb680c19c384b5bf3e4d5662034afe367d74281319` |
| test | 233070 | `b9d9231b67969c96585dcb9ea8ce46ee9079501c02b1f18fd473c2e61a4d487f` |

These are full T219 transaction IDs, not operational event IDs. Archive metadata
states that earlier notebook/experiment identity mappings are incomplete. The
lists therefore do not prove complete historical exclusions for new calibration.
No new fit/evaluation partitions or labels were included; B2 stays unresolved.

## Required native-model verification

```powershell
$env:PYTHONPATH = (Join-Path $PWD 'backend/src')
.venv/Scripts/python.exe -m pytest backend/tests/csv_pipeline/test_actual_model.py -q -ra -p no:cacheprovider --basetemp .cache/original-model-tests
```

Observed: **1 passed in 12.28s**. Existing required test loaded the exact original
bundle under Python 3.14.10/LightGBM 4.7.0, independently checked the direct/batch
32-column matrices for equality and native scores for maximum absolute difference
<=1e-12. The three invented label-free CSV records give one warm-up and two eligible
predictions. This verifies implementation parity for those inputs, not detector
effectiveness, full-source IBM parity or calibration quality. No labels, retraining,
threshold change, T230 rerun, provider calls or app-state activation were involved.

T021/T028/T062 are complete for their local original-artifact verification scope.
Trusted hosted runner provisioning and its actual execution remain T069; local
native success is not a hosted/container model execution receipt.
