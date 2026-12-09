import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, createElement, type ComponentType } from 'react';
import { createRoot, type Root } from 'react-dom/client';

type LineagePanelProps = { predictionRunId: string };
type LineagePanelType = ComponentType<LineagePanelProps>;
const predictionRunId = '00000000-0000-4000-8000-000000000041';
const digest = 'a'.repeat(64);
const lineageReceipt = {
  prediction_run_id: predictionRunId,
  status: 'resolved',
  semantic_digest: digest,
  replay_matches: true,
  verification_scope: 'synthetic_fixture',
  actual_model_parity: 'not_verified',
  references: {
    input: { digest, status: 'resolved' },
    configuration: { digest, status: 'resolved' },
    features: { digest, status: 'resolved' },
    model: { model_id: 'fixture-model-v1', sha256: digest, artifact_kind: 'base_detector', status: 'content_verified' },
    manifest: { sha256: digest, status: 'content_verified' },
    release: { release_id: 'fixture-release-v1', status: 'verified', created_at_utc: '2024-01-01T00:00:00Z' },
    code: { digest, status: 'resolved' },
    environment: { digest, status: 'resolved' },
    calibration: { status: 'unresolved', reason: 'prediction_snapshot_has_no_calibrator_reference' },
  },
  calibrator_versions: [],
  activation_history: [],
};
const replayReceipt = {
  prediction_run_id: predictionRunId,
  original_semantic_digest: digest,
  semantic_digest: digest,
  matches: true,
};
const readinessReceipt = { releases: [], active_csv_release_id: null, model_ready: false, integrity_status: 'no_active_release', reason: 'NO_ACTIVE_RELEASE' };
let root: Root | undefined;

async function loadPanel(): Promise<LineagePanelType | null> {
  try {
    const path = '../src/csv-pipeline/LineagePanel';
    const loaded = await import(/* @vite-ignore */ path) as { LineagePanel?: LineagePanelType };
    return loaded.LineagePanel ?? null;
  } catch {
    // T033 intentionally precedes T034; a missing component is a behavioral RED,
    // not a test collection or import-resolution failure.
    return null;
  }
}

function mount(Panel: LineagePanelType) {
  const node = document.createElement('main');
  document.body.append(node);
  root = createRoot(node);
  act(() => root!.render(createElement(Panel, { predictionRunId })));
  return node;
}

afterEach(() => {
  if (root) act(() => root?.unmount());
  root = undefined;
  document.body.replaceChildren();
  vi.unstubAllGlobals();
});

const response = (value: unknown) => new Response(JSON.stringify(value), {
  status: 200,
  headers: { 'content-type': 'application/json' },
});

describe('CSV immutable lineage panel (T034)', () => {
  it('distinguishes verified synthetic fixture bytes from unverified actual-model parity', async () => {
    const Panel = await loadPanel();
    expect(Panel, 'missing T034 functionality: CSV lineage panel is not implemented').toBeTypeOf('function');
    if (!Panel) return;
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('/lineage')) return response(lineageReceipt);
      if (url.endsWith('/replay')) return response(replayReceipt);
      return response(readinessReceipt);
    });
    vi.stubGlobal('fetch', fetchMock);
    const node = mount(Panel);
    await act(async () => { await Promise.resolve(); });
    expect(node.textContent).toContain('Synthetic fixture');
    expect(node.textContent).toContain('Actual model parity has not been verified');
    expect(node.textContent).toContain('fixture-release-v1');
    expect(node.textContent).not.toContain('approved model verified');
  });

  it('shows replay result and semantic digest without presenting it as model parity', async () => {
    const Panel = await loadPanel();
    expect(Panel, 'missing T034 functionality: CSV lineage panel is not implemented').toBeTypeOf('function');
    if (!Panel) return;
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('/replay')) return response(replayReceipt);
      if (url.endsWith('/lineage')) return response(lineageReceipt);
      return response(readinessReceipt);
    });
    vi.stubGlobal('fetch', fetchMock);
    const node = mount(Panel);
    await act(async () => { await Promise.resolve(); });
    expect(node.textContent).toContain('Replay matches stored semantic digest');
    expect(node.textContent).toContain(digest);
    expect(node.textContent).toContain('not verified');
  });

  it('shows unresolved calibration and missing release references explicitly', async () => {
    const Panel = await loadPanel();
    expect(Panel, 'missing T034 functionality: CSV lineage panel is not implemented').toBeTypeOf('function');
    if (!Panel) return;
    const unresolved = {
      ...lineageReceipt,
      references: {
        ...lineageReceipt.references,
        release: { release_id: null, status: 'unresolved', reason: 'release_reference_missing' },
        calibration: { status: 'unresolved', reason: 'prediction_snapshot_has_no_calibrator_reference' },
      },
    };
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith('/releases')) return response(readinessReceipt);
      if (url.endsWith('/replay')) return response(replayReceipt);
      return response(unresolved);
    }));
    const node = mount(Panel);
    await act(async () => { await Promise.resolve(); });
    expect(node.textContent).toContain('Release reference unresolved');
    expect(node.textContent).toContain('Calibration reference unresolved');
    expect(node.textContent).toContain('prediction_snapshot_has_no_calibrator_reference');
  });
});
