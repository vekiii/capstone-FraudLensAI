"""T050 reproducible API/process supplement; this is NOT a browser drill.

Run from repository root with PYTHONPATH=backend/src and locked Python.
All generated inputs, DBs, aggregates and receipts stay under ignored .cache.
No label, model, calibration or evaluation inputs are accessed.
"""
from __future__ import annotations

import csv
import io
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from fraudlens.csv_pipeline.worker import CsvPipelineWorker
from fraudlens.main import create_app

API = '/api/csv-pipeline/v1'
HEADERS = {'origin': 'http://127.0.0.1:5173', 'x-fraudlens-client': 'csv-ui-v1'}


def worker(*args: str) -> dict:
    completed = subprocess.run(
        [sys.executable, '-m', 'fraudlens.csv_pipeline.cli', *args],
        capture_output=True, text=True, check=True, timeout=45,
    )
    return json.loads(completed.stdout)


def source(prefix: str, amount: int) -> bytes:
    output = io.StringIO(newline='')
    writer = csv.writer(output)
    writer.writerow(['event_id', 'timestamp', 'sender_bank', 'sender_account', 'receiver_bank',
                     'receiver_account', 'amount_received', 'receiving_currency', 'amount_paid',
                     'payment_currency', 'payment_format'])
    for index in range(1001):
        stamp = '2024-01-01T00:00:00Z' if index == 0 else '2024-01-03T00:00:00Z'
        writer.writerow([f'{prefix}-{index}', stamp, 'S', f'S-{index}', 'R', f'R-{index}',
                         amount, 'USD', amount, 'USD', 'TRANSFER'])
    return output.getvalue().encode()


def post(client: TestClient, path: str, **kwargs) -> dict:
    response = client.post(API + path, headers={**HEADERS, 'idempotency-key': str(uuid4()),
                                              **kwargs.pop('headers', {})}, **kwargs)
    assert response.status_code == 202, (response.status_code, response.text)
    return response.json()


def prepare(client: TestClient, prefix: str, amount: int) -> str:
    uploaded = post(client, '/uploads', content=source(prefix, amount), headers={
        'content-type': 'text/csv', 'x-csv-schema': 'csv-transactions-v1', 'x-synthetic-data': 'true'})
    worker('worker', '--once')
    job = client.get(f"{API}/jobs/{uploaded['job_id']}").json()
    assert job['status'] == 'succeeded', job
    receipt = post(client, f"/datasets/{job['dataset_id']}/preparations", json={
        'coverage_start_utc': '2024-01-01T00:00:00Z', 'coverage_end_utc': '2024-01-03T00:00:00Z',
        'continuous': True, 'synthetic': True})
    worker('worker', '--once')
    run = client.get(f"{API}/runs/{receipt['run_id']}").json()
    assert run['status'] == 'complete' and run['counts']['scoreable_count'] == 1000, run
    assert run['counts']['warmup_count'] == 1
    return receipt['run_id']


def main() -> None:
    if len(sys.argv) == 3 and sys.argv[1] == '--hold-lease':
        # Fault injection: claim a real lease, signal the parent, then be killed.
        lease = CsvPipelineWorker.from_settings().repository.claim_next()
        assert lease is not None
        marker = Path(sys.argv[2])
        temporary = marker.with_suffix('.tmp')
        temporary.write_text(str(lease.job_id), encoding='ascii')
        temporary.replace(marker)
        time.sleep(120)
        return
    cache = Path('.cache').resolve()
    cache.mkdir(exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix='t050-', dir=cache))
    os.environ.update(CSV_PIPELINE_ENABLED='true', CSV_PIPELINE_DATABASE=str(root / 'pipeline.sqlite'),
                      CSV_PIPELINE_STORAGE_ROOT=str(root / 'blobs'), CSV_PIPELINE_OPERATOR_ROOT=str(root))
    vocabulary = root / 'vocabulary.json'
    vocabulary.write_text(json.dumps({'current_payment_currency': ['USD'],
                                     'current_payment_format': ['TRANSFER']}), encoding='utf-8')
    with TestClient(create_app()) as client:
        baseline = prepare(client, 'baseline', 1)
        stable_run = prepare(client, 'stable', 1)
        shifted_run = prepare(client, 'shifted', 100)
        reference = worker('register-reference', '--reference-id', str(uuid4()),
                           '--preparation-id', baseline, '--vocabulary-json', str(vocabulary),
                           '--approval-ref', 't050-invented-reference-approval')
        stable_request = post(client, f'/runs/{stable_run}/monitoring',
                              json={'reference_id': reference['reference_id']})
        worker('worker', '--once')
        stable = client.get(f"{API}/monitoring/{stable_request['monitoring_id']}").json()
        assert stable['status'] == 'complete' and stable['report']['warning'] is False, stable
        assert all(field['distance'] == 0 for field in stable['report']['fields'].values())
        shifted_request = post(client, f'/runs/{shifted_run}/monitoring',
                               json={'reference_id': reference['reference_id']})
        assert client.get(f"{API}/monitoring/{shifted_request['monitoring_id']}").json()['status'] == 'queued'
        marker = root / 'claimed.txt'
        process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--hold-lease', str(marker)],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + 15
            while not marker.exists() and process.poll() is None and time.monotonic() < deadline:
                time.sleep(0.05)
            assert marker.exists(), 'owned fault worker did not claim a lease'
            assert marker.read_text() == shifted_request['job_id']
            assert client.get(f"{API}/monitoring/{shifted_request['monitoring_id']}").json()['status'] == 'running'
        finally:
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=10)
    print('Owned lease holder terminated. API closed; waiting 61s for real lease expiry.', flush=True)
    time.sleep(61)
    with TestClient(create_app()) as restarted:
        pending = restarted.get(f"{API}/monitoring/{shifted_request['monitoring_id']}").json()
        assert pending['status'] == 'running' and pending['report'] is None
        worker('worker', '--once')
        shifted = restarted.get(f"{API}/monitoring/{shifted_request['monitoring_id']}").json()
        assert shifted['status'] == 'complete' and shifted['report']['warning'] is True, shifted
        assert shifted['report']['fields']['current_amount_paid_log1p']['distance'] == 1
        job = restarted.get(f"{API}/jobs/{shifted_request['job_id']}").json()
        assert job['attempt'] == 2 and job['status'] == 'succeeded', job
        preserved = restarted.get(f"{API}/monitoring/{stable_request['monitoring_id']}").json()
        assert preserved == stable
        operations = restarted.get(API + '/operations?limit=20').json()
        assert operations['queue_size'] == 0 and operations['retried_count'] == 1
        assert all(r['report']['performance']['metrics'] is None for r in [stable, shifted])
        for name, value in [('stable', stable), ('shifted', shifted), ('operations', operations)]:
            (root / f'{name}.json').write_text(json.dumps(value, sort_keys=True), encoding='utf-8')
        summary = {'browser_verified': False, 'source_records_per_batch': 1001,
                   'warmup_per_batch': 1, 'eligible_per_batch': 1000,
                   'policy': reference['policy_version'], 'policy_digest': reference['policy_digest'],
                   'versions': reference['versions'],
                   'stable_distances': {k: v['distance'] for k, v in stable['report']['fields'].items()},
                   'shifted_distances': {k: v['distance'] for k, v in shifted['report']['fields'].items()},
                   'restart_attempt': job['attempt'], 'queue_size': operations['queue_size'],
                   'retried_count': operations['retried_count'], 'error_counts': operations['error_counts'],
                   'stage_durations': operations['stage_durations'],
                   'stable_digest_preserved': preserved['report']['semantic_digest'] == stable['report']['semantic_digest'],
                   'performance': shifted['report']['performance'], 'actual_labels_accessed': False}
        (root / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
        print(json.dumps({'receipts_root': root.relative_to(Path.cwd()).as_posix(), **summary}, indent=2))


if __name__ == '__main__':
    main()
