from __future__ import annotations

from pathlib import Path

import pytest

from fraudlens.csv_pipeline.cli import _read_incremental_source
from fraudlens.csv_pipeline.contracts import IncrementalSourceLocator


def test_local_incremental_source_is_bounded_to_operator_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / 'operator'
    root.mkdir()
    source = root / 'batch.csv'
    source.write_bytes(b'bounded synthetic input')
    (tmp_path / 'outside.csv').write_bytes(b'outside')
    monkeypatch.setenv('CSV_PIPELINE_OPERATOR_ROOT', str(root))

    assert _read_incremental_source(IncrementalSourceLocator(path='batch.csv')) == b'bounded synthetic input'
    with pytest.raises(ValueError, match='beneath operator root'):
        _read_incremental_source(IncrementalSourceLocator(path='../outside.csv'))


def test_incremental_source_rejects_absolute_path_and_oversize_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path / 'operator'
    root.mkdir()
    monkeypatch.setenv('CSV_PIPELINE_OPERATOR_ROOT', str(root))

    with pytest.raises(ValueError, match='relative'):
        _read_incremental_source(IncrementalSourceLocator(path=str(root / 'absolute.csv')))

    from fraudlens.csv_pipeline.contracts import MAX_SOURCE_BYTES

    oversized = root / 'large.csv'
    with oversized.open('wb') as stream:
        stream.truncate(MAX_SOURCE_BYTES + 1)
    with pytest.raises(ValueError, match='size limit'):
        _read_incremental_source(IncrementalSourceLocator(path='large.csv'))
