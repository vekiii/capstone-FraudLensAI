export type JobStatus = 'queued' | 'running' | 'succeeded' | 'blocked' | 'failed';
export type RowOutcome = 'accepted' | 'rejected' | 'duplicate';

export type QualityCounts = {
  source_count: number;
  accepted_count: number;
  rejected_count: number;
  duplicate_count: number;
};

export type CsvJob = {
  job_id: string;
  kind: 'quality' | 'preparation' | 'prediction' | 'monitoring';
  status: JobStatus;
  stage: string;
  attempt: number;
  reason: string | null;
  dataset_id: string | null;
  run_id: string | null;
  counts: QualityCounts | null;
  created_at: string;
  updated_at: string;
};

export type QualityReport = {
  dataset_id: string;
  empty: boolean;
  counts: QualityCounts;
  reason_counts: Record<string, number>;
  quality_digest: string;
};

export type CsvRow = {
  dataset_id: string;
  record_number: number;
  event_id: string | null;
  outcome: RowOutcome;
  primary_reason: string | null;
};

export type CsvRowPage = { items: CsvRow[]; total: number; offset: number; limit: number };

export class CsvPipelineContractError extends Error {
  constructor() { super('The CSV service returned an invalid response.'); }
}

const jobKeys = ['job_id', 'kind', 'status', 'stage', 'attempt', 'reason', 'dataset_id', 'run_id', 'counts', 'created_at', 'updated_at'];
const countKeys = ['source_count', 'accepted_count', 'rejected_count', 'duplicate_count'];
const reasonCodes = new Set([
  'COLUMN_COUNT', 'INVALID_EVENT_ID', 'INVALID_TIMESTAMP', 'INVALID_SENDER_BANK',
  'INVALID_SENDER_ACCOUNT', 'INVALID_RECEIVER_BANK', 'INVALID_RECEIVER_ACCOUNT',
  'INVALID_AMOUNT_RECEIVED', 'INVALID_RECEIVING_CURRENCY', 'INVALID_AMOUNT_PAID',
  'INVALID_PAYMENT_CURRENCY', 'INVALID_PAYMENT_FORMAT', 'RESERVED_CATEGORY',
  'DUPLICATE_IDENTICAL', 'EVENT_ID_CONFLICT',
]);
const jobReasonCodes = new Set([...reasonCodes, 'EMPTY_FILE', 'UNSUPPORTED_MEDIA_TYPE', 'FILE_TOO_LARGE', 'ROW_LIMIT',
  'FIELD_LIMIT', 'INVALID_ENCODING', 'INVALID_HEADER', 'FORBIDDEN_COLUMN', 'MALFORMED_CSV', 'STAGE_TIMEOUT',
  'INSUFFICIENT_STORAGE', 'STORAGE_PREFLIGHT_FAILED', 'RESOURCE_LIMIT_UNAVAILABLE', 'SOURCE_UNAVAILABLE',
  'STAGE_FAILED', 'LEASE_EXPIRED', 'ATTEMPT_LIMIT']);

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function closed(value: Record<string, unknown>, keys: string[]): void {
  if (Object.keys(value).length !== keys.length || Object.keys(value).some((key) => !keys.includes(key)) || keys.some((key) => !(key in value))) {
    throw new CsvPipelineContractError();
  }
}

function uuid(value: unknown): value is string {
  return typeof value === 'string' && /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(value);
}

function digest(value: unknown): value is string {
  return typeof value === 'string' && /^[0-9a-f]{64}$/.test(value);
}

function nonnegativeInt(value: unknown): value is number {
  return Number.isSafeInteger(value) && Number(value) >= 0;
}

function decodeCounts(value: unknown): QualityCounts {
  if (!record(value)) throw new CsvPipelineContractError();
  closed(value, countKeys);
  if (!countKeys.every((key) => nonnegativeInt(value[key]))) throw new CsvPipelineContractError();
  const counts = value as unknown as QualityCounts;
  if (counts.source_count !== counts.accepted_count + counts.rejected_count + counts.duplicate_count) throw new CsvPipelineContractError();
  return {
    source_count: Number(counts.source_count),
    accepted_count: Number(counts.accepted_count),
    rejected_count: Number(counts.rejected_count),
    duplicate_count: Number(counts.duplicate_count),
  };
}

function utcTimestamp(value: unknown): value is string {
  return typeof value === 'string' && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$/.test(value) && Number.isFinite(Date.parse(value));
}

export function decodeCsvJob(value: unknown): CsvJob {
  if (!record(value)) throw new CsvPipelineContractError();
  closed(value, jobKeys);
  if (!uuid(value.job_id) || !['quality', 'preparation', 'prediction', 'monitoring'].includes(String(value.kind)) ||
      !['queued', 'running', 'succeeded', 'blocked', 'failed'].includes(String(value.status)) ||
      typeof value.stage !== 'string' || value.stage.length < 1 || value.stage.length > 64 ||
      !nonnegativeInt(value.attempt) || !(value.reason === null || (typeof value.reason === 'string' && jobReasonCodes.has(value.reason))) ||
      !(value.dataset_id === null || uuid(value.dataset_id)) || !(value.run_id === null || uuid(value.run_id)) ||
      !(value.counts === null || record(value.counts)) || !utcTimestamp(value.created_at) || !utcTimestamp(value.updated_at)) {
    throw new CsvPipelineContractError();
  }
  const counts = value.counts === null ? null : decodeCounts(value.counts);
  return { ...value, counts } as CsvJob;
}

export function decodeQualityReport(value: unknown): QualityReport {
  if (!record(value)) throw new CsvPipelineContractError();
  closed(value, ['dataset_id', 'empty', 'counts', 'reason_counts', 'quality_digest']);
  if (!uuid(value.dataset_id) || typeof value.empty !== 'boolean' || !record(value.reason_counts) || !digest(value.quality_digest)) {
    throw new CsvPipelineContractError();
  }
  const reasonCounts: Record<string, number> = {};
  for (const [reason, count] of Object.entries(value.reason_counts)) {
    if (!reasonCodes.has(reason) || !nonnegativeInt(count)) throw new CsvPipelineContractError();
    reasonCounts[reason] = count;
  }
  return { dataset_id: value.dataset_id, empty: value.empty, counts: decodeCounts(value.counts), reason_counts: reasonCounts, quality_digest: value.quality_digest };
}

function decodeRow(value: unknown): CsvRow {
  if (!record(value)) throw new CsvPipelineContractError();
  closed(value, ['dataset_id', 'record_number', 'event_id', 'outcome', 'primary_reason']);
  if (!uuid(value.dataset_id) || !Number.isSafeInteger(value.record_number) || Number(value.record_number) < 1 ||
      !(value.event_id === null || (typeof value.event_id === 'string' && /^[A-Za-z0-9._-]{1,64}$/.test(value.event_id))) ||
      !['accepted', 'rejected', 'duplicate'].includes(String(value.outcome)) ||
      !(value.primary_reason === null || (typeof value.primary_reason === 'string' && reasonCodes.has(value.primary_reason)))) {
    throw new CsvPipelineContractError();
  }
  if ((value.outcome === 'accepted' && value.primary_reason !== null) ||
      (value.outcome === 'rejected' && (value.primary_reason === null || value.primary_reason === 'DUPLICATE_IDENTICAL')) ||
      (value.outcome === 'duplicate' && value.primary_reason !== 'DUPLICATE_IDENTICAL')) throw new CsvPipelineContractError();
  return value as CsvRow;
}

export function decodeCsvRowPage(value: unknown): CsvRowPage {
  if (!record(value)) throw new CsvPipelineContractError();
  closed(value, ['items', 'total', 'offset', 'limit']);
  if (!Array.isArray(value.items) || !nonnegativeInt(value.total) || !nonnegativeInt(value.offset) ||
      !Number.isSafeInteger(value.limit) || Number(value.limit) < 1 || Number(value.limit) > 500 || value.items.length > Number(value.limit) ||
      Number(value.offset) + value.items.length > Number(value.total)) throw new CsvPipelineContractError();
  const items = value.items.map(decodeRow);
  return { items, total: Number(value.total), offset: Number(value.offset), limit: Number(value.limit) };
}
