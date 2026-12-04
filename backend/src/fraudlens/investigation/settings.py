"""Private, side-effect-free investigation configuration, separate from APP_MODE."""
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

from fraudlens.investigation.environment import read_environment

ROOT = Path(__file__).resolve().parents[4]
# Largest provider request body. 48,000 B fitted v1's short passages. A K=5 search over
# corpus v2 returns at most 12,461 B to the model (20 probe queries), so 100,000 B covers
# the observed v1 base request (47,915 B) plus four K=5 searches of up to 13,000 B.
# See docs/decisions/rag-hybrid-retrieval.md.
MAX_PROVIDER_INPUT_BYTES = 100000


class InvestigationSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra='forbid', hide_input_in_errors=True)
    enabled: bool = False
    semantic_retrieval: bool = False
    semantic_profile: Literal['v6', 'v7', 'v8'] = 'v6'
    report_prompt: Literal['v4', 'v5', 'v6', 'v7'] = 'v4'
    report_parallel_tools: bool = False
    report_strict_sections: bool = False
    report_reasoning_effort: Literal['low'] | None = None
    max_semantic_requests: int = Field(default=10, ge=1, le=30)
    provider: Literal['test', 'openai', 'google'] = 'test'
    test_scenario: Literal['grounded', 'needs_information', 'invalid_citation', 'refusal', 'incomplete'] = 'grounded'
    source: Literal['fixture', 'dataset'] = 'fixture'
    store: Path = ROOT / 'data/processed/investigations.sqlite'
    dataset_run_store: Path = ROOT / 'data/processed/scored-runs.sqlite'
    dataset_store: Path = ROOT / 'data/processed/dataset.sqlite'
    dataset_score_source: Literal['rules', 'model'] = 'rules'
    model_case_bridge_root: Path | None = None
    model_case_bridge_manifest_sha256: str | None = None
    local_contribution_path: Path | None = None
    local_contribution_sha256: str | None = Field(default=None, pattern='^[0-9a-f]{64}$')
    dataset_history_index: Path | None = None
    dataset_history_index_sha256: str | None = Field(default=None, pattern='^[0-9a-f]{64}$')
    analyst: str = Field(default='local-demo-analyst', min_length=1, max_length=80)
    api_key: SecretStr = Field(default_factory=lambda: SecretStr(''), repr=False, exclude=True)
    model: SecretStr = Field(default_factory=lambda: SecretStr(''), repr=False, exclude=True)
    google_api_key: SecretStr = Field(default_factory=lambda: SecretStr(''), repr=False, exclude=True)
    google_model: SecretStr = Field(default_factory=lambda: SecretStr(''), repr=False, exclude=True)
    max_provider_requests: int = Field(default=8, ge=1, le=8)
    max_tool_calls: int = Field(default=12, ge=1, le=12)
    total_timeout_seconds: int = Field(default=120, ge=1, le=120)
    request_timeout_seconds: int = Field(default=30, ge=1, le=60)
    max_input_bytes: int = Field(default=MAX_PROVIDER_INPUT_BYTES, ge=1, le=MAX_PROVIDER_INPUT_BYTES)
    max_output_tokens: int = Field(default=4096, ge=1, le=8192)
    max_response_bytes: int = Field(default=2097152, ge=1, le=2097152)

    @field_validator('store', 'dataset_run_store', 'dataset_store', 'dataset_history_index',
                     'model_case_bridge_root', 'local_contribution_path', mode='before')
    @classmethod
    def resolve_store(cls, value):
        if value is None:
            return None
        if isinstance(value, str) and not value.strip():
            raise ValueError('Store path must not be empty')
        path = Path(value)
        return (ROOT / path).resolve() if not path.is_absolute() else path.resolve()

    @field_validator('analyst')
    @classmethod
    def nonblank_analyst(cls, value):
        if not value.strip():
            raise ValueError('Analyst must not be blank')
        return value

    @model_validator(mode='after')
    def explicit_model(self):
        if self.provider == 'google':
            # Gemini thinking models spend output tokens on reasoning, so 8192 tokens and
            # 60 s are allowed; the OpenAI-specific report profiles are not.
            if self.report_reasoning_effort is not None or self.report_parallel_tools or self.report_strict_sections:
                raise ValueError('Report profile flags are OpenAI-only')
            if not self.google_model.get_secret_value().strip():
                raise ValueError('Google provider requires an explicit GEMINI_MODEL')
        elif (self.max_output_tokens > 4096 or self.request_timeout_seconds > 45
                or self.report_reasoning_effort is not None or self.report_parallel_tools
                or self.report_strict_sections) and (self.report_prompt not in ('v6', 'v7') or
                self.provider != 'openai' or not self.semantic_retrieval or self.semantic_profile != 'v8'):
            raise ValueError('Extended generation settings require explicit OpenAI semanticv8/reportv6 or reportv7')
        if self.provider != 'google' and self.request_timeout_seconds > 30 and (
                not self.semantic_retrieval or self.semantic_profile not in ('v7', 'v8') or self.provider != 'openai'):
            raise ValueError('Request limits above30 require an explicit OpenAI semantic v7/v8 profile')
        if ((self.dataset_history_index is None) != (self.dataset_history_index_sha256 is None)
                or self.dataset_history_index is not None and self.source != 'dataset'):
            raise ValueError('History index requires dataset mode and an explicit digest')
        if self.model_case_bridge_root is not None and (self.source != 'dataset' or self.dataset_score_source != 'model'):
            raise ValueError('Model case bridge requires dataset/model source')
        if ((self.local_contribution_path is None) != (self.local_contribution_sha256 is None)
                or self.local_contribution_path is not None and self.model_case_bridge_root is None):
            raise ValueError('Local contributions require bridge and an independent pin')
        if self.provider == 'openai' and not self.model.get_secret_value().strip():
            raise ValueError('OpenAI provider requires an explicit model identifier')
        if self.semantic_retrieval and self.provider != 'openai':
            raise ValueError('Semantic retrieval requires explicit OpenAI configuration')
        return self


def load_settings() -> InvestigationSettings:
    """Read root .env plus process overrides; no database, SDK or network access.

    Values for key/model are private and excluded from repr and serialization.
    Errors intentionally omit supplied input, even for malformed unrelated fields.
    Presence of a model identifier is not evidence of provider access/capabilities.
    """
    environment = read_environment()
    values = {}
    for name in InvestigationSettings.model_fields:
        variable = {
            'api_key': 'OPENAI_API_KEY',
            'model': 'OPENAI_MODEL',
            'google_api_key': 'GEMINI_API_KEY',
            'google_model': 'GEMINI_MODEL',
            'model_case_bridge_manifest_sha256': 'MODEL_CASE_BRIDGE_MANIFEST_SHA256',
        }.get(name, 'INVESTIGATION_' + name.upper())
        if variable in environment:
            raw = environment[variable]
            if name.startswith('max_') or name.endswith('_seconds'):
                # Integer-only environment spelling; no bool/float coercion.
                if not raw.isascii() or not raw.isdecimal():
                    raise ValueError('Invalid investigation limit configuration')
                raw = int(raw)
            elif name in ('enabled', 'semantic_retrieval', 'report_parallel_tools', 'report_strict_sections'):
                if raw.lower() not in ('true', 'false'):
                    raise ValueError('INVESTIGATION_ENABLED must be true or false')
                raw = raw.lower() == 'true'
            values[name] = raw
    try:
        return InvestigationSettings.model_validate(values)
    except (ValueError, TypeError):
        raise ValueError('Invalid investigation configuration; check documented settings') from None
