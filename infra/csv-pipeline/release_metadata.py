"""Create conservative compatibility fingerprints for fixture application images."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = ROOT / 'backend' / 'migrations' / 'csv_pipeline'
MODEL_CONTRACT_FILES = (
    ROOT / 'backend/src/fraudlens/scoring/model_scorer.py',
    ROOT / 'backend/src/fraudlens/scoring/artifacts.py',
    ROOT / 'backend/src/fraudlens/csv_pipeline/registry.py',
)


def fingerprint(paths: tuple[Path, ...], *, relative_to: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(path.relative_to(relative_to).as_posix().encode('utf-8'))
        digest.update(b'\0')
        digest.update(path.read_bytes())
        digest.update(b'\0')
    return digest.hexdigest()


def compatibility_fingerprints() -> tuple[str, str]:
    migrations = tuple(MIGRATIONS.glob('V*__*.sql'))
    if not migrations or any(not path.is_file() for path in MODEL_CONTRACT_FILES):
        raise RuntimeError('Database migrations or model contract sources are missing.')
    return (
        fingerprint(migrations, relative_to=ROOT),
        fingerprint(MODEL_CONTRACT_FILES, relative_to=ROOT),
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--version', required=True)
    parser.add_argument('--github-output', type=Path)
    args = parser.parse_args()
    db_schema, model_contract = compatibility_fingerprints()
    output = (
        f'version={args.version}\n'
        f'db_schema={db_schema}\n'
        f'model_contract={model_contract}\n'
    )
    if args.github_output:
        with args.github_output.open('a', encoding='utf-8') as stream:
            stream.write(output)
    else:
        print(output, end='')


if __name__ == '__main__':
    main()
