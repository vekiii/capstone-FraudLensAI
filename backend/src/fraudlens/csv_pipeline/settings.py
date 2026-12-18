"""Side-effect-free settings for the opt-in, local CSV pipeline."""

from __future__ import annotations

import ipaddress
import os
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_ROOT = Path(__file__).resolve().parents[4]
_PIPELINE_ROOT = _ROOT / 'data' / 'processed' / 'csv-mlops'
_DEFAULT_ORIGINS = (
    'http://127.0.0.1:5173',
    'http://127.0.0.1:8000',
)


def _is_loopback_origin(origin: str) -> bool:
    try:
        parsed = urlsplit(origin)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError:
        return False
    if (
        parsed.scheme not in {'http', 'https'}
        or not hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        return False
    if port is not None and not 1 <= port <= 65_535:
        return False
    if hostname.lower() == 'localhost':
        return True
    try:
        return ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        return False


class PipelineSettings(BaseModel):
    """Local configuration; loading it never opens model or label inputs."""

    model_config = ConfigDict(frozen=True, extra='forbid')

    enabled: bool = False
    database_path: Path = Field(default_factory=lambda: _PIPELINE_ROOT / 'pipeline.sqlite')
    storage_root: Path = Field(default_factory=lambda: _PIPELINE_ROOT / 'blobs')
    allowed_origins: tuple[str, ...] = _DEFAULT_ORIGINS

    @field_validator('allowed_origins')
    @classmethod
    def require_loopback_origins(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if not values:
            raise ValueError('at least one loopback origin is required')
        if any(not _is_loopback_origin(origin) for origin in values):
            raise ValueError('allowed origins must be exact loopback origins')
        return values

    @model_validator(mode='after')
    def require_independent_storage_paths(self) -> PipelineSettings:
        database = self.database_path.resolve()
        storage = self.storage_root.resolve()
        if database == storage or database.is_relative_to(storage) or storage.is_relative_to(database):
            raise ValueError('database and blob storage paths must be independent')
        return self


def _parse_enabled(value: str) -> bool:
    normalized = value.strip().lower()
    if normalized in {'1', 'true'}:
        return True
    if normalized in {'0', 'false'}:
        return False
    raise ValueError('CSV_PIPELINE_ENABLED must be true or false')


def load_settings(environ: Mapping[str, str] | None = None) -> PipelineSettings:
    """Load explicit CSV pipeline variables without filesystem or ML side effects."""
    source = os.environ if environ is None else environ
    values: dict[str, object] = {}
    enabled = source.get('CSV_PIPELINE_ENABLED')
    if enabled is not None:
        values['enabled'] = _parse_enabled(enabled)
    database = source.get('CSV_PIPELINE_DATABASE')
    if database is not None:
        values['database_path'] = Path(database)
    storage = source.get('CSV_PIPELINE_STORAGE_ROOT')
    if storage is not None:
        values['storage_root'] = Path(storage)
    origins = source.get('CSV_PIPELINE_ALLOWED_ORIGINS')
    if origins is not None:
        values['allowed_origins'] = tuple(origin.strip() for origin in origins.split(','))
    return PipelineSettings.model_validate(values)
