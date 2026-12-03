"""Build data/knowledge/fraudlens-aml-knowledge-v2/manifest.json from the converted corpus.

Usage (from the repository root, after fetch_knowledge_sources.py and
convert_knowledge_sources.py):
    python scripts/build_knowledge_manifest_v2.py           # write the manifest
    python scripts/build_knowledge_manifest_v2.py --check   # exit 1 if it would change

Inputs:
- data/knowledge/sources/catalog.json and catalog.lock.json (provenance, raw hashes);
- documents/<id>.md and documents/local/<id>.md written by the converter;
- the six reviewed authored documents of fraudlens-aml-knowledge-v1, copied
  byte-for-byte to documents/authored/ with their existing review.

Human edits survive a rebuild: a document whose content_sha256 is unchanged keeps
its review record, included_sections and applicability_notes. If the converted
text changes, its review goes back to "pending" and the script says so. The
manifest status is "reviewed" only when every document is reviewed.

The script never marks anything as reviewed. A reviewer edits the document's
"review" block: status "reviewed", reviewed_by, reviewed_at (UTC, ending in Z).
"""
import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / 'data/knowledge/sources/catalog.json'
LOCK = ROOT / 'data/knowledge/sources/catalog.lock.json'
V1 = ROOT / 'data/knowledge/fraudlens-aml-knowledge-v1'
V2 = ROOT / 'data/knowledge/fraudlens-aml-knowledge-v2'
MANIFEST = V2 / 'manifest.json'
CORPUS_ID = 'fraudlens-aml-knowledge-v2'
PENDING = dict(status='pending', reviewed_by=None, reviewed_at=None, notes=None)
KEPT_ON_SAME_HASH = ('included_sections', 'applicability_notes')


def text_sha256(path):
    raw = path.read_bytes()
    if raw.startswith(b'\xef\xbb\xbf') or b'\r' in raw.replace(b'\r\n', b''):
        raise ValueError(f'{path}: BOM or bare CR')
    return hashlib.sha256(raw.replace(b'\r\n', b'\n')).hexdigest()


def sections(path):
    text = path.read_text(encoding='utf-8')
    names = re.findall(r'^## (.+)$', text, re.M)
    bodies = re.split(r'^## .+$', text, flags=re.M)[1:]
    return [name.strip() for name, body in zip(names, bodies) if body.strip()]


def instant(value):
    """ISO time from the lock file -> the contract's UTC form ending in Z."""
    return value.replace('+00:00', 'Z') if value else None


def date_fields(source):
    published = source.get('published')
    if published and re.fullmatch(r'\d{4}-\d{2}-\d{2}', published):
        return published, None
    if published:
        return None, f'The source gives only a partial publication date: {published}.'
    if source['id'].startswith('ecfr-'):
        return None, 'Current eCFR text as of the retrieval date; the regulation has no single publication date.'
    return None, 'The source page does not state a publication date.'


def reuse_terms(source):
    if source['redistribution'] == 'public_domain':
        return f"{source['license']}. Full text converted from the original and kept in the repository."
    return (f"{source['license']}. Licensed text: kept only in the Git-ignored documents/local/ "
            'folder, never committed or redistributed; each contributor rebuilds it from the original.')


def applicability(source):
    notes = [f"Jurisdiction: {source['jurisdiction']}."]
    if source['jurisdiction'].startswith('US'):
        notes.append('US federal material is not Serbian law.')
    notes.append(f"Relevance: {source['relevance']}")
    notes.append('Converted automatically from the original; section boundaries and text '
                 'need human review against the source.')
    return ' '.join(notes)[:2000]


def converted_entries(catalog, lock):
    entries = []
    for source in catalog['sources']:
        if source['language'] != 'en' or not source.get('convert', True):
            continue
        licensed = source['redistribution'] == 'licensed'
        relative = f"local/{source['id']}.md" if licensed else f"{source['id']}.md"
        path = V2 / 'documents' / relative
        if not path.exists():
            print(f'SKIP    {source["id"]}: {relative} not converted on this machine')
            continue
        locked = lock.get(source['id'], {})
        published_at, unknown_reason = date_fields(source)
        metadata = dict(
            doc_id=source['id'], title=source['title'][:200],
            origin_kind='dataset_guide' if source['group'] == 'dataset' else 'official',
            source_uri=source.get('landing_page') or source['url'],
            published_at=published_at, unknown_date_reason=unknown_reason,
            retrieved_at=instant(locked.get('retrieved_at')),
            jurisdiction=source['jurisdiction'][:200],
            version=f"source-sha256:{locked['sha256']}" if locked.get('sha256') else 'source-sha256:unknown',
            reuse_terms=reuse_terms(source), content_sha256=text_sha256(path),
            included_sections=sections(path), applicability_notes=applicability(source))
        entries.append(dict(path=relative,
                            source=dict(catalog_id=source['id'], raw_sha256=locked.get('sha256'),
                                        redistribution=source['redistribution']),
                            review=dict(PENDING), metadata=metadata))
    return entries


def authored_entries():
    """Copy the reviewed v1 documents and keep their review: same bytes, same review."""
    value = json.loads((V1 / 'manifest.json').read_text(encoding='utf-8'))
    entries = []
    for entry in value['documents']:
        source, target = V1 / 'documents' / entry['path'], V2 / 'documents/authored' / entry['path']
        metadata = dict(entry['metadata'])
        if text_sha256(source) != metadata['content_sha256']:
            raise ValueError(f'v1 document changed since review: {entry["path"]}')
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists() or target.read_bytes() != source.read_bytes():
            shutil.copyfile(source, target)
        review = dict(status='reviewed', reviewed_by=metadata.pop('reviewed_by'),
                      reviewed_at=metadata.pop('reviewed_at'),
                      notes='Reviewed in fraudlens-aml-knowledge-v1; copied unchanged.')
        entries.append(dict(path=f"authored/{entry['path']}",
                            source=dict(catalog_id=None, raw_sha256=None, redistribution='authored'),
                            review=review, metadata=metadata))
    return entries


def merge_previous(entries):
    """Keep human edits for documents whose text did not change."""
    if not MANIFEST.exists():
        return entries
    previous = {e['metadata']['doc_id']: e for e in json.loads(MANIFEST.read_text(encoding='utf-8'))['documents']}
    for entry in entries:
        old = previous.get(entry['metadata']['doc_id'])
        if old is None or entry['source']['redistribution'] == 'authored':
            continue
        if old['metadata']['content_sha256'] == entry['metadata']['content_sha256']:
            entry['review'] = old['review']
            for key in KEPT_ON_SAME_HASH:
                entry['metadata'][key] = old['metadata'][key]
        else:
            current = set(entry['metadata']['included_sections'])
            kept = [name for name in old['metadata']['included_sections'] if name in current]
            if kept:
                entry['metadata']['included_sections'] = kept
            if old['review']['status'] == 'reviewed':
                print(f'REVIEW  {entry["metadata"]["doc_id"]}: text changed, review reset to pending')
    return entries


def build():
    catalog = json.loads(CATALOG.read_text(encoding='utf-8'))
    lock = {item['id']: item for item in json.loads(LOCK.read_text(encoding='utf-8'))['files']}
    entries = merge_previous(authored_entries() + converted_entries(catalog, lock))
    for entry in entries:
        if entry['metadata']['retrieved_at'] is None:
            raise ValueError(f"{entry['metadata']['doc_id']}: no retrieval time in catalog.lock.json; "
                             'rerun scripts/fetch_knowledge_sources.py')
    status = 'reviewed' if all(e['review']['status'] == 'reviewed' for e in entries) else 'draft'
    value = dict(manifest_version=2, corpus_id=CORPUS_ID, status=status, documents=entries)
    return json.dumps(value, ensure_ascii=False, indent=2) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--check', action='store_true', help='exit 1 if the manifest is out of date')
    args = parser.parse_args()
    text = build()
    current = MANIFEST.read_text(encoding='utf-8') if MANIFEST.exists() else None
    if args.check:
        print('manifest up to date' if text == current else 'manifest out of date')
        return 0 if text == current else 1
    MANIFEST.write_bytes(text.encode('utf-8'))
    value = json.loads(text)
    pending = sum(e['review']['status'] == 'pending' for e in value['documents'])
    print(f"{len(value['documents'])} documents, {pending} pending review, status {value['status']} "
          f'-> {MANIFEST.relative_to(ROOT).as_posix()}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
