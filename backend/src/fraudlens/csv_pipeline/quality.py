"""Deterministic normalization and row-level quality decisions."""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Sequence

from fraudlens.csv_pipeline.contracts import QualityCounts
from fraudlens.csv_pipeline.ingestion import SCHEMA_HEADER

_EVENT_ID = re.compile(r'[A-Za-z0-9._-]{1,64}', re.ASCII)
_AMOUNT = re.compile(r'[0-9]{1,13}(?:\.[0-9]{1,6})?', re.ASCII)
_ASCII_WS = ' \t\n\r\v\f'
_REASON_FIELDS = (
    ('event_id', 'INVALID_EVENT_ID'), ('timestamp', 'INVALID_TIMESTAMP'),
    ('sender_bank', 'INVALID_SENDER_BANK'), ('sender_account', 'INVALID_SENDER_ACCOUNT'),
    ('receiver_bank', 'INVALID_RECEIVER_BANK'), ('receiver_account', 'INVALID_RECEIVER_ACCOUNT'),
    ('amount_received', 'INVALID_AMOUNT_RECEIVED'),
    ('receiving_currency', 'INVALID_RECEIVING_CURRENCY'), ('amount_paid', 'INVALID_AMOUNT_PAID'),
    ('payment_currency', 'INVALID_PAYMENT_CURRENCY'), ('payment_format', 'INVALID_PAYMENT_FORMAT'),
)


@dataclass(frozen=True)
class CanonicalRecord:
    record_number: int
    event_id: str
    timestamp_utc: str
    sender_bank: str
    sender_account: str
    receiver_bank: str
    receiver_account: str
    amount_received: Decimal
    receiving_currency: str
    amount_paid: Decimal
    payment_currency: str
    payment_format: str
    canonical_sha256: str

    def canonical_payload(self) -> dict[str, object]:
        return {
            'event_id': self.event_id, 'timestamp_utc': self.timestamp_utc,
            'sender_bank': self.sender_bank, 'sender_account': self.sender_account,
            'receiver_bank': self.receiver_bank, 'receiver_account': self.receiver_account,
            'amount_received': format(self.amount_received, 'f'),
            'receiving_currency': self.receiving_currency,
            'amount_paid': format(self.amount_paid, 'f'), 'payment_currency': self.payment_currency,
            'payment_format': self.payment_format,
        }


@dataclass(frozen=True)
class RowResult:
    record_number: int
    event_id: str | None
    outcome: str
    primary_reason: str | None


@dataclass(frozen=True)
class QualityReport:
    source_sha256: str
    counts: QualityCounts
    empty: bool
    rows: tuple[RowResult, ...]
    accepted: tuple[CanonicalRecord, ...]
    reason_counts: dict[str, int]


def _text_valid(value: str, maximum: int) -> bool:
    return bool(value) and len(value) <= maximum and value == value.strip() and not any(
        unicodedata.category(char) == 'Cc' for char in value
    )


def _timestamp(value: str) -> str | None:
    cleaned = value.strip(_ASCII_WS)
    try:
        parsed = datetime.fromisoformat(cleaned.replace('Z', '+00:00'))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    utc = parsed.astimezone(timezone.utc)
    return utc.isoformat(timespec='microseconds').replace('+00:00', 'Z')


def _amount(value: str) -> Decimal | None:
    cleaned = value.strip(_ASCII_WS)
    if not _AMOUNT.fullmatch(cleaned):
        return None
    try:
        amount = Decimal(cleaned)
    except InvalidOperation:
        return None
    return amount if amount.is_finite() and amount >= 0 else None


def assess_records(records: Sequence[Sequence[str]], source_sha256: str = '') -> QualityReport:
    rows: list[RowResult] = []
    accepted: list[CanonicalRecord] = []
    reasons: dict[str, int] = {}
    identity: dict[str, str] = {}
    accepted_n = rejected_n = duplicate_n = 0

    for number, row in enumerate(records, start=1):
        if len(row) != len(SCHEMA_HEADER):
            reason = 'COLUMN_COUNT'
            rows.append(RowResult(number, None, 'rejected', reason))
            reasons[reason] = reasons.get(reason, 0) + 1
            rejected_n += 1
            continue
        values = dict(zip(SCHEMA_HEADER, row, strict=True))
        trimmed = {key: values[key].strip(_ASCII_WS) if key in {
            'timestamp', 'amount_received', 'receiving_currency', 'amount_paid',
            'payment_currency', 'payment_format'
        } else values[key] for key in SCHEMA_HEADER}
        event_id = trimmed['event_id']
        reason: str | None = None
        for key, code in _REASON_FIELDS:
            value = trimmed[key]
            if key == 'event_id':
                valid = _EVENT_ID.fullmatch(value) is not None
            elif key == 'timestamp':
                valid = _timestamp(value) is not None
            elif key in {'sender_bank', 'sender_account', 'receiver_bank', 'receiver_account'}:
                valid = _text_valid(value, 128)
            elif key in {'receiving_currency', 'payment_currency', 'payment_format'}:
                valid = _text_valid(value, 64)
            else:
                valid = _amount(value) is not None
            if not valid:
                reason = code
                break
        if reason is None and (trimmed['payment_currency'] == '__UNKNOWN__' or trimmed['payment_format'] == '__UNKNOWN__'):
            reason = 'RESERVED_CATEGORY'

        candidate: CanonicalRecord | None = None
        if reason is None:
            at = _timestamp(trimmed['timestamp'])
            received = _amount(trimmed['amount_received'])
            paid = _amount(trimmed['amount_paid'])
            assert at is not None and received is not None and paid is not None
            raw_payload = {
                'event_id': event_id, 'timestamp_utc': at,
                'sender_bank': trimmed['sender_bank'], 'sender_account': trimmed['sender_account'],
                'receiver_bank': trimmed['receiver_bank'], 'receiver_account': trimmed['receiver_account'],
                'amount_received': format(received, 'f'), 'receiving_currency': trimmed['receiving_currency'],
                'amount_paid': format(paid, 'f'), 'payment_currency': trimmed['payment_currency'],
                'payment_format': trimmed['payment_format'],
            }
            digest = hashlib.sha256(json.dumps(raw_payload, sort_keys=True, separators=(',', ':'),
                                                  ensure_ascii=False).encode('utf-8')).hexdigest()
            candidate = CanonicalRecord(number, event_id, at, trimmed['sender_bank'],
                trimmed['sender_account'], trimmed['receiver_bank'], trimmed['receiver_account'],
                received, trimmed['receiving_currency'], paid, trimmed['payment_currency'],
                trimmed['payment_format'], digest)
            previous = identity.get(event_id)
            if previous is None:
                identity[event_id] = digest
            elif previous == digest:
                reason = 'DUPLICATE_IDENTICAL'
            else:
                reason = 'EVENT_ID_CONFLICT'

        if reason == 'DUPLICATE_IDENTICAL':
            rows.append(RowResult(number, event_id, 'duplicate', reason))
            duplicate_n += 1
            reasons[reason] = reasons.get(reason, 0) + 1
        elif reason is not None:
            # Only expose the ID if its scalar validation succeeded.
            valid_id = _EVENT_ID.fullmatch(event_id) is not None
            rows.append(RowResult(number, event_id if valid_id else None, 'rejected', reason))
            rejected_n += 1
            reasons[reason] = reasons.get(reason, 0) + 1
        else:
            assert candidate is not None
            accepted.append(candidate)
            rows.append(RowResult(number, event_id, 'accepted', None))
            accepted_n += 1

    count = len(records)
    counts = QualityCounts(source_count=count, accepted_count=accepted_n,
                           rejected_count=rejected_n, duplicate_count=duplicate_n)
    return QualityReport(source_sha256, counts, count == 0, tuple(rows), tuple(accepted), dict(sorted(reasons.items())))
