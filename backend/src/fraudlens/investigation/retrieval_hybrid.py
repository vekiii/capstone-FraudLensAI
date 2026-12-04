"""Hybrid retrieval: BM25 and dense-embedding candidates fused by reciprocal rank.

1. Lexical: the existing BM25 scorer ranks passages (``lexical.candidates`` kept).
2. Dense: the query is embedded with the pinned model and compared by cosine
   similarity with every passage vector of the prepared index (``dense.candidates``).
3. Fusion: each candidate scores sum(1 / (k + rank)) over the lists it appears in.
4. Adequacy: a candidate is returned only if its BM25 score reaches
   ``adequacy.lexical_minimum`` (null: BM25 never suffices), or its cosine similarity reaches
   ``adequacy.dense_minimum`` and at least one query word occurs in the corpus
   (``adequacy.dense_requires_known_term``). Short nonsense queries such as
   "qwerty asdf" otherwise reach a high similarity through the instruction prompt
   alone. With no adequate candidate the search is ``no_match``. The thresholds were
   set on probe queries and stay heuristics until the v2 evaluation set measures them.

The returned ``score`` is the fused reciprocal-rank score, not a probability.
"""
import math

from fraudlens.investigation import embeddings
from fraudlens.investigation.knowledge import KnowledgeUnavailable
from fraudlens.investigation.models import validate
from fraudlens.investigation.retrieval import (
    ENGLISH_FUNCTION_WORDS,
    SearchResult,
    bm25_ranked,
    tokens,
)

TOP_KEYS = {'configuration_version', 'algorithm', 'status', 'corpus', 'maximum_results',
            'lexical', 'dense', 'fusion', 'adequacy', 'notes'}
LEXICAL_KEYS = {'algorithm', 'k1', 'b', 'variant', 'query_normalization', 'candidates'}
DENSE_KEYS = {'library', 'model', 'revision', 'dtype', 'dimensions', 'max_seq_length', 'normalize',
              'document_template', 'query_prompt', 'candidates'}
ADEQUACY_KEYS = {'lexical_minimum', 'dense_minimum', 'dense_requires_known_term'}
_VOCABULARY = {}
VARIANTS = ('baseline', 'english_coverage_v4', 'english_coverage_v5')


def _number(value, low, high):
    return (not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)
            and low <= value <= high)


def _count(value, low, high):
    return type(value) is int and low <= value <= high


def checked_configuration(config):
    """Raise KnowledgeUnavailable unless ``config`` is a complete hybrid configuration."""
    lexical, dense, fusion = config.get('lexical'), config.get('dense'), config.get('fusion')
    adequacy = config.get('adequacy')
    valid = (
        set(config) <= TOP_KEYS and TOP_KEYS - {'notes', 'status', 'corpus'} <= set(config)
        and config['configuration_version'] == 3 and config['algorithm'] == 'hybrid'
        and config['maximum_results'] == 5
        and isinstance(lexical, dict) and set(lexical) == LEXICAL_KEYS
        and lexical['algorithm'] == 'bm25' and lexical['k1'] == 1.2 and lexical['b'] == .75
        and lexical['variant'] in VARIANTS and lexical['query_normalization'] == 'legacy'
        and _count(lexical['candidates'], 5, 500)
        and isinstance(dense, dict) and set(dense) == DENSE_KEYS
        and dense['library'] in ('sentence-transformers', 'test-concepts')
        and isinstance(dense['model'], str) and 0 < len(dense['model']) <= 200
        and isinstance(dense['revision'], str) and len(dense['revision']) == 40
        and dense['dtype'] in ('float32', 'bfloat16', 'float16')
        and _count(dense['dimensions'], 1, 8192) and _count(dense['max_seq_length'], 16, 32768)
        and dense['normalize'] is True and isinstance(dense['query_prompt'], str)
        and len(dense['query_prompt']) <= 500
        and _count(dense['candidates'], 5, 500)
        and isinstance(adequacy, dict) and set(adequacy) == ADEQUACY_KEYS
        and (adequacy['lexical_minimum'] is None or _number(adequacy['lexical_minimum'], 0, 1000))
        and _number(adequacy['dense_minimum'], -1, 1)
        and type(adequacy['dense_requires_known_term']) is bool
        and isinstance(fusion, dict) and fusion.get('method') == 'reciprocal_rank'
        and set(fusion) == {'method', 'k'} and _count(fusion['k'], 1, 1000))
    if not valid:
        raise KnowledgeUnavailable('Retrieval configuration unavailable')
    try:
        embeddings.check_template(dense['document_template'])
    except embeddings.EmbeddingUnavailable as exc:
        raise KnowledgeUnavailable('Retrieval configuration unavailable') from exc
    return config


def query_vector(dense, query):
    try:
        return embeddings.embed_query(dense, query)
    except embeddings.EmbeddingUnavailable as exc:
        raise KnowledgeUnavailable(str(exc)) from exc


def dense_ranked(store, corpus, dense, query, vector=None, depth=None):
    """(similarity, passage_id), best first, for ``dense.candidates`` (or ``depth``) passages."""
    import numpy
    ids, matrix = store.embedding_index(embeddings.index_version(corpus, dense))
    vector = numpy.asarray(query_vector(dense, query) if vector is None else vector, dtype='<f4')
    similarities = matrix @ vector
    order = sorted(range(len(ids)), key=lambda i: (-float(similarities[i]), ids[i]))
    return [(float(similarities[i]), ids[i]) for i in order[:depth or dense['candidates']]]


def known_term(corpus, passages, query):
    """True if any non-function word of the query occurs in the corpus text."""
    if corpus not in _VOCABULARY:
        _VOCABULARY[corpus] = frozenset(term for p in passages for term in tokens(p['text']))
    return any(term in _VOCABULARY[corpus] for term in tokens(query)
               if term not in ENGLISH_FUNCTION_WORDS and len(term) > 2)


def candidates(store, query, corpus, config, vector=None):
    """Fused candidates, best first: dicts with passage_id, fused, bm25 and similarity.

    ``bm25`` / ``similarity`` are None when the passage was not in that candidate list.
    ``known_term`` says whether the query has a word that occurs in the corpus.
    """
    lexical, dense, k = config['lexical'], config['dense'], config['fusion']['k']
    passages = store.passages(corpus)
    if not passages:
        raise KnowledgeUnavailable('Empty corpus')
    rows = {}
    for rank, (score, passage) in enumerate(bm25_ranked(passages, query, lexical, 'legacy', 0)
                                            [:lexical['candidates']], 1):
        row = rows.setdefault(passage['passage_id'], dict(passage_id=passage['passage_id'], fused=0.0,
                                                          bm25=None, similarity=None))
        row['fused'] += 1 / (k + rank)
        row['bm25'] = score
    for rank, (similarity, passage_id) in enumerate(dense_ranked(store, corpus, dense, query, vector), 1):
        row = rows.setdefault(passage_id, dict(passage_id=passage_id, fused=0.0, bm25=None, similarity=None))
        row['fused'] += 1 / (k + rank)
        row['similarity'] = similarity
    ranked = sorted(rows.values(), key=lambda row: (-row['fused'], row['passage_id']))
    return ranked, known_term(corpus, passages, query)


def adequate(ranked, known, adequacy):
    """Keep candidates that pass the lexical or the dense threshold (order preserved)."""
    dense_allowed = known or not adequacy['dense_requires_known_term']
    lexical_minimum = adequacy['lexical_minimum']
    return [row for row in ranked
            if (lexical_minimum is not None and row['bm25'] is not None and row['bm25'] >= lexical_minimum)
            or (dense_allowed and row['similarity'] is not None and row['similarity'] >= adequacy['dense_minimum'])]


def hybrid_search(store, query, corpus, retrieval, config):
    checked_configuration(config)
    ranked, known = candidates(store, query, corpus, config)
    kept = adequate(ranked, known, config['adequacy'])
    passages = {p['passage_id']: p for p in store.passages(corpus)}
    limit = config['maximum_results']
    result = SearchResult(validate('SearchResult', dict(
        contract_version=1, corpus_version=corpus, retrieval_version=retrieval,
        query=query, status='matched' if kept else 'no_match',
        hits=[dict(rank=i + 1, score=row['fused'], passage=passages[row['passage_id']])
              for i, row in enumerate(kept[:limit])])))
    result.truncated = len(kept) > limit
    return result
