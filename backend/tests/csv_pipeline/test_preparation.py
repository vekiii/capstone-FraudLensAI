"""Independent golden checks for the CSV temporal preparation boundary."""

import math
from datetime import datetime, timezone

import pytest

from fraudlens.csv_pipeline.preparation import prepare
from fraudlens.csv_pipeline.quality import assess_records


def _row(event_id, timestamp, *, sender_bank='BANK-A', sender_account='S-1',
         receiver_bank='BANK-B', receiver_account='R-1', amount_paid='2',
         payment_currency='USD', amount_received='3', receiving_currency='USD',
         payment_format='TRANSFER'):
    return [event_id, timestamp, sender_bank, sender_account, receiver_bank,
            receiver_account, amount_received, receiving_currency, amount_paid,
            payment_currency, payment_format]


def _report(rows):
    return assess_records(rows)


def _coverage(start, end, *, continuous=True):
    return dict(coverage_start_utc=start, coverage_end_utc=end,
                continuous=continuous, synthetic=True)


def _at(hour, minute=0, second=0):
    return f'2024-01-01T{hour:02d}:{minute:02d}:{second:02d}Z'


def test_clean_fixture_uses_inclusive_coverage_and_warmup_boundary():
    report = _report([
        _row('late', '2024-01-02T00:00:00Z'),
        _row('first', '2024-01-01T00:00:00Z'),
    ])
    prepared = prepare(report, **_coverage('2023-12-31T00:00:00+00:00',
                                             '2024-01-02T00:00:00Z'))

    assert prepared.coverage_start_utc == datetime(2023, 12, 31, tzinfo=timezone.utc)
    assert prepared.coverage_end_utc == datetime(2024, 1, 2, tzinfo=timezone.utc)
    assert [row.event_id for row in prepared.features] == ['first', 'late']
    assert [row.is_scoreable for row in prepared.features] == [False, True]
    assert prepared.first_scoreable_at_utc == datetime(2024, 1, 2, tzinfo=timezone.utc)


@pytest.mark.parametrize('start,end', [
    ('2024-01-01T00:00:01Z', '2024-01-02T00:00:00Z'),
    ('2024-01-01T00:00:00Z', '2024-01-01T23:59:59Z'),
])
def test_coverage_must_include_every_accepted_instant(start, end):
    report = _report([_row('first', '2024-01-01T00:00:00Z'),
                      _row('last', '2024-01-02T00:00:00Z')])

    with pytest.raises(ValueError, match='coverage'):
        prepare(report, **_coverage(start, end))


def test_equal_time_events_are_excluded_and_exact_24h_lower_edge_is_included():
    report = _report([
        _row('edge', '2024-01-01T00:00:00Z'),
        _row('peer-a', '2024-01-02T00:00:00Z'),
        _row('peer-b', '2024-01-02T00:00:00Z', receiver_account='R-2'),
    ])
    prepared = prepare(report, **_coverage('2024-01-01T00:00:00Z',
                                             '2024-01-02T00:00:00Z'))
    by_id = {row.event_id: row for row in prepared.features}

    assert by_id['peer-a'].features['sender_out_count_24h'] == 1
    assert by_id['peer-a'].features['sender_paid_sum_same_currency_24h'] == '2'
    assert by_id['peer-a'].features['receiver_in_count_24h'] == 1
    assert by_id['peer-b'].features['sender_out_count_24h'] == 1


def test_history_is_isolated_by_bank_and_currency():
    report = _report([
        _row('prior', '2024-01-01T00:00:00Z', amount_paid='10',
             payment_currency='EUR', sender_bank='BANK-A'),
        _row('target', '2024-01-02T00:00:00Z', amount_paid='4',
             payment_currency='USD', sender_bank='BANK-A'),
        _row('other-bank', '2024-01-02T00:00:00Z', amount_paid='4',
             payment_currency='USD', sender_bank='BANK-B'),
    ])
    prepared = prepare(report, **_coverage('2024-01-01T00:00:00Z',
                                             '2024-01-02T00:00:00Z'))
    target = next(row for row in prepared.features if row.event_id == 'target')

    assert target.features['sender_out_count_24h'] == 1
    assert target.features['sender_paid_count_same_currency_24h'] == 0
    assert target.features['sender_paid_sum_same_currency_24h'] == '0'
    other_bank = next(row for row in prepared.features if row.event_id == 'other-bank')
    assert other_bank.features['sender_out_count_24h'] == 0


def test_unsorted_input_is_stably_sorted_and_future_rows_never_leak_backwards():
    report = _report([
        _row('future', '2024-01-01T00:03:00Z', amount_paid='999'),
        _row('early', '2024-01-01T00:01:00Z', amount_paid='1'),
        _row('middle', '2024-01-01T00:02:00Z', amount_paid='2'),
    ])
    prepared = prepare(report, **_coverage('2024-01-01T00:00:00Z',
                                             '2024-01-01T00:03:00Z'))
    ordered = list(prepared.features)

    assert [row.event_id for row in ordered] == ['early', 'middle', 'future']
    assert ordered[0].features['sender_out_count_24h'] == 0
    assert ordered[1].features['sender_paid_sum_same_currency_24h'] == '1'
    assert ordered[1].features['current_amount_paid_log1p'] == pytest.approx(math.log1p(2))


def test_rejection_history_is_preserved_and_disables_scoring():
    report = _report([
        _row('good-1', '2024-01-01T00:00:00Z'),
        _row('bad', '2024-01-01T01:00:00Z', amount_paid='NaN'),
        _row('good-2', '2024-01-02T00:00:00Z'),
    ])
    prepared = prepare(report, **_coverage('2024-01-01T00:00:00Z',
                                             '2024-01-02T00:00:00Z'))

    assert prepared.rejected_count == 1
    assert prepared.quality_rows[1].primary_reason == 'INVALID_AMOUNT_PAID'
    assert prepared.scoring_eligible is False
    assert all(not row.is_scoreable for row in prepared.features)


def test_noncontinuous_or_empty_coverage_is_inspectable_but_never_scoreable():
    report = _report([_row('first', '2024-01-01T00:00:00Z'),
                      _row('last', '2024-01-02T00:00:00Z')])
    gap = prepare(report, **_coverage('2024-01-01T00:00:00Z',
                                        '2024-01-02T00:00:00Z', continuous=False))
    empty = prepare(_report([]), **_coverage('2024-01-01T00:00:00Z',
                                               '2024-01-02T00:00:00Z'))

    assert gap.continuous is False and not gap.scoring_eligible
    assert empty.features == () and empty.accepted_count == 0
    assert not empty.scoring_eligible


def test_feature_contract_is_exact_ordered_and_label_free():
    report = _report([_row('a', '2024-01-01T00:00:00Z', amount_paid='0')])
    prepared = prepare(report, **_coverage('2024-01-01T00:00:00Z',
                                             '2024-01-02T00:00:00Z'))
    feature = prepared.features[0]

    assert tuple(feature.features) == (
        'sender_out_count_24h', 'sender_distinct_receivers_24h',
        'sender_paid_count_same_currency_24h', 'sender_paid_sum_same_currency_24h',
        'receiver_in_count_24h', 'receiver_distinct_senders_24h',
        'receiver_received_count_same_currency_24h',
        'receiver_received_sum_same_currency_24h', 'current_amount_paid_log1p',
        'current_payment_currency', 'current_payment_format',
    )
    assert all(isinstance(feature.features[name], int) and feature.features[name] >= 0
               for name in ('sender_out_count_24h', 'sender_distinct_receivers_24h',
                            'sender_paid_count_same_currency_24h', 'receiver_in_count_24h',
                            'receiver_distinct_senders_24h', 'receiver_received_count_same_currency_24h'))
    assert feature.features['sender_paid_sum_same_currency_24h'] == '0'
    assert feature.features['receiver_received_sum_same_currency_24h'] == '0'
    assert feature.features['current_amount_paid_log1p'] == 0.0
    assert feature.features['current_payment_currency']
    assert feature.features['current_payment_format']
    assert 'label' not in feature.features and 'target' not in feature.features
