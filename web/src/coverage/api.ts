import { decodeDetail, decodeHistory, decodePeriods, decodeSummary } from './contracts';

export type Filters = Record<string, string>;
export const API = '/api/coverage/v1';
export function query(filters: Filters) { return new URLSearchParams(Object.entries(filters).filter(([, value]) => value !== '')).toString(); }
async function request(path: string, signal?: AbortSignal, body?: unknown): Promise<unknown> {
  let response: Response;
  try {
    response = await fetch(API + path, body === undefined ? { signal } : {
      method: 'POST', signal, headers: { 'Content-Type': 'application/json', 'X-FraudLens-Client': 'csv-ui-v1' }, body: JSON.stringify(body),
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new Error('Cannot reach the coverage service. Check the backend connection and retry.');
  }
  const missingRoutes = 'Coverage is not available on the running API. Restart the backend with the current FraudLens version, then retry.';
  if (!response.headers.get('content-type')?.includes('application/json')) {
    throw new Error(response.status === 404 ? missingRoutes : 'Coverage returned an unreadable response. Please retry.');
  }
  let value: unknown;
  try { value = await response.json(); }
  catch { throw new Error('Coverage returned an unreadable response. Please retry.'); }
  if (!response.ok) {
    let code: unknown;
    if (value && typeof value === 'object' && 'error' in value) {
      const error = value.error; if (error && typeof error === 'object' && 'code' in error) code = error.code;
    }
    throw new Error(code === 'pipeline_disabled' ? 'Upload history is not enabled in this workspace.'
      : response.status === 404 && (code === 'case_not_found' || code === undefined) ? missingRoutes
      : code === 'expectation_conflict' ? 'This reporting calendar overlaps or conflicts with an existing expectation.'
      : code === 'invalid_request' ? 'Check the reporting dates, labels and required sources.'
      : 'Coverage is temporarily unavailable. Please refresh.');
  }
  return value;
}
export async function getHistory(filters: Filters, signal?: AbortSignal) { return decodeHistory(await request('/uploads?' + query(filters), signal)); }
export async function getSummary(filters: Filters, signal?: AbortSignal) { return decodeSummary(await request('/overview?' + query(filters), signal)); }
export async function getPeriods(filters: Filters, signal?: AbortSignal) { return decodePeriods(await request('/periods?' + query(filters), signal)); }
export async function getDetail(id: string, signal?: AbortSignal) { return decodeDetail(await request('/uploads/' + encodeURIComponent(id), signal)); }
export async function configure(body: unknown) { return request('/expectations', undefined, body); }
export async function associate(body: unknown) { return request('/associations', undefined, body); }
