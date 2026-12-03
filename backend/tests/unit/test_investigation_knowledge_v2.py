"""Manifest v2 and chunker v2: heading-aware passages over the expanded corpus."""
import hashlib
import json

import pytest

from fraudlens.investigation.chunking import CHUNKER_V2, chunk_section
from fraudlens.investigation.knowledge import KnowledgeStore, stage
from fraudlens.investigation.models import ROOT, validate

REVIEW = dict(status='reviewed', reviewed_by='SYNTHETIC TEST REVIEWER',
              reviewed_at='2026-01-03T00:00:00Z', notes=None)
PENDING = dict(status='pending', reviewed_by=None, reviewed_at=None, notes=None)
PARAGRAPH = ('Funds move through several accounts within a day and leave the bank by wire. '
             'The customer gives no business reason for the activity. ') * 3


def document_text(sections):
    parts = ['# Test document', '', 'Source: synthetic test text.', '']
    for name, body in sections.items():
        parts += [f'## {name}', '', body, '']
    return '\n'.join(parts)


@pytest.fixture
def corpus_v2(tmp_path):
    """Write a small manifest v2 corpus; returns a function that (re)builds it."""
    root = tmp_path / 'corpus-v2'

    def build(documents=None, status='draft', review=PENDING, mutate=None):
        documents = documents or {
            'red-flags': {'Overview': PARAGRAPH + 'Cash deposits stay just below the structuring threshold.',
                          'Indicators': '\n\n'.join(f'### Group {i}\n\n- {PARAGRAPH}' for i in range(4))},
            'local/licensed': {'Scope': PARAGRAPH},
        }
        entries = []
        for relative, sections in documents.items():
            path = root / 'documents' / f'{relative}.md'
            path.parent.mkdir(parents=True, exist_ok=True)
            text = document_text(sections)
            path.write_bytes(text.encode('utf-8'))
            licensed = relative.startswith('local/')
            entries.append(dict(
                path=f'{relative}.md',
                source=dict(catalog_id=relative.split('/')[-1], raw_sha256='a' * 64,
                            redistribution='licensed' if licensed else 'public_domain'),
                review=dict(review),
                metadata=dict(
                    doc_id=relative.split('/')[-1], title='Test document', origin_kind='official',
                    source_uri='https://example.test/source', published_at='2026-01-01',
                    unknown_date_reason=None, retrieved_at='2026-01-02T00:00:00Z',
                    jurisdiction='TEST ONLY', version='source-sha256:' + 'a' * 64,
                    reuse_terms='Synthetic test text', applicability_notes='Test only',
                    content_sha256=hashlib.sha256(text.encode('utf-8')).hexdigest(),
                    included_sections=list(sections))))
        value = dict(manifest_version=2, corpus_id='test-corpus-v2', status=status, documents=entries)
        if mutate:
            mutate(value)
        manifest = root / 'manifest.json'
        manifest.write_text(json.dumps(value), encoding='utf-8')
        return manifest

    return build


# ------------------------------------------------------------------- chunker

def test_chunks_are_exact_bounded_and_cover_the_section():
    body = '\n\n'.join([PARAGRAPH] * 6 + ['### Subsection', PARAGRAPH * 2, 'x' * 4000, PARAGRAPH])
    chunks = chunk_section('\n' + body + '\n\n')
    assert len(chunks) > 3
    for chunk in chunks:
        assert chunk['text'] == ('\n' + body + '\n\n')[chunk['start']:chunk['end']]
        assert chunk['text'] == chunk['text'].strip()
        assert len(chunk['text']) <= CHUNKER_V2['maximum_characters']
    # Every non-whitespace character is in exactly one chunk, in order.
    assert ''.join(c['text'] for c in chunks).replace(' ', '').replace('\n', '') == \
        body.replace(' ', '').replace('\n', '')
    assert [c['start'] for c in chunks] == sorted(c['start'] for c in chunks)


def test_subsection_headings_start_passages_and_are_never_left_dangling():
    body = '\n\n'.join(f'### Group {i}\n\n{PARAGRAPH}' for i in range(5))
    chunks = chunk_section(body)
    assert len(chunks) == 5
    for i, chunk in enumerate(chunks):
        assert chunk['text'].startswith(f'### Group {i}\n')
        assert chunk['subsection'] == f'Group {i}'
        assert not chunk['text'].rstrip().splitlines()[-1].startswith('#')


def test_small_subsections_are_merged_and_small_tail_joins_previous():
    body = '\n\n'.join(f'### Question {i}\n\nShort answer {i}.' for i in range(6))
    chunks = chunk_section(body)
    assert len(chunks) == 1
    assert chunks[0]['subsection'] == 'Question 0'
    tail = chunk_section(PARAGRAPH * 2 + '\n\nLast words.')
    assert tail[-1]['text'].endswith('Last words.') and len(tail[-1]['text']) > len('Last words.')


def test_chunker_is_deterministic_and_rejects_bad_parameters():
    body = '\n\n'.join([PARAGRAPH] * 10)
    assert chunk_section(body) == chunk_section(body)
    with pytest.raises(ValueError):
        chunk_section(body, dict(CHUNKER_V2, maximum_characters=CHUNKER_V2['target_characters'] - 1))
    with pytest.raises(ValueError):
        chunk_section(body, dict(CHUNKER_V2, maximum_characters=2401))


# ------------------------------------------------------------------ manifest

def test_draft_manifest_stages_with_heading_context(corpus_v2):
    corpus = stage(corpus_v2())
    assert corpus['status'] == 'draft'
    assert corpus['chunker'] == CHUNKER_V2
    passages = corpus['passages']
    assert {p['document']['doc_id'] for p in passages} == {'red-flags', 'licensed'}
    assert all(p['document']['reviewed_by'] is None for p in passages)
    indicators = [p for p in passages if p['section'] == 'Indicators']
    assert len(indicators) == 4
    for passage in passages:
        context = corpus['passage_context'][passage['passage_id']]
        assert context['heading_path'][0] == passage['section']
        source = (corpus_v2().parent / 'documents').glob('**/*.md')
        assert any(path.read_text(encoding='utf-8')[context['start']:context['end']] == passage['text']
                   for path in source)
        assert passage['content_sha256'] == hashlib.sha256(passage['text'].encode()).hexdigest()
    assert sorted(corpus['passage_context'][p['passage_id']]['heading_path'][1] for p in indicators) == \
        [f'Group {i}' for i in range(4)]
    assert stage(corpus_v2()) == corpus


def test_draft_is_not_published_but_reviewed_v2_publishes_and_is_searchable(corpus_v2, tmp_path):
    store = KnowledgeStore(tmp_path / 'inv.sqlite')
    with pytest.raises(ValueError):
        store.publish(corpus_v2())
    manifest = corpus_v2(status='reviewed', review=REVIEW)
    version = store.publish(manifest)
    passages = store.passages(version)
    assert passages == stage(manifest)['passages']
    for passage in passages:
        validate('Passage', passage)
    from fraudlens.investigation.retrieval import search
    config = json.loads((ROOT / 'data/knowledge/fraudlens-aml-knowledge-v1/retrieval.json').read_text())
    result = search(store, 'structuring threshold', version, store.save_configuration(config))
    assert result['status'] == 'matched' and result['hits']


@pytest.mark.parametrize('kind', [
    'reviewed_status_with_pending_document', 'pending_with_reviewer', 'reviewed_without_reviewer',
    'review_before_retrieval', 'licensed_outside_local', 'public_inside_local', 'hash',
    'missing_section', 'empty_sections', 'reviewer_in_metadata', 'unknown_key', 'traversal',
    'duplicate_doc', 'missing_file', 'version_one_shape'])
def test_invalid_v2_manifest(corpus_v2, kind):
    def mutate(value):
        first, second = value['documents']
        if kind == 'reviewed_status_with_pending_document':
            value['status'] = 'reviewed'
        elif kind == 'pending_with_reviewer':
            first['review']['reviewed_by'] = 'Someone'
        elif kind == 'reviewed_without_reviewer':
            first['review'] = dict(REVIEW, reviewed_by=' ')
        elif kind == 'review_before_retrieval':
            first['review'] = dict(REVIEW, reviewed_at='2025-12-31T00:00:00Z')
        elif kind == 'licensed_outside_local':
            first['source']['redistribution'] = 'licensed'
        elif kind == 'public_inside_local':
            second['source']['redistribution'] = 'public_domain'
        elif kind == 'hash':
            first['metadata']['content_sha256'] = '0' * 64
        elif kind == 'missing_section':
            first['metadata']['included_sections'].append('Not there')
        elif kind == 'empty_sections':
            first['metadata']['included_sections'] = []
        elif kind == 'reviewer_in_metadata':
            first['metadata']['reviewed_by'] = 'Someone'
        elif kind == 'unknown_key':
            first['extra'] = True
        elif kind == 'traversal':
            first['path'] = '../manifest.json'
        elif kind == 'duplicate_doc':
            second['metadata']['doc_id'] = first['metadata']['doc_id']
        elif kind == 'missing_file':
            second['path'] = 'local/not-converted.md'
        elif kind == 'version_one_shape':
            value['manifest_version'] = 1
    with pytest.raises(ValueError):
        stage(corpus_v2(mutate=mutate))


def test_passage_identity_changes_with_chunker_and_review(corpus_v2):
    draft = stage(corpus_v2())
    reviewed = stage(corpus_v2(status='reviewed', review=REVIEW))
    assert draft['corpus_version'] != reviewed['corpus_version']
    assert {p['text'] for p in draft['passages']} == {p['text'] for p in reviewed['passages']}


def test_version_one_manifest_is_unchanged(knowledge_factory):
    corpus = stage(knowledge_factory())
    assert 'status' not in corpus and corpus['chunker']['version'] == 1


V2_MANIFEST = ROOT / 'data/knowledge/fraudlens-aml-knowledge-v2/manifest.json'


@pytest.mark.skipif(not V2_MANIFEST.exists(), reason='corpus v2 manifest not built')
def test_repository_v2_manifest_stages():
    value = json.loads(V2_MANIFEST.read_text(encoding='utf-8'))
    missing = [e['path'] for e in value['documents']
               if not (V2_MANIFEST.parent / 'documents' / e['path']).exists()]
    if missing:
        pytest.skip(f'licensed documents not converted locally: {missing}')
    corpus = stage(V2_MANIFEST)
    assert corpus['status'] in ('draft', 'reviewed')
    assert len(corpus['passages']) > 200
    assert len({p['passage_id'] for p in corpus['passages']}) == len(corpus['passages'])
    assert all(len(p['text']) <= CHUNKER_V2['maximum_characters'] for p in corpus['passages'])
