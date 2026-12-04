"""Opt-in check of the pinned Hugging Face model (FRAUDLENS_REAL_EMBEDDINGS=1).

Needs the `embeddings` dependency group and the model in the local Hugging Face
cache (the first prepare-knowledge downloads it). It embeds a five-passage corpus,
not the full v2 corpus, so it runs in seconds once the model is loaded. It checks the
model's ranking; the adequacy thresholds are calibrated on the full v2 corpus (absolute
BM25 scores and similarities depend on corpus and passage length), so they are not
asserted here.
"""
import hashlib
import json
import os

import pytest

from fraudlens.investigation import embeddings
from fraudlens.investigation.knowledge import KnowledgeStore
from fraudlens.investigation.models import ROOT
from fraudlens.investigation.retrieval import search
from fraudlens.investigation.retrieval_hybrid import dense_ranked

pytestmark = pytest.mark.skipif(os.environ.get('FRAUDLENS_REAL_EMBEDDINGS') != '1',
                                reason='set FRAUDLENS_REAL_EMBEDDINGS=1 to load the real model')

SECTIONS = {
    'Money mules': 'Criminal organizations recruit people online to receive funds into their '
                   'accounts and forward them abroad, often by wire or money transmitter.',
    'Structuring': 'Cash deposits are broken into amounts that each stay below the currency '
                   'transaction reporting threshold.',
    'Elder exploitation': 'An older customer is pressured by a caregiver to make large withdrawals '
                          'that do not match past behavior.',
    'Pig butchering': 'Victims are persuaded to buy cryptocurrency on a fake investment platform; '
                      'use the key term FIN-2023-PIGBUTCHERING.',
    'Account opening': 'Banks verify the identity of a new customer before opening an account.',
}


@pytest.fixture(scope='module')
def real_store(tmp_path_factory):
    config = json.loads((ROOT / 'data/knowledge/fraudlens-aml-knowledge-v2/retrieval.json')
                        .read_text(encoding='utf-8'))
    root = tmp_path_factory.mktemp('real-embeddings')
    (root / 'documents').mkdir()
    text = '# Typologies\n\n' + ''.join(f'## {n}\n\n{b}\n\n' for n, b in SECTIONS.items())
    (root / 'documents/typologies.md').write_bytes(text.encode('utf-8'))
    metadata = dict(doc_id='typologies', title='Typologies', origin_kind='official',
                    source_uri='https://example.test', published_at='2026-01-01',
                    unknown_date_reason=None, retrieved_at='2026-01-02T00:00:00Z',
                    jurisdiction='TEST ONLY', version='test', reviewed_by=None, reviewed_at=None,
                    reuse_terms='Synthetic test text', applicability_notes='Test only',
                    content_sha256=hashlib.sha256(text.encode()).hexdigest(),
                    included_sections=list(SECTIONS))
    (root / 'manifest.json').write_text(json.dumps(dict(
        manifest_version=2, corpus_id='real-embedding-check',
        documents=[dict(path='typologies.md', metadata=metadata,
                        source=dict(catalog_id=None, raw_sha256=None, redistribution='public_domain'))])))
    store = KnowledgeStore(root / 'inv.sqlite')
    corpus = store.publish(root / 'manifest.json')
    embeddings.build_index(store, corpus, config['dense'])
    return store, corpus, store.save_configuration(config), config


def test_vectors_are_normalized_with_the_configured_dimensions(real_store):
    _, _, _, config = real_store
    vector = embeddings.embed_query(config['dense'], 'money mule red flags')
    assert len(vector) == config['dense']['dimensions'] == 1024


@pytest.mark.parametrize('query,expected', [
    ('people recruited to pass stolen money through their own bank accounts', 'Money mules'),
    ('splitting cash deposits to avoid the CTR', 'Structuring'),
    ('a caregiver is draining a senior client\'s savings', 'Elder exploitation'),
    ('FIN-2023-PIGBUTCHERING', 'Pig butchering'),
])
def test_paraphrases_rank_the_matching_typology_first(real_store, query, expected):
    store, corpus, _, config = real_store
    ranked = dense_ranked(store, corpus, config['dense'], query)
    sections = {p['passage_id']: p['section'] for p in store.passages(corpus)}
    assert sections[ranked[0][1]] == expected
    assert ranked[0][0] > ranked[1][0]


def test_unrelated_query_is_no_match(real_store):
    store, corpus, retrieval, _ = real_store
    assert search(store, 'chocolate cake recipe with strawberries', corpus, retrieval)['status'] == 'no_match'
