"""Invented metadata only: independent coverage oracles, no model evaluation."""
import json

import pytest

from fraudlens.coverage.models import combine, instant
from fraudlens.coverage.service import CoverageService


def fixture():
    start, end = instant('2026-01-01T00:00:00Z'), instant('2026-02-01T00:00:00Z')
    expected = {'id': 'period', 'entity': 'Demo', 'label': 'January', 'frequency': 'monthly',
                'period_start': start, 'period_end': end, 'created_at': start,
                'required_sources': json.dumps([{'source': 'tx', 'category': 'csv'}]),
                'operations': '["prediction"]'}
    documents = {'csv:old': {'document_id': 'csv:old', 'category': 'csv', 'status': 'complete',
                 'dataset_id': 'dataset-old', 'uploaded_at': '2026-02-02T00:00:00Z'}}
    links = {'csv:old': [{'entity': 'Demo', 'source': 'tx', 'period_start': start,
                         'period_end': end, 'linked_at': instant('2026-02-03T00:00:00Z')}]}
    prediction = {'id': 'prediction-old', 'status': 'succeeded', 'dataset_id': 'dataset-old',
                  'coverage_start_utc': '2025-12-01T00:00:00Z', 'coverage_end_utc': '2026-02-01T00:00:00Z',
                  'prediction_count': 10, 'source_count': 10, 'scoreable_count': 10,
                  'warmup_count': 0, 'rejected_count': 0, 'duplicate_count': 0,
                  'continuous': 1, 'preparation_status': 'complete', 'updated_at_utc': '2026-02-04T00:00:00Z',
                  'period_id': 'period', 'period_feature_count': 10, 'period_scoreable_count': 10,
                  'period_prediction_count': 10, 'period_warmup_count': 0}
    return expected, documents, links, [prediction]


def calculate(values):
    return CoverageService(None)._period(*values)


def test_full_current_execution_is_complete_and_keeps_link_time_separate():
    values = fixture()
    values[2]['csv:old'][0]['linked_at'] = instant('2026-02-10T00:00:00Z')
    result = calculate(values)
    assert result['overall'] == result['screening'] == 'complete'
    assert result['rag'] == 'not_applicable' and result['missing_requirements'] == []


def test_new_version_keeps_execution_history_and_marks_screening_stale():
    expected, docs, links, runs = fixture()
    docs['csv:new'] = {**docs['csv:old'], 'document_id': 'csv:new', 'dataset_id': 'dataset-new',
                       'uploaded_at': '2026-02-05T00:00:00Z'}
    links['csv:new'] = [{**links['csv:old'][0], 'linked_at': instant('2026-02-06T00:00:00Z')}]
    result = calculate((expected, docs, links, runs))
    assert result['screening'] == 'partial'
    assert 'stale_screening' in result['reasons']
    assert result['executions'][0]['id'] == 'prediction-old'


def test_only_rows_inside_expected_period_determine_period_execution():
    values = fixture()
    values[3][0].update(source_count=11, scoreable_count=10, warmup_count=1)
    # Warm-up row predates January and is excluded from all period counts.
    assert calculate(values)['screening'] == 'complete'


def test_identical_reupload_does_not_invalidate_unchanged_input_version():
    expected, docs, links, runs = fixture()
    docs['csv:old']['version'] = 'same-content-digest'
    docs['csv:duplicate'] = {**docs['csv:old'], 'document_id': 'csv:duplicate',
                             'dataset_id': 'dataset-duplicate', 'uploaded_at': '2026-02-10T00:00:00Z'}
    links['csv:duplicate'] = [{**links['csv:old'][0], 'linked_at': instant('2026-02-11T00:00:00Z')}]
    assert calculate((expected, docs, links, runs))['screening'] == 'complete'
    docs['csv:duplicate']['status'] = 'pending'
    assert calculate((expected, docs, links, runs))['overall'] == 'complete'


@pytest.mark.parametrize('update', [{'period_warmup_count': 1}, {'period_prediction_count': 9},
                                    {'rejected_count': 1}, {'continuous': 0}])
def test_unscored_rows_and_incomplete_history_prevent_full_coverage(update):
    values = fixture()
    values[3][0].update(update)
    assert calculate(values)['screening'] != 'complete'


def test_partial_interval_cannot_satisfy_whole_period():
    values = fixture()
    values[2]['csv:old'][0]['period_start'] = instant('2026-01-02T00:00:00Z')
    assert calculate(values)['overall'] == 'missing'


def test_unknown_rag_source_cannot_be_called_missing():
    values = fixture()
    values[0]['required_sources'] = '[{"source":"procedures","category":"rag"}]'
    values[0]['operations'] = '[]'
    result = calculate(values)
    assert result['overall'] == 'unknown' and result['missing_requirements'] == []
    assert result['unknown_requirements'] == ['rag:procedures']


@pytest.mark.parametrize(('states', 'expected'), [([], 'not_applicable'), (['complete'], 'complete'),
    (['complete', 'missing'], 'partial'), (['missing'], 'missing'), (['pending'], 'pending'),
    (['failed', 'complete'], 'failed'), (['unknown', 'complete'], 'unknown')])
def test_all_seven_coverage_states(states, expected):
    assert combine(states) == expected
