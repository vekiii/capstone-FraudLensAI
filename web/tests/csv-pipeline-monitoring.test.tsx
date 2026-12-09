/** T048 intended RED. Invented aggregates only; MonitoringPanel belongs to T049. */
import { act, createElement, type ComponentType } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, expect, it, vi } from 'vitest';
import { decodeMonitoring } from '../src/csv-pipeline/contracts';

const runId = '00000000-0000-4000-8000-000000000071';
const referenceId = '00000000-0000-4000-8000-000000000072';
const monitoringId = '00000000-0000-4000-8000-000000000073';
const jobId = '00000000-0000-4000-8000-000000000074';
const digest = 'a'.repeat(64);
const versions = {
  schema_version: 'csv-transactions-v1', cleaning_version: 'csv-cleaning-v1',
  feature_version: 'hi-small-temporal-v1', model_id: null, model_sha256: null,
  calibration_id: null, calibration_sha256: null,
};
const numericNames = [
  'sender_out_count_24h', 'sender_distinct_receivers_24h', 'sender_paid_count_same_currency_24h',
  'sender_paid_sum_same_currency_24h', 'receiver_in_count_24h', 'receiver_distinct_senders_24h',
  'receiver_received_count_same_currency_24h', 'receiver_received_sum_same_currency_24h', 'current_amount_paid_log1p',
];
type Field = { bins: { kind: string; value?: string; categories?: string[] };
  reference_counts: number[]; target_counts: number[]; distance: number; reason: null; warning: boolean };
function comparison(shifted = false) {
  const fields: Record<string, Field> = {};
  const rates: Record<string, { reference: number; target: number; delta: number; warning: boolean }> = {};
  for (const name of numericNames) {
    fields[name] = { bins: { kind: 'constant', value: '2' }, reference_counts: [0, 1000, 0],
      target_counts: shifted ? [0, 0, 1000] : [0, 1000, 0], distance: shifted ? 1 : 0, reason: null, warning: shifted };
  }
  for (const [name, categories] of [
    ['current_payment_currency', ['USD', 'EUR', '__UNKNOWN__']],
    ['current_payment_format', ['Wire', 'ACH', '__UNKNOWN__']],
  ] as const) {
    fields[name] = { bins: { kind: 'categorical', categories: [...categories] },
      reference_counts: [1000, 0, 0], target_counts: [1000, 0, 0], distance: 0, reason: null, warning: false };
    rates[`${name}.unknown`] = { reference: 0, target: 0, delta: 0, warning: false };
  }
  for (const name of [...numericNames, 'current_payment_currency', 'current_payment_format']) {
    rates[`${name}.missing`] = { reference: 0, target: 0, delta: 0, warning: false };
  }
  rates.rejection = { reference: 0, target: 0, delta: 0, warning: false };
  // Validate the normal invented fixtures before reaching the missing-component
  // boundary. Invalid-response tests mutate the valid document afterwards.
  for (const field of Object.values(fields)) {
    if (field.reference_counts.some(count => count < 0) || field.target_counts.some(count => count < 0) ||
        field.reference_counts.reduce((sum, count) => sum + count, 0) !== 1000 ||
        field.target_counts.reduce((sum, count) => sum + count, 0) !== 1000) {
      throw new Error('Invented monitoring fixture counts do not reconcile');
    }
  }
  return {
    schema: 'csv-monitoring-report-v1', policy_version: 'drift-policy-v1',
    policy_digest: 'a1d2b87c2af15bacf5506bcf826fcea5b59179e8400e609b8e6b596850a8b70f',
    reference_digest: digest as string | null, target_digest: 'b'.repeat(64), versions,
    target_source_count: 1000, target_rejected_count: 0,
    reference_count: 1000 as number | null, target_count: 1000,
    performance: { status: 'performance_unavailable', reason: 'approved_labels_unavailable', metrics: null },
    automatic_action: null, predictive_degradation: null,
    limitations: 'Population drift is a heuristic, not evidence of predictive degradation.',
    status: 'complete', reason: null as string | null,
    fields: fields as Record<string, Field> | null, rates: rates as typeof rates | null,
    warning: shifted as boolean | null, semantic_digest: 'c'.repeat(64),
  };
}
function receipt(report: ReturnType<typeof comparison> | null = comparison()) {
  return { monitoring_id: monitoringId, job_id: jobId, reference_id: referenceId,
    target_preparation_id: runId, target_prediction_run_id: null as string | null,
    status: report?.status ?? 'failed', reason: report?.reason ?? null, report };
}
const operations = {
  queue_size: 0, queued_count: 0, running_count: 0, failed_count: 0, retried_count: 0,
  error_counts: {}, stage_durations: [{ stage: 'monitoring', completed_attempts: 1, total_seconds: 0.25 }],
  recent_jobs: [{ job_id: jobId, kind: 'monitoring', status: 'succeeded', stage: 'monitoring', attempt: 1,
    reason: null as string | null, created_at_utc: '2024-01-03T00:00:00Z',
    updated_at_utc: '2024-01-03T00:00:01Z', duration_seconds: 0.25 }],
  quality_trend: [{ created_at_utc: '2024-01-03T00:00:00Z', source_count: 1000,
    accepted_count: 1000, rejected_count: 0, duplicate_count: 0 }],
  model_readiness: { model_ready: false, integrity_status: 'no_active_release', reason: 'NO_ACTIVE_RELEASE' },
};
type Props = { runId: string | null; predictionRunId?: string | null };
type Panel = ComponentType<Props>;
let root: Root | undefined;
async function loadPanel(): Promise<Panel> {
  // Resolve at test time so missing T049 behavior fails an explicit assertion,
  // rather than breaking collection or importing a nonexistent static module.
  const path = '../src/csv-pipeline/MonitoringPanel';
  const module = await import(/* @vite-ignore */ path).catch(() => null);
  expect(module?.MonitoringPanel, 'missing T049 behavior: MonitoringPanel').toBeTypeOf('function');
  return module.MonitoringPanel;
}
function mount(Panel: Panel, props: Props = { runId }) {
  const node = document.createElement('main'); document.body.append(node);
  root = createRoot(node); act(() => root!.render(createElement(Panel, props))); return node;
}
const response = (value: unknown, status = 200) => new Response(JSON.stringify(value), {
  status, headers: { 'content-type': 'application/json' },
});
function mockService(value = receipt(), operationValues = operations) {
  const fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.includes('/operations')) return response(operationValues);
    if (init?.method === 'POST') return response({ job_id: jobId, monitoring_id: monitoringId, status: 'queued' }, 202);
    const jobStatus = ['complete', 'unavailable'].includes(value.status) ? 'succeeded' : value.status;
    if (url.endsWith(`/jobs/${jobId}`)) return response({ job_id: jobId, kind: 'monitoring',
      status: jobStatus, stage: 'monitoring', attempt: 1,
      reason: jobStatus === 'failed' ? value.reason : null, dataset_id: '00000000-0000-4000-8000-000000000075', run_id: null,
      counts: null, created_at: '2024-01-03T00:00:00Z', updated_at: '2024-01-03T00:00:01Z' });
    return response(value);
  });
  vi.stubGlobal('fetch', fetch);
  return fetch;
}
async function requestReport(node: HTMLElement) {
  const input = node.querySelector('input')!;
  act(() => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(input, referenceId);
    input.dispatchEvent(new Event('input', { bubbles: true }));
  });
  await act(async () => { node.querySelector('form')!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true })); });
}
afterEach(() => {
  if (root) act(() => root!.unmount()); root = undefined;
  document.body.replaceChildren(); vi.unstubAllGlobals();
  vi.useRealTimers();
});

it('polls a queued job through worker recovery to a published result', async () => {
  vi.useFakeTimers();
  let reads = 0;
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    if (String(input).includes('/operations')) return response(operations);
    if (init?.method === 'POST') return response({ job_id: jobId, monitoring_id: monitoringId, status: 'queued' }, 202);
    reads += 1;
    return response(reads === 1 ? { ...receipt(null), status: 'queued' } : receipt());
  }));
  const node = mount(await loadPanel()); await requestReport(node);
  expect(node.textContent).toMatch(/queued/i);
  expect(node.textContent).not.toMatch(/no drift warning/i);
  await act(async () => { await vi.advanceTimersByTimeAsync(1000); });
  expect(node.textContent).toMatch(/no drift warning/i);
  expect(reads).toBe(2);
});

it('clears old comparisons and cancels polling when the selected source changes', async () => {
  vi.useFakeTimers();
  const fetch = mockService({ ...receipt(null), status: 'running' });
  const Panel = await loadPanel(); const node = mount(Panel); await requestReport(node);
  act(() => root!.render(createElement(Panel, { runId: null })));
  await act(async () => { await vi.advanceTimersByTimeAsync(2000); });
  expect(node.textContent).toMatch(/prepare a CSV source/i);
  expect(node.textContent).not.toMatch(/monitoring status|no drift warning/i);
  expect(fetch.mock.calls.filter(([url]) => String(url).includes(`/monitoring/${monitoringId}`))).toHaveLength(1);
});

it('accepts the backend limitation text and safe operational failure codes', async () => {
  const report = comparison();
  report.limitations = 'Population drift is a heuristic, not a significance test or predictive degradation. Currency-scoped sums remain influenced by population currency mix.';
  mockService(receipt(report), { ...operations, error_counts: { INVALID_HEADER: 1 },
    recent_jobs: [{ ...operations.recent_jobs[0], status: 'failed', reason: 'INVALID_HEADER' }] });
  const node = mount(await loadPanel()); await requestReport(node);
  expect(node.textContent).toMatch(/no drift warning/i);
  expect(node.textContent).toContain('INVALID_HEADER');
});

it('requests the explicit frozen prediction source when present', async () => {
  const predictionId = '00000000-0000-4000-8000-000000000076';
  const fetch = mockService({ ...receipt(), target_prediction_run_id: predictionId });
  const node = mount(await loadPanel(), { runId, predictionRunId: predictionId }); await requestReport(node);
  expect(fetch.mock.calls.find(([, init]) => init?.method === 'POST')?.[0]).toBe(`/api/csv-pipeline/v1/prediction-runs/${predictionId}/monitoring`);
});

it('requires an explicit reference and source without silently selecting a latest baseline', async () => {
  const fetch = mockService(); const node = mount(await loadPanel(), { runId: null });
  await act(async () => { await Promise.resolve(); });
  expect(node.textContent).toMatch(/prepar|source/i);
  expect(fetch.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false);
  expect(node.querySelector('input[type=file]')).toBeNull();
});

it('shows stable data-only distributions and both eligible sample counts even without an active model', async () => {
  const fetch = mockService(); const node = mount(await loadPanel()); await requestReport(node);
  expect(node.textContent).toMatch(/stable|no drift warning/i);
  expect(node.textContent).toMatch(/reference(?: sample)?[: ]+1000/i);
  expect(node.textContent).toMatch(/target(?: sample)?[: ]+1000/i);
  expect(node.textContent).toContain('drift-policy-v1');
  expect(node.querySelector('table')).not.toBeNull();
  const post = fetch.mock.calls.find(([, init]) => init?.method === 'POST');
  expect(post?.[0]).toBe(`/api/csv-pipeline/v1/runs/${runId}/monitoring`);
  expect(JSON.parse(String(post?.[1]?.body))).toEqual({ reference_id: referenceId });
});

it('shows shifted distributions and warning reasons without claiming predictive degradation', async () => {
  mockService(receipt(comparison(true))); const node = mount(await loadPanel()); await requestReport(node);
  expect(node.textContent).toMatch(/warning/i); expect(node.textContent).toContain('sender_out_count_24h');
  expect(node.textContent).toMatch(/heuristic|does not (prove|establish)/i);
  expect(node.textContent).not.toMatch(/model (has degraded|is inaccurate)/i);
});

it.each(['insufficient_sample', 'reference_missing', 'version_mismatch'])('shows %s as unavailable without zero drift', async reason => {
  const report = comparison(); report.status = 'unavailable'; report.reason = reason;
  report.fields = null; report.rates = null; report.warning = null;
  if (reason === 'insufficient_sample') { report.target_count = 999; report.target_source_count = 999; }
  if (reason === 'reference_missing') { report.reference_count = null; report.reference_digest = null; }
  mockService(receipt(report)); const node = mount(await loadPanel()); await requestReport(node);
  expect(node.textContent!.replaceAll('_', ' ').toLowerCase()).toContain(reason.replaceAll('_', ' '));
  expect(node.textContent).toMatch(/unavailable/i);
  expect(node.textContent).not.toMatch(/stable|no drift warning/i);
  if (reason === 'insufficient_sample') expect(node.textContent).toContain('999');
});

it('shows delayed-label performance as unavailable without invented accuracy', async () => {
  mockService(); const node = mount(await loadPanel()); await requestReport(node);
  expect(node.textContent!.replaceAll('_', ' ')).toMatch(/performance unavailable/i);
  expect(node.textContent).toMatch(/approved labels|approved_labels/i);
  expect(node.textContent).not.toMatch(/accuracy[: ]+\d/i);
  expect(node.textContent).not.toMatch(/retrain now|activate model/i);
});

it('shows failed worker status and operational backlog without exposing exception text', async () => {
  const failed = receipt(null); failed.reason = 'STAGE_TIMEOUT';
  mockService(failed, { ...operations, queue_size: 3, queued_count: 3, failed_count: 1, retried_count: 1,
    recent_jobs: [{ ...operations.recent_jobs[0], status: 'failed', reason: 'STAGE_TIMEOUT' }] });
  const node = mount(await loadPanel()); await requestReport(node);
  expect(node.textContent).toMatch(/failed/i); expect(node.textContent).toContain('STAGE_TIMEOUT');
  expect(node.textContent).toMatch(/queue|queued/i); expect(node.textContent).toContain('3');
  expect(node.textContent).not.toMatch(/stable|accuracy[: ]+0/i);
});

it('shows a safe incompatible-reference submission error', async () => {
  vi.stubGlobal('fetch', vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => init?.method === 'POST' ?
    response({ error: { code: 'version_mismatch', message: 'private-label-sentinel C:/private', retryable: false } }, 409) : response(operations)));
  const node = mount(await loadPanel()); await requestReport(node);
  expect(node.textContent).toMatch(/incompatible|version/i);
  expect(node.textContent).not.toContain('private-label-sentinel'); expect(node.textContent).not.toContain('C:/private');
});

it('shows pending worker progress without premature drift or performance', async () => {
  const pending = receipt(null); pending.status = 'running';
  mockService(pending); const node = mount(await loadPanel()); await requestReport(node);
  expect(node.textContent).toMatch(/running|processing|queued/i);
  expect(node.textContent).not.toMatch(/stable|no drift warning|accuracy[: ]+\d/i);
});

it.each(['labels', 'nonfinite', 'counts'])('rejects invalid %s aggregates without echoing raw contents', async kind => {
  const report = comparison();
  if (kind === 'labels') Object.assign(report, { labels: [{ event_id: 'private-label-sentinel', label: 1 }] });
  if (kind === 'nonfinite') report.fields!.sender_out_count_24h.distance = NaN;
  if (kind === 'counts') report.fields!.sender_out_count_24h.target_counts = [-1, 1001, 0];
  mockService(receipt(report)); const node = mount(await loadPanel()); await requestReport(node);
  expect(node.textContent).toMatch(/invalid response|invalid report/i);
  expect(node.textContent).not.toContain('private-label-sentinel');
});

it.each(['unaccounted_rows', 'wrong_bin_kind', 'duplicate_edges', 'descending_decimal_edges', 'empty_with_distance'])
('rejects inconsistent monitoring aggregate: %s', kind => {
  const value = receipt();
  const field = value.report!.fields!.sender_out_count_24h;
  const bins = field.bins as unknown as Record<string, unknown>;
  if (kind === 'unaccounted_rows') field.target_counts = [0, 900, 0];
  if (kind === 'wrong_bin_kind') field.bins = { kind: 'categorical', categories: ['a', 'b', '__UNKNOWN__'] };
  if (kind === 'duplicate_edges' || kind === 'descending_decimal_edges') {
    Object.assign(bins, { kind: 'numeric', edges: ['-infinity', '9999999999999999999.000002',
      kind === 'duplicate_edges' ? '9999999999999999999.000002' : '9999999999999999999.000001', '+infinity'] });
    delete bins.value;
  }
  if (kind === 'empty_with_distance') {
    field.target_counts = [0, 0, 0];
    value.report!.rates!['sender_out_count_24h.missing'] = { reference: 0, target: 1, delta: 1, warning: true };
    value.report!.warning = true;
  }
  expect(() => decodeMonitoring(value)).toThrow(/invalid response/i);
});

it('refreshes a temporarily unavailable monitoring receipt without submitting another job', async () => {
  let reads = 0;
  const fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    if (String(input).includes('/operations')) return response(operations);
    if (init?.method === 'POST') return response({ job_id: jobId, monitoring_id: monitoringId, status: 'queued' }, 202);
    reads += 1;
    return reads === 1 ? response({ error: { code: 'storage_unavailable', message: 'private-sentinel', retryable: true } }, 503) : response(receipt());
  });
  vi.stubGlobal('fetch', fetch);
  const node = mount(await loadPanel()); await requestReport(node);
  const refresh = [...node.querySelectorAll('button')].find(button => /refresh monitoring status/i.test(button.textContent ?? ''));
  expect(refresh).toBeDefined();
  await act(async () => { refresh!.click(); });
  expect(node.textContent).toMatch(/no drift warning/i);
  expect(node.textContent).not.toContain('private-sentinel');
  expect(fetch.mock.calls.filter(([, init]) => init?.method === 'POST')).toHaveLength(1);
});

it('does not describe entirely unobserved distributions as stable', async () => {
  const report = comparison();
  for (const [name, field] of Object.entries(report.fields!)) {
    field.reference_counts.fill(0); field.target_counts.fill(0);
    Object.assign(field, { distance: null, reason: 'no_observed_values', warning: null });
    report.rates![`${name}.missing`] = { reference: 1, target: 1, delta: 0, warning: false };
  }
  mockService(receipt(report)); const node = mount(await loadPanel()); await requestReport(node);
  expect(node.textContent).toMatch(/no observed distributions|distribution comparison unavailable/i);
  expect(node.textContent).not.toMatch(/stable distributions|no drift warning/i);
});

it('accepts exact increasing decimal edges and reconciled missing records', () => {
  const value = receipt(); const field = value.report!.fields!.sender_paid_sum_same_currency_24h;
  Object.assign(field.bins, { kind: 'numeric', edges: ['-infinity', '9999999999999999999.000001', '9999999999999999999.000002', '+infinity'] });
  delete field.bins.value;
  field.target_counts = [0, 950, 0];
  value.report!.rates!['sender_paid_sum_same_currency_24h.missing'] = { reference: 0, target: 0.05, delta: 0.05, warning: false };
  expect(decodeMonitoring(value).report?.warning).toBe(false);
});
