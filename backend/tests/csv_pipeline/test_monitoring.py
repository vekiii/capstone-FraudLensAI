"""T045 independent drift and immutable-storage acceptance tests; invented data only."""
from __future__ import annotations

import importlib
import json
import math
import sqlite3
from copy import deepcopy
from uuid import uuid4

import pytest

from fraudlens.csv_pipeline.blobs import BlobStore
from fraudlens.csv_pipeline.repository import CsvPipelineRepository, RepositoryError
from fraudlens.data.features import FEATURE_ORDER, FEATURE_VERSION

NUMERIC = tuple(name for name in FEATURE_ORDER if not name.startswith('current_payment_'))
VOCABULARIES = {'current_payment_currency': ['USD', 'EUR'], 'current_payment_format': ['Wire', 'ACH']}
VERSIONS = {
    'schema_version': 'csv-transactions-v1', 'cleaning_version': 'clean-v1',
    'feature_version': FEATURE_VERSION, 'model_id': None, 'model_sha256': None,
    'calibration_id': None, 'calibration_sha256': None,
}


def api():
    try:
        return importlib.import_module('fraudlens.csv_pipeline.monitoring')
    except ModuleNotFoundError as exc:
        if exc.name != 'fraudlens.csv_pipeline.monitoring':
            raise
        pytest.fail('missing T046 functionality: monitoring module')


def rows(count=1000, value=2):
    return [{**{name: str(value) if '_sum_' in name else value for name in NUMERIC},
             'current_payment_currency': 'USD', 'current_payment_format': 'Wire'} for _ in range(count)]


def reference(values=None, versions=None):
    return api().build_reference_profile(
        rows() if values is None else values, versions=versions or VERSIONS,
        vocabularies=VOCABULARIES, source_digest='a' * 64,
        source_count=1000 if values is None else len(values), rejected_count=0,
    )


def compare(ref, values=None, versions=None, **kwargs):
    values = rows() if values is None else values
    return api().compare_reference(
        ref, values, versions=versions or VERSIONS, source_digest='b' * 64,
        source_count=len(values), rejected_count=0, **kwargs,
    )


def test_linear_deciles_are_exact_deduplicated_and_json_finite():
    bins = api().numeric_bins(list(range(10)))
    assert bins == {'kind': 'numeric', 'edges': [
        '-infinity', '0.9', '1.8', '2.7', '3.6', '4.5', '5.4', '6.3', '7.2', '8.1', '+infinity']}
    assert api().histogram([0, 0.9, 9, 999], bins) == [1, 1, 0, 0, 0, 0, 0, 0, 0, 2]
    tied = api().numeric_bins([0] * 950 + [10] * 50)
    assert tied['edges'] == ['-infinity', '0', '+infinity']
    assert 'Infinity' not in json.dumps(bins, allow_nan=False)


def test_constant_reference_uses_less_equal_greater_bins_without_losing_decimal_precision():
    bins = api().numeric_bins(['9999999999999999999.000001'] * 1000)
    assert bins == {'kind': 'constant', 'value': '9999999999999999999.000001'}
    assert api().histogram(['9999999999999999999', '9999999999999999999.000001',
                            '9999999999999999999.000002'], bins) == [1, 1, 1]


@pytest.mark.parametrize('left,right,expected', [([1, 0], [1, 0], 0), ([1, 0], [0, 1], 1),
    ([10, 20], [100, 200], 0), ([1, 0], [1, 1], math.sqrt(0.31127812445913283))])
def test_base_two_jensen_shannon_distance_golden_values(left, right, expected):
    result = api().jensen_shannon_distance(left, right)
    assert result == pytest.approx(expected, abs=1e-14)
    assert math.isfinite(result) and 0 <= result <= 1


@pytest.mark.parametrize('left,right', [([-1, 2], [1, 2]), ([1.5, 2], [1, 2]),
    ([True, 0], [1, 0]), ([0, 0], [1, 0]), ([1], [1, 2]), ([], []), ([float('nan')], [1])])
def test_histogram_invalid_counts_and_empty_distributions_are_rejected(left, right):
    with pytest.raises(ValueError):
        api().jensen_shannon_distance(left, right)


def test_identical_profile_is_stable_and_shift_reuses_frozen_reference_bins():
    ref = reference()
    original = deepcopy(ref)
    stable = compare(ref)
    shifted = compare(ref, rows(value=20))
    assert stable['status'] == 'complete' and stable['warning'] is False
    assert all(item['distance'] == 0 for item in stable['fields'].values())
    assert shifted['warning'] is True
    assert all(shifted['fields'][name]['distance'] == 1 for name in NUMERIC)
    assert len(NUMERIC) == 9
    assert ref == original
    assert shifted['policy_version'] == 'drift-policy-v1'
    assert shifted['performance'] == {'status': 'performance_unavailable', 'reason': 'approved_labels_unavailable', 'metrics': None}
    assert shifted['automatic_action'] is None
    assert shifted['predictive_degradation'] is None


def test_category_vocabulary_keeps_absent_reference_categories_and_unknown_bucket():
    ref = reference()
    currency = ref['fields']['current_payment_currency']
    assert currency['bins'] == {'kind': 'categorical', 'categories': ['USD', 'EUR', '__UNKNOWN__']}
    assert currency['counts'] == [1000, 0, 0]
    values = rows()
    for item in values[:100]:
        item['current_payment_currency'] = 'JPY'
    result = compare(ref, values)
    assert result['fields']['current_payment_currency']['target_counts'] == [900, 0, 100]
    assert result['rates']['current_payment_currency.unknown']['delta'] == pytest.approx(0.1)
    assert result['rates']['current_payment_currency.unknown']['warning'] is True


def test_missing_and_rejection_rates_are_separate_from_distribution_counts():
    values = rows()
    for item in values[:60]:
        item['sender_out_count_24h'] = None
    result = api().compare_reference(reference(), values, versions=VERSIONS,
        source_digest='b' * 64, source_count=1100, rejected_count=100)
    assert result['rates']['sender_out_count_24h.missing']['target'] == 0.06
    assert sum(result['fields']['sender_out_count_24h']['target_counts']) == 940
    assert result['rates']['rejection']['target'] == pytest.approx(100 / 1100)
    assert result['rates']['rejection']['warning'] is True


def test_warning_thresholds_are_strict_and_rate_decreases_do_not_warn():
    policy = api()
    assert policy.distance_warning(0.1) is False
    assert policy.distance_warning(0.1000000001) is True
    assert policy.rate_warning(0.1, 0.15) is False
    assert policy.rate_warning(0.1, 0.1500000001) is True
    assert policy.rate_warning(0.9, 0.1) is False


@pytest.mark.parametrize('reference_count,target_count', [(999, 1000), (1000, 999), (0, 1000)])
def test_each_population_requires_1000_eligible_records(reference_count, target_count):
    result = compare(reference(rows(reference_count)), rows(target_count))
    assert result['status'] == 'unavailable' and result['reason'] == 'insufficient_sample'
    assert result['fields'] is None and result['warning'] is None
    assert result['reference_count'] == reference_count and result['target_count'] == target_count


def test_no_reference_is_explicit_and_never_chooses_a_recent_batch():
    result = compare(None)
    assert result['reason'] == 'reference_missing' and result['fields'] is None


@pytest.mark.parametrize('key', ['schema_version', 'cleaning_version', 'feature_version'])
def test_data_version_mismatch_blocks_comparison(key):
    result = compare(reference(), versions={**VERSIONS, key: 'different-v2'})
    assert result['reason'] == 'version_mismatch' and result['fields'] is None


def test_score_bins_and_model_calibrator_identity_are_frozen():
    version = {**VERSIONS, 'model_id': 'invented-model', 'model_sha256': '1' * 64,
               'calibration_id': 'invented-calibrator', 'calibration_sha256': '2' * 64}
    values = [{**item, 'raw_score': 1.0, 'calibrated_score': 0.5} for item in rows()]
    ref = reference(values, version)
    assert ref['fields']['raw_score']['counts'] == [0] * 9 + [1000]
    assert ref['fields']['calibrated_score']['counts'] == [0] * 5 + [1000] + [0] * 4
    assert compare(ref, values, version)['warning'] is False
    for key in ['model_id', 'model_sha256', 'calibration_id', 'calibration_sha256']:
        changed = {**version, key: '3' * 64}
        assert compare(ref, values, changed)['reason'] == 'version_mismatch'


def test_data_only_baseline_ignores_uncompared_model_identity():
    version = {**VERSIONS, 'model_id': 'invented-model', 'model_sha256': '1' * 64}
    values = [{**item, 'raw_score': 0.5} for item in rows()]
    result = compare(reference(), values, version)
    assert result['status'] == 'complete' and result['warning'] is False
    assert 'raw_score' not in result['fields']


def test_all_missing_field_has_null_distance_with_reason_not_false_zero():
    values = rows()
    for item in values:
        item['receiver_in_count_24h'] = None
    result = compare(reference(), values)
    field = result['fields']['receiver_in_count_24h']
    assert field['distance'] is None and field['reason'] == 'no_observed_values'
    assert field['warning'] is None
    assert result['rates']['receiver_in_count_24h.missing']['warning'] is True


def test_tampered_profile_is_rejected_before_distribution_comparison():
    ref = reference()
    ref['fields']['sender_out_count_24h']['counts'][0] = 1
    with pytest.raises(ValueError, match='digest mismatch'):
        compare(ref)


@pytest.mark.parametrize('field', ['sender_paid_count_same_currency_24h', 'receiver_received_count_same_currency_24h'])
def test_all_history_count_features_require_nonnegative_integers(field):
    values = rows()
    values[0][field] = 0.5
    with pytest.raises(ValueError, match='integer'):
        reference(values)


@pytest.mark.parametrize('field,value', [('sender_paid_sum_same_currency_24h', 2.5),
    ('receiver_received_sum_same_currency_24h', '2e3'), ('current_amount_paid_log1p', '2.5')])
def test_feature_scalar_representation_is_preserved(field, value):
    values = rows()
    values[0][field] = value
    with pytest.raises(ValueError):
        reference(values)


def test_profile_and_report_pin_the_frozen_policy_digest():
    profile = reference()
    report = compare(profile)
    assert len(profile['policy_digest']) == 64
    assert profile['policy_digest'] == report['policy_digest']


@pytest.mark.parametrize('value', ['', None, 'C:/private/approval.txt'])
def test_storage_rejects_missing_or_path_approval_receipts(tmp_path, value):
    repo = repo_api(tmp_path)
    prep = seed_preparation(repo)
    with pytest.raises(ValueError):
        repo.register_monitoring_reference(reference_id=str(uuid4()), preparation_id=prep,
            vocabularies=VOCABULARIES, approval_ref=value)


def test_profile_digest_is_deterministic_and_changes_for_content_or_configuration():
    ref = reference()
    assert ref == reference(list(reversed(rows())))
    assert ref['profile_digest'] != reference(rows(value=3))['profile_digest']
    assert ref['profile_digest'] != reference(versions={**VERSIONS, 'cleaning_version': 'clean-v2'})['profile_digest']


@pytest.mark.parametrize('value', [float('inf'), float('nan'), True, '-1', 'not numeric'])
def test_invalid_numeric_values_are_not_silently_imputed(value):
    values = rows()
    values[0]['sender_paid_sum_same_currency_24h'] = value
    with pytest.raises(ValueError):
        reference(values)


def test_labels_and_unknown_input_fields_never_enter_profile_or_report():
    values = rows()
    values[0]['label'] = 1
    with pytest.raises(ValueError):
        reference(values)
    text = json.dumps(compare(reference()), allow_nan=False)
    assert 'event_id' not in text and 'accuracy' not in text


def seed_preparation(repo, *, count=1000, value=2, status='complete', rejected=0, cleaning='clean-v1'):
    dataset_id, prep_id = str(uuid4()), str(uuid4())
    stamp = '2024-01-03T00:00:00Z'
    blob = repo.blob_store.put(f'invented-{prep_id}'.encode())
    with repo.connection() as connection:
        connection.execute('INSERT INTO source_blobs VALUES (?,?,?,?)',
            (blob.digest, blob.size_bytes, blob.relative_path, stamp))
        connection.execute('INSERT INTO datasets VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (dataset_id, blob.digest, 'csv-transactions-v1', cleaning, '2'*64, '3'*64,
             '4'*64, count+rejected, count, rejected, 0, 0, stamp))
        connection.execute('INSERT INTO preparation_runs '
            '(id,dataset_id,coverage_start_utc,coverage_end_utc,continuous,synthetic,status,scoring_eligible,'
            'accepted_count,rejected_count,duplicate_count,feature_count,warmup_count,scoreable_count,'
            'feature_digest,config_digest,created_at_utc,updated_at_utc) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (prep_id, dataset_id, '2024-01-01T00:00:00Z', stamp, 1, 1, status,
             int(status == 'complete'), count, rejected, 0, count, 0, count, 'a'*64, '2'*64, stamp, stamp))
        connection.executemany('INSERT INTO feature_records VALUES (?,?,?,?,?,?,?,?)',
            [(prep_id, f'invented-{i}', i+1, stamp, FEATURE_VERSION, json.dumps(row), 0, 1)
             for i, row in enumerate(rows(count, value))])
    return prep_id


def repo_api(tmp_path):
    repo = CsvPipelineRepository(tmp_path / 'pipeline.sqlite', BlobStore(tmp_path / 'blobs'))
    repo.initialize()
    assert callable(getattr(repo, 'register_monitoring_reference', None)), 'missing immutable reference storage'
    return repo


def test_explicit_reference_and_report_are_immutable_and_survive_restart(tmp_path):
    repo = repo_api(tmp_path)
    prep = seed_preparation(repo)
    reference_id, report_id = str(uuid4()), str(uuid4())
    profile = repo.register_monitoring_reference(reference_id=reference_id, preparation_id=prep,
        vocabularies=VOCABULARIES, approval_ref='invented-owner-receipt')
    report = repo.create_monitoring_report(report_id=report_id, target_preparation_id=prep,
        reference_id=reference_id)
    assert profile['profile']['eligible_count'] == 1000
    assert report['report']['warning'] is False
    restarted = CsvPipelineRepository(repo.database_path, repo.blob_store)
    restarted.initialize()
    assert restarted.get_monitoring_reference(reference_id) == profile
    assert restarted.get_monitoring_report(report_id) == report
    with repo.connection() as connection:
        for table in ['monitoring_references', 'monitoring_reports']:
            with pytest.raises(sqlite3.IntegrityError, match='immutable'):
                connection.execute(f'UPDATE {table} SET created_at_utc=created_at_utc')
            with pytest.raises(sqlite3.IntegrityError, match='immutable'):
                connection.execute(f'DELETE FROM {table}')


@pytest.mark.parametrize('status,count,rejected', [('incomplete', 1000, 0), ('complete', 999, 0), ('complete', 1000, 1)])
def test_registration_requires_approved_clean_completed_sufficient_source(tmp_path, status, count, rejected):
    repo = repo_api(tmp_path)
    prep = seed_preparation(repo, status=status, count=count, rejected=rejected)
    with pytest.raises((ValueError, RepositoryError)):
        repo.register_monitoring_reference(reference_id=str(uuid4()), preparation_id=prep,
            vocabularies=VOCABULARIES, approval_ref='invented-receipt')


def test_registration_never_overwrites_or_silently_refreshes_reference(tmp_path):
    repo = repo_api(tmp_path)
    first, second = seed_preparation(repo), seed_preparation(repo, value=50)
    identifier = str(uuid4())
    baseline = repo.register_monitoring_reference(reference_id=identifier, preparation_id=first,
        vocabularies=VOCABULARIES, approval_ref='invented-receipt')
    with pytest.raises(RepositoryError):
        repo.register_monitoring_reference(reference_id=identifier, preparation_id=second,
            vocabularies=VOCABULARIES, approval_ref='invented-receipt')
    report = repo.create_monitoring_report(report_id=str(uuid4()), target_preparation_id=second,
        reference_id=identifier)
    assert report['report']['warning'] is True
    assert repo.get_monitoring_reference(identifier) == baseline
    missing = repo.create_monitoring_report(report_id=str(uuid4()), target_preparation_id=second,
        reference_id=None)
    assert missing['report']['reason'] == 'reference_missing'


def test_failed_report_commit_and_tampered_blob_never_publish_valid_results(tmp_path):
    repo = repo_api(tmp_path)
    prep = seed_preparation(repo)
    identifier = str(uuid4())
    ref = repo.register_monitoring_reference(reference_id=identifier, preparation_id=prep,
        vocabularies=VOCABULARIES, approval_ref='invented-receipt')
    with repo.connection() as connection:
        connection.execute("CREATE TRIGGER injected_monitor_failure BEFORE INSERT ON monitoring_reports "
                           "BEGIN SELECT RAISE(ABORT,'injected failure'); END")
    report_id = str(uuid4())
    with pytest.raises((sqlite3.IntegrityError, RepositoryError)):
        repo.create_monitoring_report(report_id=report_id, target_preparation_id=prep, reference_id=identifier)
    assert repo.get_monitoring_report(report_id) is None
    repo.blob_store.path_for(ref['blob_digest']).write_bytes(b'tampered')
    with pytest.raises(OSError):
        repo.get_monitoring_reference(identifier)


def test_stored_small_missing_and_version_mismatch_reports_preserve_reasons(tmp_path):
    repo = repo_api(tmp_path)
    prep = seed_preparation(repo)
    identifier = str(uuid4())
    repo.register_monitoring_reference(reference_id=identifier, preparation_id=prep,
        vocabularies=VOCABULARIES, approval_ref='invented-receipt')
    small = seed_preparation(repo, count=999)
    result = repo.create_monitoring_report(report_id=str(uuid4()), target_preparation_id=small,
        reference_id=identifier)
    assert result['report']['reason'] == 'insufficient_sample'
    assert result['report']['fields'] is None
    unknown = str(uuid4())
    result = repo.create_monitoring_report(report_id=str(uuid4()), target_preparation_id=prep,
        reference_id=unknown)
    assert result['reference_id'] is None and result['requested_reference_id'] == unknown
    assert result['report']['reason'] == 'reference_missing'
    incompatible = seed_preparation(repo, cleaning='clean-v2')
    result = repo.create_monitoring_report(report_id=str(uuid4()), target_preparation_id=incompatible,
        reference_id=identifier)
    assert result['report']['reason'] == 'version_mismatch'
    assert result['report']['warning'] is None


def test_duplicate_report_id_foreign_keys_and_blob_integrity_are_enforced(tmp_path):
    repo = repo_api(tmp_path)
    prep = seed_preparation(repo)
    identifier, report_id = str(uuid4()), str(uuid4())
    repo.register_monitoring_reference(reference_id=identifier, preparation_id=prep,
        vocabularies=VOCABULARIES, approval_ref='invented-receipt')
    receipt = repo.create_monitoring_report(report_id=report_id, target_preparation_id=prep,
        reference_id=identifier)
    with pytest.raises(RepositoryError, match='immutable'):
        repo.create_monitoring_report(report_id=report_id, target_preparation_id=prep, reference_id=None)
    with repo.connection() as connection:
        assert connection.execute('PRAGMA foreign_keys').fetchone()[0] == 1
        assert connection.execute('PRAGMA journal_mode').fetchone()[0] == 'wal'
        assert connection.execute('PRAGMA foreign_key_check').fetchall() == []
    repo.blob_store.path_for(receipt['blob_digest']).write_bytes(b'tampered-report')
    with pytest.raises(OSError):
        repo.get_monitoring_report(report_id)
