/** Closed, aggregate-only monitoring wire contracts. No label or raw-row fields. */
export class MonitoringContractError extends Error {
  constructor() { super('The CSV service returned an invalid response.'); }
}
type Obj = Record<string, unknown>;
function object(value: unknown): Obj {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new MonitoringContractError();
  return value as Obj;
}
function closed(value: unknown, keys: string[]): Obj {
  const item = object(value);
  if (Object.keys(item).length !== keys.length || keys.some(key => !(key in item))) throw new MonitoringContractError();
  return item;
}
function require(value: unknown): asserts value { if (!value) throw new MonitoringContractError(); }
const integer = (n: unknown): n is number => typeof n === 'number' && Number.isSafeInteger(n) && n >= 0;
const score = (n: unknown): n is number => typeof n === 'number' && Number.isFinite(n) && n >= 0 && n <= 1;
const duration = (n: unknown): n is number => typeof n === 'number' && Number.isFinite(n) && n >= 0;
const uuid = (s: unknown): s is string => typeof s === 'string' && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(s);
const digest = (s: unknown): s is string => typeof s === 'string' && /^[0-9a-f]{64}$/.test(s);
const utc = (s: unknown) => typeof s === 'string' && /Z$/.test(s) && Number.isFinite(Date.parse(s));
const stages = ['quality', 'preparation', 'prediction', 'monitoring'];
const statuses = ['queued', 'running', 'succeeded', 'blocked', 'failed'];
const codes = ['STARTED', 'SUCCEEDED', 'FAILED', 'LEASE_ACTIVE', 'OTHER', 'MONITORING_FAILED',
  'STAGE_FAILED', 'STAGE_TIMEOUT', 'LEASE_EXPIRED', 'ATTEMPT_LIMIT', 'MODEL_UNAVAILABLE',
  'INSUFFICIENT_STORAGE', 'STORAGE_PREFLIGHT_FAILED', 'RESOURCE_LIMIT_UNAVAILABLE',
  'SOURCE_UNAVAILABLE', 'INVALID_HEADER', 'MALFORMED_CSV', 'INVALID_ENCODING',
  'FORBIDDEN_COLUMN', 'ROW_LIMIT', 'FIELD_LIMIT', 'FILE_TOO_LARGE', 'EMPTY_FILE',
  'DATASET_INTEGRITY_MISMATCH', 'COVERAGE_MISMATCH', 'DATASET_UNAVAILABLE',
  'PREPARATION_UNAVAILABLE', 'PREDICTION_UNAVAILABLE', 'MONITORING_UNAVAILABLE',
  'OPERATIONS_UNAVAILABLE', 'UNSUPPORTED_STAGE'];
const safeCode = (s: unknown) => s === null || (typeof s === 'string' && codes.includes(s));
export const monitoringNumeric = ['sender_out_count_24h', 'sender_distinct_receivers_24h',
  'sender_paid_count_same_currency_24h', 'sender_paid_sum_same_currency_24h', 'receiver_in_count_24h',
  'receiver_distinct_senders_24h', 'receiver_received_count_same_currency_24h',
  'receiver_received_sum_same_currency_24h', 'current_amount_paid_log1p'];
const categories = ['current_payment_currency', 'current_payment_format'];
function rateWarning(reference: number, target: number): boolean {
  // Match Python Decimal(str(rate)) at the strict 0.05 boundary.
  const parts = (value: number): [bigint, number] => {
    const [mantissa, exponent = '0'] = String(value).split('e');
    const [whole, fraction = ''] = mantissa.split('.');
    return [BigInt(whole + fraction), fraction.length - Number(exponent)];
  };
  const [r, rs] = parts(reference), [t, ts] = parts(target);
  const scale = Math.max(2, rs, ts);
  return t * 10n ** BigInt(scale - ts) - r * 10n ** BigInt(scale - rs) > 5n * 10n ** BigInt(scale - 2);
}
type Bins = { kind: string; value?: string; edges?: string[]; categories?: string[] };
export type MonitoringField = { bins: Bins; reference_counts: number[]; target_counts: number[];
  distance: number | null; reason: string | null; warning: boolean | null };
export type MonitoringRate = { reference: number; target: number; delta: number; warning: boolean };
export type MonitoringReport = {
  schema: string; policy_version: string; policy_digest: string; semantic_digest: string;
  reference_digest: string | null; target_digest: string; versions: Record<string, string | null>;
  reference_count: number | null; target_count: number; target_source_count: number; target_rejected_count: number;
  status: 'complete' | 'unavailable'; reason: string | null; warning: boolean | null;
  fields: Record<string, MonitoringField> | null; rates: Record<string, MonitoringRate> | null;
  performance: { status: 'performance_unavailable'; reason: 'approved_labels_unavailable'; metrics: null };
  automatic_action: null; predictive_degradation: null; limitations: string;
};
export type MonitoringReceipt = { monitoring_id: string; job_id: string; reference_id: string | null;
  target_preparation_id: string; target_prediction_run_id: string | null; status: string; reason: string | null;
  report: MonitoringReport | null };
export type Operations = {
  queue_size: number; queued_count: number; running_count: number; failed_count: number; retried_count: number;
  error_counts: Record<string, number>;
  stage_durations: Array<{stage: string; completed_attempts: number; total_seconds: number}>;
  recent_jobs: Array<{job_id: string; kind: string; status: string; stage: string; attempt: number;
    reason: string | null; created_at_utc: string; updated_at_utc: string; duration_seconds: number | null}>;
  quality_trend: Array<{created_at_utc: string; source_count: number; accepted_count: number; rejected_count: number; duplicate_count: number}>;
  model_readiness: {model_ready: boolean; integrity_status: string; reason: string | null};
};
function bins(value: unknown): number {
  const item = object(value);
  const decimal = (n: unknown) => typeof n === 'string' && /^(?:0|[1-9]\d*)(?:\.\d+)?$/.test(n);
  if (item.kind === 'constant') { closed(item, ['kind', 'value']); require(decimal(item.value)); return 3; }
  if (item.kind === 'categorical') {
    closed(item, ['kind', 'categories']);
    require(Array.isArray(item.categories) && item.categories.length >= 1 && item.categories.length <= 10000 &&
      item.categories.every(x => typeof x === 'string' && x.length > 0 && x.length <= 64 && !/[\x00-\x1f\x7f]/.test(x)) &&
      new Set(item.categories).size === item.categories.length && item.categories.at(-1) === '__UNKNOWN__');
    return item.categories.length;
  }
  closed(item, ['kind', 'edges']);
  require(Array.isArray(item.edges) && item.edges.length >= 2 && item.edges.length <= 12);
  const edges = item.edges;
  if (item.kind === 'numeric') {
    require(edges[0] === '-infinity' && edges.at(-1) === '+infinity' && edges.slice(1, -1).every(decimal));
  } else {
    require(item.kind === 'score' && edges.length === 11 && edges.every((v, i) => v === String(i / 10)));
  }
  // Compare canonical decimal text without collapsing high-precision edges
  // into equal IEEE-754 floats. Quantile edges are strictly deduplicated.
  const less = (left: string, right: string) => {
    const [lw, lf = ''] = left.split('.'), [rw, rf = ''] = right.split('.');
    const scale = Math.max(lf.length, rf.length);
    return BigInt(lw + lf.padEnd(scale, '0')) < BigInt(rw + rf.padEnd(scale, '0'));
  };
  require(edges.slice(1, -2).every((v, i) => less(v, edges[i + 2])));
  return edges.length - 1;
}
export function decodeMonitoring(value: unknown): MonitoringReceipt {
  const item = closed(value, ['monitoring_id', 'job_id', 'reference_id', 'target_preparation_id', 'target_prediction_run_id', 'status', 'reason', 'report']);
  require(uuid(item.monitoring_id) && uuid(item.job_id) && uuid(item.target_preparation_id) &&
    (item.reference_id === null || uuid(item.reference_id)) && (item.target_prediction_run_id === null || uuid(item.target_prediction_run_id)));
  if (item.report === null) {
    require(['queued', 'running', 'failed', 'blocked'].includes(String(item.status)) && safeCode(item.reason));
    return item as unknown as MonitoringReceipt;
  }
  const report = closed(item.report, ['schema', 'policy_version', 'policy_digest', 'reference_digest', 'target_digest', 'versions',
    'target_source_count', 'target_rejected_count', 'reference_count', 'target_count', 'performance', 'automatic_action',
    'predictive_degradation', 'limitations', 'status', 'reason', 'fields', 'rates', 'warning', 'semantic_digest']);
  require(report.schema === 'csv-monitoring-report-v1' && report.policy_version === 'drift-policy-v1' &&
    report.policy_digest === 'a1d2b87c2af15bacf5506bcf826fcea5b59179e8400e609b8e6b596850a8b70f' &&
    digest(report.semantic_digest) && digest(report.target_digest) && (report.reference_digest === null || digest(report.reference_digest)) &&
    integer(report.target_source_count) && integer(report.target_rejected_count) && integer(report.target_count) &&
    report.target_count + report.target_rejected_count <= report.target_source_count &&
    (report.reference_count === null || integer(report.reference_count)) && report.automatic_action === null && report.predictive_degradation === null &&
    ['Population drift is a heuristic, not evidence of predictive degradation.',
      'Population drift is a heuristic, not a significance test or predictive degradation. Currency-scoped sums remain influenced by population currency mix.'].includes(String(report.limitations)) && item.status === report.status && item.reason === report.reason);
  const versions = closed(report.versions, ['schema_version', 'cleaning_version', 'feature_version', 'model_id', 'model_sha256', 'calibration_id', 'calibration_sha256']);
  for (const name of ['schema_version', 'cleaning_version', 'feature_version']) require(typeof versions[name] === 'string' && /^[A-Za-z0-9._:-]{1,128}$/.test(String(versions[name])));
  for (const prefix of ['model', 'calibration']) {
    require(versions[`${prefix}_id`] === null ? versions[`${prefix}_sha256`] === null :
      typeof versions[`${prefix}_id`] === 'string' && /^[A-Za-z0-9._:-]{1,128}$/.test(String(versions[`${prefix}_id`])) && digest(versions[`${prefix}_sha256`]));
  }
  const performance = closed(report.performance, ['status', 'reason', 'metrics']);
  require(performance.status === 'performance_unavailable' && performance.reason === 'approved_labels_unavailable' && performance.metrics === null);
  if (report.status === 'unavailable') {
    require(['insufficient_sample', 'reference_missing', 'version_mismatch'].includes(String(report.reason)) && report.fields === null && report.rates === null && report.warning === null);
  } else {
    require(report.status === 'complete' && report.reason === null && integer(report.reference_count) && report.reference_count >= 1000 && report.target_count >= 1000 && typeof report.warning === 'boolean');
    const present = object(report.fields);
    // Data-only references remain data-only when compared with a prediction source.
    require(!('raw_score' in present) || versions.model_id !== null);
    require(!('calibrated_score' in present) || (versions.calibration_id !== null && 'raw_score' in present));
    const names = [...monitoringNumeric, ...categories, ...('raw_score' in present ? ['raw_score'] : []), ...('calibrated_score' in present ? ['calibrated_score'] : [])];
    const fields = closed(report.fields, names);
    let warned = false;
    for (const name of names) {
      const field = closed(fields[name], ['bins', 'reference_counts', 'target_counts', 'distance', 'reason', 'warning']);
      const definition = object(field.bins);
      require(categories.includes(name) ? definition.kind === 'categorical' :
        ['raw_score', 'calibrated_score'].includes(name) ? definition.kind === 'score' :
        ['numeric', 'constant'].includes(String(definition.kind)));
      const length = bins(field.bins);
      for (const [key, count] of [['reference_counts', report.reference_count], ['target_counts', report.target_count]] as const) {
        const values = field[key]; require(Array.isArray(values) && values.length === length && values.every(integer) && values.reduce((sum, n) => sum + n, 0) <= count);
      }
      const observed = (field.reference_counts as number[]).some(n => n > 0) && (field.target_counts as number[]).some(n => n > 0);
      require(observed === (field.distance !== null));
      require(field.distance === null ? field.reason === 'no_observed_values' && field.warning === null :
        score(field.distance) && field.reason === null && field.warning === (field.distance > 0.1));
      warned ||= field.warning === true;
    }
    const rates = closed(report.rates, [...names.map(n => `${n}.missing`), ...categories.map(n => `${n}.unknown`), 'rejection']);
    for (const rate of Object.values(rates)) {
      const r = closed(rate, ['reference', 'target', 'delta', 'warning']);
      require(score(r.reference) && score(r.target) && typeof r.delta === 'number' && Number.isFinite(r.delta) &&
        Math.abs(r.delta - (r.target - r.reference)) < 1e-12 && r.warning === rateWarning(r.reference, r.target));
      warned ||= r.warning === true;
    }
    for (const name of names) {
      const field = object(fields[name]), missing = object(rates[`${name}.missing`]);
      for (const [side, key, size] of [['reference', 'reference_counts', report.reference_count], ['target', 'target_counts', report.target_count]] as const) {
        const total = (field[key] as number[]).reduce((sum, count) => sum + count, 0);
        require(Math.abs(total / size - (1 - Number(missing[side]))) < 1e-12);
      }
    }
    require(report.warning === warned);
  }
  return item as unknown as MonitoringReceipt;
}
export function decodeMonitoringSubmission(value: unknown): {job_id: string; monitoring_id: string; status: string} {
  const item = closed(value, ['job_id', 'monitoring_id', 'status']);
  require(uuid(item.job_id) && uuid(item.monitoring_id) && ['queued', 'running', 'succeeded'].includes(String(item.status)));
  return item as {job_id: string; monitoring_id: string; status: string};
}
export function decodeOperations(value: unknown): Operations {
  const item = closed(value, ['queue_size', 'queued_count', 'running_count', 'failed_count', 'retried_count', 'error_counts', 'stage_durations', 'recent_jobs', 'quality_trend', 'model_readiness']);
  for (const name of ['queue_size', 'queued_count', 'running_count', 'failed_count', 'retried_count']) require(integer(item[name]));
  require(Number(item.queued_count) + Number(item.running_count) === item.queue_size && Number(item.queue_size) <= 10);
  for (const [key, count] of Object.entries(object(item.error_counts))) require(codes.includes(key) && integer(count));
  require(Array.isArray(item.stage_durations) && item.stage_durations.length <= 4);
  for (const stage of item.stage_durations) {
    const s = closed(stage, ['stage', 'completed_attempts', 'total_seconds']);
    require(stages.includes(String(s.stage)) && integer(s.completed_attempts) && duration(s.total_seconds));
  }
  require(Array.isArray(item.recent_jobs) && item.recent_jobs.length <= 100);
  for (const job of item.recent_jobs) {
    const j = closed(job, ['job_id', 'kind', 'status', 'stage', 'attempt', 'reason', 'created_at_utc', 'updated_at_utc', 'duration_seconds']);
    require(uuid(j.job_id) && stages.includes(String(j.kind)) && stages.includes(String(j.stage)) && statuses.includes(String(j.status)) && integer(j.attempt) && j.attempt <= 3 && safeCode(j.reason) && utc(j.created_at_utc) && utc(j.updated_at_utc) && (j.duration_seconds === null || duration(j.duration_seconds)));
  }
  require(Array.isArray(item.quality_trend) && item.quality_trend.length <= 100);
  for (const trend of item.quality_trend) {
    const t = closed(trend, ['created_at_utc', 'source_count', 'accepted_count', 'rejected_count', 'duplicate_count']);
    require(utc(t.created_at_utc) && ['source_count', 'accepted_count', 'rejected_count', 'duplicate_count'].every(n => integer(t[n])) && Number(t.accepted_count) + Number(t.rejected_count) + Number(t.duplicate_count) === t.source_count);
  }
  const ready = closed(item.model_readiness, ['model_ready', 'integrity_status', 'reason']);
  require(typeof ready.model_ready === 'boolean' && ['no_active_release', 'verified', 'unapproved', 'artifact_unavailable', 'runtime_unavailable'].includes(String(ready.integrity_status)) &&
    (ready.reason === null || ['NO_ACTIVE_RELEASE', 'ACTIVE_RELEASE_UNAPPROVED', 'APPROVED_ARTIFACT_UNAVAILABLE', 'APPROVED_MODEL_RUNTIME_UNAVAILABLE'].includes(String(ready.reason))));
  return item as unknown as Operations;
}
