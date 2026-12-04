"""Metric and relevance rules of the retrieval-v2 evaluation (no model, no store)."""
import hashlib
import json

import pytest

from fraudlens.investigation import retrieval_benchmark_v2 as bench

PASSAGE = dict(passage_id='p1', section='Red Flags', text='Funds   are sent to a\nShell Company abroad.',
               document=dict(doc_id='advisory'))


@pytest.mark.parametrize('target,expected', [
    (dict(doc_id='advisory'), True),
    (dict(doc_id='advisory', section='Red Flags'), True),
    (dict(doc_id='advisory', section='Red Flags', contains='shell company'), True),  # case/whitespace
    (dict(doc_id='advisory', contains='sent to a shell'), True),
    (dict(doc_id='advisory', section='Overview'), False),
    (dict(doc_id='other'), False),
    (dict(contains='trust'), False),
])
def test_relevance_matching(target, expected):
    assert bench.matches(target, PASSAGE) is expected


def test_first_relevant_rank_and_summary():
    assert bench.first_relevant_rank(['a', 'b', 'c'], {'c'}) == 3
    assert bench.first_relevant_rank(['a', 'b', 'c'], {'z'}) is None
    assert bench.first_relevant_rank(['a'] * 10 + ['z'], {'z'}) is None  # beyond depth 10
    summary = bench.summarize([1, 3, None, 6])
    assert summary == {'n': 4, 'mrr': round((1 + 1 / 3 + 1 / 6) / 4, 4), 'hit@1': 0.25, 'hit@3': 0.5,
                       'hit@5': 0.5, 'hit@10': 0.75}


def test_sweep_counts_hits_and_rejections():
    rows = {'q1': ([dict(passage_id='p1', fused=.1, bm25=8.0, similarity=.4)], True),
            'q2': ([dict(passage_id='p9', fused=.1, bm25=None, similarity=.7)], False)}
    result = bench.sweep(rows, {'q1': {'p1'}}, {'q1'}, {'q2'}, guard_options=(True,))
    by = {(r['lexical_minimum'], r['dense_minimum']): r for r in result}
    assert by[(5.0, 0.5)] == dict(lexical_minimum=5.0, dense_minimum=0.5, known_term_guard=True,
                                  answerable_hit5=1.0, answerable_matched=1.0, negative_rejected=1.0)
    assert by[(10.0, 0.5)]['answerable_hit5'] == 0.0   # 8.0 < 10 and similarity .4 < .5


def test_load_rejects_changed_files(tmp_path):
    (tmp_path / 'inputs').mkdir()
    (tmp_path / 'reference').mkdir()
    (tmp_path / 'inputs/questions.json').write_text(json.dumps({'questions': [{'id': 'Q1'}]}))
    (tmp_path / 'reference/labels.json').write_text(json.dumps({'labels': [{'id': 'Q1'}]}))
    digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()  # noqa: E731
    protocol = dict(questions_sha256=digest(tmp_path / 'inputs/questions.json'),
                    labels_sha256=digest(tmp_path / 'reference/labels.json'))
    (tmp_path / 'protocol.json').write_text(json.dumps(protocol))
    assert bench.load(tmp_path)[1] == [{'id': 'Q1'}]
    (tmp_path / 'reference/labels.json').write_text(json.dumps({'labels': [{'id': 'Q1', 'x': 1}]}))
    with pytest.raises(ValueError):
        bench.load(tmp_path)


def test_repository_set_is_frozen_and_consistent():
    protocol, questions, labels = bench.load()
    assert protocol['corpus_id'] == 'fraudlens-aml-knowledge-v2'
    assert {q['split'] for q in questions} == {'development', 'held_out'}
    assert all(labels[q['id']]['answerable'] == bool(labels[q['id']]['targets']) for q in questions)
    assert all('targets' not in q and 'answerable' not in q for q in questions), 'inputs carry no labels'
