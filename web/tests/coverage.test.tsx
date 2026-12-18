import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, createElement } from 'react';
import { createRoot, type Root } from 'react-dom/client';

const loaders = import.meta.glob('../src/pages/Coverage.tsx');
const contractLoaders = import.meta.glob('../src/coverage/contracts.ts');
let root: Root | undefined;
afterEach(() => { act(() => root?.unmount()); root = undefined; document.body.replaceChildren(); vi.unstubAllGlobals(); });

export const item = {
  document_id: 'csv:00000000-0000-4000-8000-000000000001', filename: 'transactions.csv',
  document_type: 'text/csv', category: 'csv', uploaded_by: null, actor_kind: 'unknown',
  uploaded_at: '2026-12-10T12:00:00Z', size_bytes: 200, status: 'partial',
  last_processing_at: '2026-12-10T12:01:00Z', last_indexed_at: null,
  completed_at: '2026-12-10T12:01:00Z', source_count: 3, accepted_count: 2,
  rejected_count: 1, duplicate_count: 0, error: null, version: 'a'.repeat(64),
  job_id: '00000000-0000-4000-8000-000000000001', dataset_id: null, chunk_count: null,
  extraction_status: null, chunking_status: null, embedding_status: null, indexing_status: null,
  retrieval_available: null, title: null, associations: [],
};
const history = { contract_version: 1, items: [item], total: 30, offset: 0, limit: 25, rag_source_status: 'unavailable' };
const summary = { contract_version: 1, total_documents: 30, csv_imports: 30, rag_documents: null,
  rag_failed_publications: null,
  processed_documents: 20, pending_documents: 5, failed_documents: 2, partial_documents: 3,
  fully_screened_periods: 0, partially_screened_periods: 0, missing_periods: 0,
  coverage_percentage: null, last_successful_upload: null, last_successful_screening: null,
  rag_source_status: 'unavailable', metrics_scope: 'known_records', expectations_configured: false };
const periods = { contract_version: 1, items: [], total: 0, offset: 0, limit: 25,
  expectations_configured: false, coverage_percentage: null,
  counts: { complete: 0, partial: 0, missing: 0, pending: 0, failed: 0, not_applicable: 0, unknown: 0 }, rag_source_status: 'unavailable' };
const response = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status, headers: { 'content-type': 'application/json' } });
async function settle() { await act(async () => { await new Promise(resolve => setTimeout(resolve, 20)); }); }
async function render() {
  const load = Object.values(loaders)[0];
  expect(load, 'coverage page is not implemented').toBeDefined();
  const { CoveragePage } = await load() as { CoveragePage: () => JSX.Element };
  const app = document.createElement('main'); document.body.append(app); root = createRoot(app);
  act(() => root!.render(createElement(CoveragePage))); await settle(); return app;
}
function mockApi() {
  const mock = vi.fn(async (url: RequestInfo | URL, _init?: RequestInit) => {
    const path = String(url);
    if (path.includes('/overview')) return response(summary);
    if (path.includes('/uploads/')) return response({ contract_version: 1, document: item, associations: [], audit: [], validation_errors: { INVALID_TIMESTAMP: 1 } });
    if (path.includes('/uploads')) return response(history);
    if (path.includes('/periods')) return response(periods);
    return response({ error: { code: 'not_found', message: 'private error', retryable: false } }, 404);
  }); vi.stubGlobal('fetch', mock); return mock;
}
function click(app: HTMLElement, label: string) {
  const button = [...app.querySelectorAll('button')].find(b => b.textContent === label);
  expect(button, `missing button ${label}`).toBeDefined(); act(() => button!.click());
}

describe('coverage page', () => {
  it('shows six sections, backend totals and explicit unknown provenance', async () => {
    mockApi(); const app = await render();
    expect(app.textContent).toContain('Data Coverage & Upload History');
    for (const label of ['Overview', 'Upload History', 'CSV Imports', 'RAG Documents', 'Screening Coverage', 'Missing Data']) expect(app.textContent).toContain(label);
    click(app, 'Upload History'); await settle();
    expect(app.textContent).toContain('transactions.csv'); expect(app.textContent).toContain('Unknown');
    expect(app.querySelector('table')).not.toBeNull();
  });
  it('requests server pagination and CSV category filters', async () => {
    const fetchMock = mockApi(); const app = await render();
    click(app, 'CSV Imports'); await settle();
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes('category=csv'))).toBe(true);
    click(app, 'Next'); await settle();
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes('offset=25'))).toBe(true);
  });
  it('opens safe detail with validation reasons and keyboard dismissal', async () => {
    mockApi(); const app = await render(); click(app, 'Upload History'); await settle();
    click(app, 'Inspect'); await settle();
    expect(app.querySelector('[role="dialog"]')).not.toBeNull(); expect(app.textContent).toContain('INVALID_TIMESTAMP');
    act(() => document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })));
    expect(app.querySelector('[role="dialog"]')).toBeNull();
  });
  it('does not classify unconfigured periods as missing', async () => {
    mockApi(); const app = await render(); click(app, 'Missing Data'); await settle();
    expect(app.textContent).toContain('No reporting expectations configured');
    expect(app.textContent).not.toContain('100%');
  });
  it('shows a safe error and retry action', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response({ error: { message: '<script>private</script>' } }, 503)));
    const app = await render(); expect(app.querySelector('[role="alert"]')).not.toBeNull();
    expect(app.textContent).not.toContain('private'); expect(app.querySelector('script')).toBeNull();
    expect(app.textContent).toContain('Refresh');
  });
  it('diagnoses a running backend without coverage routes and retries successfully', async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(response({ error: { code: 'case_not_found', message: 'Case not found.' } }, 404))
      .mockResolvedValue(response(summary));
    vi.stubGlobal('fetch', fetchMock);
    const app = await render();
    expect(app.querySelector('[role="alert"]')?.textContent).toContain('Restart the backend');
    click(app, 'Retry'); await settle();
    expect(app.querySelector('[role="alert"]')).toBeNull();
    expect(app.textContent).toContain('Known uploaded documents');
    expect(fetchMock.mock.calls.every(([url]) => String(url).includes('/overview'))).toBe(true);
  });
  it('keeps upload history usable when the overview endpoint fails', async () => {
    const fetchMock = mockApi();
    fetchMock.mockImplementation(async url => String(url).includes('/overview')
      ? response({ error: { code: 'coverage_unavailable' } }, 503) : response(history));
    const app = await render(); click(app, 'Upload History'); await settle();
    expect(app.textContent).toContain('transactions.csv');
    expect(app.querySelector('[role="alert"]')).toBeNull();
    click(app, 'Refresh'); await settle();
    expect(app.textContent).toContain('transactions.csv');
  });
  it('rejects invalid history and unknown status contracts', async () => {
    const load = Object.values(contractLoaders)[0]; expect(load).toBeDefined();
    const { decodeHistory } = await load() as { decodeHistory: (v: unknown) => unknown };
    expect(decodeHistory(history)).toMatchObject({ total: 30 });
    for (const value of [null, {}, { ...history, limit: 101 }, { ...history, total: -1 },
      { ...history, items: [{ ...item, status: 'screened' }] }, { ...history, items: [{ ...item, accepted_count: -2 }] }]) {
      expect(() => decodeHistory(value)).toThrow();
    }
  });
  it('submits explicit reporting expectations through guarded server mutation', async () => {
    const fetchMock = mockApi();
    fetchMock.mockImplementation(async (url, init?: RequestInit) => {
      if (init?.method === 'POST') return response({ expectation_ids: ['period-1'] });
      if (String(url).includes('/overview')) return response(summary);
      return response(history);
    });
    const app = await render();
    const form = app.querySelector<HTMLFormElement>('.coverage-config form')!;
    for (const [name, value] of Object.entries({ entity: 'Demo', label: 'Monthly review', start: '2026-01-01', end: '2026-02-01', sources: 'csv:transactions' })) {
      form.querySelector<HTMLInputElement>(`[name="${name}"]`)!.value = value;
    }
    act(() => form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true })));
    await settle();
    const mutation = fetchMock.mock.calls.find(([, init]) => (init as RequestInit | undefined)?.method === 'POST');
    expect(mutation).toBeDefined();
    const init = mutation![1] as RequestInit;
    expect(new Headers(init.headers).get('x-fraudlens-client')).toBe('csv-ui-v1');
    expect(JSON.parse(String(init.body))).toMatchObject({ entity: 'Demo', required_sources: [{ category: 'csv', source: 'transactions' }], operations: ['prediction'] });
    expect(String(init.body)).not.toContain('uploaded_by');
  });
  it('applies filters to backend queries and matching export links', async () => {
    const fetchMock = mockApi(); const app = await render();
    const form = app.querySelector<HTMLFormElement>('.coverage-filters')!;
    form.querySelector<HTMLInputElement>('[name="entity"]')!.value = 'Demo';
    form.querySelector<HTMLInputElement>('[name="q"]')!.value = 'January';
    act(() => form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true })));
    await settle(); click(app, 'Upload History'); await settle();
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes('entity=Demo') && String(url).includes('q=January'))).toBe(true);
    expect(app.querySelector<HTMLAnchorElement>('.coverage-export')?.href).toContain('entity=Demo');
    click(app, 'Missing Data'); await settle();
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes('gaps_only=true'))).toBe(true);
  });
});
