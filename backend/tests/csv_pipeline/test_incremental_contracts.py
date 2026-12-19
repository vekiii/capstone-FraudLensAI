from __future__ import annotations

from uuid import uuid4

import pytest
from pydantic import ValidationError

from fraudlens.csv_pipeline.contracts import (
    IncrementalRunReport,
    IncrementalSourceManifest,
)


def _manifest(**overrides: object) -> dict[str, object]:
    value: dict[str, object] = {
        'contract_version': 'incremental-source-manifest-v1',
        'collection_id': str(uuid4()),
        'idempotency_key': 'manifest-001',
        'mode': 'append',
        'schema_version': 'csv-transactions-v1',
        'normalization_version': 'csv-cleaning-v1',
        'dedupe_policy_version': 'event-id-canonical-v1',
        'sources': [
            {'source_identity': 'export-001', 'source': {'path': 'batch-001.csv'}},
        ],
    }
    value.update(overrides)
    return value


def test_manifest_accepts_closed_local_source_request() -> None:
    parsed = IncrementalSourceManifest.model_validate(_manifest())
    assert parsed.mode == 'append'
    assert parsed.sources[0].source_identity == 'export-001'


@pytest.mark.parametrize('extra', [
    {'unexpected': 'value'},
    {'sources': [{'source_identity': 'x', 'source': {'path': 'a.csv', 'blob_sha256': 'a' * 64}}]},
    {'sources': [{'source_identity': 'x', 'source': {}}]},
    {'contract_version': 'future-version'},
    {'mode': 'upsert'},
])
def test_manifest_rejects_unknown_or_ambiguous_contract_fields(extra: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        IncrementalSourceManifest.model_validate(_manifest(**extra))


def test_manifest_has_a_bounded_nonempty_source_list() -> None:
    with pytest.raises(ValidationError):
        IncrementalSourceManifest.model_validate(_manifest(sources=[]))
    with pytest.raises(ValidationError):
        IncrementalSourceManifest.model_validate(_manifest(sources=[
            {'source_identity': f'export-{index}', 'source': {'path': f'{index}.csv'}}
            for index in range(101)
        ]))


def test_run_report_is_closed_and_uses_safe_statuses() -> None:
    payload = {
        'contract_version': 'incremental-run-report-v1',
        'run_id': str(uuid4()),
        'collection_id': str(uuid4()),
        'generation': 1,
        'mode': 'append',
        'status': 'queued',
        'manifest_sha256': 'a' * 64,
        'checkpoint': {'last_committed_sequence': 0, 'total_occurrences': 1},
        'quality_totals': {
            'source_count': 0, 'accepted_count': 0, 'rejected_count': 0, 'duplicate_count': 0,
        },
        'incremental_totals': {
            'new': 0, 'duplicate_prior': 0, 'conflict_prior': 0,
            'duplicate_source': 0, 'duplicate_within_file': 0, 'quality_rejected': 0,
        },
        'generation_digest': None,
        'sources': [],
    }
    assert IncrementalRunReport.model_validate(payload).status == 'queued'
    with pytest.raises(ValidationError):
        IncrementalRunReport.model_validate({**payload, 'absolute_path': r'C:\private\batch.csv'})
    with pytest.raises(ValidationError):
        IncrementalRunReport.model_validate({**payload, 'status': 'looks-good'})
