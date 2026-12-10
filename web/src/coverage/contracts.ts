export type CoverageStatus = 'complete' | 'partial' | 'missing' | 'pending' | 'failed' | 'not_applicable' | 'unknown';
export const statusLabel = (status: CoverageStatus | null) => status === 'not_applicable' ? 'Not applicable' : status ? status[0].toUpperCase() + status.slice(1) : 'Unknown';
export interface Association { id: string; document_id: string; entity: string; source: string; period_start: string; period_end: string; linked_at: string }
export interface Upload {
  document_id: string; filename: string | null; title: string | null; document_type: string;
  category: 'csv' | 'rag' | 'other'; uploaded_by: string | null; actor_kind: 'human' | 'system' | 'unknown';
  uploaded_at: string | null; size_bytes: number | null; status: CoverageStatus; completed_at: string | null;
  last_processing_at: string | null; last_indexed_at: string | null;
  source_count: number | null; accepted_count: number | null; rejected_count: number | null; duplicate_count: number | null;
  error: string | null; version: string; job_id: string | null; dataset_id: string | null;
  chunk_count: number | null; extraction_status: CoverageStatus | null; chunking_status: CoverageStatus | null;
  embedding_status: CoverageStatus | null; indexing_status: CoverageStatus | null; retrieval_available: boolean | null;
  associations?: Association[];
}
export interface History { contract_version: 1; items: Upload[]; total: number; offset: number; limit: number; rag_source_status: string }
export interface Period {
  id: string; entity: string; label: string; frequency: string; period_start: string; period_end: string;
  required_sources: { source: string; category: string }[]; operations: string[];
  availability: CoverageStatus; processing: CoverageStatus; rag: CoverageStatus; screening: CoverageStatus; overall: CoverageStatus;
  document_ids: string[]; missing_requirements: string[]; unknown_requirements: string[]; reasons: string[];
  executions: { id: string; status: string; prediction_count: number; updated_at_utc: string }[];
  screening_percentage: number | null; last_screening_at: string | null;
}
export interface Periods { contract_version: 1; items: Period[]; total: number; offset: number; limit: number; expectations_configured: boolean; coverage_percentage: number | null; counts: Record<CoverageStatus, number>; rag_source_status: string }
export interface Summary {
  contract_version: 1; total_documents: number; csv_imports: number; rag_documents: number | null;
  processed_documents: number; pending_documents: number; failed_documents: number; partial_documents: number;
  rag_failed_publications: number | null;
  fully_screened_periods: number; partially_screened_periods: number; missing_periods: number;
  coverage_percentage: number | null; last_successful_upload: string | null; last_successful_screening: string | null;
  rag_source_status: string; metrics_scope: string; expectations_configured: boolean;
}
export interface Detail { contract_version: 1; document: Upload; associations: Association[]; validation_errors: Record<string, number>; audit: { id: number; event_type: string; occurred_at: string; previous_status: string | null; new_status: string | null; actor_kind: string; user_id: string | null; reason: string | null }[] }

const statuses = new Set(['complete', 'partial', 'missing', 'pending', 'failed', 'not_applicable', 'unknown']);
function invalid(): never { throw new Error('Invalid coverage response'); }
function object(value: unknown): Record<string, unknown> { if (!value || typeof value !== 'object' || Array.isArray(value)) invalid(); return value as Record<string, unknown>; }
function integer(value: unknown) { if (!Number.isSafeInteger(value) || (value as number) < 0) invalid(); }
function text(value: unknown, nullable = false) { if (nullable && value === null) return; if (typeof value !== 'string' || value.length > 1000) invalid(); }
function date(value: unknown) { if (value === null) return; text(value); if (!Number.isFinite(Date.parse(value as string)) || !(value as string).endsWith('Z')) invalid(); }
function percentage(value: unknown) { if (value !== null && (typeof value !== 'number' || !Number.isFinite(value) || value < 0 || value > 100)) invalid(); }
function status(value: unknown, nullable = false) { if (nullable && value === null) return; if (typeof value !== 'string' || !statuses.has(value)) invalid(); }
function texts(value: unknown) { if (!Array.isArray(value) || value.some(v => typeof v !== 'string')) invalid(); }
function version(value: Record<string, unknown>) { if (value.contract_version !== 1) invalid(); }
function associations(value: unknown) {
  if (!Array.isArray(value)) invalid();
  for (const entry of value) { const a = object(entry); for (const key of ['id', 'document_id', 'entity', 'source']) text(a[key]); for (const key of ['period_start', 'period_end', 'linked_at']) date(a[key]); }
}
function upload(value: unknown) {
  const d = object(value);
  for (const key of ['document_id', 'document_type', 'version']) text(d[key]);
  for (const key of ['filename', 'title', 'uploaded_by', 'error', 'job_id', 'dataset_id']) text(d[key], true);
  if (!['csv', 'rag', 'other'].includes(String(d.category)) || !['unknown', 'human', 'system'].includes(String(d.actor_kind))) invalid();
  for (const key of ['uploaded_at', 'completed_at', 'last_processing_at', 'last_indexed_at']) date(d[key]);
  for (const key of ['size_bytes', 'source_count', 'accepted_count', 'rejected_count', 'duplicate_count', 'chunk_count']) if (d[key] !== null) integer(d[key]);
  status(d.status);
  for (const key of ['extraction_status', 'chunking_status', 'embedding_status', 'indexing_status']) status(d[key], true);
  if (d.retrieval_available !== null && typeof d.retrieval_available !== 'boolean') invalid();
  if (d.associations !== undefined) associations(d.associations);
}
function page(value: Record<string, unknown>) {
  version(value); integer(value.total); integer(value.offset); integer(value.limit);
  if ((value.limit as number) < 1 || (value.limit as number) > 100 || !Array.isArray(value.items)
      || value.items.length > (value.limit as number) || value.items.length > (value.total as number)) invalid();
  text(value.rag_source_status);
}
export function decodeHistory(value: unknown): History {
  const d = object(value); page(d); (d.items as unknown[]).forEach(upload); return value as History;
}
export function decodePeriods(value: unknown): Periods {
  const d = object(value); page(d); percentage(d.coverage_percentage);
  if (typeof d.expectations_configured !== 'boolean') invalid();
  const counts = object(d.counts); statuses.forEach(key => integer(counts[key]));
  for (const entry of d.items as unknown[]) {
    const p = object(entry);
    for (const key of ['id', 'entity', 'label', 'frequency']) text(p[key]);
    for (const key of ['period_start', 'period_end', 'last_screening_at']) date(p[key]);
    for (const key of ['availability', 'processing', 'rag', 'screening', 'overall']) status(p[key]);
    for (const key of ['operations', 'document_ids', 'missing_requirements', 'unknown_requirements', 'reasons']) texts(p[key]);
    percentage(p.screening_percentage);
    if (!Array.isArray(p.required_sources) || !Array.isArray(p.executions)) invalid();
    for (const source of p.required_sources) { const s = object(source); text(s.source); if (!['csv', 'rag', 'other'].includes(String(s.category))) invalid(); }
    for (const execution of p.executions) { const e = object(execution); text(e.id); text(e.status); integer(e.prediction_count); date(e.updated_at_utc); }
  }
  return value as Periods;
}
export function decodeSummary(value: unknown): Summary {
  const d = object(value); version(d);
  for (const key of ['total_documents', 'csv_imports', 'processed_documents', 'pending_documents', 'failed_documents', 'partial_documents', 'fully_screened_periods', 'partially_screened_periods', 'missing_periods']) integer(d[key]);
  if (d.rag_documents !== null) integer(d.rag_documents);
  if (d.rag_failed_publications !== null) integer(d.rag_failed_publications);
  percentage(d.coverage_percentage); date(d.last_successful_upload); date(d.last_successful_screening);
  text(d.rag_source_status); text(d.metrics_scope); if (typeof d.expectations_configured !== 'boolean') invalid();
  return value as Summary;
}
export function decodeDetail(value: unknown): Detail {
  const d = object(value); version(d); upload(d.document); associations(d.associations);
  const errors = object(d.validation_errors); Object.values(errors).forEach(integer);
  if (!Array.isArray(d.audit)) invalid();
  for (const entry of d.audit) { const e = object(entry); integer(e.id); text(e.event_type); date(e.occurred_at); text(e.actor_kind); for (const key of ['previous_status', 'new_status', 'user_id', 'reason']) text(e[key], true); }
  return value as Detail;
}
