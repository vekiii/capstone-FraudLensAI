"""Isolated live HTTP/container verification, not a browser/peer/model check.

Defaults to csv-t051-t053 on loopback 18080; CI may select a csv-verify-* project.
Starts/stops/recreates only that project; never deletes volumes or user data.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
PROJECT = 'csv-t051-t053'
BASE = 'http://127.0.0.1:18080'
PREFIX = BASE + '/api/csv-pipeline/v1'
DOCKER = ['docker', '--config', str(ROOT / '.cache/docker')]
COMPOSE = [*DOCKER, 'compose', '--project-name', PROJECT, '-f',
           str(ROOT / 'infra/csv-pipeline/compose.yaml')]
OUTPUT: Path | None = None


def configure(argv: list[str] | None = None) -> None:
    global PROJECT, BASE, PREFIX, COMPOSE, OUTPUT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', default='csv-t051-t053')
    parser.add_argument('--port', type=int, default=18080)
    parser.add_argument('--image', default='fraudlens-csv-pipeline:t051-t053')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args(argv)
    if args.project != 'csv-t051-t053' and not re.fullmatch(r'csv-verify-[a-z0-9-]{1,40}', args.project):
        parser.error('use csv-t051-t053 or an isolated csv-verify-* project')
    if not 1024 <= args.port <= 65535:
        parser.error('use an unprivileged loopback port between 1024 and 65535')
    if args.output and not args.output.resolve().is_relative_to((ROOT / '.cache').resolve()):
        parser.error('verification receipts must stay under the ignored .cache directory')
    PROJECT, BASE = args.project, f'http://127.0.0.1:{args.port}'
    PREFIX = BASE + '/api/csv-pipeline/v1'
    COMPOSE = [*DOCKER, 'compose', '--project-name', PROJECT, '-f',
               str(ROOT / 'infra/csv-pipeline/compose.yaml')]
    OUTPUT = args.output.resolve() if args.output else None
    os.environ.update(CSV_PIPELINE_PORT=str(args.port), CSV_PIPELINE_IMAGE=args.image)


def command(args: list[str]) -> str:
    result = subprocess.run(args, cwd=ROOT, check=True, capture_output=True, text=True, timeout=100)
    return result.stdout


def get(path: str) -> dict:
    with urllib.request.urlopen(PREFIX + path, timeout=5) as response:
        return json.load(response)


def upload(name: str, key: str) -> dict:
    request = urllib.request.Request(PREFIX + '/uploads', data=(ROOT / 'data/fixtures/csv_pipeline' / name).read_bytes(),
        headers={'Content-Type': 'text/csv', 'Origin': BASE, 'X-FraudLens-Client': 'csv-ui-v1',
                 'Idempotency-Key': key, 'X-CSV-Schema': 'csv-transactions-v1', 'X-Synthetic-Data': 'true'},
        method='POST')
    with urllib.request.urlopen(request, timeout=5) as response:
        assert response.status in {200, 202}
        return json.load(response)


def completed(job_id: str) -> dict:
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        job = get('/jobs/' + job_id)
        if job['status'] == 'succeeded':
            return job
        assert job['status'] in {'queued', 'running'}, job['status']
        time.sleep(0.2)
    raise AssertionError('bounded quality journey did not complete')


def verify() -> None:
    configuration = json.loads(command([*COMPOSE, 'config', '--format', 'json']))
    assert set(configuration['services']) == {'app', 'worker'}
    assert configuration['services']['app']['image'] == configuration['services']['worker']['image']
    image = configuration['services']['app']['image']
    inspected_image = json.loads(command([*DOCKER, 'image', 'inspect', image]))[0]
    assert len(configuration['volumes']) == 1
    for name in ('app', 'worker'):
        service = configuration['services'][name]
        assert service['user'] == '10001:10001' and service['read_only'] is True
        assert len(service['volumes']) == 1 and service['volumes'][0]['type'] == 'volume'
        assert service['environment']['APP_MODE'] == 'fixture'
    assert configuration['services']['app']['ports'][0]['host_ip'] == '127.0.0.1'
    with urllib.request.urlopen(BASE + '/data', timeout=5) as response:
        assert response.status == 200 and b'<html' in response.read().lower()
    with urllib.request.urlopen(BASE + '/api/cases', timeout=5) as response:
        assert response.status == 200
    with urllib.request.urlopen(BASE + '/api/simulation/scenarios', timeout=5) as response:
        assert response.status == 200
    try:
        urllib.request.urlopen(BASE + '/api/not-an-endpoint', timeout=5)
    except urllib.error.HTTPError as response:
        assert response.code == 404 and response.headers['Content-Type'].startswith('application/json')
    else:
        raise AssertionError('API fallback contract changed')
    first = completed(upload('mixed.csv', str(uuid4()))['job_id'])
    quality = get('/datasets/' + first['dataset_id'] + '/quality')
    assert quality['counts'] == {'source_count': 4, 'accepted_count': 1, 'rejected_count': 2, 'duplicate_count': 1}
    command([*COMPOSE, 'stop', 'worker'])
    key = str(uuid4())
    queued = upload('clean.csv', key)
    assert upload('clean.csv', key)['job_id'] == queued['job_id']
    time.sleep(0.5)
    assert get('/jobs/' + queued['job_id'])['status'] == 'queued'
    command([*COMPOSE, 'up', '-d', '--wait', '--wait-timeout', '60', 'worker'])
    resumed = completed(queued['job_id'])
    clean = get('/datasets/' + resumed['dataset_id'] + '/quality')
    assert clean['counts'] == {'source_count': 3, 'accepted_count': 3, 'rejected_count': 0, 'duplicate_count': 0}
    command([*COMPOSE, 'stop'])
    # Replace containers, retain the named volume and all completed records.
    command([*COMPOSE, 'up', '-d', '--force-recreate', '--wait', '--wait-timeout', '60'])
    assert get('/datasets/' + first['dataset_id'] + '/quality') == quality
    assert get('/datasets/' + resumed['dataset_id'] + '/quality') == clean
    readiness = get('/releases')
    assert readiness['model_ready'] is False and readiness['active_csv_release_id'] is None
    instances = json.loads(command([*DOCKER, 'inspect', PROJECT + '-app-1', PROJECT + '-worker-1']))
    assert instances[0]['Image'] == instances[1]['Image']
    assert instances[0]['Image'] == inspected_image['Id']
    assert all(item['Config']['User'] == '10001:10001' and item['HostConfig']['ReadonlyRootfs'] for item in instances)
    assert all(item['State']['Health']['Status'] == 'healthy' for item in instances)
    assert instances[0]['Mounts'][0]['Name'] == instances[1]['Mounts'][0]['Name']
    summary = {'scope': 'live HTTP and isolated containers, not browser/actual model',
               'checkout_commit': command(['git', 'rev-parse', 'HEAD']).strip(),
               'checkout_dirty': bool(command(['git', 'status', '--porcelain']).strip()),
               'image_revision_label': (inspected_image['Config'].get('Labels') or {}).get('org.opencontainers.image.revision'),
               'lock_sha256': {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                               for name in ('uv.lock', 'web/package-lock.json')},
               'project': PROJECT, 'image_id': instances[0]['Image'],
               'volume': instances[0]['Mounts'][0]['Name'],
               'mixed': quality['counts'], 'clean': clean['counts'],
               'worker_stopped_queued': True, 'idempotency_preserved': True,
               'container_recreation_preserved_reports': True, 'model_ready': False,
               'non_root_readonly': True, 'both_healthy': True,
               'limits_bytes': {item['Config']['Labels']['com.docker.compose.service']:
                                item['HostConfig']['Memory'] for item in instances}}
    output = OUTPUT or ROOT / '.cache' / f't053-verification-{uuid4().hex}.json'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps({'receipt': output.relative_to(ROOT).as_posix(), **summary}, indent=2))


def main(argv: list[str] | None = None) -> None:
    configure(argv)
    try:
        command([*COMPOSE, 'up', '-d', '--no-build', '--wait', '--wait-timeout', '60'])
        verify()
    finally:
        command([*COMPOSE, 'stop'])


if __name__ == '__main__':
    main()
