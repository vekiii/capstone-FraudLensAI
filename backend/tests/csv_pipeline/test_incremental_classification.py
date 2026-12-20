from __future__ import annotations

from fraudlens.csv_pipeline.incremental import classify_quality_row
from fraudlens.csv_pipeline.ingestion import parse_csv
from fraudlens.csv_pipeline.quality import assess_records

HEADER = (
    'event_id,timestamp,sender_bank,sender_account,receiver_bank,receiver_account,'
    'amount_received,receiving_currency,amount_paid,payment_currency,payment_format\n'
)


def _csv(event_id: str, amount: str = '10.00') -> bytes:
    return (HEADER + f'{event_id},2026-01-02T00:00:00Z,b1,a1,b2,a2,{amount},USD,{amount},USD,wire\n').encode()


def _accepted(source: bytes):
    report = assess_records(parse_csv(source).records, parse_csv(source).source_sha256)
    assert len(report.accepted) == 1
    return report.rows[0], report.accepted[0]


def test_classifier_distinguishes_new_equal_conflict_and_distinct_event_ids() -> None:
    row, record = _accepted(_csv('event-a'))
    new = classify_quality_row(row, record, None)
    same = classify_quality_row(row, record, record.canonical_sha256)
    changed_row, changed = _accepted(_csv('event-a', '11.00'))
    conflict = classify_quality_row(changed_row, changed, record.canonical_sha256)
    other_row, other_id_same_values = _accepted(_csv('event-b'))
    other = classify_quality_row(other_row, other_id_same_values, None)

    assert new.disposition == 'new' and new.insert_registry
    assert same.disposition == 'duplicate_prior' and not same.insert_registry
    assert conflict.disposition == 'conflict_prior' and not conflict.insert_registry
    assert other.disposition == 'new' and other.insert_registry
    assert record.canonical_sha256 != other_id_same_values.canonical_sha256


def test_classifier_uses_approved_feature008_decimal_scale_semantics() -> None:
    row_one, record_one = _accepted(_csv('scaled-event', '10.0'))
    row_two, record_two = _accepted(_csv('scaled-event', '10.00'))

    assert row_one.outcome == row_two.outcome == 'accepted'
    assert record_one.canonical_payload()['amount_paid'] == '10.0'
    assert record_two.canonical_payload()['amount_paid'] == '10.00'
    assert classify_quality_row(row_two, record_two, record_one.canonical_sha256).disposition == 'conflict_prior'


def test_classifier_keeps_file_rejection_and_within_file_duplicate_separate() -> None:
    invalid_source = (HEADER + ',2026-01-02T00:00:00Z,b1,a1,b2,a2,10.00,USD,10.00,USD,wire\n').encode()
    invalid_report = assess_records(parse_csv(invalid_source).records)
    assert invalid_report.rows[0].outcome == 'rejected'
    rejected = classify_quality_row(invalid_report.rows[0], None, None)

    repeated_source = (_csv('within-file') + b'within-file,2026-01-02T00:00:00Z,b1,a1,b2,a2,10.00,USD,10.00,USD,wire\n')
    repeated_report = assess_records(parse_csv(repeated_source).records)
    assert [row.outcome for row in repeated_report.rows] == ['accepted', 'duplicate']
    duplicate = classify_quality_row(repeated_report.rows[1], None, None)

    assert rejected.disposition == 'quality_rejected'
    assert rejected.event_id is None
    assert duplicate.disposition == 'duplicate_within_file'
    assert duplicate.event_id == 'within-file'
