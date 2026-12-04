"""Hybrid retrieval: BM25 and dense-embedding candidates fused by reciprocal rank.

1. Lexical: the existing BM25 scorer ranks passages (``lexical.candidates`` kept).
2. Dense: the query is embedded with the pinned model and compared by cosine
   similarity with every passage vector of the prepared index (``dense.candidates``).
3. Fusion: each candidate scores sum(1 / (k + rank)) over the lists it appears in.
4. Adequacy: a candidate is returned only if its BM25 score reaches
   ``adequacy.lexical_minimum``, or its cosine similarity reaches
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
        and _number(adequacy['lexical_minimum'], 0, 1000) and _number(adequacy['dense_minimum'], -1, 1)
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


def dense_ranked(store, corpus, dense, query):
    """(similarity, passage_id) for the best ``dense.candidates`` passages."""
    import numpy
    ids, matrix = store.embedding_index(embeddings.index_version(corpus, dense))
    try:
        vector = numpy.asarray(embeddings.embed_query(dense, query), dtype='<f4')
    except embeddings.EmbeddingUnavailable as exc:
        raise KnowledgeUnavailable(str(exc)) from exc
    similarities = matrix @ vector
    order = sorted(range(len(ids)), key=lambda i: (-float(similarities[i]), ids[i]))
    return [(float(similarities[i]), ids[i]) for i in order[:dense['candidates']]]


def known_term(corpus, passages, query):
    """True if any non-function word of the query occurs in the corpus text."""
    if corpus not in _VOCABULARY:
        _VOCABULARY[corpus] = frozenset(term for p in passages for term in tokens(p['text']))
    return any(term in _VOCABULARY[corpus] for term in tokens(query)
               if term not in ENGLISH_FUNCTION_WORDS and len(term) > 2)


def hybrid_search(store, query, corpus, retrieval, config):
    checked_configuration(config)
    lexical, dense, k = config['lexical'], config['dense'], config['fusion']['k']
    adequacy = config['adequacy']
    passages = {p['passage_id']: p for p in store.passages(corpus)}
    if not passages:
        raise KnowledgeUnavailable('Empty corpus')
    lexical_ranked = bm25_ranked(list(passages.values()), query, lexical, 'legacy', 0)
    lexical_ranked = lexical_ranked[:lexical['candidates']]
    dense_list = dense_ranked(store, corpus, dense, query)
    dense_allowed = not adequacy['dense_requires_known_term'] or known_term(
        corpus, list(passages.values()), query)
    fused, adequate = {}, set()
    for rank, (score, passage) in enumerate(lexical_ranked, 1):
        fused[passage['passage_id']] = fused.get(passage['passage_id'], 0.0) + 1 / (k + rank)
        if score >= adequacy['lexical_minimum']:
            adequate.add(passage['passage_id'])
    for rank, (similarity, passage_id) in enumerate(dense_list, 1):
        fused[passage_id] = fused.get(passage_id, 0.0) + 1 / (k + rank)
        if dense_allowed and similarity >= adequacy['dense_minimum']:
            adequate.add(passage_id)
    ranked = sorted(((score, pid) for pid, score in fused.items() if pid in adequate),
                    key=lambda item: (-item[0], item[1]))
    result = SearchResult(validate('SearchResult', dict(
        contract_version=1, corpus_version=corpus, retrieval_version=retrieval,
        query=query, status='matched' if ranked else 'no_match',
        hits=[dict(rank=i + 1, score=score, passage=passages[pid])
              for i, (score, pid) in enumerate(ranked[:config['maximum_results']])])))
    result.truncated = len(ranked) > config['maximum_results']
    return result
