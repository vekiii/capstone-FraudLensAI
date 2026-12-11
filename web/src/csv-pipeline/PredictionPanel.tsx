import { useEffect, useRef, useState } from 'react';
import { createPreparation, getCsvJob, getFeaturePage, getPreparation, getPredictions, getReleaseReadiness, requestPredictions, CsvPipelineApiError } from './api';
import type { FeatureRecordPage, PredictionPage, PreparationRun, ReleaseReadiness } from './contracts';

type Props = { datasetId: string | null; releaseId?: string | null; runId?: string | null; predictionRunId?: string | null; qualityRejectedCount?: number; onPredictionRunIdChange?: (id: string | null) => void; onPreparationRunIdChange?: (id: string | null) => void };
const MAX_SOURCE_ROWS = 100_000;
const PAGE_SIZE = 100;

export function PredictionPanel({ datasetId, releaseId = null, runId: initialRunId = null, predictionRunId: initialPredictionId = null, qualityRejectedCount = 0, onPredictionRunIdChange, onPreparationRunIdChange }: Props) {
  const [coverageStart, setCoverageStart] = useState('');
  const [coverageEnd, setCoverageEnd] = useState('');
  const [continuous, setContinuous] = useState(true);
  const [runId, setRunId] = useState<string | null>(initialRunId);
  const [predictionRunId, setPredictionRunId] = useState<string | null>(initialPredictionId);
  const [run, setRun] = useState<PreparationRun | null>(null);
  const [features, setFeatures] = useState<FeatureRecordPage | null>(null);
  const [predictions, setPredictions] = useState<PredictionPage | null>(null);
  const [releaseReadiness, setReleaseReadiness] = useState<ReleaseReadiness | null>(null);
  const [releaseCheckComplete, setReleaseCheckComplete] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [featureDateFrom, setFeatureDateFrom] = useState('');
  const [featureDateTo, setFeatureDateTo] = useState('');
  const [featureSearch, setFeatureSearch] = useState('');
  const previousDatasetId = useRef(datasetId);

  useEffect(() => { onPredictionRunIdChange?.(predictionRunId); }, [predictionRunId, onPredictionRunIdChange]);
  useEffect(() => { onPreparationRunIdChange?.(runId); }, [runId, onPreparationRunIdChange]);

  useEffect(() => {
    if (previousDatasetId.current !== datasetId) {
      previousDatasetId.current = datasetId;
      setCoverageStart('');
      setCoverageEnd('');
      setContinuous(true);
      setRunId(null);
      setPredictionRunId(null);
      setRun(null);
      setFeatures(null);
      setPredictions(null);
      setReleaseReadiness(null);
      setReleaseCheckComplete(false);
      setFeatureDateFrom('');
      setFeatureDateTo('');
      setFeatureSearch('');
      setError(null);
      setBusy(false);
      return;
    }
    setRunId(initialRunId);
    setPredictionRunId(initialPredictionId);
  }, [datasetId, initialRunId, initialPredictionId]);
  useEffect(() => {
    if (!runId) return;
    let live = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const deadline = Date.now() + 120_000;
    const load = () => void getPreparation(runId).then(async (value) => {
      if (!live) return;
      setRun(value);
      if (value.status === 'queued' || value.status === 'running') {
        if (Date.now() >= deadline) setError('Preparation has not completed within the 120-second stage deadline. No partial features or scores are displayed.');
        else timer = setTimeout(load, 1000);
        return;
      }
      if (value.status === 'complete' || value.status === 'incomplete') {
        const page = await getFeaturePage(runId, 0, PAGE_SIZE);
        if (live) setFeatures(page);
      }
      if (value.scoring_eligible && value.counts.scoreable_count > 0 && predictionRunId) {
        const page = await getPredictions(predictionRunId, 0, PAGE_SIZE);
        if (live) setPredictions(page);
      } else if (!value.scoring_eligible) {
        setPredictions(null);
      }
      if (value.scoring_eligible && value.counts.scoreable_count > 0 && !releaseId && !predictionRunId) {
        setReleaseReadiness(null);
        setReleaseCheckComplete(false);
        try {
          const readiness = await getReleaseReadiness();
          if (live) setReleaseReadiness(readiness);
        } catch (cause) {
          if (live) setError(cause instanceof Error ? cause.message : 'Model release readiness could not be checked.');
        } finally {
          if (live) setReleaseCheckComplete(true);
        }
      }
    }).catch((cause: unknown) => { if (live) setError(cause instanceof Error ? cause.message : 'Preparation could not be loaded.'); });
    load();
    return () => { live = false; if (timer) clearTimeout(timer); };
  }, [runId, predictionRunId, releaseId]);

  async function prepare() {
    if (!datasetId || !coverageStart || !coverageEnd) return;
    setBusy(true); setError(null); setRun(null); setFeatures(null); setPredictions(null);
    setPredictionRunId(null); setReleaseReadiness(null); setReleaseCheckComplete(false);
    try {
      const receipt = await createPreparation(datasetId, { coverage_start_utc: coverageStart, coverage_end_utc: coverageEnd, continuous });
      setRunId(receipt.run_id);
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Preparation could not be accepted.'); }
    finally { setBusy(false); }
  }
  async function score() {
    if (!runId || !effectiveReleaseId || !run?.scoring_eligible || run.counts.scoreable_count < 1) return;
    setBusy(true); setError(null);
    try {
      const receipt = await requestPredictions(runId, effectiveReleaseId);
      for (let attempt = 0; attempt < 120; attempt += 1) {
        const job = await getCsvJob(receipt.job_id);
        if (job.status === 'succeeded') { setPredictionRunId(receipt.prediction_run_id); return; }
        if (job.status === 'failed' || job.status === 'blocked') {
          throw new CsvPipelineApiError(job.reason === 'MODEL_UNAVAILABLE' ? 'model_unavailable' : 'pipeline_unavailable');
        }
        await new Promise((resolve) => setTimeout(resolve, 1000));
      }
      setError('Model scoring has not completed within the 120-second stage deadline. No partial scores are displayed.');
    }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'The approved model is unavailable; no scores were produced.'); }
    finally { setBusy(false); }
  }
  async function pagePredictions(offset: number) {
    if (!predictionRunId || !predictions) return;
    setBusy(true);
    try { setPredictions(await getPredictions(predictionRunId, offset, predictions.limit)); }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Predictions could not be loaded.'); }
    finally { setBusy(false); }
  }
  async function pageFeatures(offset: number) {
    if (!runId || !features) return;
    setBusy(true);
    try { setFeatures(await getFeaturePage(runId, offset, features.limit)); }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Feature records could not be loaded.'); }
    finally { setBusy(false); }
  }

  const ineligible = Boolean(run && (!run.scoring_eligible || run.counts.rejected_count > 0 || !run.coverage.continuous || run.counts.accepted_count === 0));
  const hasCalibratedScores = predictions?.items.some(item => item.calibration_status === 'active') ?? false;
  const effectiveReleaseId = releaseId ?? (releaseReadiness?.model_ready ? releaseReadiness.active_csv_release_id : null);
  const filteredFeatures = features?.items.filter(item => {
    const day = item.occurred_at_utc.slice(0, 10);
    const query = featureSearch.trim().toLocaleLowerCase();
    return (!featureDateFrom || day >= featureDateFrom)
      && (!featureDateTo || day <= featureDateTo)
      && (!query || item.event_id.toLocaleLowerCase().includes(query)
        || String(item.record_number).includes(query));
  }) ?? [];
  const featureTimeline = Object.entries(filteredFeatures.reduce<Record<string, number>>((days, item) => {
    const day = item.occurred_at_utc.slice(0, 10);
    days[day] = (days[day] ?? 0) + 1;
    return days;
  }, {})).sort(([a], [b]) => a.localeCompare(b));
  const timelineMax = Math.max(1, ...featureTimeline.map(([, count]) => count));
  const releaseBlockMessage = releaseReadiness?.integrity_status === 'unapproved'
    ? 'The active release does not match the approved model pins. No scores were requested.'
    : releaseReadiness?.integrity_status === 'artifact_unavailable'
      ? 'The approved model artifact failed its integrity check. No scores were requested.'
      : releaseReadiness?.integrity_status === 'runtime_unavailable'
        ? 'The pinned model runtime is unavailable. No scores were requested.'
        : releaseReadiness?.integrity_status === 'no_active_release'
          ? 'No approved model release is active. No scores were requested.'
          : releaseCheckComplete && !releaseReadiness
            ? 'Approved model readiness could not be verified. No scores were requested.'
            : 'Checking approved model release readiness.';
  return <section className="section-block csv-prediction-panel" aria-labelledby="csv-prediction-title">
    <h2 id="csv-prediction-title">Preparation and batch scoring</h2>
    <p>Declare the complete observation coverage. Timestamp gaps cannot establish whether transactions are missing; this declaration is your coverage assertion.</p>
    <p>CSV limits: 10 MiB, {MAX_SOURCE_ROWS.toLocaleString()} source records, and 64 KiB per decoded field. Results are paginated in pages of up to 500 rows.</p>
    {datasetId && <form onSubmit={(event) => { event.preventDefault(); void prepare(); }}>
      <label htmlFor="csv-coverage-start">Coverage starts (ISO 8601 with UTC offset)</label><input id="csv-coverage-start" type="text" placeholder="2024-01-01T00:00:00Z" value={coverageStart} onChange={(event) => setCoverageStart(event.target.value)} required />
      <label htmlFor="csv-coverage-end">Coverage ends (ISO 8601 with UTC offset)</label><input id="csv-coverage-end" type="text" placeholder="2024-01-03T00:00:00Z" value={coverageEnd} onChange={(event) => setCoverageEnd(event.target.value)} required />
      <label><input type="checkbox" checked={continuous} onChange={(event) => setContinuous(event.target.checked)} /> I confirm the declared coverage is continuous</label>
      <button type="submit" disabled={busy}>Prepare features</button>
    </form>}
    {error && <p role="alert">{error}</p>}
    {qualityRejectedCount > 0 && <p>Partial data remains available for row inspection; {qualityRejectedCount} rejected row(s) mean scoring is blocked until corrected.</p>}
    {run && <div aria-live="polite" aria-busy={busy || run.status === 'queued' || run.status === 'running'}>
      <h3>Coverage declaration</h3><p>{run.coverage.coverage_start_utc} through {run.coverage.coverage_end_utc}; continuous coverage: {run.coverage.continuous ? 'confirmed' : 'not confirmed'}.</p>
      <p>{run.counts.accepted_count} accepted; {run.counts.rejected_count} rejected; {run.counts.feature_count} features; {run.counts.warmup_count} warm-up; {run.counts.scoreable_count} scoreable.</p>
      {(run.status === 'queued' || run.status === 'running') && <p className="csv-inline-loading" role="status"><span className="csv-spinner" aria-hidden="true" />Preparing features; waiting for the worker. No partial features or scores are displayed.</p>}
      {run.status === 'complete' && run.counts.scoreable_count === 0 && <p>0 predictions during warm-up. The first 24 hours are retained for inspection and are not scored.</p>}
      {features && <>
        <div className="csv-preview-heading"><div><h4>Prepared records over time</h4><p>Filter by UTC date or event. Search applies to the currently loaded page.</p></div><span>Page {features.total ? Math.floor(features.offset / features.limit) + 1 : 0} · {features.total.toLocaleString()} total</span></div>
        <form className="csv-time-filters" onSubmit={event => event.preventDefault()}>
          <label>From date (UTC)<input type="date" value={featureDateFrom} max={featureDateTo || undefined} onChange={event => setFeatureDateFrom(event.target.value)} /></label>
          <label>Through date (UTC)<input type="date" value={featureDateTo} min={featureDateFrom || undefined} onChange={event => setFeatureDateTo(event.target.value)} /></label>
          <label>Event or row number<input type="search" value={featureSearch} maxLength={64} placeholder="Search loaded records" onChange={event => setFeatureSearch(event.target.value)} /></label>
          {(featureDateFrom || featureDateTo || featureSearch) && <button className="csv-secondary-button" type="button" onClick={() => { setFeatureDateFrom(''); setFeatureDateTo(''); setFeatureSearch(''); }}>Clear filters</button>}
        </form>
        {featureTimeline.length > 0 && <figure className="csv-timeline" aria-label={`Daily counts for ${filteredFeatures.length} matching records on this page`}>
          <figcaption>Daily activity · {filteredFeatures.length} of {features.items.length} records on this page</figcaption>
          <div className="csv-timeline-bars">{featureTimeline.map(([day, count]) => <div className="csv-timeline-day" key={day} title={`${day}: ${count} records`}>
            <span className="csv-timeline-count">{count}</span><span className="csv-timeline-bar" style={{ height: `${Math.max(5, (count / timelineMax) * 100)}%` }} />
            <span className="csv-timeline-label">{day}</span>
          </div>)}</div>
        </figure>}
        {filteredFeatures.length === 0 ? <p className="csv-empty-note">No prepared records match these filters on the current page. Try another page or clear the filters.</p>
          : <div className="csv-table-scroll" tabIndex={0} aria-label="Scrollable prepared records"><table className="csv-outcomes-table"><caption>Prepared source records · UTC timestamps</caption><thead><tr><th scope="col">Source row</th><th scope="col">Event</th><th scope="col">Time (UTC)</th><th scope="col">Feature status</th><th scope="col">Feature values</th></tr></thead><tbody>{filteredFeatures.map((item) => <tr className={item.is_scoreable ? 'csv-row-accepted' : 'csv-row-review'} key={`${item.record_number}-${item.event_id}`}><th scope="row">{item.record_number}</th><td>{item.event_id}</td><td>{item.occurred_at_utc}</td><td><span className={`csv-outcome-tag ${item.is_scoreable ? 'is-accepted' : 'is-review'}`}>{item.warmup ? 'Warm-up' : item.is_scoreable ? 'Scoreable' : 'Not scoreable'}</span></td><td><details><summary>View 11 features</summary><dl>{Object.entries(item.features).map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{String(value)}</dd></div>)}</dl></details></td></tr>)}</tbody></table></div>}
        <nav className="csv-pagination" aria-label="Prepared record pages"><button className="csv-secondary-button" type="button" disabled={busy || features.offset === 0} onClick={() => void pageFeatures(Math.max(0, features.offset - features.limit))}>Previous page</button><span aria-live="polite">{features.total ? features.offset + 1 : 0}–{Math.min(features.offset + features.items.length, features.total)} of {features.total}</span><button className="csv-secondary-button" type="button" disabled={busy || features.offset + features.limit >= features.total} onClick={() => void pageFeatures(features.offset + features.limit)}>Next page</button></nav>
        {busy && <p className="csv-page-loading" role="status"><span className="csv-spinner" aria-hidden="true" />Loading prepared records…</p>}
      </>}
      {ineligible && run.status !== 'queued' && run.status !== 'running' && <p>Preparation is incomplete; scoring is blocked. Rows and feature records remain available for inspection.</p>}
      {!effectiveReleaseId && !ineligible && run.counts.scoreable_count > 0 && <p>{releaseBlockMessage}</p>}
      {effectiveReleaseId && !ineligible && run.counts.scoreable_count > 0 && <button type="button" onClick={() => void score()} disabled={busy}>Request raw model scores</button>}
    </div>}
    {predictions && <div><h3>Predictions</h3><p>Immutable release: {predictions.items[0]?.release_id ?? releaseId}; release identity is snapshotted for this run.</p>
      <p>{hasCalibratedScores ? 'Raw and calibrated scores are shown with their persisted calibration identity. Analyst review recommendations still use the pinned raw threshold.' : 'Raw score only. Calibration unavailable; calibrated score is not provided. A score at or above the pinned raw threshold is recommended for analyst review.'} A human analyst makes the final decision.</p>
      {predictions.items.length === 0 ? <p>No prediction rows on this page.</p> : <div className="table-scroll"><table><caption>Raw model predictions</caption><thead><tr><th>Source record</th><th>Event ID</th><th>Raw score</th>{hasCalibratedScores && <><th>Calibrated score</th><th>Calibration</th></>}<th>Threshold</th><th>Review recommendation</th><th>Model / release</th></tr></thead><tbody>{predictions.items.map((item) => <tr key={item.prediction_id}><th>{item.source_record_number}</th><td>{item.event_id}</td><td>{item.raw_risk_score.toFixed(6)}</td>{hasCalibratedScores && <><td>{item.calibrated_score?.toFixed(6) ?? 'Unavailable'}</td><td>{item.calibration_id ?? 'Unavailable'}</td></>}<td>{item.raw_threshold}</td><td>{item.review_status === 'review_recommended' ? 'Analyst review recommended' : 'Below review threshold'}</td><td>{item.model_id} / {item.release_id}</td></tr>)}</tbody></table></div>}
      <nav aria-label="Prediction pages"><button type="button" disabled={busy || predictions.offset === 0} onClick={() => void pagePredictions(Math.max(0, predictions.offset - predictions.limit))}>Previous predictions</button><span>{predictions.total ? predictions.offset + 1 : 0}–{Math.min(predictions.offset + predictions.items.length, predictions.total)} of {predictions.total}</span><button type="button" disabled={busy || predictions.offset + predictions.limit >= predictions.total} onClick={() => void pagePredictions(predictions.offset + predictions.limit)}>Next predictions</button></nav>
    </div>}
  </section>;
}
