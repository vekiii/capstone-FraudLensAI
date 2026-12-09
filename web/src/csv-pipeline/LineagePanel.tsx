import { useEffect, useState } from 'react';
import { getPredictionLineage, getPredictionReplay, getReleaseReadiness } from './api';
import type { PredictionLineage, PredictionReplay, ReleaseReadiness } from './contracts';

type Props = { predictionRunId: string | null };

export function LineagePanel({ predictionRunId }: Props) {
  const [lineage, setLineage] = useState<PredictionLineage | null>(null);
  const [replay, setReplay] = useState<PredictionReplay | null>(null);
  const [readiness, setReadiness] = useState<ReleaseReadiness | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    setLineage(null); setReplay(null); setReadiness(null); setError(null);
    if (predictionRunId) {
      void Promise.all([getPredictionLineage(predictionRunId), getPredictionReplay(predictionRunId), getReleaseReadiness()])
        .then(([lineageResult, replayResult, releaseResult]) => {
          if (live) { setLineage(lineageResult); setReplay(replayResult); setReadiness(releaseResult); }
        })
        .catch((cause: unknown) => { if (live) setError(cause instanceof Error ? cause.message : 'Lineage could not be loaded.'); });
    }
    return () => { live = false; };
  }, [predictionRunId]);

  return <section className="section-block csv-lineage-panel" aria-labelledby="csv-lineage-title">
    <h2 id="csv-lineage-title">Model lineage and reproducibility</h2>
    {!predictionRunId && <p>Lineage receipts appear after a prediction run is available.</p>}
    {error && <p role="alert">Lineage could not be verified: {error}</p>}
    {lineage && replay && <div aria-live="polite">
      <p>Prediction run <code>{lineage.prediction_run_id}</code> · receipt status: {lineage.status}.</p>
      <h3>Reproduction</h3>
      <p>{replay.matches ? 'Replay matches stored semantic digest' : 'Replay does not match the stored semantic digest'}: <code>{replay.semantic_digest}</code></p>
      <p>Verification scope: {lineage.verification_scope === 'synthetic_fixture' ? 'Synthetic fixture' : 'Registered artifact bytes only'}.</p>
      <p>Actual model parity has not been verified. A matching stored digest confirms the saved semantic receipt; it does not verify native model scoring.</p>
      <h3>Immutable references</h3>
      <dl>
        <dt>Release</dt><dd>{lineage.references.release.release_id ?? 'Release reference unresolved'} · {lineage.references.release.status}</dd>
        {lineage.references.release.reason && <dd>{lineage.references.release.reason}</dd>}
        <dt>Model version</dt><dd>{lineage.references.model.model_id} · {lineage.references.model.status} · SHA-256 <code>{lineage.references.model.sha256}</code></dd>
        <dt>Manifest</dt><dd>{lineage.references.manifest.status} · SHA-256 <code>{lineage.references.manifest.sha256}</code></dd>
        <dt>Input</dt><dd>{lineage.references.input.status} · {lineage.references.input.digest ? <code>{lineage.references.input.digest}</code> : 'digest unavailable'}</dd>
        <dt>Configuration</dt><dd>{lineage.references.configuration.status} · {lineage.references.configuration.digest ? <code>{lineage.references.configuration.digest}</code> : 'digest unavailable'}</dd>
        <dt>Features</dt><dd>{lineage.references.features.status} · {lineage.references.features.digest ? <code>{lineage.references.features.digest}</code> : 'digest unavailable'}</dd>
        <dt>Code and environment</dt><dd>code {lineage.references.code.status}; environment {lineage.references.environment.status}</dd>
        <dt>Calibration</dt><dd>{lineage.references.calibration.status === 'unresolved' ? 'Calibration reference unresolved' : lineage.references.calibration.status}{lineage.references.calibration.reason ? `: ${lineage.references.calibration.reason}` : ''}</dd>
      </dl>
      {lineage.calibrator_versions.length > 0 && <><h4>Registered calibrator versions</h4><ul>{lineage.calibrator_versions.map((item) => <li key={item.artifact_id}>{item.artifact_id} · {item.status} · {item.sha256}</li>)}</ul></>}
      <h3>Release state</h3>
      <p>Current active release: {readiness?.active_csv_release_id ?? 'none'} ({readiness?.integrity_status ?? 'unavailable'}). Historical prediction references above remain unchanged when activation or rollback changes the active release.</p>
      <nav aria-label="Lineage receipt sections"><a href="#csv-lineage-references">References</a>{' · '}<a href="#csv-lineage-activation">Activation history</a>{' · '}<a href="#csv-lineage-operator">Operator instructions</a></nav>
      <div id="csv-lineage-references"><h3>Verification status</h3><p>Receipt: {lineage.status}; replay {replay.matches ? 'matches' : 'does not match'}; actual-model parity: {lineage.actual_model_parity.replaceAll('_', ' ')}.</p></div>
      <div id="csv-lineage-activation"><h3>Activation history</h3>{lineage.activation_history.length === 0 ? <p>No activation history is attached to this receipt.</p> : <ol>{lineage.activation_history.map((item) => <li key={item.revision}>Revision {item.revision}: {item.operation}, {item.prior_release_id ?? 'no prior release'} → {item.active_release_id} ({item.created_at_utc})</li>)}</ol>}</div>
      <div id="csv-lineage-operator"><h3>Operator release activation</h3>
        <p>This page is read-only. It cannot select releases or accept artifact paths. Only activate a release after verifying its independent artifact receipt and trusted hashes.</p>
        <p>Use the local operator CLI with the expected current revision:</p>
        <pre><code>{`$env:PYTHONPATH = 'backend/src'\nuv run --locked python -m fraudlens.csv_pipeline.cli activate-release --release-id <verified-release-id> --expected-revision <current-revision>`}</code></pre>
        <p>Rollback is an append-only activation to a prior verified release; it does not rewrite this prediction’s stored release snapshot.</p>
      </div>
    </div>}
  </section>;
}
