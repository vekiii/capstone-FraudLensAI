import { useCallback, useEffect, useState, type ChangeEvent } from 'react';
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

  const onFile = useCallback(async (event: ChangeEvent<HTMLInputElement>) => {
    const input = event.currentTarget;
    const file = input.files?.[0];
    if (!file) return;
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
      input.value = '';
    }
  }, []);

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

  return <section className="section-block csv-quality-panel" aria-labelledby="csv-quality-title">
    <h2 id="csv-quality-title">CSV quality check</h2>
    <p>Upload a synthetic transaction CSV to validate and clean rows. This quality report does not run fraud scoring.</p>
    <label htmlFor="csv-quality-upload">Choose a CSV file</label>
    <input id="csv-quality-upload" type="file" accept=".csv,text/csv" onChange={onFile} disabled={busy} />
    <form onSubmit={(event) => {
      event.preventDefault();
      const id = savedJobId.trim();
      if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(id)) return;
      setQuality(null); setRows(null); setJob(null); setError(null);
      setJobId(id); setRefresh(value => value + 1);
    }}>
      <label htmlFor="csv-saved-job">Saved quality job ID</label>{' '}
      <input id="csv-saved-job" value={savedJobId} maxLength={36} required pattern="[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}" onChange={event => setSavedJobId(event.target.value)} />{' '}
      <button type="submit" disabled={busy}>Open saved quality job</button>
    </form>
    {jobId && <p>Save this quality job ID to reopen its stored results: <code>{jobId}</code></p>}
    <div aria-live="polite" aria-atomic="true" className="csv-job-status">{progress}</div>
    {error && <p role="alert">{error}</p>}
    {job && <p>Job status: {job.status}{job.attempt > 0 ? ` · attempt ${job.attempt}` : ''}</p>}
    {(job?.status === 'failed' || job?.status === 'blocked') && <button type="button" aria-label="Retry CSV processing" onClick={() => void retry()} disabled={busy}>Retry processing</button>}
    {quality && <div className="csv-quality-result">
      <h3>Quality report</h3>
      {quality.empty && <p>No rows were present in this CSV.</p>}
      <p>{quality.counts.accepted_count} accepted, {quality.counts.rejected_count} rejected, {quality.counts.duplicate_count} duplicates from {quality.counts.source_count} source rows.</p>
      {quality.counts.rejected_count > 0 && <p>Partial quality: rejected rows require correction before preparation.</p>}
      <p>Quality checks only; model scoring eligibility has not been evaluated.</p>
      <ul aria-label="Quality reason counts">{Object.entries(quality.reason_counts).map(([reason, count]) => <li key={reason}>{reason}: {count}</li>)}</ul>
      {rows && <>
        {rows.items.length === 0 ? <p>No rows on this page.</p> : <div className="table-scroll"><table>
          <caption>CSV row outcomes</caption><thead><tr><th scope="col">Record</th><th scope="col">Event ID</th><th scope="col">Outcome</th><th scope="col">Primary reason</th></tr></thead>
          <tbody>{rows.items.map((row) => <tr key={row.record_number}><th scope="row">{row.record_number}</th><td>{row.event_id ?? '—'}</td><td>{row.outcome}</td><td>{row.primary_reason ?? '—'}</td></tr>)}</tbody>
        </table></div>}
        <nav aria-label="CSV result pages">
          <button type="button" onClick={() => void turnPage(Math.max(0, rows.offset - rows.limit))} disabled={busy || rows.offset === 0}>Previous page</button>
          <span>Rows {rows.total === 0 ? 0 : rows.offset + 1}–{Math.min(rows.offset + rows.items.length, rows.total)} of {rows.total}</span>
          <button type="button" onClick={() => void turnPage(rows.offset + rows.limit)} disabled={busy || rows.offset + rows.limit >= rows.total}>Next page</button>
        </nav>
      </>}
    </div>}
  </section>;
}
