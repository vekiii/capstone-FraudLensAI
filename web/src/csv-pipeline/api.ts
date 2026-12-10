import { decodeCsvJob, decodeCsvRowPage, decodeQualityReport, decodePreparationRun, decodePredictionPage, decodeFeaturePage, decodeReleaseReadiness, decodePredictionLineage, decodePredictionReplay, type CsvJob, type CsvRowPage, type QualityReport, type PreparationRun, type PredictionPage, type FeatureRecordPage, type ReleaseReadiness, type PredictionLineage, type PredictionReplay } from './contracts';
import { decodeCalibrationEvaluation, type CalibrationEvaluation } from './contracts';
import { decodeMonitoring, decodeMonitoringSubmission, decodeOperations } from './contracts';

const API = '/api/csv-pipeline/v1';
const CLIENT_HEADER = 'csv-ui-v1';

export class CsvPipelineApiError extends Error {
  constructor(readonly code: string) {
    super(safeMessages[code] ?? 'The CSV service could not complete that request.');
  }
}

const safeMessages: Record<string, string> = {
  invalid_response: 'The CSV service returned an invalid response.',
  version_mismatch: 'The reference is incompatible with the target version.',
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
  scoring_ineligible: 'Preparation is incomplete or its coverage does not permit scoring.',
  model_unavailable: 'The approved model is unavailable; no scores were produced.',
  pipeline_unavailable: 'The approved model runtime is unavailable; no scores were produced.',
  not_ready: 'This result is not ready to display.',
};

export async function requestMonitoring(runId: string, referenceId: string, predictionRunId: string | null = null) {
  const path = predictionRunId ? `/prediction-runs/${encodeURIComponent(predictionRunId)}` : `/runs/${encodeURIComponent(runId)}`;
  return decodeMonitoringSubmission(await request(`${path}/monitoring`, {
    method: 'POST', headers: mutationHeaders(key(), 'application/json'), body: JSON.stringify({ reference_id: referenceId }),
  }));
}
export async function getMonitoring(id: string) {
  return decodeMonitoring(await request(`/monitoring/${encodeURIComponent(id)}`));
}
export async function getOperations() {
  return decodeOperations(await request('/operations?limit=20'));
}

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

const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
const ALLOWED_CSV_TYPES = new Set(['', 'text/csv', 'application/vnd.ms-excel', 'text/plain']);

export async function uploadCsv(file: File, idempotencyKey = key()): Promise<{ job_id: string; status: string; dataset_id: null }> {
  const mediaType = file.type.split(';', 1)[0].trim().toLowerCase();
  if (!file.name.toLowerCase().endsWith('.csv') || !ALLOWED_CSV_TYPES.has(mediaType)) {
    throw new CsvPipelineApiError('unsupported_media_type');
  }
  if (file.size === 0) {
    throw new CsvPipelineApiError('invalid_request');
  }
  if (file.size > MAX_UPLOAD_BYTES) {
    throw new CsvPipelineApiError('source_too_large');
  }
  const value = await request('/uploads', {
    method: 'POST',
    headers: {
      ...mutationHeaders(idempotencyKey, 'text/csv'),
      'X-CSV-Schema': 'csv-transactions-v1',
      'X-Synthetic-Data': 'true',
      'X-Upload-Filename': encodeURIComponent(file.name),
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

export async function createPreparation(datasetId: string, coverage: { coverage_start_utc: string; coverage_end_utc: string; continuous: boolean }, idempotencyKey = key()): Promise<{ job_id: string; run_id: string; status: string }> {
  const value = await request(`/datasets/${encodeURIComponent(datasetId)}/preparations`, { method: 'POST', headers: { ...mutationHeaders(idempotencyKey, 'application/json'), 'Origin': window.location.origin }, body: JSON.stringify({ ...coverage, synthetic: true }) });
  if (!recordObject(value) || Object.keys(value).length !== 3 || typeof value.job_id !== 'string' || typeof value.run_id !== 'string' || typeof value.status !== 'string') throw new CsvPipelineApiError('invalid_response');
  return value as { job_id: string; run_id: string; status: string };
}
function recordObject(value: unknown): value is Record<string, unknown> { return typeof value === 'object' && value !== null && !Array.isArray(value); }
export async function getPreparation(runId: string): Promise<PreparationRun> { return decodePreparationRun(await request(`/runs/${encodeURIComponent(runId)}`)); }
export async function getFeaturePage(runId: string, offset = 0, limit = 100): Promise<FeatureRecordPage> {
  if (!Number.isSafeInteger(offset) || offset < 0 || !Number.isSafeInteger(limit) || limit < 1 || limit > 500) throw new CsvPipelineApiError('invalid_response');
  return decodeFeaturePage(await request(`/runs/${encodeURIComponent(runId)}/features?${new URLSearchParams({ offset: String(offset), limit: String(limit) })}`));
}
export async function requestPredictions(runId: string, releaseId: string, idempotencyKey = key()): Promise<{ job_id: string; run_id: string; prediction_run_id: string; status: string }> {
  const value = await request(`/runs/${encodeURIComponent(runId)}/predictions`, { method: 'POST', headers: { ...mutationHeaders(idempotencyKey, 'application/json'), 'Origin': window.location.origin }, body: JSON.stringify({ release_id: releaseId }) });
  if (!recordObject(value) || Object.keys(value).length !== 4 || typeof value.job_id !== 'string' || typeof value.run_id !== 'string' || typeof value.prediction_run_id !== 'string' || typeof value.status !== 'string') throw new CsvPipelineApiError('invalid_response');
  return value as { job_id: string; run_id: string; prediction_run_id: string; status: string };
}
export async function getPredictions(predictionRunId: string, offset = 0, limit = 100): Promise<PredictionPage> {
  if (!Number.isSafeInteger(offset) || offset < 0 || !Number.isSafeInteger(limit) || limit < 1 || limit > 500) throw new CsvPipelineApiError('invalid_response');
  return decodePredictionPage(await request(`/prediction-runs/${encodeURIComponent(predictionRunId)}/predictions?${new URLSearchParams({ offset: String(offset), limit: String(limit) })}`));
}
export async function getReleaseReadiness(): Promise<ReleaseReadiness> {
  return decodeReleaseReadiness(await request('/releases'));
}
export async function getPredictionLineage(predictionRunId: string): Promise<PredictionLineage> {
  return decodePredictionLineage(await request(`/prediction-runs/${encodeURIComponent(predictionRunId)}/lineage`));
}
export async function getPredictionReplay(predictionRunId: string): Promise<PredictionReplay> {
  return decodePredictionReplay(await request(`/prediction-runs/${encodeURIComponent(predictionRunId)}/replay`));
}

export async function getCalibrationEvaluation(evaluationId: string): Promise<CalibrationEvaluation> {
  if (!/^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(evaluationId)) throw new CsvPipelineApiError('invalid_request');
  const value = decodeCalibrationEvaluation(await request(`/evaluations/${encodeURIComponent(evaluationId)}`));
  if (value.evaluation_id !== evaluationId) throw new CsvPipelineApiError('invalid_response');
  return value;
}
