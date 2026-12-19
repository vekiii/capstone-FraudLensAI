"""Closed value contracts and fixed resource bounds for the CSV pipeline."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

MAX_SOURCE_BYTES = 10_485_760
MAX_SOURCE_RECORDS = 100_000
MAX_FIELD_BYTES = 65_536
MAX_ACTIVE_EXECUTION_LEASES = 1
MAX_QUEUED_JOBS = 10
MAX_INCREMENTAL_SOURCES = 100
MAX_INCREMENTAL_TOTAL_SOURCE_BYTES = 104_857_600
IDEMPOTENCY_KEY_MIN_LENGTH = 1
IDEMPOTENCY_KEY_MAX_LENGTH = 128
LEASE_TTL_SECONDS = 60
HEARTBEAT_INTERVAL_SECONDS = 10
MAX_ATTEMPTS = 3
STAGE_DEADLINE_SECONDS = 120
SQLITE_BUSY_TIMEOUT_SECONDS = 5

_SHA256_PATTERN = r'^[0-9a-f]{64}$'
_UTC_ISO_PATTERN = re.compile(
    r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$'
)

Sha256 = Annotated[str, StringConstraints(pattern=_SHA256_PATTERN)]
NonNegativeInt = Annotated[int, Field(strict=True, ge=0)]
PositiveRecordNumber = Annotated[int, Field(strict=True, ge=1)]


class ClosedContract(BaseModel):
    """Base for immutable contract values that reject unrecognized fields."""

    model_config = ConfigDict(frozen=True, extra='forbid')


class JobKind(StrEnum):
    QUALITY = 'quality'
    PREPARATION = 'preparation'
    PREDICTION = 'prediction'
    MONITORING = 'monitoring'


class MonitoringRequestContract(ClosedContract):
    reference_id: UUID | None


class JobStatus(StrEnum):
    QUEUED = 'queued'
    RUNNING = 'running'
    SUCCEEDED = 'succeeded'
    BLOCKED = 'blocked'
    FAILED = 'failed'


class ReleaseIntegrityStatus(StrEnum):
    NO_ACTIVE_RELEASE = 'no_active_release'
    VERIFIED = 'verified'
    UNAPPROVED = 'unapproved'
    ARTIFACT_UNAVAILABLE = 'artifact_unavailable'
    RUNTIME_UNAVAILABLE = 'runtime_unavailable'


class ReleaseReadinessReason(StrEnum):
    NO_ACTIVE_RELEASE = 'NO_ACTIVE_RELEASE'
    ACTIVE_RELEASE_UNAPPROVED = 'ACTIVE_RELEASE_UNAPPROVED'
    APPROVED_ARTIFACT_UNAVAILABLE = 'APPROVED_ARTIFACT_UNAVAILABLE'
    APPROVED_MODEL_RUNTIME_UNAVAILABLE = 'APPROVED_MODEL_RUNTIME_UNAVAILABLE'


class RowOutcomeKind(StrEnum):
    ACCEPTED = 'accepted'
    REJECTED = 'rejected'
    DUPLICATE = 'duplicate'


class RowReasonCode(StrEnum):
    COLUMN_COUNT = 'COLUMN_COUNT'
    INVALID_EVENT_ID = 'INVALID_EVENT_ID'
    INVALID_TIMESTAMP = 'INVALID_TIMESTAMP'
    INVALID_SENDER_BANK = 'INVALID_SENDER_BANK'
    INVALID_SENDER_ACCOUNT = 'INVALID_SENDER_ACCOUNT'
    INVALID_RECEIVER_BANK = 'INVALID_RECEIVER_BANK'
    INVALID_RECEIVER_ACCOUNT = 'INVALID_RECEIVER_ACCOUNT'
    INVALID_AMOUNT_RECEIVED = 'INVALID_AMOUNT_RECEIVED'
    INVALID_RECEIVING_CURRENCY = 'INVALID_RECEIVING_CURRENCY'
    INVALID_AMOUNT_PAID = 'INVALID_AMOUNT_PAID'
    INVALID_PAYMENT_CURRENCY = 'INVALID_PAYMENT_CURRENCY'
    INVALID_PAYMENT_FORMAT = 'INVALID_PAYMENT_FORMAT'
    RESERVED_CATEGORY = 'RESERVED_CATEGORY'
    DUPLICATE_IDENTICAL = 'DUPLICATE_IDENTICAL'
    EVENT_ID_CONFLICT = 'EVENT_ID_CONFLICT'


class JobContract(ClosedContract):
    id: UUID
    kind: JobKind
    status: JobStatus
    created_at_utc: datetime
    attempt: NonNegativeInt
    lease_generation: NonNegativeInt

    @field_validator('created_at_utc', mode='before')
    @classmethod
    def parse_explicit_utc_timestamp(cls, value: object) -> datetime:
        if not isinstance(value, str) or not _UTC_ISO_PATTERN.fullmatch(value):
            raise ValueError('timestamp must be an explicit UTC ISO instant ending in Z')
        try:
            parsed = datetime.fromisoformat(value[:-1] + '+00:00')
        except ValueError as exc:
            raise ValueError('timestamp must be a valid UTC ISO instant') from exc
        if parsed.utcoffset() != timezone.utc.utcoffset(parsed):
            raise ValueError('timestamp must be UTC')
        return parsed.astimezone(timezone.utc)


class ReleaseSummaryContract(ClosedContract):
    release_id: str = Field(min_length=1, max_length=128, pattern=r'^[A-Za-z0-9][A-Za-z0-9._-]*$')
    model_id: str = Field(min_length=1, max_length=128, pattern=r'^[A-Za-z0-9][A-Za-z0-9._-]*$')
    model_sha256: Sha256
    manifest_sha256: Sha256
    feature_version: str = Field(min_length=1, max_length=64)
    threshold: float = Field(ge=0, le=1, allow_inf_nan=False)
    status: str = Field(pattern=r'^verified$')
    created_at_utc: datetime
    active: bool = Field(strict=True)

    @field_validator('created_at_utc', mode='before')
    @classmethod
    def parse_release_timestamp(cls, value: object) -> datetime:
        if not isinstance(value, str) or not _UTC_ISO_PATTERN.fullmatch(value):
            raise ValueError('release timestamp must be explicit UTC ISO')
        return JobContract.parse_explicit_utc_timestamp(value)


class ReleaseReadinessContract(ClosedContract):
    releases: tuple[ReleaseSummaryContract, ...]
    active_csv_release_id: str | None = Field(
        min_length=1, max_length=128, pattern=r'^[A-Za-z0-9][A-Za-z0-9._-]*$'
    )
    model_ready: bool = Field(strict=True)
    integrity_status: ReleaseIntegrityStatus
    reason: ReleaseReadinessReason | None

    @model_validator(mode='after')
    def reconcile_active_readiness(self) -> ReleaseReadinessContract:
        active = tuple(item.release_id for item in self.releases if item.active)
        if (len({item.release_id for item in self.releases}) != len(self.releases)
                or len(active) > 1
                or (self.active_csv_release_id is None and active)
                or (self.active_csv_release_id is not None and active != (self.active_csv_release_id,))):
            raise ValueError('active release must identify exactly one listed release')
        if self.model_ready:
            if (self.integrity_status is not ReleaseIntegrityStatus.VERIFIED
                    or self.reason is not None or self.active_csv_release_id is None):
                raise ValueError('ready release requires verified integrity and active identity')
        elif self.integrity_status is ReleaseIntegrityStatus.VERIFIED or self.reason is None:
            raise ValueError('unready release requires an explicit integrity reason')
        if ((self.active_csv_release_id is None)
                != (self.integrity_status is ReleaseIntegrityStatus.NO_ACTIVE_RELEASE)):
            raise ValueError('active identity and release integrity status disagree')
        return self


class UploadLimits(ClosedContract):
    source_bytes: Annotated[int, Field(strict=True, ge=0, le=MAX_SOURCE_BYTES)]
    source_records: Annotated[int, Field(strict=True, ge=0, le=MAX_SOURCE_RECORDS)]
    fields: tuple[str, ...]

    @field_validator('fields')
    @classmethod
    def enforce_decoded_field_bytes(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        for value in values:
            try:
                encoded_size = len(value.encode('utf-8'))
            except UnicodeEncodeError as exc:
                raise ValueError('field is not valid Unicode text') from exc
            if encoded_size > MAX_FIELD_BYTES:
                raise ValueError(f'field exceeds {MAX_FIELD_BYTES} UTF-8 bytes')
        return values


class IdempotencyRequest(ClosedContract):
    idempotency_key: str = Field(
        min_length=IDEMPOTENCY_KEY_MIN_LENGTH,
        max_length=IDEMPOTENCY_KEY_MAX_LENGTH,
    )
    request_fingerprint: Sha256

    @field_validator('idempotency_key')
    @classmethod
    def require_printable_ascii(cls, value: str) -> str:
        if any(ord(character) < 0x20 or ord(character) > 0x7E for character in value):
            raise ValueError('idempotency key must contain printable ASCII only')
        return value


class IncrementalSourceLocator(ClosedContract):
    """One local source path or an already stored immutable blob digest."""

    path: Annotated[str, StringConstraints(min_length=1, max_length=1024)] | None = None
    blob_sha256: Sha256 | None = None

    @model_validator(mode='after')
    def exactly_one_locator(self) -> IncrementalSourceLocator:
        if (self.path is None) == (self.blob_sha256 is None):
            raise ValueError('source requires exactly one path or blob_sha256')
        return self


class IncrementalManifestSource(ClosedContract):
    source_identity: Annotated[str, StringConstraints(
        min_length=1, max_length=128, pattern=r'^[\x21-\x7e]+$')]
    source: IncrementalSourceLocator
    display_name: Annotated[str, StringConstraints(max_length=180)] | None = None


class IncrementalSourceManifest(ClosedContract):
    """Closed, versioned local request; local paths are never persisted in a run."""

    contract_version: Literal['incremental-source-manifest-v1']
    collection_id: UUID | None = None
    idempotency_key: Annotated[str, StringConstraints(
        min_length=IDEMPOTENCY_KEY_MIN_LENGTH, max_length=IDEMPOTENCY_KEY_MAX_LENGTH,
        pattern=r'^[\x20-\x7e]+$')]
    mode: Literal['append', 'rebuild', 'verify_replay']
    generation: Annotated[int, Field(strict=True, ge=1)] | None = None
    schema_version: Literal['csv-transactions-v1']
    normalization_version: Literal['csv-cleaning-v1']
    dedupe_policy_version: Literal['event-id-canonical-v1']
    sources: Annotated[list[IncrementalManifestSource], Field(
        min_length=1, max_length=MAX_INCREMENTAL_SOURCES)]
    replay_of_run_id: UUID | None = None

    @model_validator(mode='after')
    def valid_mode_fields(self) -> IncrementalSourceManifest:
        if self.mode == 'append' and self.generation is not None:
            raise ValueError('append selects the active generation')
        if self.mode == 'verify_replay' and self.replay_of_run_id is None:
            raise ValueError('verify_replay requires replay_of_run_id')
        if self.mode != 'verify_replay' and self.replay_of_run_id is not None:
            raise ValueError('replay_of_run_id is only valid for verify_replay')
        if self.mode == 'rebuild' and self.generation is not None:
            raise ValueError('rebuild creates a new generation')
        return self


class IncrementalCheckpoint(ClosedContract):
    last_committed_sequence: Annotated[int, Field(strict=True, ge=0)]
    total_occurrences: Annotated[int, Field(strict=True, ge=0)]
    last_source_sha256: Sha256 | None = None


class IncrementalQualityTotals(ClosedContract):
    source_count: NonNegativeInt
    accepted_count: NonNegativeInt
    rejected_count: NonNegativeInt
    duplicate_count: NonNegativeInt


class IncrementalDispositionTotals(ClosedContract):
    new: NonNegativeInt
    duplicate_prior: NonNegativeInt
    conflict_prior: NonNegativeInt
    duplicate_source: NonNegativeInt
    duplicate_within_file: NonNegativeInt
    quality_rejected: NonNegativeInt


class IncrementalSourceSummary(ClosedContract):
    ordinal: Annotated[int, Field(strict=True, ge=1)]
    generation_sequence: Annotated[int, Field(strict=True, ge=1)]
    source_identity: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    source_sha256: Sha256
    status: Literal['pending', 'queued', 'running', 'committed', 'blocked']
    source_disposition: Literal['processed', 'duplicate_source', 'source_conflict'] | None = None
    quality_job_id: UUID | None = None
    dataset_id: UUID | None = None
    safe_error_code: Annotated[str, StringConstraints(max_length=64)] | None = None


class IncrementalRunReport(ClosedContract):
    """Path-free projection of durable incremental run and outcome state."""

    contract_version: Literal['incremental-run-report-v1']
    run_id: UUID
    collection_id: UUID
    generation: Annotated[int, Field(strict=True, ge=1)]
    mode: Literal['append', 'rebuild', 'verify_replay']
    status: Literal[
        'queued', 'running', 'failed_retryable', 'blocked', 'succeeded',
        'succeeded_with_conflicts', 'failed_terminal', 'cancelled',
    ]
    manifest_sha256: Sha256
    checkpoint: IncrementalCheckpoint
    quality_totals: IncrementalQualityTotals
    incremental_totals: IncrementalDispositionTotals
    generation_digest: Sha256 | None = None
    sources: list[IncrementalSourceSummary]


class PreparationRequestContract(ClosedContract):
    coverage_start_utc: str = Field(min_length=20, max_length=40)
    coverage_end_utc: str = Field(min_length=20, max_length=40)
    continuous: bool = Field(strict=True)
    synthetic: bool = Field(strict=True)

    @field_validator('coverage_start_utc', 'coverage_end_utc')
    @classmethod
    def normalize_coverage_timestamp(cls, value: str) -> str:
        if not re.fullmatch(
            r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})',
            value,
        ):
            raise ValueError('coverage timestamp must be explicit-offset ISO')
        try:
            parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        except ValueError as exc:
            raise ValueError('coverage timestamp is invalid') from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError('coverage timestamp must include an offset')
        return parsed.astimezone(timezone.utc).isoformat(timespec='microseconds').replace('+00:00', 'Z')

    @model_validator(mode='after')
    def ordered_coverage(self) -> PreparationRequestContract:
        start = datetime.fromisoformat(self.coverage_start_utc[:-1] + '+00:00')
        end = datetime.fromisoformat(self.coverage_end_utc[:-1] + '+00:00')
        if start > end:
            raise ValueError('coverage_start_utc must not exceed coverage_end_utc')
        if self.synthetic is not True:
            raise ValueError('CSV preparation requires synthetic=true')
        return self


class QualityCounts(ClosedContract):
    source_count: NonNegativeInt
    accepted_count: NonNegativeInt
    rejected_count: NonNegativeInt
    duplicate_count: NonNegativeInt

    @model_validator(mode='after')
    def reconcile_source_rows(self) -> QualityCounts:
        if self.source_count != self.accepted_count + self.rejected_count + self.duplicate_count:
            raise ValueError('source_count must equal accepted + rejected + duplicate')
        return self


class RowOutcomeContract(ClosedContract):
    dataset_id: UUID
    record_number: PositiveRecordNumber
    event_id: str | None = None
    outcome: RowOutcomeKind
    primary_reason: RowReasonCode | None = None

    @model_validator(mode='after')
    def reconcile_outcome_reason(self) -> RowOutcomeContract:
        if self.outcome is RowOutcomeKind.ACCEPTED and self.primary_reason is not None:
            raise ValueError('accepted rows cannot have a primary rejection reason')
        if self.outcome is RowOutcomeKind.DUPLICATE and self.primary_reason is not RowReasonCode.DUPLICATE_IDENTICAL:
            raise ValueError('duplicate rows require DUPLICATE_IDENTICAL')
        if self.outcome is RowOutcomeKind.REJECTED and (
            self.primary_reason is None or self.primary_reason is RowReasonCode.DUPLICATE_IDENTICAL
        ):
            raise ValueError('rejected rows require a rejection reason')
        return self
