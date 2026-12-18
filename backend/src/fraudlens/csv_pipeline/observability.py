"""Closed operational projections and structured stage logs; never raw data."""
from __future__ import annotations

import json
import logging
import math
from uuid import UUID

STAGES = frozenset({'quality', 'preparation', 'prediction', 'monitoring'})
SAFE_CODES = frozenset({
    'STARTED', 'SUCCEEDED', 'FAILED', 'LEASE_ACTIVE', 'OTHER', 'MONITORING_FAILED',
    'STAGE_FAILED', 'STAGE_TIMEOUT', 'LEASE_EXPIRED', 'ATTEMPT_LIMIT', 'MODEL_UNAVAILABLE',
    'INSUFFICIENT_STORAGE', 'STORAGE_PREFLIGHT_FAILED', 'RESOURCE_LIMIT_UNAVAILABLE',
    'SOURCE_UNAVAILABLE', 'INVALID_HEADER', 'MALFORMED_CSV', 'INVALID_ENCODING',
    'FORBIDDEN_COLUMN', 'ROW_LIMIT', 'FIELD_LIMIT', 'FILE_TOO_LARGE',
    'EMPTY_FILE', 'DATASET_INTEGRITY_MISMATCH', 'COVERAGE_MISMATCH',
    'DATASET_UNAVAILABLE', 'PREPARATION_UNAVAILABLE', 'PREDICTION_UNAVAILABLE',
    'MONITORING_UNAVAILABLE', 'OPERATIONS_UNAVAILABLE', 'UNSUPPORTED_STAGE',
})


def safe_code(value: object) -> str | None:
    return None if value is None else value if isinstance(value, str) and value in SAFE_CODES else 'OTHER'


def emit_stage_event(*, job_id: str, stage: str, code: str, attempt: int,
                     duration_seconds: float) -> None:
    normalized = str(UUID(job_id))
    if stage not in STAGES or code not in SAFE_CODES or type(attempt) is not int or not 1 <= attempt <= 3:
        raise ValueError('stage log contains an unsupported value')
    if type(duration_seconds) not in (float, int) or not math.isfinite(duration_seconds) or duration_seconds < 0:
        raise ValueError('stage duration must be finite and nonnegative')
    logging.getLogger(__name__).info(json.dumps({
        'job_id': normalized, 'stage': stage, 'code': code, 'attempt': attempt,
        'duration_seconds': duration_seconds, 'version': 'csv-operations-v1',
    }, sort_keys=True, separators=(',', ':'), allow_nan=False))


def emit_service_event(code: str) -> None:
    if code not in SAFE_CODES:
        raise ValueError('service log contains an unsupported code')
    logging.getLogger(__name__).error(json.dumps({'code': code, 'version': 'csv-operations-v1'}, sort_keys=True))


def operations_snapshot(repository, *, limit: int = 20) -> dict[str, object]:
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError('operations limit must be between 1 and 100')
    from fraudlens.csv_pipeline.registry import release_readiness

    with repository.connection() as connection:
        counts = {row['status']: row['n'] for row in connection.execute(
            'SELECT status,count(*) AS n FROM jobs GROUP BY status')}
        retried = connection.execute('SELECT count(*) FROM jobs WHERE attempt>1').fetchone()[0]
        reasons = connection.execute("SELECT reason,count(*) AS n FROM stage_attempts "
            "WHERE outcome IN ('failed','expired','blocked') GROUP BY reason").fetchall()
        errors: dict[str, int] = {}
        for row in reasons:
            code = safe_code(row['reason']) or 'OTHER'
            errors[code] = errors.get(code, 0) + row['n']
        durations = [dict(row) for row in connection.execute(
            'SELECT stage,count(*) AS completed_attempts,'
            'sum(max(0,(julianday(finished_at_utc)-julianday(started_at_utc))*86400)) AS total_seconds '
            'FROM stage_attempts WHERE finished_at_utc IS NOT NULL GROUP BY stage ORDER BY stage')]
        recent = []
        for row in connection.execute(
            'SELECT j.id AS job_id,j.kind,j.status,j.stage,j.attempt,j.reason,j.created_at_utc,j.updated_at_utc,'
            '(SELECT max(0,(julianday(a.finished_at_utc)-julianday(a.started_at_utc))*86400) '
            'FROM stage_attempts a WHERE a.job_id=j.id AND a.attempt=j.attempt '
            'AND a.finished_at_utc IS NOT NULL) AS duration_seconds '
            'FROM jobs j ORDER BY j.created_at_utc DESC,j.id DESC LIMIT ?', (limit,)):
            item = dict(row)
            item['reason'] = safe_code(item['reason'])
            recent.append(item)
        trend = [dict(row) for row in connection.execute(
            'SELECT created_at_utc,source_count,accepted_count,rejected_count,duplicate_count '
            'FROM datasets ORDER BY created_at_utc DESC,id DESC LIMIT ?', (limit,))]
    readiness = release_readiness(repository)
    return {
        'queue_size': counts.get('queued', 0) + counts.get('running', 0),
        'queued_count': counts.get('queued', 0), 'running_count': counts.get('running', 0),
        'failed_count': counts.get('failed', 0), 'retried_count': retried,
        'error_counts': errors, 'stage_durations': durations, 'recent_jobs': recent,
        'quality_trend': trend,
        'model_readiness': {key: readiness[key] for key in ('model_ready', 'integrity_status', 'reason')},
    }
