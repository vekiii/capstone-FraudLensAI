# Gitleaks exception audit and remediation

**Scope:** `ci-cd-implementation`, commit `aed3160401385b07137e8d44c7e4b791c6e19733`, with local CI security changes under review. No application, evaluation, contract, Trivy, or Git-history changes were made.

## Classification evidence

The redacted classification report at `%TEMP%\fraudlens-gitleaks-audit\gitleaks-classification-report.json` now records **31 verified non-sensitive groups**, **77 confirmed false-positive findings**, **zero unresolved findings**, and **zero confirmed credentials**. It retains the evidence and provenance notes for each group. The 77 finding fingerprints were unique, and each mapped one-to-one to the original redacted 77-finding inventory. The classifications cover content hashes/checksums, deterministic identifiers, and feature identifiers. No classification was based only on filename, length, or entropy; evidence included source/history inspection, generator/consumer tracing, tests/contracts, and deterministic reproduction where applicable.

CRED-002's value is the SHA-256 digest of UTF-8 encoded `sources.api.md` in `specs/002-data-and-risk-scoring/proposals/technical-amendment-baseline.json`, at commit `182d0b290c8819e602fc5d77e8df8e904228b032`. `evidence/tasks/feature-002-proposal-validation.py` reproduces and checks that digest as a proposal integrity precondition; independent recomputation passed. It has no authentication relevance. The baseline artifact's original source Git revision remains unknown: byte comparison against 12 reachable revisions of `specs/002-data-and-risk-scoring/contracts/api.md` found no match. This is a **contract data-provenance limitation**, not a secret-scanning blocker. The redacted classification report records this distinction.

## Exceptions and workflow

`.gitleaksignore` contains exactly the 77 distinct fingerprints from the verified groups, with no comments, patterns, path exclusions, or directory exclusions. Fingerprint set comparison confirmed exact equality with the original inventory and updated classification report.

`.github/workflows/devsecops.yml` explicitly passes `--gitleaks-ignore-path /repo/.gitleaksignore`. It retains the existing Gitleaks v8.30.1 image and digest, full-history checkout, existing detectors, `--redact=100`, read-only `/repo:ro` mount, least-privilege `contents: read`, and nonzero failure for new findings. No scanner thresholds or detector rules changed.

## Verification

All scanner reports were written outside the repository with 100% redaction. The comparison harnesses inspected counts, rules, and fingerprints only.

| Check | Result |
|---|---|
| Unexcepted history baseline | Gitleaks 8.30.1 in a disposable copy of the full-ref Git metadata, without `.gitleaksignore`; full history + origin remotes + tags; exit 1; 77 findings. Exact fingerprint set matched the original inventory. |
| History scan with exceptions | Same scanner and history/ref scope; explicit ignore path; exit 0; zero findings. Baseline minus post-exception fingerprints equalled exactly all 77 approved entries. |
| Current-tree directory scan | Separate scan of a clean HEAD snapshot refreshed with the audited files; exit 1; 36 `generic-api-key` findings. Directory-mode fingerprints differ from historical Git fingerprints and are reported separately; the historical exception list does not broadly suppress them. |
| Positive security regression | Disposable repository, same previously affected proposal file path, 77-entry exception file present, deliberately synthetic/nonfunctional value; one `generic-api-key` finding, its fingerprint not excepted, exit 1. Confirms new findings in an affected path still fail. Disposable repository removed. |
| Policy and report validation | 77 unique fingerprints; exact match across inventory, classification report, `.gitleaksignore`, and history scan delta. Classification counts validated. |
| Local tool checks | `git diff --check` passed. Docker Engine, `actionlint`, and PyYAML unavailable. Local Gitleaks executable was v8.30.1; actual pinned-container execution and read-only mount remain for GitHub-hosted verification. |

An initial attempt to get a clean baseline by supplying an empty ignore file still loaded the repository-root exception file and returned one finding. That was a baseline-method error, not a scanner failure. The corrected baseline used a disposable copy of `.git` without `.gitleaksignore`, then matched all 77 original fingerprints. The post-exception and regression results were produced with the explicit ignore file.

## Interpretation, controls, and limits

A fingerprint exception suppresses one finding identity, generally tied to commit, path, and line; it does not suppress a value, rule, directory, or later finding with a different fingerprint. The security baseline is the reviewed set of 77 known findings for this history scope, not proof that the repository contains no secrets. Gitleaks uses pattern matches and entropy heuristics; neither determines data purpose. False-positive management requires evidence for each occurrence, a minimal exact exception, and a regression that demonstrates new matches still fail.

The post-exception history scan is a negative security test for the 77 reviewed fingerprints (expected exit 0). The disposable fixture is a positive security test (expected exit 1). The workflow remains fail-closed for any finding outside the exception set. Zero findings after exceptions means only that no unexcepted matches were found by this scanner, version, ruleset, and scope; it is not a guarantee that no secret exists.

Review exceptions when Gitleaks version, history, file locations, or fingerprints change. Remove stale entries; require provenance review for each addition; never use wildcard, whole-file, directory, or detector-wide allowlisting. Keep the unknown source Git revision in contract provenance follow-up, separate from credential response.

## Commands and results record

Commands were run from the repository root. Scanner executable: `%TEMP%\fraudlens-gitleaks-audit\gitleaks.exe` (8.30.1). Redacted JSON reports and temporary repositories are under that external temp directory; raw scanner stdout/stderr was withheld.

```powershell
& "$env:TEMP\fraudlens-gitleaks-audit\gitleaks.exe" version
& "$env:TEMP\fraudlens-gitleaks-audit\gitleaks.exe" git --help
git status --short --branch
git rev-parse HEAD
git log --all --follow --format='%H %s' -- specs/002-data-and-risk-scoring/proposals/v2-contract-changes.json
git show --format='commit %H%nsubject %s%nparent %P' --name-only 182d0b290c8819e602fc5d77e8df8e904228b032 --
```

The following scanner invocations were executed by temporary Python harnesses that captured output and parsed redacted JSON. Baseline ran from the disposable full-ref Git copy without the ignore file; history-after ran from the repository with the explicit exception path; current-tree ran against the separate snapshot; regression ran in a disposable repository and was deleted afterward.

```powershell
& "$env:TEMP\fraudlens-gitleaks-audit\gitleaks.exe" git --redact=100 --no-banner --log-opts="--full-history --remotes=origin --tags" --report-format json --report-path "$env:TEMP\fraudlens-gitleaks-audit\baseline-history-77-redacted.json" .
& "$env:TEMP\fraudlens-gitleaks-audit\gitleaks.exe" git --redact=100 --no-banner --gitleaks-ignore-path .gitleaksignore --log-opts="--full-history --remotes=origin --tags" --report-format json --report-path "$env:TEMP\fraudlens-gitleaks-audit\exceptions-history-77-redacted.json" .
& "$env:TEMP\fraudlens-gitleaks-audit\gitleaks.exe" dir --redact=100 --no-banner --gitleaks-ignore-path "$env:TEMP\fraudlens-gitleaks-audit\current-tree\.gitleaksignore" --report-format json --report-path "$env:TEMP\fraudlens-gitleaks-audit\current-tree-77-redacted.json" "$env:TEMP\fraudlens-gitleaks-audit\current-tree"
docker info --format '{{.ServerVersion}}'
```

Python harnesses also validated the 77-way fingerprint set, updated the redacted report, independently recomputed the CRED-002 digest from the baseline source text, and created/removed the same-path synthetic repository. `docker info` confirmed the local Docker Engine was unavailable. The GHCR container execution therefore still requires a hosted workflow run.

## Modified files

- `.gitleaksignore` — 77 exact verified historical fingerprints.
- `.github/workflows/devsecops.yml` — explicit ignore-file argument already added during this remediation; other security controls preserved.
- `docs/cicd/gitleaks-exception-audit.md` — current classifications, results, policy, provenance limitation, and command record.
- `prompts/development/2026-12-17-gitleaks-exception-audit.md` — task record.
- `next_work.md` — progress and next step.
- `%TEMP%\fraudlens-gitleaks-audit\gitleaks-classification-report.json` — redacted classification evidence updated outside the repository.

## Recommendation

**Local Gitleaks remediation: GO** for the 77 reviewed historical findings: the exact exception set clears the original history findings, while same-path regression remains blocking. This recommendation is limited to local Gitleaks behavior. GitHub-hosted container verification is pending, and the unknown source Git revision remains a separate data-provenance limitation.
