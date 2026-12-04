"""Embedding index and hybrid (BM25 + dense) retrieval over manifest v2 corpora.

A deterministic concept embedder stands in for the Hugging Face model, so these
tests need no download or network. It maps words to shared concept dimensions,
which lets a paraphrase match a passage that has none of the query's words.
"""
import copy
import hashlib
import json
import sqlite3

import pytest
from conftest import DIMENSIONS  # the shared test embedder lives in conftest

from fraudlens.investigation import embeddings
from fraudlens.investigation.knowledge import KnowledgeStore, KnowledgeUnavailable
from fraudlens.investigation.models import ROOT, validate
from fraudlens.investigation.retrieval import search

HYBRID = {
    'configuration_version': 3,
    'algorithm': 'hybrid',
    'status': 'test',
    'corpus': 'test-corpus-v2',
    'maximum_results': 5,
    'lexical': {'algorithm': 'bm25', 'k1': 1.2, 'b': 0.75, 'variant': 'english_coverage_v5',
                'query_normalization': 'legacy', 'candidates': 50},
    'dense': {'library': 'test-concepts', 'model': 'test/concepts', 'revision': '0' * 40, 'dtype': 'float32',
              'dimensions': DIMENSIONS, 'max_seq_length': 512, 'normalize': True,
              'document_template': '{title}\n{headings}\n\n{text}',
              'query_prompt': 'Query: ', 'candidates': 50},
    'fusion': {'method': 'reciprocal_rank', 'k': 60},
    'adequacy': {'lexical_minimum': 1.0, 'dense_minimum': 0.6, 'dense_requires_known_term': True},
}

SECTIONS = {
    'Money mules': 'Criminals often use a person recruited online to move funds between accounts '
                   'and send the money abroad by wire.',
    'Structuring': 'Cash deposits are split so that each stays below the reporting threshold.',
    'Elder exploitation': 'Older customers may be pressured by a caregiver to withdraw savings.',
    'Pig butchering': 'Victims buy cryptocurrency on a fake platform; key term FIN-2023-PIGBUTCHERING.',
    'Other': 'General text about account opening procedures and customer identification.',
}


@pytest.fixture
def hybrid_store(tmp_path, concept_embedder):
    root = tmp_path / 'corpus'
    (root / 'documents').mkdir(parents=True)
    text = '# Typologies\n\n' + ''.join(f'## {name}\n\n{body}\n\n' for name, body in SECTIONS.items())
    (root / 'documents/typologies.md').write_bytes(text.encode('utf-8'))
    metadata = dict(doc_id='typologies', title='Typologies test document', origin_kind='official',
                    source_uri='https://example.test/typologies', published_at='2026-01-01',
                    unknown_date_reason=None, retrieved_at='2026-01-02T00:00:00Z',
                    jurisdiction='TEST ONLY', version='test', reviewed_by=None, reviewed_at=None,
                    reuse_terms='Synthetic test text', applicability_notes='Test only',
                    content_sha256=hashlib.sha256(text.encode()).hexdigest(),
                    included_sections=list(SECTIONS))
    manifest = root / 'manifest.json'
    manifest.write_text(json.dumps(dict(
        manifest_version=2, corpus_id='test-corpus-v2',
        documents=[dict(path='typologies.md', metadata=metadata,
                        source=dict(catalog_id=None, raw_sha256=None, redistribution='public_domain'))])))
    store = KnowledgeStore(tmp_path / 'inv.sqlite')
    corpus = store.publish(manifest)
    retrieval = store.save_configuration(HYBRID)
    index = embeddings.build_index(store, corpus, HYBRID['dense'])
    return store, corpus, retrieval, index


def sections(result):
    return [hit['passage']['section'] for hit in result['hits']]


# ---------------------------------------------------------------- the index

def test_index_has_one_normalized_vector_per_passage_and_is_reused(hybrid_store, concept_embedder):
    store, corpus, _, index = hybrid_store
    ids, matrix = store.embedding_index(index)
    passages = store.passages(corpus)
    assert ids == [p['passage_id'] for p in passages]
    assert len(matrix) == len(passages) and all(len(row) == DIMENSIONS for row in matrix)
    assert all(abs(sum(v * v for v in row) - 1) < 1e-5 for row in matrix)
    calls = len(concept_embedder)
    assert embeddings.build_index(store, corpus, HYBRID['dense']) == index
    assert len(concept_embedder) == calls, 'an existing index is not recomputed'
    with sqlite3.connect(store.repository.path) as db, pytest.raises(sqlite3.DatabaseError):
        db.execute('UPDATE passage_embeddings SET vector=? WHERE index_version=?', (b'', index))


def test_index_identity_follows_model_and_text_but_not_search_settings():
    dense = HYBRID['dense']
    base = embeddings.index_version('corpus_' + 'a' * 64, dense)
    assert base == embeddings.index_version('corpus_' + 'a' * 64,
                                            dict(dense, candidates=10, query_prompt='Other: '))
    for change in ({'revision': '1' * 40}, {'model': 'test/other'}, {'document_template': '{text}'},
                   {'max_seq_length': 256}, {'dtype': 'bfloat16'}):
        assert embeddings.index_version('corpus_' + 'a' * 64, dict(dense, **change)) != base
    assert embeddings.index_version('corpus_' + 'b' * 64, dense) != base


def test_document_text_carries_title_and_heading_path():
    passage = dict(text='Body text.', section='Red Flags', document=dict(title='Advisory'))
    text = embeddings.document_text(passage, dict(heading_path=['Red Flags', 'Funds Transfers']),
                                    HYBRID['dense']['document_template'])
    assert text == 'Advisory\nRed Flags > Funds Transfers\n\nBody text.'
    assert embeddings.document_text(passage, None, '{title}\n{headings}\n\n{text}') == \
        'Advisory\nRed Flags\n\nBody text.'


# ----------------------------------------------------------------- the search

def test_paraphrase_is_found_by_the_dense_side(hybrid_store):
    store, corpus, retrieval, _ = hybrid_store
    result = search(store, 'intermediary recruits', corpus, retrieval)
    validate('SearchResult', dict(result))
    assert result['status'] == 'matched' and sections(result)[0] == 'Money mules'
    assert all(hit['score'] > 0 for hit in result['hits'])


def test_exact_term_is_found_by_the_lexical_side(hybrid_store):
    store, corpus, retrieval, _ = hybrid_store
    result = search(store, 'FIN-2023-PIGBUTCHERING', corpus, retrieval)
    assert result['status'] == 'matched' and sections(result) == ['Pig butchering']


def test_unrelated_query_is_no_match(hybrid_store):
    store, corpus, retrieval, _ = hybrid_store
    result = search(store, 'nomatchxyz', corpus, retrieval)
    assert result['status'] == 'no_match' and result['hits'] == []


def test_dense_match_needs_a_query_word_known_to_the_corpus(hybrid_store):
    """A query of unknown words can still be close in vector space (here: same hashed
    dimension as 'Other'); without any known word it must not match on similarity alone."""
    store, corpus, retrieval, _ = hybrid_store
    config = store.configuration(retrieval)
    loose = store.save_configuration(dict(config, adequacy=dict(config['adequacy'], dense_minimum=-1)))
    assert search(store, 'zzqx', corpus, loose)['status'] == 'no_match'
    unguarded = store.save_configuration(dict(config, adequacy=dict(
        config['adequacy'], dense_minimum=-1, dense_requires_known_term=False)))
    assert search(store, 'zzqx', corpus, unguarded)['status'] == 'matched'


def test_results_are_fused_ranked_and_deterministic(hybrid_store):
    store, corpus, retrieval, _ = hybrid_store
    first = search(store, 'elderly senior customers', corpus, retrieval)
    assert first == search(store, 'elderly senior customers', corpus, retrieval)
    assert [hit['rank'] for hit in first['hits']] == list(range(1, len(first['hits']) + 1))
    scores = [hit['score'] for hit in first['hits']]
    assert scores == sorted(scores, reverse=True)
    assert sections(first)[0] == 'Elder exploitation'


def test_missing_index_is_unavailable(tmp_path, hybrid_store):
    store, corpus, _, _ = hybrid_store
    other = store.save_configuration(dict(HYBRID, dense=dict(HYBRID['dense'], revision='9' * 40)))
    with pytest.raises(KnowledgeUnavailable):
        search(store, 'structuring', corpus, other)


@pytest.mark.parametrize('change', [
    ('fusion', 'method', 'sum'), ('fusion', 'k', 0), ('dense', 'dimensions', 0),
    ('adequacy', 'dense_minimum', 1.5), ('dense', 'document_template', '{unknown}'),
    ('adequacy', 'dense_requires_known_term', 'yes'), ('adequacy', 'lexical_minimum', -1),
    ('lexical', 'k1', 2.0), ('lexical', 'variant', 'other'), (None, 'maximum_results', 10),
    ('dense', 'candidates', 0), (None, 'unexpected', True),
])
def test_invalid_hybrid_configuration_is_unavailable(hybrid_store, change):
    store, corpus, _, _ = hybrid_store
    section, key, value = change
    config = copy.deepcopy(HYBRID)
    (config[section] if section else config)[key] = value
    with pytest.raises(KnowledgeUnavailable):
        search(store, 'structuring', corpus, store.save_configuration(config))


def test_version_one_bm25_configuration_still_uses_bm25(knowledge_factory, tmp_path, concept_embedder):
    store = KnowledgeStore(tmp_path / 'v1.sqlite')
    corpus = store.publish(knowledge_factory('missing evidence money'))
    config = json.loads((ROOT / 'data/knowledge/fraudlens-aml-knowledge-v1/retrieval.json').read_text())
    result = search(store, 'missing evidence', corpus, store.save_configuration(config))
    assert result['status'] == 'matched'
    assert concept_embedder == [], 'BM25 configurations never load an embedder'


def test_repository_v2_retrieval_configuration_is_hybrid():
    config = json.loads((ROOT / 'data/knowledge/fraudlens-aml-knowledge-v2/retrieval.json')
                        .read_text(encoding='utf-8'))
    assert config['algorithm'] == 'hybrid' and config['maximum_results'] == 5
    assert config['dense']['model'] == 'Qwen/Qwen3-Embedding-0.6B'
    assert len(config['dense']['revision']) == 40
    from fraudlens.investigation.retrieval_hybrid import checked_configuration
    checked_configuration(config)


# -------------------------------------------------------- preparing the store

def test_prepare_knowledge_builds_the_index_for_a_hybrid_configuration(hybrid_store, tmp_path, capsys):
    from fraudlens.investigation.cli import main
    store, corpus, _, _ = hybrid_store
    manifest = next((tmp_path / 'corpus').glob('manifest.json'))
    config = tmp_path / 'hybrid.json'
    config.write_text(json.dumps(dict(HYBRID, dense=dict(HYBRID['dense'], revision='5' * 40))))
    fresh = tmp_path / 'fresh.sqlite'
    assert main(['prepare-knowledge', '--manifest', str(manifest), '--retrieval', str(config),
                 '--store', str(fresh)]) == 0
    output = capsys.readouterr().out
    assert 'Embedding index:' in output
    prepared = KnowledgeStore(fresh)
    retrieval = prepared.latest('retrieval')
    assert search(prepared, 'structuring threshold', prepared.latest('corpus'), retrieval)['status'] == 'matched'


def test_null_lexical_minimum_makes_the_dense_threshold_the_only_gate(hybrid_store):
    """Adequacy from similarity alone: a strong BM25 match below the dense threshold is not returned."""
    store, corpus, retrieval, _ = hybrid_store
    config = store.configuration(retrieval)
    dense_only = store.save_configuration(dict(config, adequacy=dict(config['adequacy'], lexical_minimum=None,
                                                                     dense_minimum=0.99)))
    assert search(store, 'FIN-2023-PIGBUTCHERING', corpus, retrieval)['status'] == 'matched'
    assert search(store, 'FIN-2023-PIGBUTCHERING', corpus, dense_only)['status'] == 'no_match'
