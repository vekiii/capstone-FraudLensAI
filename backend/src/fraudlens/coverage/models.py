"""Closed inputs and conservative shared coverage status rules."""
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Status = Literal['complete', 'partial', 'missing', 'pending', 'failed', 'not_applicable', 'unknown']
Category = Literal['csv', 'rag', 'other']


def safe_label(value: str, maximum: int = 80) -> str:
    if (not isinstance(value, str) or not 1 <= len(value.strip()) <= maximum
            or any(ord(c) < 32 or ord(c) == 127 for c in value)
            or '/' in value or '\\' in value):
        raise ValueError('invalid label')
    return value.strip()


def instant(value: str) -> str:
    if not isinstance(value, str) or len(value) > 40:
        raise ValueError('invalid timestamp')
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('timezone required')
    return parsed.astimezone(UTC).isoformat(timespec='microseconds').replace('+00:00', 'Z')


def now() -> str:
    return datetime.now(UTC).isoformat(timespec='microseconds').replace('+00:00', 'Z')


class Closed(BaseModel):
    model_config = ConfigDict(extra='forbid', hide_input_in_errors=True)


class Interval(Closed):
    entity: str = Field(min_length=1, max_length=80)
    period_start: str
    period_end: str

    @field_validator('entity')
    @classmethod
    def entity_label(cls, value):
        return safe_label(value)

    @field_validator('period_start', 'period_end')
    @classmethod
    def timestamp(cls, value):
        return instant(value)

    @model_validator(mode='after')
    def ordered(self):
        if self.period_start >= self.period_end:
            raise ValueError('empty or reversed interval')
        return self


class RequiredSource(Closed):
    source: str = Field(min_length=1, max_length=80)
    category: Category

    @field_validator('source')
    @classmethod
    def source_label(cls, value):
        return safe_label(value)


class Expectation(Interval):
    label: str = Field(min_length=1, max_length=120)
    frequency: Literal['monthly', 'quarterly', 'yearly']
    required_sources: list[RequiredSource] = Field(min_length=1, max_length=30)
    operations: list[Literal['prediction']] = Field(max_length=1)

    @field_validator('label')
    @classmethod
    def label_value(cls, value):
        return safe_label(value, 120)

    @model_validator(mode='after')
    def unique_sources(self):
        keys = {(r.source, r.category) for r in self.required_sources}
        if len(keys) != len(self.required_sources):
            raise ValueError('duplicate source requirement')
        if self.operations and not any(r.category == 'csv' for r in self.required_sources):
            raise ValueError('prediction requires a CSV source')
        return self


class Association(Interval):
    document_id: str = Field(min_length=1, max_length=300)
    source: str = Field(min_length=1, max_length=80)

    @field_validator('source')
    @classmethod
    def source_label(cls, value):
        return safe_label(value)


def combine(states: list[str]) -> str:
    """Conservative aggregation: unknown/failure cannot be hidden by successes."""
    active = [s for s in states if s != 'not_applicable']
    if not active:
        return 'not_applicable'
    if all(s == 'complete' for s in active):
        return 'complete'
    if 'failed' in active:
        return 'failed'
    if 'unknown' in active:
        return 'unknown'
    if all(s == 'missing' for s in active):
        return 'missing'
    if 'pending' in active:
        return 'pending'
    return 'partial'
