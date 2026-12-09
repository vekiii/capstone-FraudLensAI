import { useEffect, useRef, useState, type FormEvent } from 'react';
import { CsvPipelineApiError, getMonitoring, getOperations, requestMonitoring } from './api';
import type { MonitoringReceipt, Operations } from './contracts';

type Props = { runId: string | null; predictionRunId?: string | null };
const uuidPattern = '[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}';
const text = (s: string) => s.replaceAll('_', ' ');
const number = (n: number | null) => n === null ? 'Unavailable' : n.toPrecision(6);

export function MonitoringPanel({ runId, predictionRunId = null }: Props) {
  const [referenceId, setReferenceId] = useState('');
  const [result, setResult] = useState<MonitoringReceipt | null>(null);
  const [operations, setOperations] = useState<Operations | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [operationsError, setOperationsError] = useState(false);
  const [busy, setBusy] = useState(false);
  const generation = useRef(0);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const refreshRead = useRef<(() => Promise<void>) | null>(null);
  const stop = () => { generation.current += 1; refreshRead.current = null; if (timer.current) clearTimeout(timer.current); };
  useEffect(() => {
    stop(); setResult(null); setMessage(null); setBusy(false);
    setOperations(null); setOperationsError(false);
    let live = true;
    if (runId) void getOperations().then(value => { if (live) { setOperations(value); setOperationsError(false); } })
      .catch(() => { if (live) setOperationsError(true); });
    return () => { live = false; stop(); };
  }, [runId, predictionRunId]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!runId || !new RegExp(`^${uuidPattern}$`).test(referenceId.trim())) return;
    stop(); const current = generation.current;
    setBusy(true); setMessage(null); setResult(null);
    try {
      const receipt = await requestMonitoring(runId, referenceId.trim(), predictionRunId);
      async function refresh() {
        if (generation.current !== current) return;
        setMessage(null); setBusy(true);
        try {
          const value = await getMonitoring(receipt.monitoring_id);
          if (generation.current !== current) return;
          // A different source's receipt must never be rendered as this request.
          if (value.target_preparation_id !== runId || value.target_prediction_run_id !== predictionRunId ||
              value.reference_id !== referenceId.trim() || value.job_id !== receipt.job_id || value.monitoring_id !== receipt.monitoring_id) {
            throw new Error('invalid receipt');
          }
          setResult(value);
          if (value.status === 'queued' || value.status === 'running') timer.current = setTimeout(() => { void refresh(); }, 1000);
          else setBusy(false);
          try {
            const ops = await getOperations();
            if (generation.current === current) { setOperations(ops); setOperationsError(false); }
          } catch { if (generation.current === current) setOperationsError(true); }
        } catch (error) { failed(error); }
      }
      function failed(error: unknown) {
        if (generation.current !== current) return;
        setBusy(false); setResult(null);
        setMessage(error instanceof CsvPipelineApiError ? error.message : 'The CSV service returned an invalid response.');
      }
      refreshRead.current = refresh;
      await refresh();
    } catch (error) {
      if (generation.current === current) {
        setBusy(false); setMessage(error instanceof CsvPipelineApiError ? error.message : 'The CSV service returned an invalid response.');
      }
    }
  }
  const report = result?.report;
  return <section className="section-block" aria-labelledby="csv-monitoring-title">
    <h2 id="csv-monitoring-title">Population drift and operations</h2>
    <p>Compare this {predictionRunId ? 'prediction run' : 'preparation source (data only)'} with an explicit approved reference. References are immutable; no latest baseline is selected automatically.</p>
    <p>Ask the operator to register a reference using the register-reference CLI command. Monitoring is read-only for models and releases. Human analysts retain final decisions.</p>
    {!runId && <p>Prepare a CSV source before requesting monitoring.</p>}
    {runId && <p>Preparation: {runId}{predictionRunId && <>; prediction run: {predictionRunId}</>}</p>}
    <form onSubmit={submit}>
      <label htmlFor="csv-reference-id">Approved reference ID</label>{' '}
      <input id="csv-reference-id" value={referenceId} maxLength={36} pattern={uuidPattern} required
        onChange={e => { stop(); setReferenceId(e.target.value); setResult(null); setBusy(false); setMessage(null); }} />{' '}
      <button disabled={!runId || busy || !referenceId.trim()} type="submit">Compare distributions</button>
    </form>
    {message && <p role="alert">{message}</p>}
    {message && refreshRead.current && !busy && <button type="button" onClick={() => { void refreshRead.current?.(); }}>Refresh monitoring status</button>}
    {busy && <p role="status">Monitoring {result?.status ?? 'queued'}; waiting for the worker. No comparison is available until publication.</p>}
    {result && <p>Monitoring status: {result.status}{result.reason && `; ${text(result.reason)}`}.</p>}
    {report && <>
      <h3>Frozen comparison</h3>
      <p>Reference sample: {report.reference_count ?? 'Unavailable'}; target sample: {report.target_count} eligible records. Both populations require at least 1000.</p>
      <p>Target source records: {report.target_source_count}; rejected: {report.target_rejected_count}.</p>
      <p>Policy: {report.policy_version}; digest: {report.policy_digest}.</p>
      <p>Reference digest: {report.reference_digest ?? 'Unavailable'}; target digest: {report.target_digest}; report digest: {report.semantic_digest}.</p>
      <dl>{Object.entries(report.versions).map(([name, value]) => <div key={name}><dt>{text(name)}</dt><dd>{value ?? 'Not applicable (data only or raw only)'}</dd></div>)}</dl>
      <p>Population drift is a heuristic, not evidence of predictive degradation. Currency mix can influence currency-scoped amount distributions.</p>
      <p>Performance unavailable: approved labels unavailable. No accuracy is inferred from model scores or analyst decisions.</p>
      {report.status === 'unavailable' ? <p>Comparison unavailable: {text(report.reason!)}. Distances are unavailable.</p> : <>
        <p>{report.warning ? 'Distribution warning: inspect the flagged fields and rates.' :
          Object.values(report.fields!).some(field => field.distance !== null) ?
            'No drift warning: observed distributions are stable under the frozen policy; inspect any unavailable fields.' :
            'Distribution comparison unavailable: no observed distributions. Missing-value rates remain available.'}</p>
        <p>Warnings use Jensen-Shannon distance &gt; 0.1 or rate increase &gt; 0.05.</p>
        <table><caption>Frozen bins and base-2 Jensen-Shannon distances</caption>
          <thead><tr><th>Field</th><th>Bins</th><th>Reference counts</th><th>Target counts</th><th>Distance</th><th>Status</th></tr></thead>
          <tbody>{Object.entries(report.fields!).map(([name, field]) => <tr key={name}><th>{name}</th><td>{JSON.stringify(field.bins)}</td><td>{field.reference_counts.join(', ')}</td><td>{field.target_counts.join(', ')}</td><td>{number(field.distance)}</td><td>{field.reason ? text(field.reason) : field.warning ? 'Warning' : 'No warning'}</td></tr>)}</tbody>
        </table>
        <table><caption>Missing, unknown and rejection rates</caption><thead><tr><th>Rate</th><th>Reference</th><th>Target</th><th>Delta</th><th>Status</th></tr></thead>
          <tbody>{Object.entries(report.rates!).map(([name, rate]) => <tr key={name}><th>{name}</th><td>{number(rate.reference)}</td><td>{number(rate.target)}</td><td>{number(rate.delta)}</td><td>{rate.warning ? 'Warning' : 'No warning'}</td></tr>)}</tbody>
        </table>
      </>}
    </>}
    <h3>Worker operations</h3>
    {operationsError && <p role="alert">Operations unavailable; no zero counts are inferred.</p>}
    {operations && <>
      <p>Queue: {operations.queue_size}; queued: {operations.queued_count}; running: {operations.running_count}; failed: {operations.failed_count}; retried: {operations.retried_count}.</p>
      <p>Model readiness: {operations.model_readiness.integrity_status}. Data-only comparisons do not require a model.</p>
      <ul>{operations.stage_durations.map(s => <li key={s.stage}>{s.stage}: {s.completed_attempts} completed attempts; {number(s.total_seconds)} seconds total.</li>)}</ul>
      <table><caption>Recent worker jobs (bounded to 20)</caption><thead><tr><th>Stage</th><th>Status</th><th>Attempt</th><th>Reason</th><th>Seconds</th></tr></thead>
        <tbody>{operations.recent_jobs.map(j => <tr key={j.job_id}><th>{j.stage}</th><td>{j.status}</td><td>{j.attempt}</td><td>{j.reason ?? 'None'}</td><td>{number(j.duration_seconds)}</td></tr>)}</tbody>
      </table>
      <table><caption>Recent quality trend</caption><thead><tr><th>UTC</th><th>Source</th><th>Accepted</th><th>Rejected</th><th>Duplicate</th></tr></thead>
        <tbody>{operations.quality_trend.map((q, i) => <tr key={i}><th>{q.created_at_utc}</th><td>{q.source_count}</td><td>{q.accepted_count}</td><td>{q.rejected_count}</td><td>{q.duplicate_count}</td></tr>)}</tbody>
      </table>
    </>}
  </section>;
}
