import { act, createElement, type ComponentType } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, expect, it, vi } from 'vitest';

const metrics = () => ({
  brier: 0.12, log_loss: 0.4, average_precision: 0.7, average_precision_undefined_reason: null,
  roc_auc: 0.8, roc_auc_undefined_reason: null, precision: null,
  precision_undefined_reason: 'no_positive_decisions', recall: 0, recall_undefined_reason: null,
  f1: 0, f1_undefined_reason: null,
  confusion: { true_positive: 0, false_positive: 0, true_negative: 980, false_negative: 20 },
  decision_threshold: 0.2489517623052024, decision_source: 'raw_score_for_both_score_reports',
  reliability_bins: Array.from({ length: 10 }, (_, index) => ({
    bin_index: index, lower_inclusive: index / 10, upper_exclusive: index === 9 ? null : (index + 1) / 10,
    count: index === 0 ? 1000 : 0, mean_predicted: index === 0 ? 0.05 : null,
    observed_positive_rate: index === 0 ? 0.02 : null,
  })),
});
function receipt() {
  return { evaluation_id: 'eval-fixture', protocol_id: 'protocol-fixture', candidate_eligible: true,
    status: 'completed', created_at_utc: '2024-03-01T00:00:00Z', report: {
      eligible_count: 1000, positive_count: 20, negative_count: 980, prevalence: 0.02,
      raw_threshold: 0.2489517623052024,
      classification_policy: 'raw_threshold_preserved_for_both_score_reports',
      raw: metrics(), calibrated: metrics(),
      candidate: { eligible: true, reasons: [] as string[], automatic_promotion: false,
        activation_required: 'explicit_operator_acceptance_new_release' },
      auto_promoted: false, activation_required: 'explicit_operator_acceptance_new_release',
    } };
}
type Panel = ComponentType;
let root: Root | undefined;
async function loadPanel(): Promise<Panel> {
  const path = '../src/csv-pipeline/CalibrationPanel';
  const module = await import(/* @vite-ignore */ path).catch(() => null);
  expect(module?.CalibrationPanel, 'T043 missing calibration panel behavior').toBeTypeOf('function');
  return module.CalibrationPanel;
}
function mount(Panel: Panel) {
  const node = document.createElement('main'); document.body.append(node);
  root = createRoot(node); act(() => root!.render(createElement(Panel))); return node;
}
async function open(node: HTMLElement, id = 'eval-fixture') {
  const input = node.querySelector('input')!;
  act(() => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(input, id);
    input.dispatchEvent(new Event('input', { bubbles: true }));
  });
  await act(async () => { node.querySelector('form')!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true })); });
}
const response = (value: unknown, status = 200) => new Response(JSON.stringify(value), {
  status, headers: { 'content-type': 'application/json' },
});
afterEach(() => { if (root) act(() => root!.unmount()); root = undefined; document.body.replaceChildren(); vi.unstubAllGlobals(); });

it('starts with missing-label guidance without requesting or inventing metrics', async () => {
  const fetch = vi.fn(); vi.stubGlobal('fetch', fetch);
  const node = mount(await loadPanel());
  expect(node.textContent).toContain('Missing approved labels or report');
  expect(node.textContent).toContain('Raw review rule remains');
  expect(fetch).not.toHaveBeenCalled();
  expect(node.querySelector('input[type=file]')).toBeNull();
});

it('displays aggregate comparisons, counts, undefined reasons, empty bins and no-improvement status', async () => {
  const fetch = vi.fn(async (_input: RequestInfo | URL) => response(receipt())); vi.stubGlobal('fetch', fetch);
  const node = mount(await loadPanel()); await open(node);
  expect(node.textContent).toContain('1000 eligible; 20 positive; 980 negative');
  expect(node.textContent).toContain('No measured improvement');
  expect(node.textContent).toContain('Empty bin');
  expect(node.textContent).toContain('no_positive_decisions');
  expect(node.textContent).toContain('Brier');
  expect(node.textContent).toContain('Raw'); expect(node.textContent).toContain('Calibrated');
  expect(node.textContent).toContain('Explicit operator acceptance');
  expect(node.textContent).toContain('does not establish real-world effectiveness');
  expect(fetch.mock.calls[0][0]).toBe('/api/csv-pipeline/v1/evaluations/eval-fixture');
});

it('shows rejected candidates without activation controls', async () => {
  const value = receipt(); value.candidate_eligible = false; value.report.candidate.eligible = false;
  value.report.candidate.reasons = ['brier_acceptance_failed'];
  value.report.calibrated.brier = 0.2;
  vi.stubGlobal('fetch', vi.fn(async () => response(value)));
  const node = mount(await loadPanel()); await open(node);
  expect(node.textContent).toContain('Rejected'); expect(node.textContent).toContain('brier_acceptance_failed');
  expect(node.textContent).not.toContain('Explicit operator acceptance');
});

it('shows loading and discards a stale report when the evaluation ID changes', async () => {
  let resolve!: (value: Response) => void;
  vi.stubGlobal('fetch', vi.fn(() => new Promise<Response>(done => { resolve = done; })));
  const node = mount(await loadPanel()); await open(node);
  expect(node.textContent).toContain('Loading evaluation report');
  const input = node.querySelector('input')!;
  act(() => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(input, 'different-id');
    input.dispatchEvent(new Event('input', { bubbles: true }));
  });
  await act(async () => { resolve(response(receipt())); });
  expect(node.querySelector('table')).toBeNull();
  expect(node.textContent).toContain('Missing approved labels or report');
});

it('shows measured losses without promising improvement or activation', async () => {
  const value = receipt(); value.report.calibrated.brier = 0.1; value.report.calibrated.log_loss = 0.3;
  vi.stubGlobal('fetch', vi.fn(async () => response(value)));
  const node = mount(await loadPanel()); await open(node);
  expect(node.textContent).toContain('0.100000');
  expect(node.textContent).toContain('not automatically activated');
  expect(node.textContent).not.toContain('No measured improvement');
  expect(node.textContent).not.toContain('improved model');
});

it('handles network failure with a safe message and an available retry', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => { throw new Error('C:/private/labels.csv'); }));
  const node = mount(await loadPanel()); await open(node);
  expect(node.querySelector('[role=alert]')).not.toBeNull();
  expect(node.textContent).not.toContain('C:/private');
  expect(node.querySelector('button')!.disabled).toBe(false);
});

it('rejects arbitrary paths before sending an API request', async () => {
  const fetch = vi.fn(); vi.stubGlobal('fetch', fetch);
  const { getCalibrationEvaluation } = await import('../src/csv-pipeline/api');
  await expect(getCalibrationEvaluation('C:/private/labels.csv')).rejects.toThrow();
  expect(fetch).not.toHaveBeenCalled();
});

it('shows unavailable report and permits retry without echoing server text', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => response({ error: { code: 'not_found', message: 'private-label-sentinel', retryable: false } }, 404)));
  const node = mount(await loadPanel()); await open(node);
  expect(node.textContent).toContain('Missing approved labels or report');
  expect(node.textContent).not.toContain('private-label-sentinel');
  expect(node.querySelector('form')).not.toBeNull();
});

it.each(['label', 'nonfinite', 'counts', 'bins', 'policy'])('rejects unsafe or inconsistent aggregate %s responses', async (kind) => {
  const value = receipt();
  if (kind === 'label') Object.assign(value.report, { labels: [{ event_id: 'private-sentinel', label: 1 }] });
  if (kind === 'nonfinite') value.report.raw.brier = NaN;
  if (kind === 'counts') value.report.negative_count = 1000;
  if (kind === 'bins') value.report.raw.reliability_bins[1].mean_predicted = 0.1;
  if (kind === 'policy') value.report.raw_threshold = 0.5;
  vi.stubGlobal('fetch', vi.fn(async () => response(value)));
  const node = mount(await loadPanel()); await open(node);
  expect(node.textContent).toContain('invalid response');
  expect(node.textContent).not.toContain('private-sentinel');
  expect(node.querySelector('table')).toBeNull();
});
