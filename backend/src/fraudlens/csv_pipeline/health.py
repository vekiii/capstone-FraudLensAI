"""Bounded container probes; operational readiness is not model readiness."""
from __future__ import annotations

import json
import math
import os
import sys
import time
import urllib.request
from pathlib import Path
from uuid import uuid4

WORKER_FRESH_SECONDS = 150  # Covers the bounded 120s stage plus supervision.


def _timestamp(value: object) -> bool:
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def write_worker_heartbeat(path: Path, *, now: float | None = None) -> None:
    stamp = time.time() if now is None else now
    if not _timestamp(stamp):
        raise ValueError('worker heartbeat time is invalid')
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f'{path.name}.{uuid4().hex}.tmp')
    try:
        temporary.write_text(json.dumps({'schema': 'csv-worker-heartbeat-v1',
                                         'updated_at_unix': stamp}, allow_nan=False), encoding='ascii')
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def worker_ready(path: Path, *, now: float | None = None) -> bool:
    stamp = time.time() if now is None else now
    try:
        with path.open('rb') as stream:
            raw = stream.read(1025)
        if len(raw) > 1024 or not _timestamp(stamp):
            return False
        value = json.loads(raw)
        if (not isinstance(value, dict) or set(value) != {'schema', 'updated_at_unix'}
                or value['schema'] != 'csv-worker-heartbeat-v1'
                or not _timestamp(value['updated_at_unix'])):
            return False
        return 0 <= stamp - value['updated_at_unix'] <= WORKER_FRESH_SECONDS
    except (OSError, ValueError, TypeError):
        return False


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    try:
        if args == ['worker']:
            path = os.environ.get('CSV_PIPELINE_WORKER_HEARTBEAT')
            return 0 if path and worker_ready(Path(path)) else 1
        if args == ['app']:
            for path in ('/api/health', '/api/csv-pipeline/v1/operations?limit=1'):
                with urllib.request.urlopen(f'http://127.0.0.1:8000{path}', timeout=3) as response:
                    if response.status != 200:
                        return 1
            return 0
    except (OSError, ValueError):
        pass
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
