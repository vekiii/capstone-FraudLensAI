import { useEffect, useRef, useState, type FormEvent } from 'react';
import { CsvPipelineApiError, getCalibrationEvaluation } from './api';
import { type CalibrationEvaluation, type EvaluationMetrics } from './contracts';

const missing = 'Missing approved labels or report: calibration performance is unavailable. Ask the operator for a completed authorized evaluation ID. Raw scoring remains available when its model prerequisites are met.';
const metricRows = [
  ['brier', 'Brier'], ['log_loss', 'Log loss'], ['average_precision', 'Average precision'],
  ['roc_auc', 'ROC AUC'], ['precision', 'Precision'], ['recall', 'Recall'], ['f1', 'F1'],
] as const;
function metricText(metrics: EvaluationMetrics, name: typeof metricRows[number][0]): string {
  const value = metrics[name];
  return value === null ? `Undefined: ${metrics[`${name}_undefined_reason` as keyof EvaluationMetrics]}` : value.toPrecision(6);
}

export function CalibrationPanel() {
  const [id, setId] = useState('');
  const [evaluation, setEvaluation] = useState<CalibrationEvaluation | null>(null);
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const generation = useRef(0);
  useEffect(() => () => { generation.current += 1; }, []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const current = ++generation.current;
    setEvaluation(null); setMessage(null); setLoading(true);
    try {
      const result = await getCalibrationEvaluation(id.trim());
      if (generation.current === current) setEvaluation(result);
    } catch (error) {
      if (generation.current === current) {
        setMessage(error instanceof CsvPipelineApiError && error.code === 'not_found' ? missing :
          error instanceof CsvPipelineApiError ? error.message : 'The CSV service returned an invalid response.');
      }
    } finally {
      if (generation.current === current) setLoading(false);
    }
  }
  const report = evaluation?.report;
  const improved = report && (report.calibrated.brier < report.raw.brier || report.calibrated.log_loss < report.raw.log_loss);
  return <section className="section-block" aria-labelledby="csv-calibration-title">
    <h2 id="csv-calibration-title">Calibration evaluation</h2>
    <p>Open an aggregate report using the evaluation ID supplied by the operator. Label files and release changes are restricted to operator workflows.</p>
    <p>Raw review rule remains raw score ≥ 0.2489517623052024. Calibrated scores do not change review decisions. Human analysts retain final decisions.</p>
    <form onSubmit={submit}>
      <label htmlFor="csv-evaluation-id">Evaluation ID</label>{' '}
      <input id="csv-evaluation-id" value={id} maxLength={128} required pattern="[A-Za-z0-9][A-Za-z0-9._\-]*"
        onChange={event => { generation.current += 1; setId(event.target.value); setEvaluation(null); setMessage(null); setLoading(false); }} />{' '}
      <button type="submit" disabled={loading || !id.trim()}>Open evaluation</button>
    </form>
    {loading && <p role="status">Loading evaluation report…</p>}
    {message && <p role="alert">{message}</p>}
    {!loading && !message && !evaluation && <p>{missing}</p>}
    {evaluation && report && <>
      <h3>Evaluation {evaluation.evaluation_id}</h3>
      <p>Protocol: {evaluation.protocol_id}; completed {evaluation.created_at_utc}.</p>
      <p>{report.eligible_count} eligible; {report.positive_count} positive; {report.negative_count} negative. Prevalence: {report.prevalence.toPrecision(6)}.</p>
      <p>{evaluation.candidate_eligible ? 'Eligible for explicit operator acceptance; not automatically activated.' : 'Rejected: candidate is ineligible for activation.'}</p>
      {report.candidate.reasons.length > 0 && <ul>{report.candidate.reasons.map(reason => <li key={reason}>{reason}</li>)}</ul>}
      {!improved && <p>No measured improvement in Brier or log loss.</p>}
      {evaluation.candidate_eligible && <p>Explicit operator acceptance into a new immutable release is required. This page cannot activate or roll back a release.</p>}
      <table><caption>Raw and calibrated aggregate comparison</caption>
        <thead><tr><th scope="col">Metric</th><th scope="col">Raw</th><th scope="col">Calibrated</th></tr></thead>
        <tbody>{metricRows.map(([key, label]) => <tr key={key}><th scope="row">{label}</th><td>{metricText(report.raw, key)}</td><td>{metricText(report.calibrated, key)}</td></tr>)}</tbody>
      </table>
      <p>Classification metrics use the same raw-selected decisions for both score reports.</p>
      <table><caption>Confusion counts under the raw review rule</caption>
        <thead><tr><th scope="col">True positives</th><th scope="col">False positives</th><th scope="col">True negatives</th><th scope="col">False negatives</th></tr></thead>
        <tbody><tr>{(['true_positive', 'false_positive', 'true_negative', 'false_negative'] as const).map(key => <td key={key}>{report.raw.confusion[key]}</td>)}</tr></tbody>
      </table>
      {(['raw', 'calibrated'] as const).map(side => <table key={side}>
        <caption>{side === 'raw' ? 'Raw' : 'Calibrated'} reliability: 10 fixed bins</caption>
        <thead><tr><th scope="col">Score interval</th><th scope="col">Count</th><th scope="col">Mean predicted</th><th scope="col">Observed positive fraction</th></tr></thead>
        <tbody>{report[side].reliability_bins.map(bin => <tr key={bin.bin_index}>
          <th scope="row">[{bin.lower_inclusive.toFixed(1)}, {bin.upper_exclusive === null ? '1.0]' : `${bin.upper_exclusive.toFixed(1)})`}</th>
          <td>{bin.count}</td><td>{bin.mean_predicted === null ? 'Empty bin' : bin.mean_predicted.toPrecision(6)}</td>
          <td>{bin.observed_positive_rate === null ? 'Empty bin' : bin.observed_positive_rate.toPrecision(6)}</td>
        </tr>)}</tbody>
      </table>)}
      <p>These metrics describe the authorized evaluation population. An aggregate report does not establish real-world effectiveness. Invented fixture reports verify software behavior only; improvement is not guaranteed. Report provenance must be reviewed by the operator.</p>
    </>}
  </section>;
}
