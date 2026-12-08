"""Strict label-free ingestion for the CSV pipeline v1 contract."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import threading
from dataclasses import dataclass
from uuid import UUID, uuid4

from fraudlens.csv_pipeline.contracts import (
    MAX_FIELD_BYTES,
    MAX_SOURCE_BYTES,
    MAX_SOURCE_RECORDS,
    RowOutcomeContract,
)

SCHEMA_HEADER = (
    'event_id', 'timestamp', 'sender_bank', 'sender_account', 'receiver_bank',
    'receiver_account', 'amount_received', 'receiving_currency', 'amount_paid',
    'payment_currency', 'payment_format',
)
_FORBIDDEN_COLUMNS = {'label', 'target', 'is_fraud', 'fraud', 'holdout', 'ground_truth'}
_CSV_LOCK = threading.RLock()


class FileFailure(ValueError):
    """A structural/source failure that invalidates the complete file."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


@dataclass(frozen=True)
class ParsedSource:
    source_bytes: bytes
    source_sha256: str
    records: tuple[tuple[str, ...], ...]


def parse_csv(source: bytes, *, media_type: str = 'text/csv') -> ParsedSource:
    if not isinstance(source, bytes):
        raise TypeError('source must be bytes')
    digest = hashlib.sha256(source).hexdigest()
    if media_type.split(';', 1)[0].strip().lower() != 'text/csv':
        raise FileFailure('UNSUPPORTED_MEDIA_TYPE')
    if len(source) > MAX_SOURCE_BYTES:
        raise FileFailure('FILE_TOO_LARGE')
    if not source:
        raise FileFailure('EMPTY_FILE')
    try:
        decoded = source.decode('utf-8-sig', errors='strict')
    except UnicodeDecodeError as exc:
        raise FileFailure('INVALID_ENCODING') from exc
    _validate_csv_syntax(decoded)

    result: list[tuple[str, ...]] = []
    with _CSV_LOCK:
        previous_limit = csv.field_size_limit()
        csv.field_size_limit(MAX_FIELD_BYTES + 1)
        try:
            reader = csv.reader(io.StringIO(decoded, newline=''), delimiter=',', quotechar='"',
                                doublequote=True, strict=True)
            try:
                header = next(reader)
            except StopIteration as exc:
                raise FileFailure('INVALID_HEADER') from exc
            if any(column.strip().lower() in _FORBIDDEN_COLUMNS for column in header):
                raise FileFailure('FORBIDDEN_COLUMN')
            if tuple(header) != SCHEMA_HEADER:
                raise FileFailure('INVALID_HEADER')
            for row in reader:
                if len(result) >= MAX_SOURCE_RECORDS:
                    raise FileFailure('ROW_LIMIT')
                if any(len(field.encode('utf-8')) > MAX_FIELD_BYTES for field in row):
                    raise FileFailure('FIELD_LIMIT')
                result.append(tuple(row))
        except csv.Error as exc:
            message = str(exc).lower()
            reason = 'FIELD_LIMIT' if 'field larger' in message else 'MALFORMED_CSV'
            raise FileFailure(reason) from exc
        finally:
            csv.field_size_limit(previous_limit)
    return ParsedSource(source, digest, tuple(result))


def _validate_csv_syntax(text: str) -> None:
    """Enforce RFC-style quoting and the contract's LF/CRLF line endings."""
    field_start, unquoted, quoted, after_quote = range(4)
    state = field_start
    index = 0
    while index < len(text):
        char = text[index]
        if char == '\r':
            if index + 1 >= len(text) or text[index + 1] != '\n':
                raise FileFailure('MALFORMED_CSV')
            if state != quoted:
                state = field_start
            index += 2
            continue
        if char == '\n':
            if state != quoted:
                state = field_start
            index += 1
            continue
        if state == quoted:
            if char == '"':
                if index + 1 < len(text) and text[index + 1] == '"':
                    index += 2
                    continue
                state = after_quote
        elif state == after_quote:
            if char == ',':
                state = field_start
            else:
                raise FileFailure('MALFORMED_CSV')
        elif state == field_start:
            if char == '"':
                state = quoted
            elif char == ',':
                pass
            else:
                state = unquoted
        elif char == '"':
            raise FileFailure('MALFORMED_CSV')
        elif char == ',':
            state = field_start
        index += 1
    if state == quoted:
        raise FileFailure('MALFORMED_CSV')


def ingest_and_publish(
    repository: object,
    lease: object,
    source: bytes,
    *,
    config_digest: str,
    dataset_id: UUID | None = None,
) -> tuple[UUID, object]:
    """Parse, assess, and atomically publish a complete quality result.

    The caller must already hold the repository's execution lease. Structural
    input failures durably fail that fenced job and publish no dataset.
    """
    from fraudlens.csv_pipeline.quality import assess_records

    try:
        parsed = parse_csv(source)
    except FileFailure as exc:
        repository.fail_execution(lease, reason=exc.reason)
        raise
    report = assess_records(parsed.records, parsed.source_sha256)
    dataset_id = dataset_id or uuid4()
    canonical_bytes = json.dumps(
        [record.canonical_payload() for record in report.accepted],
        sort_keys=True, separators=(',', ':'), ensure_ascii=False,
    ).encode('utf-8')
    quality_payload = {
        'counts': report.counts.model_dump(mode='json'),
        'rows': [row.__dict__ for row in report.rows],
        'reason_counts': report.reason_counts,
        'empty': report.empty,
    }
    quality_bytes = json.dumps(
        quality_payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False,
    ).encode('utf-8')
    row_contracts = tuple(
        RowOutcomeContract(
            dataset_id=dataset_id,
            record_number=row.record_number,
            event_id=row.event_id,
            outcome=row.outcome,
            primary_reason=row.primary_reason,
        )
        for row in report.rows
    )
    repository.publish_quality(
        lease,
        dataset_id=dataset_id,
        schema_version='csv-transactions-v1',
        cleaning_version='csv-cleaning-v1',
        config_digest=config_digest,
        canonical_digest=hashlib.sha256(canonical_bytes).hexdigest(),
        quality_digest=hashlib.sha256(quality_bytes).hexdigest(),
        counts=report.counts,
        rows=row_contracts,
        empty=report.empty,
    )
    return dataset_id, report
