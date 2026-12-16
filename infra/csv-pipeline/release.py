"""Deploy a digest-pinned fixture image and roll back only in a disposable Compose project."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / 'infra/csv-pipeline/compose.staging.yaml'
SMOKE = ROOT / 'infra/csv-pipeline/staging_smoke.py'
VERSION_RE = re.compile(r'^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$')
SHA_RE = re.compile(r'^sha256:[0-9a-f]{64}$')
LABELS = {
    'version': 'org.opencontainers.image.version',
    'db_schema': 'org.fraudlens.database-schema.sha256',
    'model_contract': 'org.fraudlens.model-contract.sha256',
}


class ReleaseError(RuntimeError):
    pass


def validate_release(version: str, image: str) -> None:
    if not VERSION_RE.fullmatch(version):
        raise ReleaseError(f'Invalid application version {version!r}; expected vMAJOR.MINOR.PATCH.')
    if '@' not in image or not SHA_RE.fullmatch(image.rsplit('@', 1)[1]):
        raise ReleaseError('Application image must be pinned by a full sha256 digest.')


def run(command: list[str], *, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    print('+ ' + ' '.join(command), flush=True)
    return subprocess.run(command, cwd=ROOT, env=env, text=True, check=False)


def image_labels(image: str) -> dict[str, str]:
    result = subprocess.run(
        ['docker', 'image', 'inspect', image, '--format', '{{json .Config.Labels}}'],
        cwd=ROOT, text=True, capture_output=True, check=False,
    )
    if result.returncode:
        raise ReleaseError(f'Cannot inspect image metadata for {image}: {result.stderr.strip()}')
    try:
        labels = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise ReleaseError(f'Image metadata is unreadable for {image}.') from error
    if not isinstance(labels, dict):
        raise ReleaseError(f'Image metadata is missing for {image}.')
    return {key: str(labels.get(label, '')) for key, label in LABELS.items()}


def check_compatibility(previous_version: str, previous: dict[str, str],
                        candidate_version: str, candidate: dict[str, str]) -> None:
    for version, labels in ((previous_version, previous), (candidate_version, candidate)):
        if labels['version'] != version:
            raise ReleaseError(f'{version} does not match the image version label {labels["version"]!r}.')
        if (not re.fullmatch(r'[0-9a-f]{64}', labels['db_schema'])
                or not re.fullmatch(r'[0-9a-f]{64}', labels['model_contract'])):
            raise ReleaseError(f'{version} lacks database-schema or model-contract metadata; refusing deployment.')
    if previous['db_schema'] != candidate['db_schema']:
        raise ReleaseError('Database schema fingerprints differ; rollback compatibility is unproven.')
    if previous['model_contract'] != candidate['model_contract']:
        raise ReleaseError('Model contract fingerprints differ; model artifact compatibility is unproven.')
    print('Compatibility verified: both images have identical migration and model-contract fingerprints.')


def compose_args(args: argparse.Namespace, override: Path | None = None) -> list[str]:
    command = ['docker', 'compose', '--project-name', args.project,
               '--file', str(COMPOSE)]
    if override:
        command += ['--file', str(override)]
    return command


def deployment_env(args: argparse.Namespace, image: str) -> dict[str, str]:
    env = os.environ.copy()
    env.update({
        'CSV_PIPELINE_IMAGE': image,
        'CSV_PIPELINE_RUNTIME_ENV_FILE': str(ROOT / 'infra/csv-pipeline/staging.env.example'),
        'CSV_PIPELINE_STAGING_PORT': args.port,
    })
    return env


def write_record(path: Path, record: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', required=True)
    parser.add_argument('--image', required=True, help='Immutable image reference, repository@sha256:...')
    parser.add_argument('--previous-version', required=True)
    parser.add_argument('--previous-image', required=True)
    parser.add_argument('--project', required=True)
    parser.add_argument('--port', default='18082')
    parser.add_argument('--record', type=Path, required=True)
    parser.add_argument('--fail-candidate-health', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--expect-rollback', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()

    record: dict[str, object] = {
        'started_at_utc': datetime.now(timezone.utc).isoformat(),
        'previous_successful_version': args.previous_version,
        'previous_successful_image': args.previous_image,
        'requested_version': args.version,
        'requested_image': args.image,
        'environment': 'disposable-synthetic-compose',
        'status': 'preflight_failed',
    }
    try:
        if os.environ.get('GITHUB_ACTIONS') != 'true':
            raise ReleaseError('This release exercise is restricted to a disposable GitHub-hosted runner.')
        validate_release(args.version, args.image)
        validate_release(args.previous_version, args.previous_image)
        if not re.fullmatch(r'fraudlens-release-[a-zA-Z0-9-]{1,48}', args.project):
            raise ReleaseError('Compose project must use the isolated fraudlens-release-* prefix.')
        if not re.fullmatch(r'[0-9]{4,5}', args.port):
            raise ReleaseError('Use an explicit local-only staging port.')

        check_compatibility(args.previous_version, image_labels(args.previous_image),
                            args.version, image_labels(args.image))
        record['compatibility'] = 'verified'
        record['status'] = 'deploying'
        write_record(args.record, record)

        overlay: Path | None = None
        if args.fail_candidate_health:
            overlay = args.record.with_name('force-unhealthy.compose.yaml')
            overlay.write_text(
                'services:\n  app:\n    healthcheck:\n      test: [CMD, \'false\']\n',
                encoding='utf-8',
            )

        print(f'Deploying {args.version} ({args.image}) to disposable project {args.project}.')
        env = deployment_env(args, args.image)
        candidate = run(compose_args(args, overlay) + ['up', '--detach', '--no-build', '--wait', '--wait-timeout', '90'], env=env)
        if args.fail_candidate_health and candidate.returncode == 0:
            record['status'] = 'drill_failed'
            raise ReleaseError('Deliberate unhealthy check unexpectedly passed; rollback drill is invalid.')
        if candidate.returncode == 0 and not args.fail_candidate_health:
            smoke = run([sys.executable, str(SMOKE), '--base', f'http://127.0.0.1:{args.port}',
                         '--output', str(args.record.with_name('release-smoke.json'))])
            candidate = smoke
        if candidate.returncode == 0:
            record['status'] = 'deployed'
            record['active_version'] = args.version
            print(f'Deployment healthy: {args.version}.')
            return 0

        print(f'Deployment or smoke check failed for {args.version}; checking the recorded previous version.')
        run(compose_args(args, overlay) + ['logs', '--no-color', '--timestamps', '--tail=200'], env=env)
        if overlay:
            overlay.unlink(missing_ok=True)
        rollback = run(compose_args(args) + ['up', '--detach', '--no-build', '--wait', '--wait-timeout', '90'],
                       env=deployment_env(args, args.previous_image))
        if rollback.returncode == 0:
            record['status'] = 'rolled_back'
            record['active_version'] = args.previous_version
            record['failed_version'] = args.version
            print(f'Rollback healthy: restored {args.previous_version} ({args.previous_image}).')
            if args.expect_rollback:
                return 0
        else:
            run(compose_args(args) + ['logs', '--no-color', '--timestamps', '--tail=200'],
                env=deployment_env(args, args.previous_image))
            record['status'] = 'rollback_failed'
            record['active_version'] = 'unknown'
            raise ReleaseError('Rollback health check failed; stop and follow the documented manual recovery procedure.')
        return 1
    except ReleaseError as error:
        record['error'] = str(error)
        print(f'Release stopped safely: {error}', file=sys.stderr)
        return 2
    finally:
        record['finished_at_utc'] = datetime.now(timezone.utc).isoformat()
        project = getattr(args, 'project', '')
        cleanup_failed = False
        if os.environ.get('GITHUB_ACTIONS') == 'true' and re.fullmatch(r'fraudlens-release-[a-zA-Z0-9-]{1,48}', project):
            cleanup = run(compose_args(args) + ['down', '--volumes', '--remove-orphans'],
                          env=deployment_env(args, args.image))
            if cleanup.returncode:
                print('Disposable Compose cleanup failed; review runner logs immediately.', file=sys.stderr)
                record['status'] = 'cleanup_failed'
                record['error'] = 'Disposable Compose cleanup failed; runner cleanup needs operator review.'
                cleanup_failed = True
        write_record(args.record, record)
        summary = os.environ.get('GITHUB_STEP_SUMMARY')
        if summary:
            with open(summary, 'a', encoding='utf-8') as stream:
                stream.write('## Disposable release result\n\n')
                stream.write(f'- Requested: `{args.version}` at `{args.image}`\n')
                stream.write(f'- Previous successful version: `{args.previous_version}` at `{args.previous_image}`\n')
                stream.write(f'- Outcome: **{record["status"]}**\n')
                if 'error' in record:
                    stream.write(f'- Detail: {record["error"]}\n')
        if cleanup_failed:
            raise SystemExit(3)


if __name__ == '__main__':
    raise SystemExit(main())
