import csv
import hashlib
import io
from decimal import Decimal

import pytest

from fraudlens.csv_pipeline.blobs import BlobStore
from fraudlens.csv_pipeline.ingestion import (
    SCHEMA_HEADER,
    FileFailure,
    ingest_and_publish,
    parse_csv,
)
from fraudlens.csv_pipeline.quality import assess_records
from fraudlens.csv_pipeline.repository import CsvPipelineRepository

HEADER = ','.join(SCHEMA_HEADER)
VALID = 'e-1,2026-01-01T00:00:00Z,bank-a,acct-a,bank-b,acct-b,12.340,EUR,12.34,EUR,SEPA'


def csv_bytes(*rows: str) -> bytes:
    return (HEADER + '\n' + '\n'.join(rows) + '\n').encode()


def test_valid_rows_and_decimal_are_exact():
    parsed = parse_csv(csv_bytes(VALID))
    report = assess_records(parsed.records, parsed.source_sha256)
    assert report.counts.source_count == report.counts.accepted_count == 1
    assert report.accepted[0].amount_received == Decimal('12.340')


def test_empty_and_header_only_are_empty_reports():
    assert assess_records(parse_csv(HEADER.encode()).records).empty
    with pytest.raises(FileFailure, match='EMPTY_FILE'):
        parse_csv(b'')


def test_exact_headers_and_forbidden_labels():
    for source, reason in [(HEADER.replace('event_id,', ''), 'INVALID_HEADER'),
                           (HEADER + ',extra', 'INVALID_HEADER'),
                           (HEADER.replace('event_id,', 'event_id,event_id,'), 'INVALID_HEADER'),
                           (HEADER + ',label', 'FORBIDDEN_COLUMN')]:
        with pytest.raises(FileFailure, match=reason):
            parse_csv(source.encode())


def test_column_count_blank_logical_record_and_ordinals():
    report = assess_records(parse_csv(csv_bytes('', VALID)).records)
    assert [(r.record_number, r.primary_reason) for r in report.rows] == [(1, 'COLUMN_COUNT'), (2, None)]


def test_quoted_commas_quotes_newlines_and_logical_ordinals():
    values = VALID.split(',')
    values[SCHEMA_HEADER.index('sender_account')] = 'acct,"quoted"\nline'
    stream = io.StringIO(newline='')
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(SCHEMA_HEADER)
    writer.writerow(values)
    parsed = parse_csv(stream.getvalue().encode())
    report = assess_records(parsed.records, parsed.source_sha256)
    assert len(parsed.records[0]) == 11
    assert report.rows[0].primary_reason == 'INVALID_SENDER_ACCOUNT'


def test_supported_scalar_boundaries_and_timestamp_normalization():
    values = VALID.split(',')
    values[SCHEMA_HEADER.index('event_id')] = 'e' * 64
    values[SCHEMA_HEADER.index('sender_bank')] = 'b' * 128
    values[SCHEMA_HEADER.index('sender_account')] = 'a' * 128
    values[SCHEMA_HEADER.index('receiver_bank')] = 'b' * 128
    values[SCHEMA_HEADER.index('receiver_account')] = 'a' * 128
    values[SCHEMA_HEADER.index('receiving_currency')] = 'C' * 64
    values[SCHEMA_HEADER.index('payment_currency')] = 'C' * 64
    values[SCHEMA_HEADER.index('payment_format')] = 'F' * 64
    values[SCHEMA_HEADER.index('amount_received')] = '9999999999999.999999'
    values[SCHEMA_HEADER.index('amount_paid')] = '0'
    values[SCHEMA_HEADER.index('timestamp')] = '2026-01-01T01:00:00+01:00'
    report = assess_records(parse_csv(csv_bytes(','.join(values))).records)
    assert report.rows[0].outcome == 'accepted'
    assert report.accepted[0].timestamp_utc == '2026-01-01T00:00:00.000000Z'
    assert report.accepted[0].amount_received == Decimal('9999999999999.999999')


@pytest.mark.parametrize(('field', 'value', 'reason'), [
    ('event_id', '\u00e9', 'INVALID_EVENT_ID'), ('event_id', 'x' * 65, 'INVALID_EVENT_ID'),
    ('sender_bank', ' bank ', 'INVALID_SENDER_BANK'), ('sender_bank', 'a\x01b', 'INVALID_SENDER_BANK'),
    ('sender_account', '', 'INVALID_SENDER_ACCOUNT'), ('sender_account', 'x' * 129, 'INVALID_SENDER_ACCOUNT'),
    ('receiver_bank', '', 'INVALID_RECEIVER_BANK'), ('receiver_account', 'x\tb', 'INVALID_RECEIVER_ACCOUNT'),
    ('receiving_currency', '', 'INVALID_RECEIVING_CURRENCY'), ('payment_format', '__UNKNOWN__', 'RESERVED_CATEGORY'),
    ('amount_received', '-1', 'INVALID_AMOUNT_RECEIVED'), ('amount_received', '+1', 'INVALID_AMOUNT_RECEIVED'),
    ('amount_received', '1e2', 'INVALID_AMOUNT_RECEIVED'), ('amount_received', '1.1234567', 'INVALID_AMOUNT_RECEIVED'),
    ('amount_received', '12345678901234', 'INVALID_AMOUNT_RECEIVED'),
])
def test_scalar_rejection(field, value, reason):
    columns = list(VALID.split(','))
    columns[SCHEMA_HEADER.index(field)] = value
    report = assess_records(parse_csv(csv_bytes(','.join(columns))).records)
    assert report.rows[0].primary_reason == reason


def test_reason_order_and_invalid_records_do_not_reserve_event_id():
    invalid = VALID.replace('acct-a', '').replace(',SEPA', ',__UNKNOWN__')
    valid = VALID.replace('acct-a', 'acct-bad')
    report = assess_records(parse_csv(csv_bytes(invalid, valid, valid)).records)
    assert [r.primary_reason for r in report.rows] == ['INVALID_SENDER_ACCOUNT', None, 'DUPLICATE_IDENTICAL']
    assert report.counts.source_count == report.counts.accepted_count + report.counts.rejected_count + report.counts.duplicate_count


def test_duplicate_conflict_and_repeat_determinism():
    source = csv_bytes(VALID, VALID, VALID.replace('12.340', '13.340'))
    first = assess_records(parse_csv(source).records)
    second = assess_records(parse_csv(source).records)
    assert [r.primary_reason for r in first.rows] == [None, 'DUPLICATE_IDENTICAL', 'EVENT_ID_CONFLICT']
    assert first == second


def test_structural_errors_and_limits():
    with pytest.raises(FileFailure, match='UNSUPPORTED_MEDIA_TYPE'):
        parse_csv(HEADER.encode(), media_type='application/json')
    with pytest.raises(FileFailure, match='INVALID_ENCODING'):
        parse_csv(b'\xff')
    bom = parse_csv(('\ufeff' + HEADER + '\n').encode())
    assert bom.source_sha256 == hashlib.sha256(('\ufeff' + HEADER + '\n').encode()).hexdigest()
    with pytest.raises(FileFailure, match='FILE_TOO_LARGE'):
        parse_csv(b'x' * 10_485_761)
    with pytest.raises(FileFailure, match='FIELD_LIMIT'):
        parse_csv(csv_bytes('x' * 65_537))
    assert len(parse_csv((HEADER + '\n' + 'x' * 65_536 + '\n').encode()).records) == 1
    with pytest.raises(FileFailure, match='ROW_LIMIT'):
        parse_csv((HEADER + '\n' + ('\n' * 100_001)).encode())
    with pytest.raises(FileFailure, match='MALFORMED_CSV'):
        parse_csv((HEADER + '\n"unclosed').encode())
    with pytest.raises(FileFailure, match='MALFORMED_CSV'):
        parse_csv((HEADER + '\n' + VALID.replace('acct-a', 'acct"bad') + '\n').encode())
    with pytest.raises(FileFailure, match='MALFORMED_CSV'):
        parse_csv((HEADER + '\r' + VALID).encode())


def test_malformed_column_count_and_invalid_timestamp_are_distinct():
    invalid_timestamp = VALID.replace('2026-01-01T00:00:00Z', '2026-01-01T00:00:00')
    report = assess_records(parse_csv(csv_bytes('too,few', invalid_timestamp)).records)
    assert [row.primary_reason for row in report.rows] == ['COLUMN_COUNT', 'INVALID_TIMESTAMP']


def test_source_and_canonical_hashes_are_stable():
    parsed = parse_csv(csv_bytes(VALID))
    report = assess_records(parsed.records, parsed.source_sha256)
    assert parsed.source_sha256 == report.source_sha256
    assert len(report.accepted[0].canonical_sha256) == 64


def test_file_failure_marks_job_failed_without_partial_publication(tmp_path):
    root = tmp_path / 'pipeline'
    repo = CsvPipelineRepository(root / 'pipeline.sqlite', BlobStore(root / 'blobs'))
    repo.initialize()
    source = b'wrong,header\nsecret-cell'
    job = repo.submit_upload(source, idempotency_key='file-failure')
    lease = repo.claim_next()
    with pytest.raises(FileFailure, match='INVALID_HEADER'):
        ingest_and_publish(repo, lease, source, config_digest='a' * 64)
    failed = repo.get_job(job.id)
    assert failed is not None and failed.status.value == 'failed'
    with repo.connection() as connection:
        assert connection.execute('SELECT count(*) FROM datasets').fetchone()[0] == 0
        assert connection.execute('SELECT count(*) FROM row_outcomes').fetchone()[0] == 0


def test_quality_publication_is_one_atomic_complete_stage(tmp_path):
    root = tmp_path / 'pipeline'
    repo = CsvPipelineRepository(root / 'pipeline.sqlite', BlobStore(root / 'blobs'))
    repo.initialize()
    source = csv_bytes(VALID)
    job = repo.submit_upload(source, idempotency_key='quality-publication')
    lease = repo.claim_next()
    dataset_id, report = ingest_and_publish(repo, lease, source, config_digest='b' * 64)
    stored = repo.get_dataset(dataset_id)
    assert stored is not None and stored['accepted_count'] == 1
    assert repo.get_job(job.id).status.value == 'succeeded'
    assert repo.list_row_outcomes(dataset_id).total == report.counts.source_count == 1


