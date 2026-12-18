from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

import pytest
from pydantic import ValidationError

from fraudlens.csv_pipeline.contracts import (
    HEARTBEAT_INTERVAL_SECONDS,
    LEASE_TTL_SECONDS,
    MAX_ACTIVE_EXECUTION_LEASES,
    MAX_ATTEMPTS,
    MAX_FIELD_BYTES,
    MAX_QUEUED_JOBS,
    MAX_SOURCE_BYTES,
    MAX_SOURCE_RECORDS,
    SQLITE_BUSY_TIMEOUT_SECONDS,
    STAGE_DEADLINE_SECONDS,
    IdempotencyRequest,
    JobContract,
    JobKind,
    JobStatus,
    QualityCounts,
    RowOutcomeContract,
    RowOutcomeKind,
    UploadLimits,
)
from fraudlens.csv_pipeline.settings import PipelineSettings, load_settings


def valid_job(**updates):
    body = {
        'id': '12e65162-76b3-46ad-9f12-21edf119a2ab',
        'kind': 'quality',
        'status': 'queued',
        'created_at_utc': '2026-12-08T12:00:00Z',
        'attempt': 0,
        'lease_generation': 0,
    }
    body.update(updates)
    return body


def test_job_contract_accepts_uuid_utc_timestamp_closed_enum_and_zero_counts():
    value = JobContract.model_validate(valid_job())

    assert value.id == UUID('12e65162-76b3-46ad-9f12-21edf119a2ab')
    assert value.created_at_utc == datetime(2026, 12, 8, 12, tzinfo=timezone.utc)
    assert value.kind is JobKind.QUALITY
    assert value.status is JobStatus.QUEUED
    assert value.attempt == value.lease_generation == 0


@pytest.mark.parametrize('value', ['0' * 63, 'g' * 64, 'A' * 64, '0' * 65])
def test_digest_is_exactly_lowercase_sha256(value):
    with pytest.raises(ValidationError):
        IdempotencyRequest(idempotency_key='key', request_fingerprint=value)


def test_digest_accepts_lowercase_sha256():
    request = IdempotencyRequest(idempotency_key='key', request_fingerprint='a' * 64)
    assert request.request_fingerprint == 'a' * 64


@pytest.mark.parametrize('timestamp', [
    '2026-12-08T12:00:00',
    '2026-12-08T12:00:00+01:00',
    '2026-02-30T12:00:00Z',
    '2026-12-08 12:00:00Z',
    '2026-12-08T12:00:00z',
])
def test_timestamps_require_a_valid_explicit_utc_iso_instant(timestamp):
    with pytest.raises(ValidationError):
        JobContract.model_validate(valid_job(created_at_utc=timestamp))


def test_contract_enums_are_closed():
    with pytest.raises(ValidationError):
        JobContract.model_validate(valid_job(kind='calibration'))
    with pytest.raises(ValidationError):
        JobContract.model_validate(valid_job(status='complete'))


@pytest.mark.parametrize('field', ['attempt', 'lease_generation'])
@pytest.mark.parametrize('value', [-1, True, 1.5, '1'])
def test_job_counters_are_nonnegative_strict_integers(field, value):
    with pytest.raises(ValidationError):
        JobContract.model_validate(valid_job(**{field: value}))


def test_job_contract_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        JobContract.model_validate(valid_job(unexpected='value'))


def test_upload_limits_accept_exact_caps_and_reject_values_above_them():
    valid = UploadLimits(
        source_bytes=MAX_SOURCE_BYTES,
        source_records=MAX_SOURCE_RECORDS,
        fields=['x' * MAX_FIELD_BYTES],
    )
    assert valid.source_bytes == 10_485_760
    assert valid.source_records == 100_000

    for field, value in (
        ('source_bytes', MAX_SOURCE_BYTES + 1),
        ('source_records', MAX_SOURCE_RECORDS + 1),
        ('fields', ['x' * (MAX_FIELD_BYTES + 1)]),
    ):
        body = {'source_bytes': 0, 'source_records': 0, 'fields': []}
        body[field] = value
        with pytest.raises(ValidationError):
            UploadLimits.model_validate(body)


def test_upload_limits_measure_decoded_utf8_field_bytes():
    UploadLimits(source_bytes=0, source_records=0, fields=['é' * (MAX_FIELD_BYTES // 2)])
    with pytest.raises(ValidationError):
        UploadLimits(source_bytes=0, source_records=0, fields=['é' * (MAX_FIELD_BYTES // 2 + 1)])


def test_upload_limits_reject_negative_and_non_integer_values():
    for kwargs in (
        {'source_bytes': -1, 'source_records': 0, 'fields': []},
        {'source_bytes': 0, 'source_records': -1, 'fields': []},
        {'source_bytes': True, 'source_records': 0, 'fields': []},
        {'source_bytes': 0, 'source_records': 1.5, 'fields': []},
        {'source_bytes': 0, 'source_records': 0, 'fields': [1]},
    ):
        with pytest.raises(ValidationError):
            UploadLimits.model_validate(kwargs)


@pytest.mark.parametrize('key', ['x' * 1, 'x' * 128, 'key with spaces'])
def test_idempotency_key_accepts_printable_ascii_within_length(key):
    request = IdempotencyRequest(idempotency_key=key, request_fingerprint='b' * 64)
    assert request.idempotency_key == key


@pytest.mark.parametrize('key', ['', 'x' * 129, 'has\nnewline', 'é', '\x7f', 'tab\tkey'])
def test_idempotency_key_rejects_empty_long_non_ascii_or_nonprintable_values(key):
    with pytest.raises(ValidationError):
        IdempotencyRequest(idempotency_key=key, request_fingerprint='b' * 64)


def test_fixed_execution_and_queue_limits_match_c9():
    assert MAX_ACTIVE_EXECUTION_LEASES == 1
    assert MAX_QUEUED_JOBS == 10
    assert LEASE_TTL_SECONDS == 60
    assert HEARTBEAT_INTERVAL_SECONDS == 10
    assert MAX_ATTEMPTS == 3
    assert STAGE_DEADLINE_SECONDS == 120
    assert SQLITE_BUSY_TIMEOUT_SECONDS == 5


def test_quality_and_row_contracts_have_closed_enums_and_nonnegative_counts():
    counts = QualityCounts(
        source_count=1,
        accepted_count=1,
        rejected_count=0,
        duplicate_count=0,
    )
    row = RowOutcomeContract(
        dataset_id='12e65162-76b3-46ad-9f12-21edf119a2ab',
        record_number=1,
        event_id='event-1',
        outcome='accepted',
        primary_reason=None,
    )
    assert counts.accepted_count == 1
    assert row.outcome is RowOutcomeKind.ACCEPTED


@pytest.mark.parametrize('field', [
    'source_count', 'accepted_count', 'rejected_count', 'duplicate_count',
])
@pytest.mark.parametrize('value', [-1, True, 1.5, '1'])
def test_quality_counts_are_strict_nonnegative_integers(field, value):
    body = {
        'source_count': 1,
        'accepted_count': 1,
        'rejected_count': 0,
        'duplicate_count': 0,
    }
    body[field] = value
    with pytest.raises(ValidationError):
        QualityCounts.model_validate(body)


def test_foundation_contracts_reject_extra_fields():
    with pytest.raises(ValidationError):
        QualityCounts(
            source_count=0,
            accepted_count=0,
            rejected_count=0,
            duplicate_count=0,
            extra='no',
        )
    with pytest.raises(ValidationError):
        RowOutcomeContract(
            dataset_id='12e65162-76b3-46ad-9f12-21edf119a2ab',
            record_number=1,
            outcome='accepted',
            unexpected='no',
        )
    with pytest.raises(ValidationError):
        RowOutcomeContract(
            dataset_id='12e65162-76b3-46ad-9f12-21edf119a2ab',
            record_number=1,
            outcome='rejected',
            primary_reason='UNRECOGNIZED_REASON',
        )


def test_pipeline_settings_are_disabled_isolated_and_loopback_only():
    settings = load_settings(environ={})
    assert settings.enabled is False
    assert settings.database_path.name == 'pipeline.sqlite'
    assert settings.database_path.is_absolute()
    assert settings.storage_root.is_absolute()
    assert settings.database_path != Path('data/processed/investigations.sqlite').resolve()
    assert settings.storage_root.name == 'blobs'
    assert settings.storage_root != settings.database_path.parent
    assert settings.allowed_origins
    assert all(origin.startswith(('http://127.0.0.1:', 'http://localhost:')) for origin in settings.allowed_origins)

    with pytest.raises(ValidationError):
        PipelineSettings(allowed_origins=('https://remote.example',))
    with pytest.raises(ValidationError):
        PipelineSettings(allowed_origins=('*',))
    with pytest.raises(ValidationError):
        PipelineSettings(enabled=False, unexpected='no')


def test_pipeline_settings_environment_does_not_open_artifacts_or_labels(tmp_path, monkeypatch):
    model = tmp_path / 'model.txt'
    labels = tmp_path / 'labels.csv'
    monkeypatch.setenv('CSV_PIPELINE_MODEL_PATH', str(model))
    monkeypatch.setenv('CSV_PIPELINE_LABEL_PATH', str(labels))

    settings = load_settings(environ={
        'CSV_PIPELINE_ENABLED': 'true',
        'CSV_PIPELINE_DATABASE': str(tmp_path / 'pipeline.sqlite'),
        'CSV_PIPELINE_STORAGE_ROOT': str(tmp_path / 'objects'),
        'CSV_PIPELINE_ALLOWED_ORIGINS': 'http://127.0.0.1:5173',
    })

    assert settings.enabled is True
    assert settings.database_path == tmp_path / 'pipeline.sqlite'
    assert settings.storage_root == tmp_path / 'objects'
    assert not model.exists()
    assert not labels.exists()

