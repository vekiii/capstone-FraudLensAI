"""Frozen, label-free population drift calculations for explicit local baselines."""
from __future__ import annotations

import hashlib
import json
import math
import re
from bisect import bisect_right
from decimal import Decimal, InvalidOperation, localcontext
from typing import Mapping, Sequence

from fraudlens.data.features import FEATURE_ORDER

POLICY_VERSION = 'drift-policy-v1'
CATEGORICAL = ('current_payment_currency', 'current_payment_format')
NUMERIC = tuple(name for name in FEATURE_ORDER if name not in CATEGORICAL)
VERSION_KEYS = {'schema_version', 'cleaning_version', 'feature_version', 'model_id',
                'model_sha256', 'calibration_id', 'calibration_sha256'}
UNKNOWN = '__UNKNOWN__'


def canonical_json(document: object) -> str:
    return json.dumps(document, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False)


def document_digest(document: object) -> str:
    return hashlib.sha256(canonical_json(document).encode('ascii')).hexdigest()


POLICY_DIGEST = document_digest({
    'version': POLICY_VERSION, 'minimum_eligible': 1000,
    'numeric_quantiles': 'linear-internal-deciles-v1', 'numeric_interval': 'left-inclusive-right-exclusive',
    'constant_bins': ['less', 'equal', 'greater'], 'score_bins': 'fixed-tenths-inclusive-one',
    'category_unknown': UNKNOWN, 'distance': 'base2-jensen-shannon-square-root-no-smoothing',
    'distance_warning_above': '0.1', 'rate_increase_warning_above': '0.05',
})


def _number(value: object) -> Decimal:
    if type(value) not in (int, float, str):
        raise ValueError('monitoring numeric value is invalid')
    try:
        result = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError('monitoring numeric value is invalid') from exc
    if not result.is_finite() or result < 0:
        raise ValueError('monitoring numeric value must be finite and nonnegative')
    return result


def _decimal_text(value: Decimal) -> str:
    text = format(value, 'f')
    return text.rstrip('0').rstrip('.') if '.' in text else text


def numeric_bins(values: Sequence[object]) -> dict[str, object]:
    """Nine internal linear deciles, deduplicated, with explicit tail bins.

    Decimal arithmetic preserves historical sum precision. Intervals are left
    inclusive/right exclusive. Constants use <, =, > rather than degenerate edges.
    """
    ordered = sorted(_number(value) for value in values if value is not None)
    if not ordered:
        return {'kind': 'numeric', 'edges': ['-infinity', '+infinity']}
    if ordered[0] == ordered[-1]:
        return {'kind': 'constant', 'value': _decimal_text(ordered[0])}
    with localcontext() as context:
        context.prec = 50
        edges = set()
        for index in range(1, 10):
            position = Decimal(len(ordered) - 1) * Decimal(index) / 10
            lower = int(position)
            fraction = position - lower
            quantile = ordered[lower] + fraction * (ordered[min(lower + 1, len(ordered) - 1)] - ordered[lower])
            edges.add(quantile)
    return {'kind': 'numeric', 'edges': ['-infinity', *[_decimal_text(edge) for edge in sorted(edges)], '+infinity']}


def histogram(values: Sequence[object], bins: Mapping[str, object]) -> list[int]:
    kind = bins['kind']
    if kind == 'categorical':
        categories = list(bins['categories'])
        counts = [0] * len(categories)
        for value in values:
            if value is not None:
                counts[categories.index(value) if value in categories else categories.index(UNKNOWN)] += 1
        return counts
    if kind == 'constant':
        anchor = _number(bins['value'])
        counts = [0, 0, 0]
        for value in values:
            if value is not None:
                number = _number(value)
                counts[0 if number < anchor else 1 if number == anchor else 2] += 1
        return counts
    if kind not in {'numeric', 'score'}:
        raise ValueError('monitoring bin kind is invalid')
    raw_edges = list(bins['edges'])
    internal = [_number(edge) for edge in raw_edges[1:-1]]
    counts = [0] * (len(internal) + 1)
    for value in values:
        if value is not None:
            number = _number(value)
            if kind == 'score' and number > 1:
                raise ValueError('monitoring score exceeds one')
            counts[bisect_right(internal, number)] += 1
    return counts


def jensen_shannon_distance(left: Sequence[int], right: Sequence[int]) -> float:
    if not left or len(left) != len(right):
        raise ValueError('histogram dimensions are incompatible')
    if any(type(count) is not int or count < 0 for count in (*left, *right)):
        raise ValueError('histogram counts must be nonnegative integers')
    left_total, right_total = sum(left), sum(right)
    if not left_total or not right_total:
        raise ValueError('histogram distributions must be nonempty')
    terms = []
    for lcount, rcount in zip(left, right, strict=True):
        p, q = lcount / left_total, rcount / right_total
        middle = (p + q) / 2
        terms.append((p * math.log2(p / middle) if p else 0) / 2)
        terms.append((q * math.log2(q / middle) if q else 0) / 2)
    return math.sqrt(min(1.0, max(0.0, math.fsum(terms))))


def distance_warning(distance: float) -> bool:
    if type(distance) not in (int, float) or not math.isfinite(distance) or not 0 <= distance <= 1:
        raise ValueError('distance must be finite in [0,1]')
    return distance > 0.1


def rate_warning(reference: float, target: float) -> bool:
    for rate in (reference, target):
        if type(rate) not in (int, float) or not math.isfinite(rate) or not 0 <= rate <= 1:
            raise ValueError('rate must be finite in [0,1]')
    return Decimal(str(target)) - Decimal(str(reference)) > Decimal('0.05')


def _validate_versions(versions: Mapping[str, object]) -> None:
    if not isinstance(versions, Mapping) or set(versions) != VERSION_KEYS:
        raise ValueError('monitoring version tuple is incomplete or unknown')
    for name in ('schema_version', 'cleaning_version', 'feature_version'):
        if not isinstance(versions[name], str) or not re.fullmatch(r'[A-Za-z0-9._:-]{1,128}', versions[name]):
            raise ValueError('monitoring data version is invalid')
    for identity, digest in (('model_id', 'model_sha256'), ('calibration_id', 'calibration_sha256')):
        if versions[identity] is None and versions[digest] is None:
            continue
        if (not isinstance(versions[identity], str) or not re.fullmatch(r'[A-Za-z0-9._-]{1,128}', versions[identity])
                or not isinstance(versions[digest], str) or not re.fullmatch(r'[0-9a-f]{64}', versions[digest])):
            raise ValueError('monitoring artifact identity or digest is invalid')
    if versions['calibration_id'] is not None and versions['model_id'] is None:
        raise ValueError('calibration requires a parent detector')


def _validate_rows(rows: Sequence[Mapping[str, object]], versions: Mapping[str, object],
                   source_count: int, rejected_count: int) -> None:
    _validate_versions(versions)
    if any(type(count) is not int or count < 0 for count in (source_count, rejected_count)):
        raise ValueError('monitoring source counts must be nonnegative integers')
    if source_count < len(rows) + rejected_count:
        raise ValueError('monitoring counts do not reconcile')
    expected = set(FEATURE_ORDER)
    if versions['model_id'] is not None:
        expected.add('raw_score')
    if versions['calibration_id'] is not None:
        expected.add('calibrated_score')
    for row in rows:
        if not isinstance(row, Mapping) or set(row) != expected:
            raise ValueError('monitoring feature fields are incomplete or unknown')
        for name, value in row.items():
            if value is None:
                continue
            if name in CATEGORICAL:
                if (not isinstance(value, str) or not value or len(value) > 64 or value != value.strip()
                        or value == UNKNOWN or any(ord(char) < 32 or ord(char) == 127 for char in value)):
                    raise ValueError('monitoring category is invalid')
            else:
                number = _number(value)
                if name in NUMERIC and '_sum_' not in name and name != 'current_amount_paid_log1p':
                    if type(value) is not int:
                        raise ValueError('monitoring feature count must be an integer')
                if '_sum_' in name and (not isinstance(value, str) or not re.fullmatch(r'[0-9]+(?:\.[0-9]+)?', value)):
                    raise ValueError('monitoring monetary sum must retain decimal text')
                if name == 'current_amount_paid_log1p' and type(value) not in (int, float):
                    raise ValueError('monitoring current log amount must be numeric')
                if name in {'raw_score', 'calibrated_score'} and number > 1:
                    raise ValueError('monitoring score exceeds one')


def _summarize(rows: Sequence[Mapping[str, object]], definitions: Mapping[str, object],
               source_count: int, rejected_count: int) -> tuple[dict[str, object], dict[str, float]]:
    fields, rates = {}, {}
    for name, bins in definitions.items():
        values = [row[name] for row in rows]
        fields[name] = {'bins': bins, 'counts': histogram(values, bins)}
        rates[f'{name}.missing'] = sum(value is None for value in values) / len(rows) if rows else 0.0
        if name in CATEGORICAL:
            categories = bins['categories']
            rates[f'{name}.unknown'] = sum(value is not None and value not in categories for value in values) / len(rows) if rows else 0.0
    rates['rejection'] = rejected_count / source_count if source_count else 0.0
    return fields, rates


def build_reference_profile(rows: Sequence[Mapping[str, object]], *, versions: Mapping[str, object],
                            vocabularies: Mapping[str, Sequence[str]], source_digest: str,
                            source_count: int, rejected_count: int) -> dict[str, object]:
    _validate_rows(rows, versions, source_count, rejected_count)
    if not isinstance(source_digest, str) or not re.fullmatch(r'[0-9a-f]{64}', source_digest):
        raise ValueError('source digest must be lowercase SHA-256')
    if not isinstance(vocabularies, Mapping) or set(vocabularies) != set(CATEGORICAL):
        raise ValueError('both explicit frozen category vocabularies are required')
    definitions = {name: numeric_bins([row[name] for row in rows]) for name in NUMERIC}
    for name in CATEGORICAL:
        categories = vocabularies[name]
        if (not isinstance(categories, (list, tuple)) or not categories
                or any(not isinstance(value, str) or not value or len(value) > 64 or value == UNKNOWN
                       or value != value.strip() or any(ord(char) < 32 or ord(char) == 127 for char in value)
                       for value in categories) or len(set(categories)) != len(categories)):
            raise ValueError('frozen vocabulary is invalid or contains the reserved unknown token')
        definitions[name] = {'kind': 'categorical', 'categories': [*categories, UNKNOWN]}
    if versions['model_id'] is not None:
        definitions['raw_score'] = {'kind': 'score', 'edges': ['0', *[f'0.{i}' for i in range(1, 10)], '1']}
    if versions['calibration_id'] is not None:
        definitions['calibrated_score'] = definitions['raw_score']
    fields, rates = _summarize(rows, definitions, source_count, rejected_count)
    profile = {'schema': 'csv-monitoring-reference-v1', 'policy_version': POLICY_VERSION, 'policy_digest': POLICY_DIGEST,
               'versions': dict(versions), 'source_digest': source_digest, 'eligible_count': len(rows),
               'source_count': source_count, 'rejected_count': rejected_count, 'fields': fields, 'rates': rates}
    return {**profile, 'profile_digest': document_digest(profile)}


def compare_reference(reference: Mapping[str, object] | None, rows: Sequence[Mapping[str, object]], *,
                      versions: Mapping[str, object], source_digest: str,
                      source_count: int, rejected_count: int) -> dict[str, object]:
    _validate_rows(rows, versions, source_count, rejected_count)
    if not isinstance(source_digest, str) or not re.fullmatch(r'[0-9a-f]{64}', source_digest):
        raise ValueError('target digest must be lowercase SHA-256')
    base = {'schema': 'csv-monitoring-report-v1', 'policy_version': POLICY_VERSION, 'policy_digest': POLICY_DIGEST,
            'reference_digest': None if reference is None else reference['profile_digest'],
            'target_digest': source_digest, 'versions': dict(versions),
            'target_source_count': source_count, 'target_rejected_count': rejected_count,
            'reference_count': None if reference is None else reference['eligible_count'], 'target_count': len(rows),
            'performance': {'status': 'performance_unavailable', 'reason': 'approved_labels_unavailable', 'metrics': None},
            'automatic_action': None, 'predictive_degradation': None,
            'limitations': 'Population drift is a heuristic, not a significance test or predictive degradation. Currency-scoped sums remain influenced by population currency mix.'}
    reason = None
    if reference is None:
        reason = 'reference_missing'
    else:
        document = {key: value for key, value in reference.items() if key != 'profile_digest'}
        if document_digest(document) != reference['profile_digest']:
            raise ValueError('reference profile digest mismatch')
        compared_versions = VERSION_KEYS if reference['versions']['model_id'] is not None else {
            'schema_version', 'cleaning_version', 'feature_version'}
        if reference['policy_version'] != POLICY_VERSION or reference['policy_digest'] != POLICY_DIGEST or any(
            reference['versions'][key] != versions[key] for key in compared_versions
        ):
            reason = 'version_mismatch'
        elif reference['eligible_count'] < 1000 or len(rows) < 1000:
            reason = 'insufficient_sample'
    if reason:
        result = {**base, 'status': 'unavailable', 'reason': reason, 'fields': None, 'rates': None, 'warning': None}
    else:
        definitions = {name: value['bins'] for name, value in reference['fields'].items()}
        target, target_rates = _summarize(rows, definitions, source_count, rejected_count)
        fields = {}
        for name, original in reference['fields'].items():
            left, right = original['counts'], target[name]['counts']
            distance = jensen_shannon_distance(left, right) if sum(left) and sum(right) else None
            fields[name] = {'bins': original['bins'], 'reference_counts': left, 'target_counts': right,
                            'distance': distance, 'reason': None if distance is not None else 'no_observed_values',
                            'warning': None if distance is None else distance_warning(distance)}
        rates = {name: {'reference': rate, 'target': target_rates[name], 'delta': target_rates[name] - rate,
                        'warning': rate_warning(rate, target_rates[name])} for name, rate in reference['rates'].items()}
        result = {**base, 'status': 'complete', 'reason': None, 'fields': fields, 'rates': rates,
                  'warning': any(field['warning'] is True for field in fields.values()) or any(rate['warning'] for rate in rates.values())}
    return {**result, 'semantic_digest': document_digest(result)}
