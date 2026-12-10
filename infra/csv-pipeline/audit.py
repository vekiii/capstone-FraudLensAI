"""Read-only tracked-file audit. Never emits file contents or private paths."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path, PurePosixPath


def forbidden_path(name: str) -> bool:
    path = PurePosixPath(name.lower())
    parts = path.parts
    blocked = {'node_modules', '__pycache__', '.cache', '.venv', '.pytest_cache',
               '.ruff_cache', 'dist', 'build', 'secrets', 'secret', 'credentials',
               'models', '.aws'}
    return (bool(blocked.intersection(parts))
            or name.lower().startswith(('data/raw/', 'data/processed/', 'data/eval/',
                                        'data/artifacts/', 'artifacts/', 'work/', 'evals/results/'))
            or (path.name.startswith('.env') and path.name != '.env.example')
            or path.suffix in {'.sqlite', '.sqlite3', '.db', '.pyc', '.pkl', '.pickle', '.joblib'}
            or name.lower() == '.codex/auth.json')


_SECRET_PATTERNS = (
    re.compile(rb'\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b'),
    re.compile(rb'\b(?:ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b'),
    re.compile(rb'\bAKIA[0-9A-Z]{16}\b'),
    re.compile(rb'\bxox[baprs]-[A-Za-z0-9-]{10,}\b'),
)


def private_key_material(content: bytes) -> bool:
    return re.search(rb'^-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----\r?$',
                     content, re.MULTILINE) is not None


def secret_material(content: bytes) -> bool:
    if private_key_material(content):
        return True
    return any(pattern.search(content) is not None for pattern in _SECRET_PATTERNS)


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    result = subprocess.run(['git', 'ls-files', '-z'], cwd=root, check=True, capture_output=True)
    names = [name for name in result.stdout.decode('utf-8').split('\0') if name]
    violations = 0
    for name in names:
        if forbidden_path(name):
            violations += 1
            continue
        path = root / name
        # Missing files are left for Git/build checks; symlinks are never followed.
        if path.is_file() and not path.is_symlink() and path.suffix.lower() in {
                '.py', '.ts', '.tsx', '.js', '.json', '.yaml', '.yml', '.toml',
                '.md', '.txt', '.pem', '.key'}:
            violations += int(secret_material(path.read_bytes()))
    subprocess.run(['git', 'check-ignore', '-q', 'data/processed/.csv-pipeline-ci-output'],
                   cwd=root, check=True)
    if violations:
        print(f'Private/generated-file audit failed: {violations} violations (contents redacted).')
        return 1
    print(f'Tracked-file privacy/generated-output audit passed ({len(names)} files).')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
