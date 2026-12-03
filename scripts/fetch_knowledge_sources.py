"""Download raw knowledge-source candidates listed in data/knowledge/sources/catalog.json.

Usage (from the repository root):
    python scripts/fetch_knowledge_sources.py            # download missing files
    python scripts/fetch_knowledge_sources.py --force    # re-download everything
    python scripts/fetch_knowledge_sources.py --extract  # also write plain-text copies
    python scripts/fetch_knowledge_sources.py --only fincen-sar-faqs-2025 apml-lista-indikatora-banke

Raw files go to data/raw/knowledge-sources/ (ignored by Git). A lock file with the
size and SHA-256 of every file is written to data/knowledge/sources/catalog.lock.json
so another machine can check that it holds the same bytes.

Sources marked "manual_download" (FFIEC, which serves a CAPTCHA to scripts) are not
fetched; save them from a browser as data/raw/knowledge-sources/<id>.<ext> and rerun
to record their hashes.

Downloading a source does not make it searchable. Converting, selecting sections and
human review happen before anything enters a reviewed corpus manifest.
"""
import argparse
import hashlib
import html
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / 'data/knowledge/sources/catalog.json'
LOCK = ROOT / 'data/knowledge/sources/catalog.lock.json'
USER_AGENT = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/131.0 Safari/537.36')
EXTENSIONS = {'pdf': '.pdf', 'html': '.html', 'md': '.md', 'txt': '.txt'}
BLOCK_MARKERS = ('captcha error', 'enable javascript and cookies to continue')


def quoted(url):
    """Percent-encode spaces and non-ASCII path characters; keep existing escapes."""
    parts = urllib.parse.urlsplit(url)
    path = urllib.parse.quote(parts.path, safe='/%')
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, parts.query, parts.fragment))


def download(url, attempts=8):
    """Return (bytes, final_url, content_type); retries cover the flaky local DNS."""
    last = None
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(quoted(url), headers={'User-Agent': USER_AGENT})
            with urllib.request.urlopen(request, timeout=90) as response:
                return response.read(), response.geturl(), response.headers.get('Content-Type', '')
        except urllib.error.HTTPError as error:
            if error.code in (401, 403, 404, 410):
                raise  # permanent; retrying does not help
            last = error
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            last = error
        time.sleep(min(2 + 2 * attempt, 15))
    raise last


def check(data, fmt):
    if not data:
        raise ValueError('empty response')
    head = data[:4096].decode('utf-8', 'replace').lower()
    if any(marker in head for marker in BLOCK_MARKERS):
        raise ValueError('received a CAPTCHA/block page instead of the document')
    if fmt == 'pdf' and not data.startswith(b'%PDF'):
        raise ValueError('expected a PDF, got something else')
    if fmt == 'html' and '<' not in head:
        raise ValueError('expected HTML')


def html_text(raw):
    body = re.sub(r'(?is)<(script|style)\b.*?</\1>', '', raw)
    body = re.sub(r'(?i)<br\s*/?>|</(p|div|h[1-6]|li|tr)>', '\n', body)
    text = html.unescape(re.sub(r'<[^>]+>', '', body))
    lines = [re.sub(r'[ \t]+', ' ', line).strip() for line in text.splitlines()]
    return re.sub(r'\n{3,}', '\n\n', '\n'.join(lines)).strip() + '\n'


def extract(path, fmt, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    if fmt == 'pdf':
        tool = shutil.which('pdftotext')
        if tool is None:
            return 'skipped: pdftotext not found'
        subprocess.run([tool, '-layout', '-enc', 'UTF-8', str(path), str(target)], check=True,
                       capture_output=True)
    elif fmt == 'html':
        target.write_text(html_text(path.read_text(encoding='utf-8', errors='replace')), encoding='utf-8')
    else:
        target.write_text(path.read_text(encoding='utf-8', errors='replace'), encoding='utf-8')
    return 'ok'


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--force', action='store_true', help='re-download files that already exist')
    parser.add_argument('--extract', action='store_true', help='write plain-text copies under text/')
    parser.add_argument('--only', nargs='+', metavar='ID', help='limit to these source ids')
    args = parser.parse_args()

    catalog = json.loads(CATALOG.read_text(encoding='utf-8'))
    raw_dir = ROOT / catalog['raw_directory']
    raw_dir.mkdir(parents=True, exist_ok=True)
    previous = {}
    if LOCK.exists():
        previous = {item['id']: item for item in json.loads(LOCK.read_text(encoding='utf-8'))['files']}

    sources = catalog['sources']
    if args.only:
        unknown = set(args.only) - {s['id'] for s in sources}
        if unknown:
            parser.error(f'unknown ids: {", ".join(sorted(unknown))}')
        sources = [s for s in sources if s['id'] in args.only]

    known = {s['id'] for s in catalog['sources']}
    results = {sid: item for sid, item in previous.items() if sid in known}  # drop removed sources
    failures, manual = [], []
    for source in sources:
        sid, fmt = source['id'], source['format']
        if source.get('manual_download'):
            found = sorted(p for p in raw_dir.glob(sid + '.*') if p.is_file())
            if not found:
                manual.append(sid)
                print(f'MANUAL  {sid}: save from a browser to {raw_dir.relative_to(ROOT)}/{sid}.html|.pdf')
                continue
            path = found[0]
            fmt = path.suffix.lstrip('.')
            saved_at = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).replace(microsecond=0)
            entry = dict(id=sid, file=path.name, url=source['url'], final_url=None,
                         content_type=None, manual=True,
                         retrieved_at=previous.get(sid, {}).get('retrieved_at') or saved_at.isoformat())
        else:
            path = raw_dir / (sid + EXTENSIONS[fmt])
            if path.exists() and not args.force:
                entry = dict(previous.get(sid, {}), id=sid, file=path.name, url=source['url'])
                print(f'EXISTS  {sid}')
            else:
                try:
                    data, final_url, content_type = download(source['url'])
                    check(data, fmt)
                except Exception as error:  # noqa: BLE001 - report every failure, continue
                    failures.append(sid)
                    print(f'FAILED  {sid}: {error}')
                    continue
                temporary = path.with_suffix(path.suffix + '.part')
                temporary.write_bytes(data)
                temporary.replace(path)
                entry = dict(id=sid, file=path.name, url=source['url'], final_url=final_url,
                             content_type=content_type,
                             retrieved_at=datetime.now(timezone.utc).replace(microsecond=0).isoformat())
                print(f'OK      {sid} ({len(data):,} B)')
        data = path.read_bytes()
        entry.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
        if args.extract:
            entry['text_extraction'] = extract(path, fmt, raw_dir / 'text' / (sid + '.txt'))
        results[sid] = entry

    order = [s['id'] for s in catalog['sources']]
    files = sorted(results.values(), key=lambda item: order.index(item['id']))
    LOCK.write_text(json.dumps(dict(lock_version=1, catalog_version=catalog['catalog_version'], files=files),
                               ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'\n{len(files)} recorded in {LOCK.relative_to(ROOT)}; {len(failures)} failed; '
          f'{len(manual)} need manual download.')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
