# Feature: Data Coverage, Upload History & Screening Overview

## Objective

Implement a new dedicated page called **Data Coverage & Upload History** within the existing application.

The purpose of this page is to provide complete visibility into:

- Who uploaded which document.
- When documents were uploaded.
- Which CSV files were imported.
- Which documents were ingested into RAG.
- Which periods have been screened.
- Which periods are fully covered, partially covered, or missing.
- Whether uploaded data has been successfully processed and is available for use.

## 1. Repository Analysis

Before implementing anything, inspect the existing codebase and identify:

- Frontend architecture and existing UI components.
- Backend architecture and API conventions.
- Database schema and existing models.
- Authentication and user management.
- CSV upload and processing pipelines.
- Document upload mechanisms.
- RAG ingestion and indexing pipelines.
- Existing screening workflows.
- How reporting and screening periods are currently represented.
- Existing audit logs and processing metadata.

Reuse existing functionality wherever possible. Do not introduce duplicate models, services, or processing pipelines.

## 2. Overview Dashboard

Create a new page accessible through the existing navigation.

Display summary cards for:

- Total uploaded documents.
- Total CSV imports.
- Total RAG documents.
- Successfully processed documents.
- Pending documents.
- Failed documents.
- Fully screened periods.
- Partially screened periods.
- Missing periods.
- Overall screening coverage percentage.
- Last successful upload.
- Last successful screening.

All metrics must be calculated from actual backend data.

## 3. Upload History

Implement a searchable, filterable, sortable, and paginated upload history table.

Display the following information where applicable:

- Document ID.
- Original filename.
- Document type.
- Upload category: CSV, RAG, or other.
- Uploaded by.
- Upload date and time.
- Associated entity, organization, or project.
- Reporting period start.
- Reporting period end.
- File size.
- Processing status.
- Processing completion time.
- Number of imported records.
- Number of rejected records.
- Error details.
- Document version.
- Available document actions.

Support filtering by uploader, date range, document type, reporting period, entity, and processing status.

Historical uploads without reliable uploader information must be displayed as unknown rather than assigned to an arbitrary user.

## 4. CSV Import Monitoring

Provide a dedicated CSV imports view containing:

- Original filename.
- Uploaded by.
- Upload timestamp.
- Associated reporting period.
- Total rows.
- Successfully imported rows.
- Failed or rejected rows.
- Duplicate rows, where supported.
- Validation errors.
- Import status.
- Last processing timestamp.

Allow authorized users to inspect import details and identify why an import failed or was only partially successful.

## 5. RAG Document Monitoring

Provide a dedicated RAG ingestion view containing:

- Document name and type.
- Uploaded by.
- Upload timestamp.
- Associated entity and reporting period.
- Ingestion status.
- Text extraction status.
- Chunking status.
- Embedding status.
- Indexing status.
- Number of chunks, where available.
- Last successful indexing timestamp.
- Error details.
- Whether the document is currently available for retrieval.

Clearly distinguish between documents that have merely been uploaded and documents that have been successfully indexed and are available to RAG.

Do not expose sensitive document content, credentials, or internal infrastructure secrets.

## 6. Screening Period Coverage

Implement a visual overview of screening coverage across reporting periods.

Support monthly, quarterly, and yearly views where compatible with the existing domain model.

For each period, display:

- Expected data sources.
- Available documents.
- Missing documents.
- CSV availability.
- RAG availability.
- Screening status.
- Screening completion percentage.
- Last screening date.
- Screening execution history.
- Responsible user, where available.

Use the following coverage statuses:

- Complete.
- Partial.
- Missing.
- Pending.
- Failed.
- Not applicable.
- Unknown.

A period must not be marked as complete solely because a document was uploaded.

Distinguish between:

1. Data availability.
2. Data processing completeness.
3. RAG indexing completeness.
4. Screening execution completeness.

## 7. Coverage Matrix

Implement a coverage matrix that allows users to quickly identify gaps across reporting periods.

Suggested layout:

| Period | Expected data | CSV | RAG | Screening | Overall |
|---|---|---|---|---|---|
| January | Available | Complete | Indexed | Complete | Complete |
| February | Partial | Complete | Missing | Partial | Partial |
| March | Missing | Missing | Missing | Not started | Missing |

The example above is illustrative only. Production values must come from the backend.

Allow users to click individual cells or periods to inspect the underlying documents, missing requirements, processing errors, and screening records.

Use accessible status indicators with both colors and text labels.

## 8. Missing Data Detection

Implement a reliable mechanism for identifying missing data.

Determine expected documents and screening requirements using existing business rules, configuration, or domain models.

If no expected-data configuration currently exists, introduce a minimal configurable mechanism defining:

- Expected reporting frequency.
- Required document categories.
- Required data sources.
- Applicable entities.
- Expected reporting periods.
- Required screening operations.

Identify:

- Entirely missing reporting periods.
- Missing required documents.
- Missing CSV imports.
- Missing RAG documents.
- Uploaded but unprocessed documents.
- Failed imports.
- Failed RAG ingestion.
- Incomplete screening.
- Outdated screening following relevant data changes.

Do not classify a document or period as missing unless it is actually expected.

Where expectations cannot be determined, use an unknown status.

## 9. Audit Trail

Ensure upload and processing activities are traceable.

Capture or reuse the following metadata:

- User ID.
- Document ID.
- Event type.
- Event timestamp.
- Associated reporting period.
- Previous status.
- New status.
- Processing outcome.
- Relevant error information.

Record the authenticated user server-side.

Preserve historical upload information when documents are replaced, updated, or deleted, subject to existing retention and privacy requirements.

Distinguish human uploads from automated system imports.

## 10. Backend and Database

Implement the necessary backend services, queries, APIs, and database migrations.

Requirements:

- Reuse existing database models where possible.
- Maintain backward compatibility.
- Avoid destructive migrations.
- Support historical records with incomplete metadata.
- Avoid N+1 queries.
- Implement server-side filtering and pagination.
- Add appropriate database indexes.
- Calculate coverage consistently using a centralized service.
- Respect existing authorization and tenant isolation.
- Return meaningful processing and coverage statuses.

Do not fabricate historical audit information during migration.

## 11. Frontend and User Experience

Follow the existing application's design system.

Organize the page into the following sections or tabs:

- Overview.
- Upload History.
- CSV Imports.
- RAG Documents.
- Screening Coverage.
- Missing Data.

Include:

- Global entity and reporting period filters.
- Search functionality.
- Date range selection.
- Status filters.
- Coverage matrix.
- Document detail drawer or modal.
- Loading states.
- Empty states.
- Error states.
- Responsive layouts.
- Accessible status indicators.

Where appropriate, allow authorized users to export filtered upload history and coverage reports as CSV.

## 12. Testing

Implement comprehensive tests covering:

- Upload attribution.
- Upload timestamp accuracy.
- CSV processing status.
- RAG indexing status.
- Reporting period calculations.
- Missing data detection.
- Partial coverage detection.
- Complete coverage detection.
- Unknown historical metadata.
- Duplicate uploads.
- Document replacements.
- Failed processing.
- Screening invalidation following relevant data updates.
- Authorization and tenant isolation.
- API filtering and pagination.
- Frontend rendering and interactions.

## 13. Acceptance Criteria

The feature is complete when:

- Users can determine who uploaded each document and when.
- Users can distinguish CSV uploads from RAG documents.
- Users can determine whether documents were successfully processed.
- Users can identify which reporting periods have been screened.
- Users can distinguish complete, partial, missing, and unknown periods.
- Users can identify exactly which expected documents or screening operations are missing.
- Users can drill down from coverage summaries into underlying records.
- All dashboard metrics are based on actual data.
- Existing upload, RAG, and screening functionality continues working.
- Authorization and data isolation are enforced.
- Relevant automated tests pass.

## 14. Spec Kit Execution Instructions

Use the existing Spec Kit workflow.

1. Inspect the repository and project constitution.
2. Run the equivalent of `/speckit.specify` to create the feature specification.
3. Use `/speckit.clarify` to resolve material ambiguities that cannot be answered through repository inspection.
4. Run `/speckit.plan` to produce the technical implementation plan, architecture, data model, API contracts, and migration strategy.
5. Run `/speckit.tasks` to generate granular, dependency-ordered implementation tasks.
6. Run `/speckit.analyze` to verify consistency between the specification, plan, and tasks.
7. Run `/speckit.implement` to implement the approved specification.
8. Execute relevant tests, linting, type checking, and build verification.
9. Update project documentation.

If Spec Kit commands are not directly available in Codex, locate and follow their corresponding repository instructions and templates.

Do not stop after generating the specification or task list. Continue through implementation unless a genuine blocker requires clarification.

## 15. Task Organization

Organize tasks into the following phases:

- Phase 1: Repository discovery and specification.
- Phase 2: Database and audit metadata.
- Phase 3: Backend coverage calculation and APIs.
- Phase 4: CSV and RAG processing integration.
- Phase 5: Screening coverage and missing data detection.
- Phase 6: Frontend dashboard and detailed views.
- Phase 7: Authorization, security, and performance.
- Phase 8: Automated testing and documentation.

Each task must include a unique ID, description, affected files, dependencies, and verifiable completion criteria.

Mark independent tasks as parallelizable where appropriate.

## 16. Implementation Constraints

- Do not hardcode dashboard metrics.
- Do not use mock data in production.
- Do not invent historical uploader information.
- Do not assume that uploaded means processed.
- Do not assume that processed means screened.
- Do not assume that missing data is expected without supporting business rules.
- Do not unnecessarily refactor unrelated functionality.
- Follow existing architectural conventions.
- Preserve backward compatibility.
- Prefer reusable services and components.
- Document assumptions and unresolved limitations.

## Final Deliverables

Provide:

- Feature specification.
- Technical implementation plan.
- Data model and API contracts.
- Detailed tasks.md.
- Implemented frontend and backend.
- Database migrations, if required.
- Automated tests.
- Documentation.
- Summary of changed files.
- Verification results.
- Remaining limitations or follow-up tasks.
