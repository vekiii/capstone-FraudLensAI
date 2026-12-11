import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, createElement } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { PredictionPanel } from '../src/csv-pipeline/PredictionPanel';
import { decodePredictionPage, decodePreparationRun } from '../src/csv-pipeline/contracts';

const run = {
  run_id: '00000000-0000-4000-8000-000000000001',
  dataset_id: '00000000-0000-4000-8000-000000000002', status: 'complete',
  coverage: { coverage_start_utc: '2024-01-01T00:00:00Z', coverage_end_utc: '2024-01-03T00:00:00Z', continuous: true, synthetic: true },
  counts: { accepted_count: 2, rejected_count: 0, duplicate_count: 0, feature_count: 2, warmup_count: 1, scoreable_count: 1 },
  scoring_eligible: true, first_scoreable_at_utc: '2024-01-02T00:00:00Z', feature_digest: 'a'.repeat(64), reason: null,
};
const prediction = {
  prediction_id: '00000000-0000-4000-8000-000000000003', event_id: 'evt-1', source_record_number: 2,
  occurred_at_utc: '2024-01-02T00:00:00Z', raw_risk_score: 0.7, calibrated_score: null,
  calibration_status: 'unavailable', calibration_id: null, raw_threshold: 0.2489517623052024,
  review_status: 'review_recommended', model_id: 'frozen-model-v1', model_sha256: 'b'.repeat(64),
  manifest_sha256: 'c'.repeat(64), feature_version: 'history-v1', feature_digest: 'a'.repeat(64),
  release_id: 'release-immutable-1', input_digest: 'd'.repeat(64), config_digest: 'e'.repeat(64),
  code_digest: 'f'.repeat(64), environment_digest: '1'.repeat(64), synthetic_data: true,
};
let root: Root | undefined;
function render(props: Parameters<typeof PredictionPanel>[0] = { datasetId: '00000000-0000-4000-8000-000000000002' }) {
  const node = document.createElement('main'); document.body.append(node); root = createRoot(node);
  act(() => root!.render(createElement(PredictionPanel, props)));
  return node;
}
function rerender(props: Parameters<typeof PredictionPanel>[0]) {
  act(() => root!.render(createElement(PredictionPanel, props)));
}
afterEach(() => { if (root) act(() => root?.unmount()); root = undefined; document.body.replaceChildren(); vi.unstubAllGlobals(); });
const jsonResponse = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status, headers: { 'content-type': 'application/json' } });

describe('CSV preparation and prediction UI (T026 RED)', () => {
  it('polls an asynchronous preparation until stored features are published', async () => {
    vi.useFakeTimers();
    try {
      let reads = 0;
      vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/features')) return jsonResponse({ items: [], total: 0, offset: 0, limit: 100 });
        if (url.endsWith('/releases')) return jsonResponse({ releases: [], active_csv_release_id: null, model_ready: false, integrity_status: 'no_active_release', reason: 'NO_ACTIVE_RELEASE' });
        reads += 1;
        return jsonResponse(reads === 1 ? { ...run, status: 'queued', scoring_eligible: false, feature_digest: null, counts: { ...run.counts, feature_count: 0, scoreable_count: 0, warmup_count: 0 } } : run);
      }));
      const node = render({ datasetId: null, runId: run.run_id });
      await act(async () => { await Promise.resolve(); });
      await act(async () => { await vi.advanceTimersByTimeAsync(1000); });
      expect(node.textContent).toContain('Prepared records over time');
      expect(reads).toBe(2);
    } finally { vi.useRealTimers(); }
  });

  it('decodes explicit coverage and eligibility while rejecting open or malformed declarations', () => {
    expect(decodePreparationRun(run)).toMatchObject({ scoring_eligible: true, coverage: { continuous: true } });
    expect(() => decodePreparationRun({ ...run, unexpected: true })).toThrow();
    expect(() => decodePreparationRun({ ...run, coverage: { ...run.coverage, continuous: 'yes' } })).toThrow();
  });

  it('bounds preparation polling and cancels scheduled reads after unmount', async () => {
    vi.useFakeTimers();
    try {
      const fetchMock = vi.fn(async () => jsonResponse({ ...run, status: 'running', scoring_eligible: false }));
      vi.stubGlobal('fetch', fetchMock);
      const node = render({ datasetId: null, runId: run.run_id });
      await act(async () => { await Promise.resolve(); });
      expect(node.textContent).toContain('Preparing features');
      await act(async () => { await vi.advanceTimersByTimeAsync(120_000); });
      expect(node.textContent).toContain('120-second stage deadline');
      const reads = fetchMock.mock.calls.length;
      await act(async () => { await vi.advanceTimersByTimeAsync(10_000); });
      expect(fetchMock.mock.calls.length).toBe(reads);
      act(() => root!.unmount()); root = undefined;
      await act(async () => { await vi.advanceTimersByTimeAsync(1000); });
      expect(fetchMock.mock.calls.length).toBe(reads);
    } finally { vi.useRealTimers(); }
  });

  it('declares the full coverage interval and does not request predictions for warm-up-only data', async () => {
    const warm = { ...run, scoring_eligible: false, first_scoreable_at_utc: null,
      counts: { ...run.counts, warmup_count: 2, scoreable_count: 0 } };
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => String(input).endsWith('/runs/run-1') ? jsonResponse(warm) : jsonResponse({ items: [], total: 0, offset: 0, limit: 100 }));
    vi.stubGlobal('fetch', fetchMock);
    const node = render({ datasetId: null, runId: 'run-1' });
    await act(async () => { await Promise.resolve(); });
    expect(node.textContent).toContain('Coverage declaration');
    expect(node.textContent).toContain('0 predictions');
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes('/predictions'))).toBe(false);
  });

  it('keeps partial quality inspectable and blocks scoring for rejected rows', async () => {
    const partial = { ...run, scoring_eligible: false, counts: { ...run.counts, rejected_count: 1 } };
    const feature = { event_id: 'evt-1', record_number: 1, occurred_at_utc: '2024-01-02T00:00:00Z', feature_version: 'hi-small-temporal-v1', features: {
      sender_out_count_24h: 0, sender_distinct_receivers_24h: 0, sender_paid_count_same_currency_24h: 0, sender_paid_sum_same_currency_24h: '0',
      receiver_in_count_24h: 0, receiver_distinct_senders_24h: 0, receiver_received_count_same_currency_24h: 0, receiver_received_sum_same_currency_24h: '0',
      current_amount_paid_log1p: 1, current_payment_currency: 'USD', current_payment_format: 'TRANSFER',
    }, warmup: false, is_scoreable: true };
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => String(input).includes('/features')
      ? jsonResponse({ items: [feature], total: 1, offset: 0, limit: 100 }) : jsonResponse(partial));
    vi.stubGlobal('fetch', fetchMock);
    const node = render({ datasetId: null, runId: run.run_id, qualityRejectedCount: 1 });
    await act(async () => { await new Promise((resolve) => setTimeout(resolve, 0)); });
    expect(node.textContent).toContain('rejected row');
    expect(node.textContent).toContain('scoring is blocked');
    expect(node.textContent).toContain('evt-1');
    expect(node.textContent).toContain('View 11 features');
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes('/predictions'))).toBe(false);
  });

  it('shows a precise actual-model block without presenting synthetic scores as model results', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => String(input).endsWith('/predictions') && String(input).includes('runs/') && !String(input).includes('prediction-runs')
      ? jsonResponse({ error: { code: 'model_unavailable', message: 'Model unavailable.', retryable: false } }, 503)
      : String(input).includes('/runs/') && !String(input).includes('/features') ? jsonResponse(run)
        : jsonResponse({ items: [], total: 0, offset: 0, limit: 100 }));
    vi.stubGlobal('fetch', fetchMock);
    const node = render({ datasetId: null, runId: run.run_id, releaseId: 'release-immutable-1' });
    await act(async () => { await new Promise((resolve) => setTimeout(resolve, 0)); });
    const button = [...node.querySelectorAll('button')].find((item) => item.textContent?.includes('Request raw model scores'))!;
    await act(async () => { button.click(); await new Promise((resolve) => setTimeout(resolve, 0)); });
    expect(node.textContent).toContain('approved model is unavailable');
    expect(node.textContent).not.toContain('0.70');
  });

  it('discovers missing active release and keeps raw-score requests blocked', async () => {
    const unavailable = { releases: [], active_csv_release_id: null, model_ready: false,
      integrity_status: 'no_active_release', reason: 'NO_ACTIVE_RELEASE' };
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('/releases')) return jsonResponse(unavailable);
      if (url.includes('/features')) return jsonResponse({ items: [], total: 1, offset: 0, limit: 100 });
      if (url.endsWith(`/runs/${run.run_id}`)) return jsonResponse(run);
      return jsonResponse({ items: [], total: 0, offset: 0, limit: 100 });
    });
    vi.stubGlobal('fetch', fetchMock);
    const node = render({ datasetId: null, runId: run.run_id });
    await act(async () => { await new Promise((resolve) => setTimeout(resolve, 0)); });

    expect(node.textContent).toContain('No approved model release is active');
    expect([...node.querySelectorAll('button')].some((button) => button.textContent?.includes('Request raw model scores'))).toBe(false);
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes('/runs/') && String(url).endsWith('/predictions'))).toBe(false);
  });

  it('clears a previous preparation when the uploaded dataset changes', async () => {
    const firstDataset = '00000000-0000-4000-8000-000000000002';
    const nextDataset = '00000000-0000-4000-8000-000000000004';
    const staleRunId = '00000000-0000-4000-8000-000000000005';
    const stale = { ...run, run_id: staleRunId, dataset_id: firstDataset, status: 'incomplete',
      scoring_eligible: false, first_scoreable_at_utc: null, feature_digest: null,
      counts: { ...run.counts, accepted_count: 3, feature_count: 0, warmup_count: 0, scoreable_count: 0 } };
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => String(input).includes('/features')
      ? jsonResponse({ items: [], total: 0, offset: 0, limit: 100 }) : jsonResponse(stale));
    vi.stubGlobal('fetch', fetchMock);
    const props = { datasetId: firstDataset, runId: staleRunId };
    const node = render(props);
    await act(async () => { await new Promise((resolve) => setTimeout(resolve, 0)); });
    expect(node.textContent).toContain('0 features');

    rerender({ ...props, datasetId: nextDataset });
    await act(async () => { await new Promise((resolve) => setTimeout(resolve, 0)); });
    expect(node.textContent).not.toContain('Coverage declaration');
    expect((node.querySelector('#csv-coverage-start') as HTMLInputElement).value).toBe('');
    expect((node.querySelector('#csv-coverage-end') as HTMLInputElement).value).toBe('');
  });

  it('displays raw-only scores, immutable release identity and human-review wording', async () => {
    expect(decodePredictionPage({ items: [prediction], total: 1, offset: 0, limit: 100 })).toMatchObject({ total: 1 });
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => String(input).includes('/prediction-runs/')
      ? jsonResponse({ items: [prediction], total: 1, offset: 0, limit: 100 })
      : String(input).includes('/features') ? jsonResponse({ items: [], total: 2, offset: 0, limit: 100 }) : jsonResponse(run));
    vi.stubGlobal('fetch', fetchMock);
    const node = render({ datasetId: null, runId: run.run_id, predictionRunId: 'prediction-run-1', releaseId: prediction.release_id });
    await act(async () => { await new Promise((resolve) => setTimeout(resolve, 0)); });
    expect(node.textContent).toContain('Raw score');
    expect(node.textContent).toContain('Calibration unavailable');
    expect(node.textContent).toContain('release-immutable-1');
    expect(node.textContent).toContain('analyst review');
  });

  it('shows persisted active calibrated scores and identity while preserving raw review decisions', async () => {
    const calibrated = { ...prediction, calibrated_score: 0.123456, calibration_status: 'active', calibration_id: 'sigmoid-invented' };
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => String(input).includes('/prediction-runs/')
      ? jsonResponse({ items: [calibrated], total: 1, offset: 0, limit: 100 })
      : String(input).includes('/features') ? jsonResponse({ items: [], total: 2, offset: 0, limit: 100 }) : jsonResponse(run)));
    const node = render({ datasetId: null, runId: run.run_id, predictionRunId: 'prediction-run-1', releaseId: prediction.release_id });
    await act(async () => { await new Promise(resolve => setTimeout(resolve, 0)); });
    expect(node.textContent).toContain('0.123456');
    expect(node.textContent).toContain('sigmoid-invented');
    expect(node.textContent).toContain('Analyst review recommended');
    expect(node.textContent).not.toContain('Calibration unavailable');
  });
});
