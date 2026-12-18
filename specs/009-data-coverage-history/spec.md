# Feature Specification: Data Coverage & Upload History

**Feature Branch**: `feature/document-provenance-overview`
**Created**: 2026-12-10
**Status**: Ready for implementation; human review pending
**Input**: [Original request](../../prompts/development/2026-12-10-data-coverage-history.md)

## User Scenarios & Testing

### User Story 1 - Trace uploads and processing (Priority: P1)

Analysts find CSV imports and RAG documents, provenance, processing outcomes and safe details.
**Why**: Existing uploads are hard to rediscover.
**Independent test**: Submit/process a synthetic CSV and find its actual receipt after reopening.

Acceptance scenarios:
1. A named CSV shows its filename, server receipt time, size, counts/status and unknown uploader unless identity is verified.
2. Historical absent filenames, dates and actors remain unknown. Reviewer identity is never uploader identity.
3. Published RAG documents are distinct from CSV uploads; retrieval readiness requires active configuration and passages.
4. Failed/partial imports show safe reason codes and rejected counts.
5. Search/filter/sort/pagination operate across backend records, not just the visible page.

### User Story 2 - Find expected gaps (Priority: P1)

Analysts configure entity/source/category/period expectations and inspect availability, processing, indexing and screening separately.
**Why**: Absence alone does not prove a requirement exists.
**Independent test**: Configure monthly periods with none, some and all required input/execution evidence.

Acceptance scenarios:
1. Without expectations, coverage is unknown and no period is declared missing.
2. Expected absent sources are missing, queued data is pending, rejected rows mean partial processing and failures remain failed.
3. Complete requires every source and required screening on current versions; new relevant data invalidates prior screening.
4. Monthly/quarterly/annual views preserve missing constituents; non-required categories are not applicable.
5. Period details expose requirements, documents, errors and execution history; Missing Data shows exact unsatisfied requirements.

### User Story 3 - Inspect and export overview (Priority: P2)

Analysts see backend totals and export filtered history/coverage.
**Independent test**: Reconcile totals across pages and formula-safe CSV exports.

Acceptance scenarios:
1. Summary shows document/category/status/period totals, coverage percentage and latest actual success times.
2. Category, uploader, date, type, period, entity, status and search filters share the same scope as details and export.
3. Loading/empty/disabled/error states are explicit; keyboard users navigate sections, pages and details with textual status indicators.

### Edge Cases

Idempotent retries preserve attribution; identical bytes with a new request remain separate events.
Versions/replacements retain prior evidence. Unknown dates cannot match explicit date filters.
Empty files cannot prove coverage. Overlapping intervals cannot prove full coverage.
Unassociated historical data cannot be assigned an entity. Unavailable stores mean unknown.
Exports neutralize formulas. No raw document/account content, paths, exceptions or secrets appear.

## Requirements

### Functional Requirements

- **FR-001**: Add navigation and Overview, Upload History, CSV Imports, RAG Documents, Screening Coverage and Missing Data sections.
- **FR-002**: Calculate all metrics over persisted filtered data; unavailable values are null with a reason.
- **FR-003**: Expose safe applicable provenance, category/type, entity/period, size, completion, counts, errors, version and detail actions.
- **FR-004**: Store server receipt timestamps and verified server identity only; reject client attribution; keep historical unknowns.
- **FR-005**: Implement backend search, filters, stable sorting and bounded pagination.
- **FR-006**: Reuse CSV jobs, datasets, quality counts and preparation/prediction evidence.
- **FR-007**: Reuse corpus documents/passages/configuration; distinguish extraction, chunking, embedding, indexing and retrieval readiness.
- **FR-008**: Configure explicit expected frequency/entities/sources/categories/periods/screening operations; no default expectations.
- **FR-009**: Centralize complete/partial/missing/pending/failed/not applicable/unknown calculations across distinct availability/processing/RAG/execution dimensions.
- **FR-010**: Expose exact missing requirements, stale screening and execution history; monthly/quarterly/yearly aggregation cannot hide gaps.
- **FR-011**: Preserve upload and processing audit events, server actor provenance, times, prior/new status, outcome and safe reason.
- **FR-012**: Use additive migrations, indexes and bulk queries; preserve old records and incomplete metadata.
- **FR-013**: Enforce current local workspace scope for all routes/details/exports; reject forged identity/scope selectors and remote hosts.
- **FR-014**: Export filtered history/coverage as formula-safe CSV.
- **FR-015**: Provide responsive accessible detail, loading, empty and error states.
- **FR-016**: Use intended RED then GREEN tests for critical behavior, negative contracts, isolation, invalidation and UI interactions.

### Key Entities

Existing CSV job/corpus document version; provenance metadata; audit transition; explicit period expectation; required source; existing prediction execution; coverage projection.
Entity is an organizational label in one local workspace, not an access-control tenant.

## Success Criteria

### Measurable Outcomes

- **SC-001**: Every test upload is discoverable after reopening without reupload.
- **SC-002**: Every unknown-provenance fixture stays unknown; client identity never becomes verified attribution.
- **SC-003**: All seven states and stale executions agree with configured evidence; no uploaded-only period is complete.
- **SC-004**: Filtered totals, pages and exports reconcile exactly.
- **SC-005**: Remote/scope-forging requests fail; no source content, credentials or paths are disclosed.
- **SC-006**: Relevant regression tests, lint, typecheck and build pass; report human/browser review separately.

## Assumptions

Discovery found no login, verified principal, tenant model, HTTP RAG upload or reporting calendar.
Keep the existing local educational workspace boundary. CSV browser actors are unknown; CLI corpus publication is a system import with human initiator unknown. Analyst configuration is not authentication. Future verified middleware may supply identity; this feature adds no invented login system.

Supported screening is existing CSV model prediction over an explicitly associated preparation interval. Case investigation does not prove whole-period screening. Warm-up/rejected rows prevent full-screening claims. RAG procedures are shared knowledge; require explicit associations for period evidence. Lexical retrieval needs no embeddings (not applicable); do not infer semantic index readiness.

Local operators configure expectations and document associations through guarded API/UI. UTC intervals are half-open. No model, restricted labels or provider calls are needed for fixture work.

## Clarification scan - 2026-12-10

Scope, identity, lifecycle, period semantics and unknown-store behavior resolved from repository evidence and the request's unknown fallback. No critical ambiguity requires a user decision.
