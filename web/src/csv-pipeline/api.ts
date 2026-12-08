import { decodeCsvJob, decodeCsvRowPage, decodeQualityReport, type CsvJob, type CsvRowPage, type QualityReport } from './contracts';

const API = '/api/csv-pipeline/v1';
const CLIENT_HEADER = 'csv-ui-v1';

export class CsvPipelineApiError extends Error {
  constructor(readonly code: string) {
    super(safeMessages[code] ?? 'The CSV service could not complete that request.');
  }
}

const safeMessages: Record<string, string> = {
  pipeline_disabled: 'CSV quality processing is not enabled.',
  origin_not_allowed: 'This page is not allowed to submit CSV files.',
  client_not_allowed: 'This page is not allowed to submit CSV files.',
  unsupported_media_type: 'Choose a CSV file to continue.',
  source_too_large: 'The CSV file exceeds the 10 MiB upload limit.',
  invalid_request: 'The CSV request is invalid. Check the file and try again.',
  idempotency_conflict: 'This upload conflicts with an earlier request. Choose the file again.',
  queue_full: 'The CSV queue is busy. Try again shortly.',
  storage_unavailable: 'CSV processing is temporarily unavailable. Try again shortly.',
  not_found: 'The saved CSV result is no longer available.',
  job_not_retryable: 'This CSV job cannot be retried.',
};

function key(): string {
  return crypto.randomUUID();
}

async function json(response: Response): Promise<unknown> {
  if (!response.headers.get('content-type')?.toLowerCase().includes('application/json')) {
    throw new CsvPipelineApiError('invalid_response');
  }
  try {
    return await response.json();
  } catch {
    throw new CsvPipelineApiError('invalid_response');
  }
}

async function request(path: string, init?: RequestInit): Promise<unknown> {
  let response: Response;
  try {
    response = await fetch(`${API}${path}`, init);
  } catch {
    throw new CsvPipelineApiError('network_error');
  }
  const value = await json(response);
  if (!response.ok) {
    if (typeof value === 'object' && value !== null && !Array.isArray(value)) {
      const envelope = value as Record<string, unknown>;
      const error = envelope.error;
      if (typeof error === 'object' && error !== null && !Array.isArray(error)) {
        const details = error as Record<string, unknown>;
        if (typeof details.code === 'string' && typeof details.message === 'string' && typeof details.retryable === 'boolean') {
          throw new CsvPipelineApiError(details.code);
        }
      }
    }
    throw new CsvPipelineApiError('invalid_response');
  }
  return value;
}

function mutationHeaders(idempotencyKey: string, contentType?: string): HeadersInit {
  return {
    'X-FraudLens-Client': CLIENT_HEADER,
    'Idempotency-Key': idempotencyKey,
    ...(contentType ? { 'Content-Type': contentType } : {}),
  };
}

export async function uploadCsv(file: File, idempotencyKey = key()): Promise<{ job_id: string; status: string; dataset_id: null }> {
  if (file.type && file.type !== 'text/csv' && !file.name.toLowerCase().endsWith('.csv')) {
    throw new CsvPipelineApiError('unsupported_media_type');
  }
  const value = await request('/uploads', {
    method: 'POST',
    headers: {
      ...mutationHeaders(idempotencyKey, 'text/csv'),
      'X-CSV-Schema': 'csv-transactions-v1',
      'X-Synthetic-Data': 'true',
    },
    body: file,
  });
  if (typeof value !== 'object' || value === null || Array.isArray(value)) throw new CsvPipelineApiError('invalid_response');
  const receipt = value as Record<string, unknown>;
  if (Object.keys(receipt).length !== 3 || !('job_id' in receipt) || !('status' in receipt) || !('dataset_id' in receipt) ||
      typeof receipt.job_id !== 'string' || !['queued', 'running', 'succeeded'].includes(String(receipt.status)) || receipt.dataset_id !== null) {
    throw new CsvPipelineApiError('invalid_response');
  }
  return receipt as { job_id: string; status: string; dataset_id: null };
}

export async function getCsvJob(jobId: string): Promise<CsvJob> {
  return decodeCsvJob(await request(`/jobs/${encodeURIComponent(jobId)}`));
}

export async function getQualityReport(datasetId: string): Promise<QualityReport> {
  return decodeQualityReport(await request(`/datasets/${encodeURIComponent(datasetId)}/quality`));
}

export async function getCsvRows(datasetId: string, offset = 0, limit = 100): Promise<CsvRowPage> {
  if (!Number.isSafeInteger(offset) || offset < 0 || !Number.isSafeInteger(limit) || limit < 1 || limit > 500) {
    throw new CsvPipelineApiError('invalid_response');
  }
  const query = new URLSearchParams({ offset: String(offset), limit: String(limit) });
  return decodeCsvRowPage(await request(`/datasets/${encodeURIComponent(datasetId)}/rows?${query}`));
}

export async function retryCsvJob(jobId: string, idempotencyKey = key()): Promise<{ job_id: string; status: string; dataset_id: string | null }> {
  const value = await request(`/jobs/${encodeURIComponent(jobId)}/retry`, {
    method: 'POST', headers: mutationHeaders(idempotencyKey, 'application/json'), body: '{}',
  });
  if (typeof value !== 'object' || value === null || Array.isArray(value)) throw new CsvPipelineApiError('invalid_response');
  const receipt = value as Record<string, unknown>;
  if (Object.keys(receipt).length !== 3 || receipt.job_id !== jobId ||
      !['queued', 'running', 'succeeded', 'failed', 'blocked'].includes(String(receipt.status)) ||
      !(receipt.dataset_id === null || typeof receipt.dataset_id === 'string')) throw new CsvPipelineApiError('invalid_response');
  return receipt as { job_id: string; status: string; dataset_id: string | null };
}
