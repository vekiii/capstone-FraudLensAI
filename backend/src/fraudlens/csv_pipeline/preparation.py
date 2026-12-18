"""Label-free CSV mapping and coverage-gated temporal feature preparation."""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from types import MappingProxyType
from typing import Mapping

from fraudlens.csv_pipeline.quality import CanonicalRecord, QualityReport, RowResult
from fraudlens.data.features import FEATURE_ORDER, FEATURE_VERSION, build_temporal_features


class CoverageError(ValueError):
    """The declaration cannot cover the accepted dataset timestamps."""


@dataclass(frozen=True)
class PreparedFeature:
    """One immutable feature row with stable source identity and time."""

    event_id: str
    record_number: int
    occurred_at_utc: datetime
    feature_version: str
    features: Mapping[str, int | str | float]
    warmup: bool
    is_scoreable: bool


@dataclass(frozen=True)
class PreparedBatch:
    """Deterministic feature-stage result; persistence is owned by the next slice."""

    coverage_start_utc: datetime
    coverage_end_utc: datetime
    continuous: bool
    synthetic: bool
    accepted_count: int
    rejected_count: int
    duplicate_count: int
    scoring_eligible: bool
    first_scoreable_at_utc: datetime | None
    quality_rows: tuple[RowResult, ...]
    features: tuple[PreparedFeature, ...]
    feature_digest: str


def _coverage_instant(value: str, name: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f'{name} must be an explicit-offset ISO instant')
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError as exc:
        raise ValueError(f'{name} must be an explicit-offset ISO instant') from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f'{name} must include an explicit UTC offset')
    return parsed.astimezone(timezone.utc)


def _kernel_row(record: CanonicalRecord) -> dict[str, object]:
    """Map CSV vocabulary to the existing normative Feature 2 vocabulary."""
    return {
        'source_row_number': record.record_number,
        'transaction_id': record.event_id,
        'timestamp': record.timestamp_utc,
        'sender_bank': record.sender_bank,
        'sender_account': record.sender_account,
        'receiver_bank': record.receiver_bank,
        'receiver_account': record.receiver_account,
        'amount_paid': format(record.amount_paid, 'f'),
        'payment_currency': record.payment_currency,
        'amount_received': format(record.amount_received, 'f'),
        'receiving_currency': record.receiving_currency,
        'payment_format': record.payment_format,
    }


def _feature_values(raw: Mapping[str, object]) -> dict[str, int | str | float]:
    values = raw.get('features')
    if not isinstance(values, dict) or tuple(values) != FEATURE_ORDER:
        raise ValueError('temporal kernel returned an unexpected feature order')
    result: dict[str, int | str | float] = {}
    for name in FEATURE_ORDER[:8]:
        value = values[name]
        if name.endswith('_sum_same_currency_24h'):
            if isinstance(value, bool) or not isinstance(value, Decimal) or not value.is_finite() or value < 0:
                raise ValueError(f'{name} must be a finite nonnegative Decimal')
            result[name] = format(value, 'f')
        else:
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f'{name} must be a nonnegative integer')
            result[name] = value
    current = values['current_amount_paid_log1p']
    if isinstance(current, bool) or not isinstance(current, (int, float)):
        raise ValueError('current_amount_paid_log1p must be numeric')
    current = float(current)
    if not math.isfinite(current) or current < 0:
        raise ValueError('current_amount_paid_log1p must be finite and nonnegative')
    result['current_amount_paid_log1p'] = current
    for name in FEATURE_ORDER[9:]:
        value = values[name]
        if not isinstance(value, str) or not value or value == '__UNKNOWN__':
            raise ValueError(f'{name} must be a nonempty non-reserved category')
        result[name] = value
    return result


def prepare(
    report: QualityReport,
    *,
    coverage_start_utc: str,
    coverage_end_utc: str,
    continuous: bool,
    synthetic: bool,
) -> PreparedBatch:
    """Prepare all accepted rows, preserving rejection history and gating scoring.

    Coverage bounds are inclusive. A false continuity declaration remains useful
    for feature inspection, but cannot make any row eligible for scoring.
    """
    if not isinstance(report, QualityReport):
        raise TypeError('report must be a completed quality report')
    if type(continuous) is not bool or type(synthetic) is not bool:
        raise ValueError('continuous and synthetic must be booleans')
    if not synthetic:
        raise ValueError('CSV preparation coverage must be declared synthetic')
    start = _coverage_instant(coverage_start_utc, 'coverage_start_utc')
    end = _coverage_instant(coverage_end_utc, 'coverage_end_utc')
    if start > end:
        raise CoverageError('coverage_start_utc must not exceed coverage_end_utc')
    accepted = report.accepted
    for record in accepted:
        instant = _coverage_instant(record.timestamp_utc, 'accepted timestamp')
        if not start <= instant <= end:
            raise CoverageError('coverage must include every accepted timestamp')

    ordered = tuple(build_temporal_features(_kernel_row(row) for row in accepted))
    eligible = continuous and report.counts.rejected_count == 0 and report.counts.accepted_count > 0
    first_scoreable = None
    prepared: list[PreparedFeature] = []
    for raw in ordered:
        instant = raw['occurred_at_utc']
        if not isinstance(instant, datetime):
            raise ValueError('temporal kernel returned an invalid UTC instant')
        instant = instant.astimezone(timezone.utc)
        warmup = not raw['is_scoreable']
        if not warmup and first_scoreable is None:
            first_scoreable = instant
        values = _feature_values(raw)
        prepared.append(PreparedFeature(
            event_id=raw['transaction_id'],
            record_number=raw['source_row_number'],
            occurred_at_utc=instant,
            feature_version=FEATURE_VERSION,
            features=MappingProxyType(values),
            warmup=warmup,
            is_scoreable=bool(raw['is_scoreable']) and eligible,
        ))

    payload = {
        'feature_version': FEATURE_VERSION,
        'feature_order': list(FEATURE_ORDER),
        'source_sha256': report.source_sha256,
        'coverage_start_utc': start.isoformat(timespec='microseconds').replace('+00:00', 'Z'),
        'coverage_end_utc': end.isoformat(timespec='microseconds').replace('+00:00', 'Z'),
        'continuous': continuous,
        'synthetic': synthetic,
        'counts': {
            'accepted': report.counts.accepted_count,
            'rejected': report.counts.rejected_count,
            'duplicate': report.counts.duplicate_count,
        },
        'quality_rows': [{
            'record_number': row.record_number,
            'event_id': row.event_id,
            'outcome': row.outcome,
            'primary_reason': row.primary_reason,
        } for row in report.rows],
        'features': [{
            'event_id': row.event_id,
            'record_number': row.record_number,
            'occurred_at_utc': row.occurred_at_utc.isoformat(timespec='microseconds').replace('+00:00', 'Z'),
            'feature_version': row.feature_version,
            'features': dict(row.features),
            'warmup': row.warmup,
            'is_scoreable': row.is_scoreable,
        } for row in prepared],
    }
    digest = hashlib.sha256(json.dumps(
        payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False,
        allow_nan=False,
    ).encode('utf-8')).hexdigest()
    return PreparedBatch(
        coverage_start_utc=start,
        coverage_end_utc=end,
        continuous=continuous,
        synthetic=synthetic,
        accepted_count=report.counts.accepted_count,
        rejected_count=report.counts.rejected_count,
        duplicate_count=report.counts.duplicate_count,
        scoring_eligible=eligible,
        first_scoreable_at_utc=first_scoreable,
        quality_rows=report.rows,
        features=tuple(prepared),
        feature_digest=digest,
    )
