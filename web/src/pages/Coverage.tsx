import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { Eyebrow } from '../components/Atoms';
import { API, associate, configure, getDetail, getHistory, getPeriods, getSummary, query, type Filters } from '../coverage/api';
import { statusLabel, type CoverageStatus, type Detail, type History, type Period, type Periods, type Summary, type Upload } from '../coverage/contracts';

const sections = ['Overview', 'Upload History', 'CSV Imports', 'RAG Documents', 'Screening Coverage', 'Missing Data'] as const;
type Section = typeof sections[number];
const known = (value: string | number | null | undefined) => value ?? 'Unknown';
const timestamp = (value: string | null) => value ? new Date(value).toLocaleString(undefined, { timeZone: 'UTC', timeZoneName: 'short' }) : 'Unknown';
const date = (value: string) => value.slice(0, 10);
function Status({ value }: { value: CoverageStatus | null }) { return <span className={`coverage-status coverage-${value ?? 'unknown'}`}>{statusLabel(value)}</span>; }
function data(form: HTMLFormElement): Filters { return Object.fromEntries([...new FormData(form)].map(([k, v]) => [k, String(v).trim()])); }
function utc(value: string) { return value ? value + 'T00:00:00Z' : ''; }

function Drawer({ title, close, children }: { title: string; close: () => void; children: ReactNode }) {
  const panel = useRef<HTMLElement>(null);
  const closeRef = useRef(close); closeRef.current = close;
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    const first = panel.current?.querySelector<HTMLButtonElement>('button'); first?.focus();
    const key = (event: KeyboardEvent) => {
      if (event.key === 'Escape') { event.preventDefault(); closeRef.current(); }
      if (event.key !== 'Tab') return;
      const controls = [...(panel.current?.querySelectorAll<HTMLElement>('button:not(:disabled),a[href],input,select,textarea,[tabindex="0"]') ?? [])];
      if (!controls.length) return;
      const firstControl = controls[0], lastControl = controls[controls.length - 1];
      if (event.shiftKey && document.activeElement === firstControl) { event.preventDefault(); lastControl.focus(); }
      else if (!event.shiftKey && document.activeElement === lastControl) { event.preventDefault(); firstControl.focus(); }
    };
    document.addEventListener('keydown', key);
    return () => { document.removeEventListener('keydown', key); previous?.focus(); };
  }, []);
  return <div className="coverage-scrim"><section ref={panel} className="coverage-drawer" role="dialog" aria-modal="true" aria-labelledby="coverage-detail-title">
    <div className="coverage-drawer-heading"><h2 id="coverage-detail-title">{title}</h2><button type="button" onClick={close}>Close</button></div>{children}
  </section></div>;
}

function ExpectationForm({ saved }: { saved: () => void }) {
  const [message, setMessage] = useState(''); const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const values = data(event.currentTarget); setBusy(true); setMessage('');
    try {
      const required = values.sources.split(',').map(value => { const [category, ...source] = value.trim().split(':'); return { category, source: source.join(':') }; });
      await configure({ entity: values.entity, label: values.label, frequency: values.frequency,
        period_start: utc(values.start), period_end: utc(values.end), required_sources: required,
        operations: values.screening === 'prediction' ? ['prediction'] : [] });
      setMessage('Reporting expectations saved.'); saved();
    } catch (error) { setMessage(error instanceof Error ? error.message : 'Could not save expectations.'); }
    finally { setBusy(false); }
  }
  return <details className="coverage-config"><summary>Configure reporting expectations</summary>
    <p>Define what is required before treating absent data as missing. Dates use UTC; the end date is excluded. Existing calendar definitions are preserved.</p>
    <form onSubmit={event => void submit(event)} className="coverage-form">
      <label>Entity<input name="entity" required maxLength={80} placeholder="Organization or project" /></label>
      <label>Calendar label<input name="label" required maxLength={120} placeholder="Monthly transaction review" /></label>
      <label>Expected frequency<select name="frequency"><option value="monthly">Monthly</option><option value="quarterly">Quarterly</option><option value="yearly">Yearly</option></select></label>
      <label>First period starts<input name="start" required type="date" /></label>
      <label>Last period ends (exclusive)<input name="end" required type="date" /></label>
      <label className="coverage-wide">Required sources<input name="sources" required placeholder="csv:transactions, rag:procedures" aria-describedby="coverage-sources-help" /></label>
      <p id="coverage-sources-help" className="caption coverage-wide">Use category:source pairs, separated by commas. Categories: csv, rag, other. Start and end dates must align with the selected frequency.</p>
      <label>Required screening<select name="screening"><option value="prediction">CSV model screening</option><option value="none">No screening required</option></select></label>
      <button type="submit" disabled={busy}>{busy ? 'Saving…' : 'Save expectations'}</button>
    </form><p role="status">{message}</p>
  </details>;
}

function AssociationForm({ documentId, saved }: { documentId: string; saved: () => void }) {
  const [message, setMessage] = useState(''); const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const values = data(event.currentTarget); setBusy(true); setMessage('');
    try {
      await associate({ document_id: documentId, entity: values.entity, source: values.source,
        period_start: utc(values.start), period_end: utc(values.end) });
      setMessage('Document associated with this reporting period.'); saved();
    } catch (error) { setMessage(error instanceof Error ? error.message : 'Could not associate document.'); }
    finally { setBusy(false); }
  }
  return <details className="coverage-config"><summary>Associate with an entity and period</summary><p>Only link a document when it is evidence for this source and the whole declared interval. Earlier associations remain in history.</p>
    <form onSubmit={event => void submit(event)} className="coverage-form">
      <label>Entity<input name="entity" required maxLength={80} /></label>
      <label>Required source name<input name="source" required maxLength={80} /></label>
      <label>Period starts<input name="start" required type="date" /></label>
      <label>Period ends (exclusive)<input name="end" required type="date" /></label>
      <button type="submit" disabled={busy}>{busy ? 'Saving…' : 'Associate document'}</button>
    </form><p role="status">{message}</p>
  </details>;
}

function UploadDetails({ detail, saved }: { detail: Detail; saved: () => void }) {
  const d = detail.document;
  const fields = [
    ['Document ID', d.document_id], ['Original filename', d.filename], ['Title', d.title], ['Category', d.category.toUpperCase()],
    ['Document type', d.document_type], ['Uploaded by', d.uploaded_by], ['Actor', d.actor_kind],
    ['Upload time', timestamp(d.uploaded_at)], ['Size (bytes)', d.size_bytes], ['Processing completed', timestamp(d.completed_at)],
    ['Last processing time', timestamp(d.last_processing_at)], ['Last indexing time', timestamp(d.last_indexed_at)],
    ['Total rows', d.source_count], ['Accepted rows', d.accepted_count], ['Rejected rows', d.rejected_count],
    ['Duplicate rows', d.duplicate_count], ['Version', d.version], ['Safe error code', d.error],
  ] as const;
  return <><Status value={d.status} /><dl className="coverage-facts">{fields.map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{known(value)}</dd></div>)}</dl>
    {d.category === 'rag' && <><h3>RAG readiness</h3><div className="coverage-stage-grid">{[['Text extraction', d.extraction_status], ['Chunking', d.chunking_status], ['Embeddings', d.embedding_status], ['Retrieval index', d.indexing_status]].map(([label, state]) => <div key={label}><span>{label}</span><Status value={state as CoverageStatus | null} /></div>)}</div><p>{known(d.chunk_count)} chunks · {d.retrieval_available ? 'Available for lexical retrieval' : 'Retrieval availability not established'}</p><p className="caption">Last indexing time: Unknown. Receipt and review dates do not establish indexing time.</p></>}
    <h3>Validation errors</h3>{Object.entries(detail.validation_errors).length ? <ul>{Object.entries(detail.validation_errors).map(([reason, count]) => <li key={reason}>{reason}: {count}</li>)}</ul> : <p>No recorded row validation errors.</p>}
    <h3>Reporting associations</h3>{detail.associations.length ? <ul>{detail.associations.map(a => <li key={a.id}>{a.entity} · {a.source} · {date(a.period_start)} to {date(a.period_end)} (end excluded)</li>)}</ul> : <p>No entity or reporting period has been declared.</p>}
    <AssociationForm key={d.document_id} documentId={d.document_id} saved={saved} />
    <h3>Audit history</h3>{detail.audit.length ? <ol className="coverage-audit">{detail.audit.map(a => <li key={a.id}><strong>{a.event_type.replaceAll('_', ' ')}</strong><span>{timestamp(a.occurred_at)} · {a.actor_kind}{a.user_id ? `: ${a.user_id}` : ''}</span><span>{a.previous_status ?? '—'} → {a.new_status ?? '—'} {a.reason ?? ''}</span></li>)}</ol> : <p>No historical audit events recorded.</p>}
  </>;
}

function HistoryTable({ history, section, inspect }: { history: History; section: Section; inspect: (id: string) => void }) {
  if (section === 'RAG Documents' && history.rag_source_status !== 'available' && !history.items.length) return <p className="coverage-empty">RAG document availability is unknown while the knowledge source is unavailable.</p>;
  if (!history.items.length) return <p className="coverage-empty">No documents match these filters.</p>;
  return <div className="coverage-table-scroll" tabIndex={0} role="region" aria-label="Upload records"><table className="coverage-table"><caption>{section} · {history.total} matching records</caption>
    <thead><tr><th scope="col">Document</th><th scope="col">Uploaded by / when</th><th scope="col">Entity / period</th><th scope="col">Processing</th><th scope="col">{section === 'RAG Documents' ? 'Retrieval readiness' : 'Records'}</th><th scope="col">Details</th></tr></thead>
    <tbody>{history.items.map((d: Upload) => <tr key={d.document_id}><td><strong>{d.filename ?? d.title ?? 'Unknown filename'}</strong><small>{d.category.toUpperCase()} · {d.document_type}</small><small className="coverage-id">{d.document_id}</small></td>
      <td>{d.uploaded_by ?? 'Unknown'}<small>{d.actor_kind === 'system' ? 'System import' : d.actor_kind === 'human' ? 'Verified user' : 'Uploader not recorded'}</small><small>{timestamp(d.uploaded_at)}</small></td>
      <td>{d.associations?.length ? d.associations.map(a => <small key={a.id}>{a.entity} · {a.source}<br />{date(a.period_start)} – {date(a.period_end)}</small>) : 'Unknown'}</td>
      <td><Status value={d.status} />{d.error && <small>{d.error}</small>}<small>{d.completed_at ? timestamp(d.completed_at) : 'Completion time unknown'}</small></td>
      <td>{d.category === 'rag' ? <><span>{known(d.chunk_count)} chunks</span><small>{d.retrieval_available ? 'Available for retrieval' : 'Availability unknown'}</small></> : <><span>{known(d.accepted_count)} accepted</span><small>{known(d.rejected_count)} rejected · {known(d.duplicate_count)} duplicate</small><small>{known(d.source_count)} total rows</small></>}</td>
      <td><button type="button" onClick={() => inspect(d.document_id)}>Inspect</button></td></tr>)}</tbody>
  </table></div>;
}

function CoverageMatrix({ periods, missingOnly, inspect }: { periods: Periods; missingOnly: boolean; inspect: (period: Period) => void }) {
  if (!periods.expectations_configured) return <div className="coverage-empty"><h3>No reporting expectations configured</h3><p>Coverage is unknown. Define expected periods and sources to identify genuine gaps.</p></div>;
  const rows = periods.items.filter(p => !missingOnly || p.overall !== 'complete' && p.overall !== 'not_applicable');
  if (!rows.length) return <p className="coverage-empty">No {missingOnly ? 'gaps on this page' : 'reporting periods'} match these filters.</p>;
  return <div className="coverage-table-scroll" tabIndex={0} role="region" aria-label="Reporting coverage matrix"><table className="coverage-table coverage-matrix"><caption>Expected reporting periods · select a status to inspect evidence</caption>
    <thead><tr>{['Period / entity', 'Expected sources', 'Availability', 'Processing', 'RAG index', 'Screening', 'Overall'].map(label => <th scope="col" key={label}>{label}</th>)}</tr></thead>
    <tbody>{rows.map(p => <tr key={p.id}><th scope="row"><button type="button" onClick={() => inspect(p)}>{date(p.period_start)} – {date(p.period_end)}</button><small>{p.entity} · {p.label}</small></th>
      <td>{p.required_sources.map(r => <small key={r.category + r.source}>{r.category.toUpperCase()}: {r.source}</small>)}{missingOnly && <small>{p.missing_requirements.join(', ') || p.reasons.join(', ') || 'Processing or availability needs review'}</small>}</td>
      {(['availability', 'processing', 'rag', 'screening', 'overall'] as const).map(dimension => <td key={dimension}><button type="button" className="coverage-cell" aria-label={`${dimension}: ${statusLabel(p[dimension])}, ${date(p.period_start)}, ${p.entity}`} onClick={() => inspect(p)}><Status value={p[dimension]} /></button>{dimension === 'screening' && <small>{p.screening_percentage === null ? 'Not required' : `${p.screening_percentage}% complete`}</small>}</td>)}</tr>)}</tbody>
  </table></div>;
}

export function CoveragePage() {
  const [section, setSection] = useState<Section>('Overview');
  const [filters, setFilters] = useState<Filters>({}); const [frequency, setFrequency] = useState('monthly');
  const [offset, setOffset] = useState(0); const [revision, setRevision] = useState(0);
  const [summary, setSummary] = useState<Summary | null>(null); const [history, setHistory] = useState<History | null>(null);
  const [periods, setPeriods] = useState<Periods | null>(null); const [loading, setLoading] = useState(true);
  const [error, setError] = useState(''); const [detail, setDetail] = useState<Detail | null>(null);
  const [selectedPeriod, setSelectedPeriod] = useState<Period | null>(null); const [detailLoading, setDetailLoading] = useState(false); const [detailError, setDetailError] = useState('');
  const [detailOpen, setDetailOpen] = useState(false);
  const periodSection = section === 'Screening Coverage' || section === 'Missing Data';
  const category = section === 'CSV Imports' ? 'csv' : section === 'RAG Documents' ? 'rag' : filters.category;
  const historyFilters = { ...filters, ...(category ? { category } : {}) };
  const periodFilters = Object.fromEntries(Object.entries({ entity: filters.entity ?? '', period_start: filters.period_start ?? '', period_end: filters.period_end ?? '', frequency, ...(section === 'Missing Data' ? { gaps_only: 'true' } : {}) }).filter(([, value]) => value));
  const refresh = () => setRevision(r => r + 1);
  useEffect(() => {
    const controller = new AbortController(); let active = true;
    setLoading(true); setError(''); setSummary(null); setHistory(null); setPeriods(null);
    const category = section === 'CSV Imports' ? 'csv' : section === 'RAG Documents' ? 'rag' : filters.category;
    const historyQuery = { ...filters, ...(category ? { category } : {}) };
    const periodQuery = { ...Object.fromEntries(Object.entries(filters).filter(([key]) => ['entity', 'period_start', 'period_end'].includes(key))), frequency, ...(section === 'Missing Data' ? { gaps_only: 'true' } : {}), offset: String(offset), limit: '25' };
    const load = section === 'Overview' ? getSummary(historyQuery, controller.signal)
      : periodSection ? getPeriods(periodQuery, controller.signal)
      : getHistory({ ...historyQuery, offset: String(offset), limit: '25' }, controller.signal);
    void load.then(records => {
      if (!active) return;
      if ('metrics_scope' in records) setSummary(records);
      else if ('expectations_configured' in records) setPeriods(records);
      else setHistory(records);
    })
      .catch((error: unknown) => { if (active) setError(error instanceof Error && !error.message.startsWith('Invalid') ? error.message : 'Coverage returned an unreadable response. Please refresh.'); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; controller.abort(); };
  }, [section, filters, offset, frequency, revision, periodSection]);
  const detailRequest = useRef(0);
  function closeDetail() { detailRequest.current += 1; setDetailOpen(false); setDetail(null); setSelectedPeriod(null); }
  useEffect(() => () => { detailRequest.current += 1; }, []);
  async function inspect(id: string) {
    const current = ++detailRequest.current; setSelectedPeriod(null); setDetail(null); setDetailError(''); setDetailOpen(true); setDetailLoading(true);
    try { const result = await getDetail(id); if (current === detailRequest.current) setDetail(result); }
    catch { if (current === detailRequest.current) setDetailError('Document details are temporarily unavailable.'); }
    finally { if (current === detailRequest.current) setDetailLoading(false); }
  }
  function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const value = data(event.currentTarget);
    for (const field of ['uploaded_from', 'uploaded_to', 'period_start', 'period_end']) value[field] = utc(value[field]);
    setFilters(value); setOffset(0);
  }
  const count = periodSection ? periods?.total ?? 0 : history?.total ?? 0;
  const metrics = summary ? [
    ['Known uploaded documents', summary.total_documents], ['CSV imports', summary.csv_imports], ['RAG documents', summary.rag_documents],
    ['Failed RAG publication attempts', summary.rag_failed_publications],
    ['Successfully processed', summary.processed_documents], ['Pending', summary.pending_documents], ['Failed', summary.failed_documents],
    ['Partial processing', summary.partial_documents], ['Fully screened periods', summary.fully_screened_periods],
    ['Partially screened periods', summary.partially_screened_periods], ['Missing expected periods', summary.missing_periods],
    ['Screening coverage', summary.coverage_percentage === null ? 'Unknown' : `${summary.coverage_percentage}%`],
    ['Last successful upload', timestamp(summary.last_successful_upload)], ['Last successful screening', timestamp(summary.last_successful_screening)],
  ] as const : [];
  return <>
    <section className="page-hero coverage-hero"><Eyebrow>DATA WORKSPACE / TRACEABILITY</Eyebrow><h1>Data Coverage &amp; Upload History</h1><p>See what arrived, what is ready, and which expected periods still need screening.</p><p className="caption">Times are shown in UTC. Historical information that was never recorded stays unknown.</p></section>
    <section className="section-block coverage-workspace" aria-label="Data coverage workspace">
      <form className="coverage-form coverage-filters" onSubmit={apply}>
        <label>Search documents<input name="q" type="search" maxLength={180} placeholder="Filename, title or document ID" /></label>
        <label>Entity<input name="entity" maxLength={80} placeholder="All entities" /></label>
        <label>Reporting starts<input name="period_start" type="date" /></label><label>Reporting ends (exclusive)<input name="period_end" type="date" /></label>
        <details className="coverage-wide"><summary>More upload filters</summary><div className="coverage-form">
          <label>Uploader<input name="uploader" placeholder="User ID, or unknown" maxLength={80} /></label>
          <label>Document type<select name="document_type"><option value="">All types</option><option value="text/csv">CSV</option><option value="text/markdown">Markdown</option></select></label>
          <label>Category<select name="category"><option value="">All categories</option><option value="csv">CSV</option><option value="rag">RAG</option><option value="other">Other</option></select></label>
          <label>Processing status<select name="status"><option value="">All statuses</option>{['complete', 'partial', 'pending', 'failed', 'unknown'].map(s => <option value={s} key={s}>{statusLabel(s as CoverageStatus)}</option>)}</select></label>
          <label>Uploaded from<input name="uploaded_from" type="date" /></label><label>Uploaded before<input name="uploaded_to" type="date" /></label>
          <label>Sort by<select name="sort"><option value="uploaded_at">Upload time</option><option value="filename">Filename</option><option value="status">Processing status</option></select></label>
          <label>Order<select name="direction"><option value="desc">Descending</option><option value="asc">Ascending</option></select></label>
        </div></details><button type="submit">Apply filters</button><button type="reset" onClick={() => { setFilters({}); setOffset(0); }}>Clear filters</button>
      </form>
      <nav className="coverage-sections" aria-label="Coverage sections">{sections.map(name => <button key={name} type="button" aria-current={section === name ? 'page' : undefined} onClick={() => { setSection(name); setOffset(0); }}>{name}</button>)}</nav>
      <div className="coverage-toolbar"><h2>{section}</h2><button type="button" onClick={refresh}>Refresh</button>
        {section !== 'Overview' && <a className="coverage-export" href={`${API}/${periodSection ? 'periods' : 'uploads'}.csv?${query(periodSection ? periodFilters : historyFilters)}`} download>Export filtered CSV</a>}
      </div>
      {loading && <p role="status">Loading coverage records…</p>}
      {error && <div className="coverage-notice"><p role="alert">{error}</p><button type="button" onClick={refresh}>Retry</button></div>}
      {!loading && !error && <>
        {(summary?.rag_source_status ?? history?.rag_source_status ?? periods?.rag_source_status) !== 'available' && <p className="coverage-notice" role="status">Knowledge source unavailable. Document totals describe known records; RAG totals and related coverage remain unknown.</p>}
        {section === 'Overview' && summary && <><div className="coverage-metrics">{metrics.map(([label, value]) => <div className="coverage-metric" key={label}><span>{label}</span><strong>{known(value)}</strong></div>)}</div><p className="caption">Complete periods require the expected sources and current screening evidence. Receiving or processing a document alone does not establish completed screening. Coverage uses the entity and reporting filters; document filters affect upload totals.</p><ExpectationForm saved={refresh} /></>}
        {section !== 'Overview' && !periodSection && history && <HistoryTable history={history} section={section} inspect={id => void inspect(id)} />}
        {periodSection && periods && <><div className="coverage-toolbar"><label>Period view<select value={frequency} onChange={event => { setFrequency(event.target.value); setOffset(0); }}><option value="monthly">Monthly</option><option value="quarterly">Quarterly</option><option value="yearly">Yearly</option></select></label><span>{periods.coverage_percentage === null ? 'Unknown coverage' : `${periods.coverage_percentage}% complete`}</span></div><p className="caption">Only configured periods are assessed. Wider views combine configured periods and retain their gaps. A quarter or year defined as one requirement remains whole in a monthly view.</p><CoverageMatrix periods={periods} missingOnly={section === 'Missing Data'} inspect={period => { setSelectedPeriod(period); setDetail(null); setDetailOpen(true); }} /><ExpectationForm saved={refresh} /></>}
        {section !== 'Overview' && <nav className="coverage-pagination" aria-label="Coverage result pages"><button type="button" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 25))}>Previous</button><span>{count ? `${offset + 1}–${Math.min(offset + 25, count)} of ${count}` : '0 results'}</span><button type="button" disabled={offset + 25 >= count} onClick={() => setOffset(offset + 25)}>Next</button></nav>}
      </>}
    </section>
    {detailOpen && <Drawer title={selectedPeriod ? `${selectedPeriod.entity} · ${date(selectedPeriod.period_start)}` : 'Document details'} close={closeDetail}>
      {detailLoading && <p role="status">Loading document details…</p>}{detailError && <p role="alert">{detailError}</p>}
      {detail && <UploadDetails detail={detail} saved={() => { refresh(); void inspect(detail.document.document_id); }} />}
      {selectedPeriod && <><Status value={selectedPeriod.overall} /><p>{date(selectedPeriod.period_start)} to {date(selectedPeriod.period_end)} (end excluded)</p><h3>Expected sources</h3><ul>{selectedPeriod.required_sources.map(r => <li key={r.category + r.source}>{r.category.toUpperCase()}: {r.source}</li>)}</ul>
        <h3>Missing requirements</h3>{selectedPeriod.missing_requirements.length ? <ul>{selectedPeriod.missing_requirements.map(r => <li key={r}>{r}</li>)}</ul> : <p>No confirmed missing requirements.</p>}
        {selectedPeriod.unknown_requirements.length > 0 && <p>Availability unknown: {selectedPeriod.unknown_requirements.join(', ')}</p>}
        {selectedPeriod.reasons.length > 0 && <p>Needs review: {selectedPeriod.reasons.join(', ').replaceAll('_', ' ')}</p>}
        <h3>Underlying documents</h3>{selectedPeriod.document_ids.length ? <ul>{selectedPeriod.document_ids.map(id => <li key={id}><button type="button" className="coverage-id" onClick={() => void inspect(id)}>{id}</button></li>)}</ul> : <p>No associated documents.</p>}
        <h3>Screening history</h3><p>Last successful screening: {timestamp(selectedPeriod.last_screening_at)} · Responsible user: Unknown</p>{selectedPeriod.executions.length ? <ol>{selectedPeriod.executions.map(e => <li key={e.id}>{e.id} · {e.status} · {e.prediction_count} scored records · {timestamp(e.updated_at_utc)}</li>)}</ol> : <p>No matching screening execution recorded.</p>}
      </>}
    </Drawer>}
  </>;
}
