# PR #13 local integration report — 2026-12-18

Request: [controlled integration prompt](../../prompts/development/2026-12-18-pr13-controlled-integration.md). The work is local to `feature/csv-mlops-pipeline`; no push or remote PR merge is part of this receipt.

## Baseline and recovery

- Clean feature tip before merge: `7df8323e6960c38f9f69771d4162ce6175f19a4f`; fetched `origin/main`: `bee6ff9d255e323c2b9b6e97e634946d19600fc2`; common ancestor: `156e25b524f035522c228d64ce824065c3890939`.
- Recovery branch: `backup/pr13-20261218-7df8323`, pointing at the unchanged feature tip. Main was not modified.
- The feature side supplied CSV quality/preparation/scoring/release/lineage/calibration/monitoring, Coverage, case findings/related alerts/RAG explanation, and the current dark visual system. Main supplied the Feature 006 evaluation and investigation changes, local LightGBM contributions, the frozen model evidence content, and RAG page changes.
- The previous feature UI is documented in [Feature 008 browser and review evidence](csv-remaining-implementation-2026-12-11.md) and [Feature 009 guide](../../docs/data-coverage-history.md). A new pre-merge screenshot was not captured before applying the merge.

## Conflict decisions

`git merge --no-commit --no-ff origin/main` reported exactly five content conflicts.

| File | Resolution |
| --- | --- |
| `README.md` | Retained the main capstone/demo evidence and added current CSV, coverage and separate fixture/original-model check instructions. |
| `next_work.md` | Preserved the feature's current handoff and the distinct historical main handoffs; prepended this integration's actual state at completion. |
| `web/src/pages/Cases.tsx` | Kept findings, related alerts and cited RAG explanation beside main's verified local contribution panel for model-backed dataset cases. Fixture cases keep their existing investigation path. |
| `web/src/pages/Data.tsx` | Kept the current CSV workspace first, then placed main's exact approved aggregate model evidence below it. Removed the superseded showcase feature list and stale “no evaluation result” panel, which contradicted the current frozen model evidence. Internal `/eda` links use anchors so direct page rendering also works. |
| `web/src/styles/site.css` | Retained coverage/case styles and main's RAG/model evidence styles. Reduced the embedded model evidence header spacing and made it an `h2` beneath the Data page's existing `h1`. |

## Semantic integration fixes

- Main added two sidecar integration tests that required ignored bridge/sidecar inputs without applying the same prerequisite skip as the four adjacent cases. Both now mark that missing external input explicitly; they still execute when the verified inputs are present. This keeps absent private artifacts visible as a blocked test scope rather than an application failure.
- Main's proposal tests import a sibling module. The feature CI's full backend run uses `--import-mode=importlib`, so its explicit test path list now includes `backend/tests/proposals`. This changes test discovery only.
- The first full backend run then exposed an actual model boundary mismatch: main's contribution path required authenticated manifest metadata, while the feature branch's verified vector predictor retained only the booster and preprocessor. It also rejected the frozen research store's JSON key order. The verified predictor now retains its already validated manifest, and the hash checked `FeatureStore` validates exact feature names before returning them in canonical order. The vector predictor still rejects arbitrary unordered request vectors. Focused local-contribution/risk/original-model tests passed after this repair.
- A later full backend run exposed a worker completion race: a child could atomically commit and remove its lease before the parent heartbeat, causing an erroneous `StaleLeaseError` despite a succeeded job. A deterministic delayed-ack regression failed with that exact error before the fix. The parent now accepts only a terminal job with the same lease generation; it still raises on superseded or running work. Worker/calibration protocol tests passed 36/36 afterward. No lease duration, ownership rule or publication fence was relaxed.
- The merged backend routes and investigation changes were retained. Fixture security, API and model tests are covered by the verification report; no model bytes, thresholds or calibration contract were changed.

## Separate integration diff review

After conflict resolution, `git diff --cached --name-status` against both the recovery branch and `origin/main` showed no tracked-file deletions. No conflict markers remain in the five resolved files; `git diff --cached --check` passed at that review point. The merged `main.py` retains the feature's CSV/Coverage registration and main's risk-query rejection; `bridge_api.py` adds the sidecar route without replacing the v2 case response. The Cases page retains the feature's findings/related-alert/RAG blocks and main's model-only contribution panel. The new CSS selectors are distinct except for existing intentional responsive overrides. The model repair does not alter the frozen threshold, model bytes, allowed vector schema, historical predictions, or release tables. This is a separate technical pass by the integrating agent, not a second contributor's independent reproduction.

The first complete backend pass found the scorer mismatch described above, and the second found the worker completion race. The final full backend run passed with 1,945 tests and 34 declared skips; the separate original-model parity test passed. Fresh isolated Chrome and Edge runs both lost CDP before the first integrated UI check. Those outcomes are tracked in the verification report, rather than treating conflict-free Git state or passing unit tests as proof of merge readiness.

## Scope and open gates

The local app has no verified user login or tenant boundary; Feature 009 explicitly treats actor identity as unknown in its local workspace. The original model and manifest are ignored local inputs. Independent calibration data and complete historical exclusions are unavailable. Docker was unavailable on this Windows host, and protected trusted-runner execution requires maintainer provisioning. Human browser/resource review and a second contributor's own reproduction remain open.

After this review, the contributor explicitly requested a local commit. Two-parent merge commit `b9baf9679105cfa4cca56488e630e820b32eac8d` records the resolved integration and its verification evidence; it does not change the **NO GO** merge-readiness decision, since integrated browser acceptance and human review remain incomplete. The recovery branch is intact. No push, PR update, remote merge, model retraining or main-branch modification occurred. See [verification](pr13_verification_report.md) and [release readiness](pr13_release_readiness.md) for actual checks and decisions. This review is the integrating agent's technical review, not independent human approval.
