import { useCallback, useEffect, useState, type ChangeEvent, type DragEvent } from 'react';
import { getCsvJob, getCsvRows, getQualityReport, retryCsvJob, uploadCsv } from './api';
import type { CsvJob, CsvRowPage, QualityReport } from './contracts';

const LAST_JOB_KEY = 'fraudlens.csvPipeline.lastJobId';
const SAFE_FAILURES: Record<string, string> = {
  EMPTY_FILE: 'The CSV file is empty.',
  INVALID_ENCODING: 'The CSV must use valid UTF-8 text.',
  INVALID_HEADER: 'The CSV headers do not match the supported transaction format.',
  FORBIDDEN_COLUMN: 'The CSV contains a column that cannot be used for quality processing.',
  MALFORMED_CSV: 'The CSV structure is invalid.',
  FILE_TOO_LARGE: 'The CSV exceeds the file size limit.',
  ROW_LIMIT: 'The CSV exceeds the row limit.',
  FIELD_LIMIT: 'A CSV field exceeds the supported size.',
  INVALID_AMOUNT_RECEIVED: 'One or more transaction rows have an invalid received amount.',
  STAGE_TIMEOUT: 'Processing took too long. You can retry this job.',
  INSUFFICIENT_STORAGE: 'There is not enough available storage to process this file.',
  STAGE_FAILED: 'The quality stage could not complete. You can retry this job.',
};

function failureText(job: CsvJob): string {
  return job.reason ? SAFE_FAILURES[job.reason] ?? 'The CSV job failed a quality check.' : 'The CSV job failed a quality check.';
}

export function QualityPanel({ onDatasetReady }: { onDatasetReady?: (datasetId: string, rejectedCount: number) => void }) {
  const [jobId, setJobId] = useState<string | null>(null);
  const [savedJobId, setSavedJobId] = useState('');
  const [job, setJob] = useState<CsvJob | null>(null);
  const [quality, setQuality] = useState<QualityReport | null>(null);
  const [rows, setRows] = useState<CsvRowPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);

  useEffect(() => { window.localStorage.removeItem(LAST_JOB_KEY); }, []);

  useEffect(() => {
    if (!jobId) return;
    let live = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const poll = async () => {
      try {
        const current = await getCsvJob(jobId);
        if (!live) return;
        setJob(current);
        setError(null);
        if (current.status === 'succeeded' && current.dataset_id) {
          const [report, page] = await Promise.all([
            getQualityReport(current.dataset_id), getCsvRows(current.dataset_id),
          ]);
          if (!live) return;
          setQuality(report);
          setRows(page);
          onDatasetReady?.(report.dataset_id, report.counts.rejected_count);
        } else if (current.status === 'queued' || current.status === 'running') {
          timer = setTimeout(poll, 1000);
        } else if (current.status === 'failed' || current.status === 'blocked') {
          setQuality(null);
          setRows(null);
          setError(failureText(current));
        }
      } catch (cause) {
        if (live) setError(cause instanceof Error ? cause.message : 'The CSV service could not complete that request.');
      }
    };
    void poll();
    return () => { live = false; if (timer) clearTimeout(timer); };
  }, [jobId, refresh]);

  const processFile = useCallback(async (file: File, reset?: () => void) => {
    setBusy(true);
    setError(null);
    setQuality(null);
    setRows(null);
    try {
      const receipt = await uploadCsv(file);
      setJob(null);
      setJobId(receipt.job_id);
      setRefresh((value) => value + 1);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'The CSV service could not complete that request.');
    } finally {
      setBusy(false);
      reset?.();
    }
  }, []);

  const onFile = useCallback(async (event: ChangeEvent<HTMLInputElement>) => {
    const input = event.currentTarget;
    const file = input.files?.[0];
    if (file) await processFile(file, () => { input.value = ''; });
  }, [processFile]);

  const onDrop = useCallback((event: DragEvent<HTMLLabelElement>) => {
    event.preventDefault();
    const file = event.dataTransfer.files[0];
    if (file) void processFile(file);
  }, [processFile]);

  const retry = useCallback(async () => {
    if (!jobId) return;
    setBusy(true);
    setError(null);
    try {
      await retryCsvJob(jobId);
      setJob(null);
      setQuality(null);
      setRows(null);
      setRefresh((value) => value + 1);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'The CSV service could not complete that request.');
    } finally {
      setBusy(false);
    }
  }, [jobId]);

  const turnPage = useCallback(async (offset: number) => {
    if (!job?.dataset_id || !rows) return;
    setBusy(true);
    try {
      setRows(await getCsvRows(job.dataset_id, offset, rows.limit));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'The saved CSV rows could not be loaded.');
    } finally {
      setBusy(false);
    }
  }, [job, rows]);

  const progress = !job ? (busy ? 'Submitting CSV' : 'Choose a CSV file') :
    job.status === 'queued' || job.status === 'running' ? 'Processing' :
      job.status === 'succeeded' ? 'Quality processing complete' : 'Processing failed';

  const processing = busy || job?.status === 'queued' || job?.status === 'running';

  return <section className="section-block csv-quality-panel" aria-labelledby="csv-quality-title">
    <div className="csv-section-heading"><div><span className="csv-eyebrow">01 / DATA INTAKE</span><h2 id="csv-quality-title">Review a transaction dataset</h2></div><span className="csv-scope-tag">SYNTHETIC DATA ONLY</span></div>
    <p className="csv-intro">Upload a CSV to validate its structure and inspect every row outcome. Quality checks do not run model scoring.</p>
    <label className={`csv-dropzone${busy ? ' is-busy' : ''}`} htmlFor="csv-quality-upload"
      onDragOver={event => event.preventDefault()} onDrop={onDrop}>
      <span className="csv-drop-icon" aria-hidden="true">↑</span>
      <span className="csv-drop-title">{busy ? 'Sending your dataset…' : 'Choose a CSV file or drop it here'}</span>
      <span className="csv-drop-hint">Up to 10 MiB · synthetic transaction records</span>
      <input id="csv-quality-upload" type="file" accept=".csv,text/csv" onChange={onFile} disabled={busy} />
    </label>
    <details className="csv-saved-job">
      <summary>Open a saved quality report</summary>
      <form className="csv-saved-job-form" onSubmit={(event) => {
      event.preventDefault();
      const id = savedJobId.trim();
      if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(id)) return;
      setQuality(null); setRows(null); setJob(null); setError(null);
      setJobId(id); setRefresh(value => value + 1);
    }}>
      <label htmlFor="csv-saved-job">Saved quality job ID</label>
      <input id="csv-saved-job" value={savedJobId} maxLength={36} required pattern="[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}" onChange={event => setSavedJobId(event.target.value)} />
      <button type="submit" disabled={busy}>Open saved quality job</button>
    </form>
    </details>
    {jobId && <p className="csv-job-id">Save this job ID to reopen its stored results: <code>{jobId}</code></p>}
    <div aria-live="polite" aria-atomic="true" aria-busy={processing} className={`csv-job-status${processing ? ' is-processing' : ''}`}>
      {processing && <span className="csv-spinner" aria-hidden="true" />}
      <span>{progress}{job?.attempt ? ` · attempt ${job.attempt}` : ''}</span>
      {processing && <span className="csv-progress-track" aria-hidden="true"><span /></span>}
    </div>
    {error && <p role="alert" className="csv-error-banner">{error}</p>}
    {job && !processing && <p className={`csv-job-badge is-${job.status}`}>Job {job.status}{job.attempt > 0 ? ` · attempt ${job.attempt}` : ''}</p>}
    {(job?.status === 'failed' || job?.status === 'blocked') && <button className="csv-action-button" type="button" aria-label="Retry CSV processing" onClick={() => void retry()} disabled={busy}>Retry processing</button>}
    {quality && <div className="csv-quality-result">
      <div className="csv-result-heading"><div><span className="csv-eyebrow">QUALITY REPORT</span><h3>Dataset validation</h3></div><span className="csv-digest">Report · {quality.quality_digest.slice(0, 12)}</span></div>
      {quality.empty && <p className="csv-empty-note">No transaction rows were present in this CSV.</p>}
      <div className="csv-stat-grid" aria-label="Dataset row counts">
        <article className="csv-stat-card is-accepted"><span>Accepted</span><strong>{quality.counts.accepted_count.toLocaleString()}</strong><small>ready for preparation</small></article>
        <article className={`csv-stat-card${quality.counts.rejected_count ? ' is-rejected' : ''}`}><span>Rejected</span><strong>{quality.counts.rejected_count.toLocaleString()}</strong><small>{quality.counts.rejected_count ? 'needs correction' : 'no rejected rows'}</small></article>
        <article className="csv-stat-card"><span>Duplicates</span><strong>{quality.counts.duplicate_count.toLocaleString()}</strong><small>not counted twice</small></article>
        <article className="csv-stat-card"><span>Source rows</span><strong>{quality.counts.source_count.toLocaleString()}</strong><small>total inspected</small></article>
      </div>
      {quality.counts.rejected_count > 0 && <p className="csv-error-banner" role="status">{quality.counts.rejected_count.toLocaleString()} rejected rows need attention. They remain visible below; preparation and scoring are blocked until the dataset is corrected.</p>}
      <p className="csv-scope-note">Quality checks only · Model scoring eligibility has not been evaluated.</p>
      {Object.keys(quality.reason_counts).length > 0 && <div className="csv-reason-list" aria-label="Quality reason counts">{Object.entries(quality.reason_counts).map(([reason, count]) => <span className="csv-reason-chip" key={reason}>{reason.replaceAll('_', ' ').toLowerCase()} <strong>{count.toLocaleString()}</strong></span>)}</div>}
      {rows && <>
        <div className="csv-preview-heading"><div><h4>Row preview</h4><p>Rejected rows are highlighted with their primary correction reason.</p></div><span>{rows.total.toLocaleString()} rows</span></div>
        {rows.items.length === 0 ? <p className="csv-empty-note">No rows on this page.</p> : <div className="csv-table-scroll" tabIndex={0} aria-label="Scrollable CSV row outcomes">
          <table className="csv-outcomes-table">
            <caption>CSV row outcomes · page {rows.total === 0 ? 0 : Math.floor(rows.offset / rows.limit) + 1}</caption><thead><tr><th scope="col">Record</th><th scope="col">Event ID</th><th scope="col">Outcome</th><th scope="col">Primary reason</th></tr></thead>
            <tbody>{rows.items.map((row) => <tr key={row.record_number} className={`csv-row-${row.outcome}`}>
              <th scope="row">{row.record_number}</th><td>{row.event_id ?? '—'}</td>
              <td><span className={`csv-outcome-tag is-${row.outcome}`}>{row.outcome}</span></td>
              <td>{row.primary_reason ? <span className="csv-row-reason">{row.primary_reason.replaceAll('_', ' ').toLowerCase()}</span> : <span className="csv-no-reason">No correction needed</span>}</td>
            </tr>)}</tbody>
          </table>
        </div>}
        <nav className="csv-pagination" aria-label="CSV result pages">
          <button className="csv-secondary-button" type="button" onClick={() => void turnPage(Math.max(0, rows.offset - rows.limit))} disabled={busy || rows.offset === 0}>Previous</button>
          <span aria-live="polite">Rows {rows.total === 0 ? 0 : rows.offset + 1}–{Math.min(rows.offset + rows.items.length, rows.total)} of {rows.total}</span>
          <button className="csv-secondary-button" type="button" onClick={() => void turnPage(rows.offset + rows.limit)} disabled={busy || rows.offset + rows.limit >= rows.total}>Next</button>
        </nav>
        {busy && <p className="csv-page-loading" role="status"><span className="csv-spinner" aria-hidden="true" /> Loading row preview…</p>}
      </>}
    </div>}
  </section>;
}
