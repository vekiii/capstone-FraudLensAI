"""Offline retrieval evaluation for corpus v2 (evals/retrieval-v2): BM25, dense and hybrid.

Run from the repository root (needs the `embeddings` dependency group):

    python -m fraudlens.investigation.retrieval_benchmark_v2 --store <copy of the app store>
        --config data/knowledge/fraudlens-aml-knowledge-v2/retrieval.json
        --config evals/retrieval-v2/configurations/granite-r2-hybrid.json
        --output evals/retrieval-v2/results/<name>.json [--build-missing-indexes]

The evaluation set is checked against the SHA-256 values frozen in protocol.json before
anything runs. Labels are read only here, never by runtime retrieval. Ranking metrics
use the methods' full rankings (no thresholds). The end-to-end result applies each
configuration's adequacy thresholds and K=5 exactly as the app does. Threshold sweeps are
computed on the development split only; the held-out split is reported, not tuned on.
"""
import argparse
import hashlib
import json
import platform
import re
import statistics
import time
from pathlib import Path

from fraudlens.investigation import embeddings
from fraudlens.investigation.knowledge import KnowledgeStore
from fraudlens.investigation.models import ROOT, canonical
from fraudlens.investigation.retrieval import bm25_ranked
from fraudlens.investigation.retrieval_hybrid import (
    adequate,
    candidates,
    checked_configuration,
    dense_ranked,
    query_vector,
)
from fraudlens.investigation.tools import provider_evidence

SET = ROOT / 'evals/retrieval-v2'
KS = (1, 3, 5, 10)
DEPTH = 10
LEXICAL_GRID = (0.0, 2.5, 5.0, 7.5, 10.0, None)          # None: lexical side never enough
DENSE_GRID = tuple(round(0.30 + 0.05 * i, 2) for i in range(13)) + (None,)  # 0.30 .. 0.90


def _normalized(text):
    return re.sub(r'\s+', ' ', text).casefold()


def load(root=SET):
    """Questions and labels, after checking both files against the frozen protocol."""
    root = Path(root)
    protocol = json.loads((root / 'protocol.json').read_text(encoding='utf-8'))
    for key, relative in (('questions_sha256', 'inputs/questions.json'), ('labels_sha256', 'reference/labels.json')):
        if hashlib.sha256((root / relative).read_bytes()).hexdigest() != protocol[key]:
            raise ValueError(f'{relative} does not match the frozen protocol')
    questions = json.loads((root / 'inputs/questions.json').read_text(encoding='utf-8'))['questions']
    labels = {item['id']: item for item in json.loads((root / 'reference/labels.json')
                                                       .read_text(encoding='utf-8'))['labels']}
    if [q['id'] for q in questions] != list(labels) or len(set(labels)) != len(labels):
        raise ValueError('Questions and labels do not line up')
    return protocol, questions, labels


def matches(target, passage):
    return ((target.get('doc_id') is None or passage['document']['doc_id'] == target['doc_id'])
            and (target.get('section') is None or passage['section'] == target['section'])
            and (target.get('contains') is None
                 or _normalized(target['contains']) in _normalized(passage['text'])))


def relevant_ids(label, passages):
    return {p['passage_id'] for p in passages for target in label['targets'] if matches(target, p)}


def first_relevant_rank(ranking, relevant, depth=DEPTH):
    for rank, passage_id in enumerate(ranking[:depth], 1):
        if passage_id in relevant:
            return rank
    return None


def summarize(ranks, ks=KS):
    """Hit@k and MRR@depth over answerable questions; ``ranks`` holds 1-based ranks or None."""
    n = len(ranks)
    if not n:
        return dict(n=0)
    result = dict(n=n, mrr=round(sum(1 / r for r in ranks if r) / n, 4))
    for k in ks:
        result[f'hit@{k}'] = round(sum(1 for r in ranks if r and r <= k) / n, 4)
    return result


def _percentile(values, fraction):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(fraction * len(ordered)))] if ordered else None


def sweep(rows, relevant_by_id, answerable_ids, negative_ids, guard_options=(True, False)):
    """Adequacy grid on precomputed candidates: K=5 hit rate (answerable) and rejection (negative)."""
    results = []
    for guard in guard_options:
        for lexical in LEXICAL_GRID:
            for dense in DENSE_GRID:
                if lexical is None and dense is None:
                    continue
                setting = dict(lexical_minimum=lexical,
                               dense_minimum=2.0 if dense is None else dense, dense_requires_known_term=guard)
                hit = matched = rejected = 0
                for qid, (ranked, known) in rows.items():
                    kept = adequate(ranked, known, setting)[:5]
                    if qid in answerable_ids:
                        matched += bool(kept)
                        hit += any(row['passage_id'] in relevant_by_id[qid] for row in kept)
                    elif qid in negative_ids:
                        rejected += not kept
                results.append(dict(lexical_minimum=lexical, dense_minimum=dense, known_term_guard=guard,
                                    answerable_hit5=round(hit / max(1, len(answerable_ids)), 4),
                                    answerable_matched=round(matched / max(1, len(answerable_ids)), 4),
                                    negative_rejected=round(rejected / max(1, len(negative_ids)), 4)))
    return results


def run(store_path, config_paths, build_missing=False, root=SET):
    protocol, questions, labels = load(root)
    store = KnowledgeStore(store_path, initialize=False)
    corpus = store.latest('corpus')
    if corpus != protocol['corpus_version']:
        raise ValueError(f'Store corpus {corpus} is not the protocol corpus {protocol["corpus_version"]}')
    passages = store.passages(corpus)
    configs = {}
    for path in config_paths:
        config = checked_configuration(json.loads(Path(path).read_text(encoding='utf-8')))
        name = Path(path).stem if Path(path).name != 'retrieval.json' else 'production-' + config['dense']['model'].split('/')[-1]
        index = embeddings.index_version(corpus, config['dense'])
        if not store.has_embedding_index(index):
            if not build_missing:
                raise ValueError(f'No embedding index for {name}; rerun with --build-missing-indexes')
            started = time.monotonic()
            embeddings.build_index(KnowledgeStore(store_path), corpus, config['dense'])
            print(f'built index for {name} in {time.monotonic() - started:.0f} s', flush=True)
        configs[name] = config
    answerable = [q for q in questions if labels[q['id']]['answerable']]
    relevant = {q['id']: relevant_ids(labels[q['id']], passages) for q in answerable}
    negatives = {q['id'] for q in questions if not labels[q['id']]['answerable']}
    timing = {}
    per_question = {q['id']: dict(id=q['id'], split=q['split'], category=q['category'], ranks={}, end_to_end={})
                    for q in questions}
    candidate_rows = {name: {} for name in configs}

    def timed(key, function):
        started = time.perf_counter()
        value = function()
        timing.setdefault(key, []).append(time.perf_counter() - started)
        return value

    lexical = next(iter(configs.values()))['lexical']
    for q in questions:
        row = per_question[q['id']]
        for variant in ('baseline', 'english_coverage_v5'):
            ranked = timed(f'bm25_{variant}', lambda: bm25_ranked(passages, q['query'], dict(lexical, variant=variant),
                                                                  'legacy', 0))
            row['ranks'][f'bm25_{variant}'] = first_relevant_rank([p['passage_id'] for _, p in ranked],
                                                                  relevant.get(q['id'], set()))
        for name, config in configs.items():
            vector = timed(f'query_embedding:{name}', lambda: query_vector(config['dense'], q['query']))
            dense = timed(f'dense_search:{name}', lambda: dense_ranked(store, corpus, config['dense'], q['query'],
                                                                       vector, depth=DEPTH))
            row['ranks'][f'dense:{name}'] = first_relevant_rank([pid for _, pid in dense], relevant.get(q['id'], set()))
            ranked, known = timed(f'hybrid_candidates:{name}', lambda: candidates(store, q['query'], corpus, config, vector))
            candidate_rows[name][q['id']] = (ranked, known)
            row['ranks'][f'hybrid:{name}'] = first_relevant_rank([r['passage_id'] for r in ranked],
                                                                 relevant.get(q['id'], set()))
            kept = adequate(ranked, known, config['adequacy'])[:config['maximum_results']]
            row['end_to_end'][name] = dict(
                matched=bool(kept), returned=len(kept),
                relevant_in_results=any(r['passage_id'] in relevant.get(q['id'], set()) for r in kept),
                top_similarity=max((r['similarity'] for r in ranked if r['similarity'] is not None), default=None),
                top_bm25=max((r['bm25'] for r in ranked if r['bm25'] is not None), default=None))
    methods = sorted({m for row in per_question.values() for m in row['ranks']})
    splits = ('development', 'held_out', 'all')
    in_split = lambda split, q: split == 'all' or q['split'] == split  # noqa: E731
    ranking = {split: {m: summarize([per_question[q['id']]['ranks'][m] for q in answerable if in_split(split, q)])
                       for m in methods} for split in splits}
    by_category = {split: {cat: {m: summarize([per_question[q['id']]['ranks'][m] for q in answerable
                                               if in_split(split, q) and q['category'] == cat]) for m in methods}
                           for cat in sorted({q['category'] for q in answerable})} for split in splits}
    end_to_end = {}
    for split in splits:
        for name in configs:
            a = [per_question[q['id']]['end_to_end'][name] for q in answerable if in_split(split, q)]
            n = [per_question[q['id']]['end_to_end'][name] for q in questions
                 if q['id'] in negatives and in_split(split, q)]
            end_to_end.setdefault(split, {})[name] = dict(
                answerable=len(a), answerable_hit5=round(sum(x['relevant_in_results'] for x in a) / len(a), 4),
                answerable_no_match=sum(not x['matched'] for x in a),
                negatives=len(n), negative_rejected=sum(not x['matched'] for x in n))
    development = [q for q in questions if q['split'] == 'development']
    dev_answerable = {q['id'] for q in development if q['id'] in relevant}
    dev_negative = {q['id'] for q in development if q['id'] in negatives}
    sweeps = {name: sweep({qid: rows[qid] for qid in dev_answerable | dev_negative}, relevant,
                          dev_answerable, dev_negative) for name, rows in candidate_rows.items()}
    passage_bytes = [len(canonical(provider_evidence(dict(
        evidence_id='ev_' + '0' * 32, kind='procedure', text=p['text'], facts=[], passage=p,
        returned_count=1, eligible_count=1, truncated=False)))) for p in passages]
    import torch
    return dict(
        set_id=protocol['set_id'], protocol_sha256=hashlib.sha256((Path(root) / 'protocol.json').read_bytes()).hexdigest(),
        corpus_version=corpus, configurations={name: dict(model=c['dense']['model'], revision=c['dense']['revision'],
                                                          adequacy=c['adequacy'], index_version=embeddings.index_version(corpus, c['dense']))
                                               for name, c in configs.items()},
        counts=dict(questions=len(questions), answerable=len(answerable), negatives=len(negatives),
                    development=len(development), held_out=len(questions) - len(development)),
        ranking=ranking, ranking_by_category=by_category, end_to_end=end_to_end, development_sweeps=sweeps,
        provider_bytes_per_passage=dict(median=statistics.median(passage_bytes), p90=_percentile(passage_bytes, .9),
                                        max=max(passage_bytes)),
        latency_seconds={key: dict(median=round(statistics.median(v), 4), p90=round(_percentile(v, .9), 4),
                                   max=round(max(v), 4)) for key, v in sorted(timing.items())},
        environment=dict(python=platform.python_version(), torch=torch.__version__, threads=torch.get_num_threads(),
                         cpu=platform.processor()),
        per_question=list(per_question.values()))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--store', required=True)
    parser.add_argument('--config', action='append', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--build-missing-indexes', action='store_true')
    parser.add_argument('--set', default=str(SET), help='evaluation set folder (default: evals/retrieval-v2)')
    args = parser.parse_args(argv)
    started = time.monotonic()
    result = run(args.store, args.config, args.build_missing_indexes, root=Path(args.set))
    result['total_seconds'] = round(time.monotonic() - started, 1)
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps(result, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps(dict(ranking=result['ranking'], end_to_end=result['end_to_end'],
                          total_seconds=result['total_seconds']), indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
