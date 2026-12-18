"""Opt-in local fixture delivery drill. Owns only csv-t054-t056 on port 18081.

Keeps its temporary volume, stopped-state backup and receipts. Never publishes,
mounts models, deletes state, or applies an operator migration/downgrade.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
PROJECT = 'csv-t054-t056'
BASE = 'http://127.0.0.1:18081'
DOCKER = ['docker', '--config', str(ROOT / '.cache/docker')]
COMPOSE = [*DOCKER, 'compose', '-p', PROJECT, '-f', str(ROOT / 'infra/csv-pipeline/compose.yaml')]
OUTPUT = ROOT / '.cache' / ('t056-delivery-' + uuid4().hex)


def command(args: list[str]) -> str:
    return subprocess.run(args, cwd=ROOT, capture_output=True, text=True,
                          check=True, timeout=100).stdout.strip()


def get(path: str) -> dict:
    with urllib.request.urlopen(BASE + '/api/csv-pipeline/v1' + path, timeout=5) as response:
        return json.load(response)


def upload(name: str) -> dict:
    request = urllib.request.Request(
        BASE + '/api/csv-pipeline/v1/uploads',
        data=(ROOT / 'data/fixtures/csv_pipeline' / name).read_bytes(),
        headers={'Content-Type': 'text/csv', 'Origin': BASE,
                 'X-FraudLens-Client': 'csv-ui-v1', 'Idempotency-Key': uuid4().hex,
                 'X-CSV-Schema': 'csv-transactions-v1', 'X-Synthetic-Data': 'true'},
        method='POST')
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.load(response)


def completed(job_id: str) -> dict:
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        job = get('/jobs/' + job_id)
        if job['status'] == 'succeeded':
            return job
        assert job['status'] in {'queued', 'running'}, job
        time.sleep(0.2)
    raise AssertionError('40 second quality deadline')


def schema(image: str) -> dict:
    code = ('import hashlib,json,pathlib; '
            'p=pathlib.Path("/app/backend/migrations/csv_pipeline"); '
            'print(json.dumps({f.name:hashlib.sha256(f.read_bytes()).hexdigest() '
            'for f in sorted(p.glob("*.sql"))}))')
    return json.loads(command([*DOCKER, 'run', '--rm', '--network', 'none', '--read-only',
                               '--entrypoint', 'python', image, '-c', code]))


def start(image: str) -> None:
    os.environ['CSV_PIPELINE_IMAGE'] = image
    command([*COMPOSE, 'up', '-d', '--no-build', '--force-recreate', '--wait', '--wait-timeout', '60'])


def history_digest() -> dict:
    code = ('import hashlib,json,pathlib,sqlite3; '
            'root=pathlib.Path("/var/lib/fraudlens"); '
            'db=sqlite3.connect("file:/var/lib/fraudlens/db/pipeline.sqlite?mode=ro",uri=True); '
            'print(json.dumps({"database_history":hashlib.sha256("\\n".join(db.iterdump()).encode()).hexdigest(),'
            '"blobs":{p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() '
            'for p in sorted((root/"blobs").rglob("*")) if p.is_file()}}))')
    return json.loads(command([*COMPOSE, 'exec', '-T', 'app', 'python', '-c', code]))


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate', required=True, help='inspected local immutable image ID')
    parser.add_argument('--prior', required=True, help='inspected compatible local immutable image ID')
    args = parser.parse_args()
    for image in (args.candidate, args.prior):
        assert image.startswith('sha256:') and len(image) == 71
        assert command([*DOCKER, 'image', 'inspect', image, '--format', '{{.Id}}']) == image
    candidate_schema, prior_schema = schema(args.candidate), schema(args.prior)
    assert candidate_schema and candidate_schema == prior_schema, 'stop: migration sets/bytes differ'
    os.environ.update(CSV_PIPELINE_PORT='18081', CSV_PIPELINE_IMAGE=args.candidate)
    OUTPUT.mkdir(parents=True)
    try:
        start(args.candidate)
        mixed = completed(upload('mixed.csv')['job_id'])
        report_path = '/datasets/' + mixed['dataset_id'] + '/quality'
        quality = get(report_path)
        assert quality['counts'] == {'source_count': 4, 'accepted_count': 1, 'rejected_count': 2, 'duplicate_count': 1}
        command([*COMPOSE, 'stop', 'worker'])
        queued = upload('clean.csv')
        assert get('/jobs/' + queued['job_id'])['status'] == 'queued'
        command([*COMPOSE, 'up', '-d', '--no-build', '--wait', '--wait-timeout', '60', 'worker'])
        recovered = completed(queued['job_id'])
        clean_path = '/datasets/' + recovered['dataset_id'] + '/quality'
        clean = get(clean_path)
        assert clean['counts']['accepted_count'] == 3
        before_release = get('/releases')
        before_history = history_digest()
        assert before_release['active_csv_release_id'] is None and not before_release['model_ready']
        # Quiesce both writers before copying the full DB/WAL/blob state.
        command([*COMPOSE, 'stop'])
        command([*DOCKER, 'cp', PROJECT + '-app-1:/var/lib/fraudlens', str(OUTPUT / 'backup')])
        backup = {p.relative_to(OUTPUT / 'backup').as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in (OUTPUT / 'backup').rglob('*') if p.is_file()}
        assert any(name.endswith('pipeline.sqlite') for name in backup)
        import sqlite3
        with sqlite3.connect(f'file:{(OUTPUT / "backup/db/pipeline.sqlite").as_posix()}?mode=ro', uri=True) as connection:
            assert connection.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
            applied = sorted(row[0] for row in connection.execute('SELECT version FROM csv_pipeline_schema_migrations'))
        assert applied == sorted(candidate_schema), 'stop: live schema differs from both images'
        for image in (args.prior, args.candidate):
            start(image)
            assert get(report_path) == quality and get(clean_path) == clean
            assert get('/releases') == before_release
            assert history_digest() == before_history, 'database history or blobs changed during image switch'
            instances = json.loads(command([*DOCKER, 'inspect', PROJECT + '-app-1', PROJECT + '-worker-1']))
            assert all(item['Image'] == image and item['State']['Health']['Status'] == 'healthy' for item in instances)
            assert all(item['Mounts'][0]['Name'] == PROJECT + '_pipeline-state' for item in instances)
            command([*COMPOSE, 'stop'])
        receipt = {'scope': 'single workstation fixture delivery/recovery; not peer/model/calibration verification',
                   'commit_base': command(['git', 'rev-parse', 'HEAD']), 'candidate_image_id': args.candidate,
                   'prior_image_id': args.prior, 'project': PROJECT, 'volume': PROJECT + '_pipeline-state',
                   'migration_sha256': candidate_schema, 'applied_migrations': applied,
                   'locks': {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest()
                             for p in ('uv.lock', 'web/package-lock.json')},
                   'release': before_release, 'backup_sha256': backup, 'preserved_history': before_history,
                   'quality': quality, 'clean': clean, 'queued_worker_recovery': True,
                   'rollback_and_reactivation_preserve_reports': True, 'both_images_healthy': True,
                   'data_deleted': False, 'remote_published': False}
        (OUTPUT / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
        print(json.dumps({'receipt': str(OUTPUT / 'receipt.json'), **receipt}, indent=2))
    finally:
        command([*COMPOSE, 'stop'])


if __name__ == '__main__':
    main()
