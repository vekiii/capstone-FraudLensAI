import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, createElement } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { DataPage } from '../src/pages/Data';

const contractLoaders = import.meta.glob('../src/csv-pipeline/contracts.ts');
const loadContracts = async (): Promise<Record<string, unknown> | null> => {
  const load = Object.values(contractLoaders)[0];
  return load ? await load() as Record<string, unknown> : null;
};

const job = {
  job_id: '00000000-0000-4000-8000-000000000001',
  kind: 'quality',
  status: 'queued',
  stage: 'quality',
  attempt: 0,
  reason: null,
  dataset_id: null,
  run_id: null,
  counts: null,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
};

const report = {
  dataset_id: '00000000-0000-4000-8000-000000000002',
  empty: false,
  counts: { source_count: 2, accepted_count: 1, rejected_count: 1, duplicate_count: 0 },
  reason_counts: { INVALID_AMOUNT_RECEIVED: 1 },
  quality_digest: 'a'.repeat(64),
};

const rowPage = {
  items: [
    { dataset_id: '00000000-0000-4000-8000-000000000002', record_number: 1, event_id: 'txn-1', outcome: 'accepted', primary_reason: null },
    { dataset_id: '00000000-0000-4000-8000-000000000002', record_number: 2, event_id: null, outcome: 'rejected', primary_reason: 'INVALID_AMOUNT_RECEIVED' },
  ],
  total: 2,
  offset: 0,
  limit: 100,
};

let root: Root | undefined;

function renderDataPage(): HTMLElement {
  const app = document.createElement('main');
  document.body.append(app);
  root = createRoot(app);
  act(() => root!.render(createElement(DataPage)));
  return app;
}

function uploadInput(app: HTMLElement): HTMLInputElement {
  const input = app.querySelector<HTMLInputElement>('input[type="file"][accept=".csv,text/csv"]');
  expect(input, 'CSV upload input must be present and labelled').not.toBeNull();
  return input!;
}

function selectFile(input: HTMLInputElement, content = 'synthetic,csv\n') {
  const file = new File([content], 'transactions.csv', { type: 'text/csv' });
  Object.defineProperty(input, 'files', { configurable: true, value: [file] });
  act(() => input.dispatchEvent(new Event('change', { bubbles: true })));
}

afterEach(() => {
  if (root) act(() => root?.unmount());
  root = undefined;
  document.body.replaceChildren();
  vi.unstubAllGlobals();
  vi.useRealTimers();
  window.localStorage.clear();
});

const jsonResponse = (value: unknown, status = 200) => new Response(JSON.stringify(value), {
  status, headers: { 'content-type': 'application/json' },
});

async function settle(): Promise<void> {
  await act(async () => { await new Promise((resolve) => setTimeout(resolve, 20)); });
}

describe('CSV pipeline closed response decoders (T014 RED)', () => {
  it('accepts a complete job and rejects missing fields, unknown fields and open enum values', async () => {
    const module = await loadContracts();
    expect(module, 'CSV pipeline response decoders are not implemented').not.toBeNull();
    const decode = module!.decodeCsvJob as (value: unknown) => unknown;
    expect(decode(job)).toMatchObject({ status: 'queued', attempt: 0 });
    expect(() => decode({ ...job, surprise: true })).toThrow();
    expect(() => decode({ ...job, status: 'maybe' })).toThrow();
    expect(() => decode({ ...job, job_id: 'not-a-uuid' })).toThrow();
    expect(() => decode({ ...job, counts: { source_count: 1 } })).toThrow();
  });

  it('rejects malformed quality JSON values and inconsistent or non-finite totals', async () => {
    const module = await loadContracts();
    expect(module, 'CSV pipeline response decoders are not implemented').not.toBeNull();
    const decode = module!.decodeQualityReport as (value: unknown) => unknown;
    expect(decode(report)).toMatchObject({ empty: false });
    for (const value of [null, [], {}, { ...report, extra: 1 },
      { ...report, quality_digest: 'A'.repeat(64) },
      { ...report, counts: { ...report.counts, source_count: 3 } },
      { ...report, counts: { ...report.counts, accepted_count: Number.NaN } }]) {
      expect(() => decode(value)).toThrow();
    }
  });

  it('rejects malformed row pages, open row outcomes and invalid page bounds', async () => {
    const module = await loadContracts();
    expect(module, 'CSV pipeline response decoders are not implemented').not.toBeNull();
    const decode = module!.decodeCsvRowPage as (value: unknown) => unknown;
    expect(decode(rowPage)).toMatchObject({ total: 2, offset: 0, limit: 100 });
    for (const value of [null, [], {}, { ...rowPage, extra: true },
      { ...rowPage, items: [{ ...rowPage.items[0], outcome: 'unknown' }] },
      { ...rowPage, items: [{ ...rowPage.items[0], record_number: 0 }] },
      { ...rowPage, items: [{ ...rowPage.items[0], event_id: '<script>alert(1)</script>' }] },
      { ...rowPage, limit: 501 }, { ...rowPage, offset: -1 },
      { ...rowPage, total: 1 }]) {
      expect(() => decode(value)).toThrow();
    }
  });
});

describe('CSV upload and quality UI (T014 RED)', () => {
  it('shows a labelled file control, polite progress region and existing data content', () => {
    const app = renderDataPage();
    const input = uploadInput(app);
    expect(input.labels?.length ?? 0).toBeGreaterThan(0);
    expect(app.querySelector('[aria-live="polite"]')).not.toBeNull();
    expect(app.textContent).toContain('Dataset notes');
    expect(app.textContent).toContain('EXPLORATORY ANALYSIS');
  });

  it('sends the selected file as raw CSV with the frozen idempotency and synthetic-data headers', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({
      job_id: job.job_id, status: 'queued', dataset_id: null,
    }), { status: 202, headers: { 'content-type': 'application/json' } }));
    vi.stubGlobal('fetch', fetchMock);
    const app = renderDataPage();
    selectFile(uploadInput(app));
    await act(async () => { await Promise.resolve(); });
    expect(fetchMock).toHaveBeenCalled();
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toContain('/api/csv-pipeline/v1/uploads');
    expect(init.method).toBe('POST');
    expect(init.body).toBeInstanceOf(File);
    const headers = new Headers(init.headers);
    expect(headers.get('content-type')).toBe('text/csv');
    expect(headers.get('x-csv-schema')).toBe('csv-transactions-v1');
    expect(headers.get('x-synthetic-data')).toBe('true');
    expect(headers.get('x-fraudlens-client')).toBe('csv-ui-v1');
    expect(headers.get('x-upload-filename')).toBe('transactions.csv');
    expect(headers.get('idempotency-key')).toMatch(/^[\x20-\x7e]{1,128}$/);
  });

  it('shows the loading state while the durable job is queued or running', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      if (String(input).endsWith('/uploads')) return jsonResponse({ job_id: job.job_id, status: 'queued', dataset_id: null }, 202);
      return jsonResponse({ ...job, status: 'running' });
    });
    vi.stubGlobal('fetch', fetchMock);
    const app = renderDataPage();
    selectFile(uploadInput(app));
    await settle();
    expect(app.querySelector('[aria-live="polite"]')?.textContent).toBe('Processing');
    expect(app.querySelector('.csv-job-status')?.getAttribute('aria-busy')).toBe('true');
    expect(app.querySelector('.csv-job-id')?.textContent).toContain(job.job_id);
  });

  it('shows an explicit empty quality report without inventing rows', async () => {
    const emptyReport = {
      ...report, empty: true,
      counts: { source_count: 0, accepted_count: 0, rejected_count: 0, duplicate_count: 0 },
      reason_counts: {},
    };
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('/uploads')) return jsonResponse({ job_id: job.job_id, status: 'queued', dataset_id: null }, 202);
      if (url.endsWith(`/jobs/${job.job_id}`)) return jsonResponse({ ...job, status: 'succeeded', dataset_id: report.dataset_id });
      if (url.endsWith('/quality')) return jsonResponse(emptyReport);
      if (url.includes('/rows?')) return jsonResponse({ items: [], total: 0, offset: 0, limit: 100 });
      throw new Error(`unexpected request ${url}`);
    });
    vi.stubGlobal('fetch', fetchMock);
    const app = renderDataPage();
    selectFile(uploadInput(app));
    await settle();
    expect(app.textContent).toContain('Dataset validation');
    expect(app.textContent).toContain('No transaction rows were present');
    expect(app.textContent).toContain('No rows on this page');
    expect([...app.querySelectorAll('.csv-stat-card strong')].map(card => card.textContent)).toEqual(['0', '0', '0', '0']);
  });

  it('shows a completed partial-quality report and fetches additional rows on pagination', async () => {
    const succeededJob = { ...job, status: 'succeeded', dataset_id: report.dataset_id };
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('/uploads')) return jsonResponse({ job_id: job.job_id, status: 'queued', dataset_id: null }, 202);
      if (url.endsWith(`/jobs/${job.job_id}`)) return jsonResponse(succeededJob);
      if (url.endsWith('/quality')) return jsonResponse(report);
      if (url.includes('/rows?offset=100')) return jsonResponse({
        ...rowPage, items: [{ ...rowPage.items[0], record_number: 101 }], total: 101, offset: 100, limit: 100,
      });
      if (url.endsWith('/rows?offset=0&limit=100')) return jsonResponse({ ...rowPage, total: 101, limit: 100 });
      throw new Error(`unexpected request ${url}`);
    });
    vi.stubGlobal('fetch', fetchMock);
    const app = renderDataPage();
    selectFile(uploadInput(app));
    await settle();
    expect(app.textContent).toContain('Dataset validation');
    expect(app.textContent).toContain('1 rejected rows need attention');
    expect(app.textContent).toContain('Model scoring eligibility has not been evaluated');
    expect(app.querySelector('.csv-reason-chip')?.textContent).toBe('invalid amount received 1');
    expect([...app.querySelectorAll('.csv-stat-card strong')].map(card => card.textContent)).toEqual(['1', '1', '0', '2']);
    expect(app.querySelector('tr.csv-row-rejected')).not.toBeNull();
    const next = app.querySelector<HTMLButtonElement>('nav[aria-label="CSV result pages"] button:last-child');
    expect(next).not.toBeNull();
    await act(async () => next!.click());
    await settle();
    expect(fetchMock.mock.calls.some(([input]) => String(input).includes('/rows?offset=100'))).toBe(true);
    expect(app.textContent).toContain('101');
  });

  it('retries a failed job and keeps retry/pagination controls keyboard operable', async () => {
    let retrySent = false;
    const succeededJob = { ...job, status: 'succeeded', dataset_id: report.dataset_id };
    const failedJob = { ...job, status: 'failed', reason: 'INVALID_HEADER' };
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith('/uploads')) return jsonResponse({ job_id: job.job_id, status: 'queued', dataset_id: null }, 202);
      if (url.endsWith(`/jobs/${job.job_id}`)) return jsonResponse(retrySent ? succeededJob : failedJob);
      if (url.endsWith(`/jobs/${job.job_id}/retry`)) { retrySent = true; return jsonResponse({ job_id: job.job_id, status: 'queued', dataset_id: null }, 202); }
      if (url.endsWith('/quality')) return jsonResponse(report);
      if (url.includes('/rows?')) return jsonResponse(rowPage);
      throw new Error(`unexpected request ${url} ${init?.method ?? 'GET'}`);
    });
    vi.stubGlobal('fetch', fetchMock);
    const app = renderDataPage();
    selectFile(uploadInput(app));
    await settle();
    const retry = app.querySelector<HTMLButtonElement>('button[aria-label="Retry CSV processing"]');
    expect(retry).not.toBeNull();
    expect(app.textContent).toContain('headers do not match');
    await act(async () => retry!.click());
    await settle();
    expect(fetchMock.mock.calls.some(([input, init]) => String(input).endsWith(`/jobs/${job.job_id}/retry`) && init?.method === 'POST')).toBe(true);
    expect(app.textContent).toContain('Dataset validation');
    const pagination = app.querySelector('nav[aria-label="CSV result pages"]');
    expect(pagination?.querySelectorAll('button').length).toBe(2);
    const previous = pagination?.querySelector<HTMLButtonElement>('button:first-child');
    const next = pagination?.querySelector<HTMLButtonElement>('button:last-child');
    expect(previous).toHaveProperty('disabled', true);
    expect(next).toHaveProperty('disabled', true);
    const input = uploadInput(app);
    input.focus();
    expect(document.activeElement).toBe(input);
  });

  it('opens a saved quality job explicitly after reopening without uploading again', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith(`/jobs/${job.job_id}`)) return jsonResponse({ ...job, status: 'succeeded', dataset_id: report.dataset_id, counts: report.counts });
      if (url.endsWith('/quality')) return jsonResponse(report);
      if (url.includes('/rows')) return jsonResponse(rowPage);
      throw new Error(`Unexpected request ${url}`);
    });
    vi.stubGlobal('fetch', fetchMock);
    const app = renderDataPage();
    const input = app.querySelector<HTMLInputElement>('#csv-saved-job');
    expect(input, 'saved quality job lookup is missing').not.toBeNull();
    if (!input) return;
    act(() => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(input, job.job_id);
      input.dispatchEvent(new Event('input', { bubbles: true }));
    });
    act(() => input.closest('form')!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true })));
    await settle();
    expect([...app.querySelectorAll('.csv-stat-card strong')].map(card => card.textContent)).toEqual(['1', '1', '0', '2']);
    expect(fetchMock.mock.calls.every(([url]) => !String(url).endsWith('/uploads'))).toBe(true);
  });

  it('starts fresh after reopening instead of restoring a successful report', async () => {
    window.localStorage.setItem('fraudlens.csvPipeline.lastJobId', job.job_id);
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
    const app = renderDataPage();
    await settle();
    expect(fetchMock).not.toHaveBeenCalled();
    expect(app.textContent).toContain('Choose a CSV file');
    expect(app.textContent).not.toContain('Quality report');
    expect(window.localStorage.getItem('fraudlens.csvPipeline.lastJobId')).toBeNull();
  });

  it('starts fresh after reopening instead of restoring a failed job', async () => {
    window.localStorage.setItem('fraudlens.csvPipeline.lastJobId', job.job_id);
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
    const first = renderDataPage();
    await settle();
    expect(first.textContent).toContain('Choose a CSV file');
    expect(first.textContent).not.toContain('Processing failed');
    expect(window.localStorage.getItem('fraudlens.csvPipeline.lastJobId')).toBeNull();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('turns malformed API JSON and hostile error messages into safe accessible text', async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response('{', { status: 202, headers: { 'content-type': 'application/json' } }))
      .mockResolvedValueOnce(jsonResponse({ error: { code: 'invalid_request', message: '<img src=x onerror=alert(1)>', retryable: false } }, 422));
    vi.stubGlobal('fetch', fetchMock);
    const app = renderDataPage();
    selectFile(uploadInput(app));
    await settle();
    const alert = app.querySelector('[role="alert"]');
    expect(alert).not.toBeNull();
    expect(alert?.textContent).not.toContain('<img');
    expect(app.querySelector('img,script,iframe')).toBeNull();
    selectFile(uploadInput(app), 'second attempt\n');
    await settle();
    expect(app.querySelector('[role="alert"]')?.textContent).not.toContain('<img');
    expect(app.querySelector('img,script,iframe')).toBeNull();
  });
});
