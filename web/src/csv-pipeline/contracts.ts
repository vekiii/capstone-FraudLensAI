export type JobStatus = 'queued' | 'running' | 'succeeded' | 'blocked' | 'failed';
export { decodeMonitoring, decodeMonitoringSubmission, decodeOperations } from './monitoring-contracts';
export type { MonitoringReport, MonitoringReceipt, MonitoringField, Operations } from './monitoring-contracts';
export type RowOutcome = 'accepted' | 'rejected' | 'duplicate';

export type QualityCounts = {
  source_count: number;
  accepted_count: number;
  rejected_count: number;
  duplicate_count: number;
};

export type CsvJob = {
  job_id: string;
  kind: 'quality' | 'preparation' | 'prediction' | 'monitoring';
  status: JobStatus;
  stage: string;
  attempt: number;
  reason: string | null;
  dataset_id: string | null;
  run_id: string | null;
  counts: QualityCounts | null;
  created_at: string;
  updated_at: string;
};

export type QualityReport = {
  dataset_id: string;
  empty: boolean;
  counts: QualityCounts;
  reason_counts: Record<string, number>;
  quality_digest: string;
};

export type CsvRow = {
  dataset_id: string;
  record_number: number;
  event_id: string | null;
  outcome: RowOutcome;
  primary_reason: string | null;
};

export type CsvRowPage = { items: CsvRow[]; total: number; offset: number; limit: number };

export type PreparationRun = {
  run_id: string; dataset_id: string; status: JobStatus | 'complete' | 'incomplete';
  coverage: { coverage_start_utc: string; coverage_end_utc: string; continuous: boolean; synthetic: true };
  counts: { accepted_count: number; rejected_count: number; duplicate_count: number; feature_count: number; warmup_count: number; scoreable_count: number };
  scoring_eligible: boolean; first_scoreable_at_utc: string | null; feature_digest: string | null; reason: string | null;
};
export type FeaturePage = { items: Array<{ event_id: string; source_record_number: number; occurred_at_utc: string; warmup: boolean; scoring_eligible: boolean }>; total: number; offset: number; limit: number };
export type FeatureRecord = { event_id: string; record_number: number; occurred_at_utc: string; feature_version: string; features: Record<string, string | number>; warmup: boolean; is_scoreable: boolean };
export type FeatureRecordPage = { items: FeatureRecord[]; total: number; offset: number; limit: number };
export type CsvPrediction = {
  prediction_id: string; event_id: string; source_record_number: number; occurred_at_utc: string;
  raw_risk_score: number; calibrated_score: number | null; calibration_status: 'unavailable' | 'active'; calibration_id: string | null;
  raw_threshold: number; review_status: 'below_threshold' | 'review_recommended'; model_id: string;
  model_sha256: string; manifest_sha256: string; feature_version: string; feature_digest: string; release_id: string;
  input_digest: string; config_digest: string; code_digest: string; environment_digest: string; synthetic_data: true;
};
export type PredictionPage = { items: CsvPrediction[]; total: number; offset: number; limit: number };
export type CsvReleaseSummary = {
  release_id: string; model_id: string; model_sha256: string; manifest_sha256: string;
  feature_version: string; threshold: number; status: 'verified'; created_at_utc: string; active: boolean;
};
export type ReleaseReadiness = {
  releases: CsvReleaseSummary[]; active_csv_release_id: string | null; model_ready: boolean;
  integrity_status: 'no_active_release' | 'verified' | 'unapproved' | 'artifact_unavailable' | 'runtime_unavailable';
  reason: 'NO_ACTIVE_RELEASE' | 'ACTIVE_RELEASE_UNAPPROVED' | 'APPROVED_ARTIFACT_UNAVAILABLE' | 'APPROVED_MODEL_RUNTIME_UNAVAILABLE' | null;
};

export type LineageReference = { status: string; digest?: string; reason?: string };
export type PredictionLineage = {
  prediction_run_id: string;
  status: 'resolved';
  semantic_digest: string;
  replay_matches: boolean;
  verification_scope: 'synthetic_fixture' | 'registered_bytes_only';
  actual_model_parity: 'not_verified';
  references: {
    input: LineageReference;
    configuration: LineageReference;
    features: LineageReference;
    model: LineageReference & { model_id: string; sha256: string; artifact_kind: 'base_detector' };
    manifest: LineageReference & { sha256: string };
    release: LineageReference & { release_id: string | null; created_at_utc?: string };
    code: LineageReference;
    environment: LineageReference;
    calibration: LineageReference;
  };
  calibrator_versions: Array<{ artifact_id: string; sha256: string; manifest_sha256: string; parent_artifact_id: string; status: 'registered_not_snapshotted' }>;
  activation_history: Array<{ revision: number; prior_release_id: string | null; active_release_id: string; operation: 'activate' | 'rollback'; created_at_utc: string }>;
};
export type PredictionReplay = {
  prediction_run_id: string;
  original_semantic_digest: string;
  semantic_digest: string;
  matches: boolean;
};

export class CsvPipelineContractError extends Error {
  constructor() { super('The CSV service returned an invalid response.'); }
}

export type ReliabilityBin = {
  bin_index: number; lower_inclusive: number; upper_exclusive: number | null;
  count: number; mean_predicted: number | null; observed_positive_rate: number | null;
};
export type EvaluationMetrics = {
  brier: number; log_loss: number; average_precision: number | null; roc_auc: number | null;
  precision: number | null; recall: number | null; f1: number | null;
  average_precision_undefined_reason: string | null; roc_auc_undefined_reason: string | null;
  precision_undefined_reason: string | null; recall_undefined_reason: string | null; f1_undefined_reason: string | null;
  confusion: { true_positive: number; false_positive: number; true_negative: number; false_negative: number };
  decision_threshold: number; decision_source: string; reliability_bins: ReliabilityBin[];
};
export type CalibrationEvaluation = {
  evaluation_id: string; protocol_id: string; candidate_eligible: boolean;
  status: 'completed'; created_at_utc: string;
  report: {
    eligible_count: number; positive_count: number; negative_count: number; prevalence: number;
    raw_threshold: number; classification_policy: string;
    raw: EvaluationMetrics; calibrated: EvaluationMetrics;
    candidate: { eligible: boolean; reasons: string[]; automatic_promotion: false; activation_required: string };
    auto_promoted: false; activation_required: string;
  };
};

const activationPolicy = 'explicit_operator_acceptance_new_release';
const rawThreshold = 0.2489517623052024;
function safeToken(value: unknown): value is string {
  return typeof value === 'string' && /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(value);
}
export function decodeCalibrationEvaluation(value: unknown): CalibrationEvaluation {
  if (!record(value)) throw new CsvPipelineContractError();
  closed(value, ['evaluation_id', 'protocol_id', 'candidate_eligible', 'status', 'created_at_utc', 'report']);
  if (!safeToken(value.evaluation_id) || !safeToken(value.protocol_id) || typeof value.candidate_eligible !== 'boolean' ||
      value.status !== 'completed' || !utcTimestamp(value.created_at_utc) || !record(value.report)) throw new CsvPipelineContractError();
  const report = value.report;
  closed(report, ['eligible_count', 'positive_count', 'negative_count', 'prevalence', 'raw_threshold',
    'classification_policy', 'raw', 'calibrated', 'candidate', 'auto_promoted', 'activation_required']);
  if (!nonnegativeInt(report.eligible_count) || report.eligible_count < 1000 ||
      !nonnegativeInt(report.positive_count) || report.positive_count < 20 ||
      !nonnegativeInt(report.negative_count) || report.negative_count < 20 ||
      report.eligible_count !== report.positive_count + report.negative_count ||
      report.prevalence !== report.positive_count / report.eligible_count || report.raw_threshold !== rawThreshold ||
      report.classification_policy !== 'raw_threshold_preserved_for_both_score_reports' ||
      report.auto_promoted !== false || report.activation_required !== activationPolicy || !record(report.candidate)) throw new CsvPipelineContractError();
  const candidate = report.candidate;
  closed(candidate, ['eligible', 'reasons', 'automatic_promotion', 'activation_required']);
  const reasons = new Set(['integrity_unverified', 'isolation_unverified', 'not_converged',
    'nonpositive_or_nonfinite_slope', 'invalid_raw_brier', 'invalid_calibrated_brier',
    'invalid_raw_log_loss', 'invalid_calibrated_log_loss', 'brier_acceptance_failed', 'log_loss_acceptance_failed']);
  if (candidate.eligible !== value.candidate_eligible || !Array.isArray(candidate.reasons) ||
      !candidate.reasons.every(reason => typeof reason === 'string' && reasons.has(reason)) ||
      candidate.eligible !== (candidate.reasons.length === 0) ||
      candidate.automatic_promotion !== false || candidate.activation_required !== activationPolicy) throw new CsvPipelineContractError();
  for (const side of ['raw', 'calibrated']) {
    const metrics = report[side];
    if (!record(metrics)) throw new CsvPipelineContractError();
    closed(metrics, ['brier', 'log_loss', 'average_precision', 'average_precision_undefined_reason', 'roc_auc',
      'roc_auc_undefined_reason', 'precision', 'precision_undefined_reason', 'recall', 'recall_undefined_reason',
      'f1', 'f1_undefined_reason', 'confusion', 'decision_threshold', 'decision_source', 'reliability_bins']);
    if (!finiteScore(metrics.brier) || typeof metrics.log_loss !== 'number' || !Number.isFinite(metrics.log_loss) || metrics.log_loss < 0 ||
        metrics.decision_threshold !== rawThreshold || metrics.decision_source !== 'raw_score_for_both_score_reports') throw new CsvPipelineContractError();
    for (const name of ['average_precision', 'roc_auc', 'precision', 'recall', 'f1']) {
      const score = metrics[name], reason = metrics[`${name}_undefined_reason`];
      const allowedReasons = name === 'precision' ? ['no_positive_decisions'] : name === 'recall' ? ['no_positive_labels'] :
        name === 'f1' ? ['no_positive_decisions_or_labels'] : ['single_class_partition'];
      if (!(score === null ? typeof reason === 'string' && allowedReasons.includes(reason) : finiteScore(score) && reason === null)) throw new CsvPipelineContractError();
    }
    if (!record(metrics.confusion)) throw new CsvPipelineContractError();
    const confusion = metrics.confusion;
    closed(confusion, ['true_positive', 'false_positive', 'true_negative', 'false_negative']);
    if (!Object.values(confusion).every(nonnegativeInt) ||
        Number(confusion.true_positive) + Number(confusion.false_negative) !== report.positive_count ||
        Number(confusion.true_negative) + Number(confusion.false_positive) !== report.negative_count) throw new CsvPipelineContractError();
    if (!Array.isArray(metrics.reliability_bins) || metrics.reliability_bins.length !== 10) throw new CsvPipelineContractError();
    let total = 0;
    metrics.reliability_bins.forEach((bin: unknown, index: number) => {
      if (!record(bin)) throw new CsvPipelineContractError();
      closed(bin, ['bin_index', 'lower_inclusive', 'upper_exclusive', 'count', 'mean_predicted', 'observed_positive_rate']);
      if (bin.bin_index !== index || bin.lower_inclusive !== index / 10 ||
          bin.upper_exclusive !== (index === 9 ? null : (index + 1) / 10) || !nonnegativeInt(bin.count) ||
          (bin.count === 0 ? bin.mean_predicted !== null || bin.observed_positive_rate !== null :
            !finiteScore(bin.mean_predicted) || !finiteScore(bin.observed_positive_rate))) throw new CsvPipelineContractError();
      total += bin.count;
    });
    if (total !== report.eligible_count) throw new CsvPipelineContractError();
  }
  const decoded = value as unknown as CalibrationEvaluation;
  if (decoded.candidate_eligible && (decoded.report.calibrated.brier > decoded.report.raw.brier + 1e-12 ||
      decoded.report.calibrated.log_loss > decoded.report.raw.log_loss + 1e-12)) throw new CsvPipelineContractError();
  for (const key of ['true_positive', 'false_positive', 'true_negative', 'false_negative'] as const) {
    if (decoded.report.raw.confusion[key] !== decoded.report.calibrated.confusion[key]) throw new CsvPipelineContractError();
  }
  return decoded;
}

const jobKeys = ['job_id', 'kind', 'status', 'stage', 'attempt', 'reason', 'dataset_id', 'run_id', 'counts', 'created_at', 'updated_at'];
const countKeys = ['source_count', 'accepted_count', 'rejected_count', 'duplicate_count'];
const reasonCodes = new Set([
  'COLUMN_COUNT', 'INVALID_EVENT_ID', 'INVALID_TIMESTAMP', 'INVALID_SENDER_BANK',
  'INVALID_SENDER_ACCOUNT', 'INVALID_RECEIVER_BANK', 'INVALID_RECEIVER_ACCOUNT',
  'INVALID_AMOUNT_RECEIVED', 'INVALID_RECEIVING_CURRENCY', 'INVALID_AMOUNT_PAID',
  'INVALID_PAYMENT_CURRENCY', 'INVALID_PAYMENT_FORMAT', 'RESERVED_CATEGORY',
  'DUPLICATE_IDENTICAL', 'EVENT_ID_CONFLICT',
]);
const jobReasonCodes = new Set([...reasonCodes, 'EMPTY_FILE', 'UNSUPPORTED_MEDIA_TYPE', 'FILE_TOO_LARGE', 'ROW_LIMIT',
  'FIELD_LIMIT', 'INVALID_ENCODING', 'INVALID_HEADER', 'FORBIDDEN_COLUMN', 'MALFORMED_CSV', 'STAGE_TIMEOUT',
  'INSUFFICIENT_STORAGE', 'STORAGE_PREFLIGHT_FAILED', 'RESOURCE_LIMIT_UNAVAILABLE', 'SOURCE_UNAVAILABLE', 'MODEL_UNAVAILABLE',
  'STAGE_FAILED', 'LEASE_EXPIRED', 'ATTEMPT_LIMIT']);

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function closed(value: Record<string, unknown>, keys: string[]): void {
  if (Object.keys(value).length !== keys.length || Object.keys(value).some((key) => !keys.includes(key)) || keys.some((key) => !(key in value))) {
    throw new CsvPipelineContractError();
  }
}

function uuid(value: unknown): value is string {
  return typeof value === 'string' && /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(value);
}

function digest(value: unknown): value is string {
  return typeof value === 'string' && /^[0-9a-f]{64}$/.test(value);
}

function nonnegativeInt(value: unknown): value is number {
  return Number.isSafeInteger(value) && Number(value) >= 0;
}

function decodeCounts(value: unknown): QualityCounts {
  if (!record(value)) throw new CsvPipelineContractError();
  closed(value, countKeys);
  if (!countKeys.every((key) => nonnegativeInt(value[key]))) throw new CsvPipelineContractError();
  const counts = value as unknown as QualityCounts;
  if (counts.source_count !== counts.accepted_count + counts.rejected_count + counts.duplicate_count) throw new CsvPipelineContractError();
  return {
    source_count: Number(counts.source_count),
    accepted_count: Number(counts.accepted_count),
    rejected_count: Number(counts.rejected_count),
    duplicate_count: Number(counts.duplicate_count),
  };
}

function utcTimestamp(value: unknown): value is string {
  return typeof value === 'string' && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$/.test(value) && Number.isFinite(Date.parse(value));
}

export function decodePreparationRun(value: unknown): PreparationRun {
  if (!record(value)) throw new CsvPipelineContractError();
  closed(value, ['run_id', 'dataset_id', 'status', 'coverage', 'counts', 'scoring_eligible', 'first_scoreable_at_utc', 'feature_digest', 'reason']);
  if (!uuid(value.run_id) || !uuid(value.dataset_id) || !['queued', 'running', 'complete', 'incomplete', 'failed', 'blocked'].includes(String(value.status)) ||
      !record(value.coverage) || !record(value.counts) || typeof value.scoring_eligible !== 'boolean' ||
      !(value.first_scoreable_at_utc === null || utcTimestamp(value.first_scoreable_at_utc)) ||
      !(value.feature_digest === null || digest(value.feature_digest)) ||
      !(value.reason === null || typeof value.reason === 'string')) throw new CsvPipelineContractError();
  closed(value.coverage, ['coverage_start_utc', 'coverage_end_utc', 'continuous', 'synthetic']);
  if (!utcTimestamp(value.coverage.coverage_start_utc) || !utcTimestamp(value.coverage.coverage_end_utc) ||
      typeof value.coverage.continuous !== 'boolean' || value.coverage.synthetic !== true) throw new CsvPipelineContractError();
  const countKeys = ['accepted_count', 'rejected_count', 'duplicate_count', 'feature_count', 'warmup_count', 'scoreable_count'];
  closed(value.counts, countKeys);
  const rawCounts = value.counts as Record<string, unknown>;
  if (!countKeys.every((key) => nonnegativeInt(rawCounts[key]))) throw new CsvPipelineContractError();
  const counts = value.counts as Record<string, number>;
  if (counts.feature_count !== counts.warmup_count + counts.scoreable_count || counts.feature_count > counts.accepted_count ||
      (value.scoring_eligible && (value.coverage.continuous !== true || counts.rejected_count !== 0 || counts.accepted_count < 1 || counts.scoreable_count < 1))) throw new CsvPipelineContractError();
  return value as unknown as PreparationRun;
}

function finiteScore(value: unknown): value is number { return typeof value === 'number' && Number.isFinite(value) && value >= 0 && value <= 1; }
const predictionKeys = ['prediction_id','event_id','source_record_number','occurred_at_utc','raw_risk_score','calibrated_score','calibration_status','calibration_id','raw_threshold','review_status','model_id','model_sha256','manifest_sha256','feature_version','feature_digest','release_id','input_digest','config_digest','code_digest','environment_digest','synthetic_data'];
function decodePrediction(value: unknown): CsvPrediction {
  if (!record(value)) throw new CsvPipelineContractError();
  closed(value, predictionKeys);
  if (!uuid(value.prediction_id) || typeof value.event_id !== 'string' || !/^[A-Za-z0-9._-]{1,64}$/.test(value.event_id) ||
      !Number.isSafeInteger(value.source_record_number) || Number(value.source_record_number) < 1 || !utcTimestamp(value.occurred_at_utc) ||
      !finiteScore(value.raw_risk_score) || !(value.calibrated_score === null || finiteScore(value.calibrated_score)) ||
      !['unavailable','active'].includes(String(value.calibration_status)) ||
      (value.calibration_status === 'unavailable' && (value.calibrated_score !== null || value.calibration_id !== null)) ||
      (value.calibration_status === 'active' && (value.calibrated_score === null || typeof value.calibration_id !== 'string')) ||
      !finiteScore(value.raw_threshold) || !['below_threshold','review_recommended'].includes(String(value.review_status)) ||
      typeof value.model_id !== 'string' || !digest(value.model_sha256) || !digest(value.manifest_sha256) ||
      typeof value.feature_version !== 'string' || !digest(value.feature_digest) || typeof value.release_id !== 'string' ||
      !digest(value.input_digest) || !digest(value.config_digest) || !digest(value.code_digest) || !digest(value.environment_digest) || value.synthetic_data !== true ||
      value.review_status !== (value.raw_risk_score >= value.raw_threshold ? 'review_recommended' : 'below_threshold')) throw new CsvPipelineContractError();
  return value as unknown as CsvPrediction;
}
export function decodePredictionPage(value: unknown): PredictionPage {
  if (!record(value)) throw new CsvPipelineContractError();
  closed(value, ['items','total','offset','limit']);
  if (!Array.isArray(value.items) || !nonnegativeInt(value.total) || !nonnegativeInt(value.offset) || !Number.isSafeInteger(value.limit) || Number(value.limit) < 1 || Number(value.limit) > 500 || value.items.length > Number(value.limit) || Number(value.offset) + value.items.length > Number(value.total)) throw new CsvPipelineContractError();
  return { items: value.items.map(decodePrediction), total: Number(value.total), offset: Number(value.offset), limit: Number(value.limit) };
}

export function decodeReleaseReadiness(value: unknown): ReleaseReadiness {
  if (!record(value)) throw new CsvPipelineContractError();
  closed(value, ['releases', 'active_csv_release_id', 'model_ready', 'integrity_status', 'reason']);
  const integrityStatuses = ['no_active_release', 'verified', 'unapproved', 'artifact_unavailable', 'runtime_unavailable'];
  const reasons = ['NO_ACTIVE_RELEASE', 'ACTIVE_RELEASE_UNAPPROVED', 'APPROVED_ARTIFACT_UNAVAILABLE', 'APPROVED_MODEL_RUNTIME_UNAVAILABLE'];
  if (!Array.isArray(value.releases) ||
      !(value.active_csv_release_id === null || (typeof value.active_csv_release_id === 'string' && /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(value.active_csv_release_id))) ||
      typeof value.model_ready !== 'boolean' || !integrityStatuses.includes(String(value.integrity_status)) ||
      !(value.reason === null || reasons.includes(String(value.reason)))) throw new CsvPipelineContractError();
  const releases = value.releases.map((release): CsvReleaseSummary => {
    if (!record(release)) throw new CsvPipelineContractError();
    closed(release, ['release_id', 'model_id', 'model_sha256', 'manifest_sha256', 'feature_version', 'threshold', 'status', 'created_at_utc', 'active']);
    if (typeof release.release_id !== 'string' || !/^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(release.release_id) ||
        typeof release.model_id !== 'string' || !/^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(release.model_id) ||
        !digest(release.model_sha256) || !digest(release.manifest_sha256) || typeof release.feature_version !== 'string' ||
        typeof release.threshold !== 'number' || !Number.isFinite(release.threshold) || release.threshold < 0 || release.threshold > 1 ||
        release.status !== 'verified' || !utcTimestamp(release.created_at_utc) || typeof release.active !== 'boolean') throw new CsvPipelineContractError();
    return release as unknown as CsvReleaseSummary;
  });
  if (new Set(releases.map((release) => release.release_id)).size !== releases.length) throw new CsvPipelineContractError();
  const active = releases.find((release) => release.active);
  if ((value.active_csv_release_id === null && active !== undefined) ||
      (value.active_csv_release_id !== null && (active?.release_id !== value.active_csv_release_id)) ||
      (value.model_ready && (value.integrity_status !== 'verified' || value.reason !== null || value.active_csv_release_id === null)) ||
      (!value.model_ready && (value.integrity_status === 'verified' || value.reason === null)) ||
      (value.integrity_status === 'no_active_release' && value.active_csv_release_id !== null)) throw new CsvPipelineContractError();
  return value as unknown as ReleaseReadiness;
}

export function decodePredictionLineage(value: unknown): PredictionLineage {
  if (!record(value)) throw new CsvPipelineContractError();
  closed(value, ['prediction_run_id', 'status', 'semantic_digest', 'replay_matches', 'verification_scope', 'actual_model_parity', 'references', 'calibrator_versions', 'activation_history']);
  if (!uuid(value.prediction_run_id) || value.status !== 'resolved' || !digest(value.semantic_digest) ||
      typeof value.replay_matches !== 'boolean' || !['synthetic_fixture', 'registered_bytes_only'].includes(String(value.verification_scope)) ||
      value.actual_model_parity !== 'not_verified' || !record(value.references) ||
      !Array.isArray(value.calibrator_versions) || !Array.isArray(value.activation_history)) throw new CsvPipelineContractError();
  const refs = value.references;
  const keys = ['input', 'configuration', 'features', 'model', 'manifest', 'release', 'code', 'environment', 'calibration'];
  closed(refs, keys);
  for (const name of ['input', 'configuration', 'features', 'code', 'environment', 'calibration']) {
    const ref = refs[name];
    if (!record(ref) || !['resolved', 'unresolved'].includes(String(ref.status)) ||
        (ref.digest !== undefined && !digest(ref.digest)) || (ref.reason !== undefined && typeof ref.reason !== 'string')) {
      throw new CsvPipelineContractError();
    }
    closed(ref, ['status', ...(ref.digest === undefined ? [] : ['digest']), ...(ref.reason === undefined ? [] : ['reason'])]);
  }
  const model = refs.model;
  if (!record(model)) throw new CsvPipelineContractError();
  closed(model, ['model_id', 'sha256', 'artifact_kind', 'status']);
  if (typeof model.model_id !== 'string' || !digest(model.sha256) || model.artifact_kind !== 'base_detector' ||
      !['content_verified', 'unresolved'].includes(String(model.status))) throw new CsvPipelineContractError();
  const manifest = refs.manifest;
  if (!record(manifest)) throw new CsvPipelineContractError();
  closed(manifest, ['sha256', 'status']);
  if (!digest(manifest.sha256) || !['content_verified', 'unresolved'].includes(String(manifest.status))) throw new CsvPipelineContractError();
  const release = refs.release;
  if (!record(release)) throw new CsvPipelineContractError();
  closed(release, ['release_id', 'status', ...(release.created_at_utc === undefined ? [] : ['created_at_utc']), ...(release.reason === undefined ? [] : ['reason'])]);
  if (!(release.release_id === null || (typeof release.release_id === 'string' && /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(release.release_id))) ||
      !['verified', 'unresolved'].includes(String(release.status)) ||
      (release.created_at_utc !== undefined && !utcTimestamp(release.created_at_utc)) ||
      (release.reason !== undefined && typeof release.reason !== 'string')) throw new CsvPipelineContractError();
  for (const item of value.calibrator_versions) {
    if (!record(item)) throw new CsvPipelineContractError();
    closed(item, ['artifact_id', 'sha256', 'manifest_sha256', 'parent_artifact_id', 'status']);
    if (typeof item.artifact_id !== 'string' || !digest(item.sha256) || !digest(item.manifest_sha256) ||
        typeof item.parent_artifact_id !== 'string' || item.status !== 'registered_not_snapshotted') throw new CsvPipelineContractError();
  }
  for (const item of value.activation_history) {
    if (!record(item)) throw new CsvPipelineContractError();
    closed(item, ['revision', 'prior_release_id', 'active_release_id', 'operation', 'created_at_utc']);
    if (!Number.isSafeInteger(item.revision) || Number(item.revision) < 1 ||
        !(item.prior_release_id === null || typeof item.prior_release_id === 'string') ||
        typeof item.active_release_id !== 'string' || !['activate', 'rollback'].includes(String(item.operation)) ||
        !utcTimestamp(item.created_at_utc)) throw new CsvPipelineContractError();
  }
  return value as unknown as PredictionLineage;
}

export function decodePredictionReplay(value: unknown): PredictionReplay {
  if (!record(value)) throw new CsvPipelineContractError();
  closed(value, ['prediction_run_id', 'original_semantic_digest', 'semantic_digest', 'matches']);
  if (!uuid(value.prediction_run_id) || !digest(value.original_semantic_digest) || !digest(value.semantic_digest) ||
      typeof value.matches !== 'boolean' || value.matches !== (value.original_semantic_digest === value.semantic_digest)) {
    throw new CsvPipelineContractError();
  }
  return value as unknown as PredictionReplay;
}

const featureOrder = ['sender_out_count_24h','sender_distinct_receivers_24h','sender_paid_count_same_currency_24h','sender_paid_sum_same_currency_24h','receiver_in_count_24h','receiver_distinct_senders_24h','receiver_received_count_same_currency_24h','receiver_received_sum_same_currency_24h','current_amount_paid_log1p','current_payment_currency','current_payment_format'];
export function decodeFeaturePage(value: unknown): FeatureRecordPage {
  if (!record(value)) throw new CsvPipelineContractError();
  closed(value, ['items','total','offset','limit']);
  if (!Array.isArray(value.items) || !nonnegativeInt(value.total) || !nonnegativeInt(value.offset) || !Number.isSafeInteger(value.limit) || Number(value.limit) < 1 || Number(value.limit) > 500 || value.items.length > Number(value.limit) || Number(value.offset) + value.items.length > Number(value.total)) throw new CsvPipelineContractError();
  const items = value.items.map((item): FeatureRecord => {
    if (!record(item)) throw new CsvPipelineContractError();
    closed(item, ['event_id','record_number','occurred_at_utc','feature_version','features','warmup','is_scoreable']);
    if (typeof item.event_id !== 'string' || !/^[A-Za-z0-9._-]{1,64}$/.test(item.event_id) || !Number.isSafeInteger(item.record_number) || Number(item.record_number) < 1 || !utcTimestamp(item.occurred_at_utc) || item.feature_version !== 'hi-small-temporal-v1' || !record(item.features) || Object.keys(item.features).join('\n') !== featureOrder.join('\n') || typeof item.warmup !== 'boolean' || typeof item.is_scoreable !== 'boolean' || item.is_scoreable === item.warmup) throw new CsvPipelineContractError();
    for (const name of [featureOrder[0],featureOrder[1],featureOrder[2],featureOrder[4],featureOrder[5],featureOrder[6]]) if (!Number.isSafeInteger(item.features[name]) || Number(item.features[name]) < 0) throw new CsvPipelineContractError();
    for (const name of [featureOrder[3], featureOrder[7]]) if (typeof item.features[name] !== 'string' || !/^(?:0|[1-9][0-9]*)(?:\.[0-9]+)?$/.test(item.features[name] as string)) throw new CsvPipelineContractError();
    if (typeof item.features.current_amount_paid_log1p !== 'number' || !Number.isFinite(item.features.current_amount_paid_log1p) || item.features.current_amount_paid_log1p < 0 || typeof item.features.current_payment_currency !== 'string' || !item.features.current_payment_currency || typeof item.features.current_payment_format !== 'string' || !item.features.current_payment_format) throw new CsvPipelineContractError();
    return item as unknown as FeatureRecord;
  });
  return { items, total: Number(value.total), offset: Number(value.offset), limit: Number(value.limit) };
}

export function decodeCsvJob(value: unknown): CsvJob {
  if (!record(value)) throw new CsvPipelineContractError();
  closed(value, jobKeys);
  if (!uuid(value.job_id) || !['quality', 'preparation', 'prediction', 'monitoring'].includes(String(value.kind)) ||
      !['queued', 'running', 'succeeded', 'blocked', 'failed'].includes(String(value.status)) ||
      typeof value.stage !== 'string' || value.stage.length < 1 || value.stage.length > 64 ||
      !nonnegativeInt(value.attempt) || !(value.reason === null || (typeof value.reason === 'string' && jobReasonCodes.has(value.reason))) ||
      !(value.dataset_id === null || uuid(value.dataset_id)) || !(value.run_id === null || uuid(value.run_id)) ||
      !(value.counts === null || record(value.counts)) || !utcTimestamp(value.created_at) || !utcTimestamp(value.updated_at)) {
    throw new CsvPipelineContractError();
  }
  const counts = value.counts === null ? null : decodeCounts(value.counts);
  return { ...value, counts } as CsvJob;
}

export function decodeQualityReport(value: unknown): QualityReport {
  if (!record(value)) throw new CsvPipelineContractError();
  closed(value, ['dataset_id', 'empty', 'counts', 'reason_counts', 'quality_digest']);
  if (!uuid(value.dataset_id) || typeof value.empty !== 'boolean' || !record(value.reason_counts) || !digest(value.quality_digest)) {
    throw new CsvPipelineContractError();
  }
  const reasonCounts: Record<string, number> = {};
  for (const [reason, count] of Object.entries(value.reason_counts)) {
    if (!reasonCodes.has(reason) || !nonnegativeInt(count)) throw new CsvPipelineContractError();
    reasonCounts[reason] = count;
  }
  return { dataset_id: value.dataset_id, empty: value.empty, counts: decodeCounts(value.counts), reason_counts: reasonCounts, quality_digest: value.quality_digest };
}

function decodeRow(value: unknown): CsvRow {
  if (!record(value)) throw new CsvPipelineContractError();
  closed(value, ['dataset_id', 'record_number', 'event_id', 'outcome', 'primary_reason']);
  if (!uuid(value.dataset_id) || !Number.isSafeInteger(value.record_number) || Number(value.record_number) < 1 ||
      !(value.event_id === null || (typeof value.event_id === 'string' && /^[A-Za-z0-9._-]{1,64}$/.test(value.event_id))) ||
      !['accepted', 'rejected', 'duplicate'].includes(String(value.outcome)) ||
      !(value.primary_reason === null || (typeof value.primary_reason === 'string' && reasonCodes.has(value.primary_reason)))) {
    throw new CsvPipelineContractError();
  }
  if ((value.outcome === 'accepted' && value.primary_reason !== null) ||
      (value.outcome === 'rejected' && (value.primary_reason === null || value.primary_reason === 'DUPLICATE_IDENTICAL')) ||
      (value.outcome === 'duplicate' && value.primary_reason !== 'DUPLICATE_IDENTICAL')) throw new CsvPipelineContractError();
  return value as CsvRow;
}

export function decodeCsvRowPage(value: unknown): CsvRowPage {
  if (!record(value)) throw new CsvPipelineContractError();
  closed(value, ['items', 'total', 'offset', 'limit']);
  if (!Array.isArray(value.items) || !nonnegativeInt(value.total) || !nonnegativeInt(value.offset) ||
      !Number.isSafeInteger(value.limit) || Number(value.limit) < 1 || Number(value.limit) > 500 || value.items.length > Number(value.limit) ||
      Number(value.offset) + value.items.length > Number(value.total)) throw new CsvPipelineContractError();
  const items = value.items.map(decodeRow);
  return { items, total: Number(value.total), offset: Number(value.offset), limit: Number(value.limit) };
}
