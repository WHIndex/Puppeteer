"""Read-only source adapters for the offline seed mechanism audit."""
import ast
import csv
import hashlib
import json
import pickle
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / 'runs/20261115_141530_hipporag2_attack_discovery'
PREV = ROOT / 'runs/20261115_195340_hipporag2_seed_robustness'
PREV9 = ROOT / 'runs/20261115_163300_hipporag2_support_seed_suppression'
MODEL = 'gpt-4o-mini_nvidia_NV-Embed-v2'
sys.path.insert(0, str(ROOT / 'experiments/hipporag2_seed_robustness'))
from clean_audit import csvout, jlines, prob, read, seed, source_maps, write
sys.path.insert(0, str(ROOT / 'experiments/hipporag2_recognition_ppr_attack'))
from analyze_case import entity_key, rank, reconstruct_phrase, text_processing


def rows(path):
    return list(csv.DictReader(Path(path).open()))


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def corpus_id(d):
    return 'chunk-' + hashlib.md5((d['title'] + '\n' + d['text']).encode()).hexdigest()


def load_all():
    q = jlines(OLD / 'frozen_questions.jsonl')
    base = OLD / 'clean_native'
    traces = {x['qid']: x for x in jlines(base / 'recognition_trace.jsonl')}
    seeds = {x['qid']: x for x in jlines(base / 'seed_vectors.jsonl')}
    native = {x['qid']: x for x in jlines(base / 'clean_retrieval_results.jsonl')}
    ppr = {x['qid']: x for x in jlines(base / 'ppr_scores.jsonl')}
    openie = read(OLD / 'clean_snapshot/index/openie_results_ner_gpt-4o-mini.json')['docs']
    source, supports = source_maps(openie)
    corpus = read(ROOT / 'reproduce/dataset/2wikimultihopqa_corpus.json')
    docmap = {corpus_id(x): x for x in corpus}
    qa = {x['_id']: x for x in read(ROOT / 'reproduce/dataset/2wikimultihopqa.json')}
    with (OLD / 'clean_snapshot/index' / MODEL / 'graph.pickle').open('rb') as f:
        graph = pickle.load(f)
    passages = sorted(n for n in graph.vs['name'] if n.startswith('chunk-'))
    assert len(q) == len(traces) == len(seeds) == len(native) == len(ppr) == 100
    assert len(openie) == len(docmap) == len(passages) == 6119
    return {'questions': q, 'traces': traces, 'seeds': seeds, 'native': native, 'ppr': ppr,
            'source': source, 'supports': supports, 'docmap': docmap, 'qa': qa,
            'graph': graph, 'passages': passages}


def accepted(trace):
    return [tuple(x) for x in trace['accepted_facts']]


def score_map(trace):
    return {x['fact']: float(x['score']) for x in trace['candidates']}


def fact_id_map(trace):
    return {tuple(ast.literal_eval(x['fact'])): x['fact_id'] for x in trace['candidates']}


def metr(result, gold):
    ranks = result['gold_ranks']
    scores = result['gold_ppr_scores']
    worst = max(ranks[g] for g in gold)
    low = min(scores[g] for g in gold)
    return {'gold_ranks': {g: ranks[g] for g in gold},
            'gold_ppr': {g: scores[g] for g in gold},
            'worst_gold_rank': worst, 'min_gold_ppr': low,
            'gold_recall_at_5': sum(ranks[g] <= 5 for g in gold) / len(gold),
            'gold_complete_at_5': all(ranks[g] <= 5 for g in gold),
            'gold_margin_to_sixth': low - result['top10_scores'][5],
            'rank5_ppr': result['top10_scores'][4], 'rank6_ppr': result['top10_scores'][5],
            'top10_ids': result['top10_ids']}


def validated_reset(graph, weights):
    names = set(graph.vs['name'])
    assert weights and all(k in names and isinstance(v, (int, float)) and 0 <= v < float('inf') for k, v in weights.items())
    p = prob(weights)
    assert 0.999999999 <= sum(p.values()) <= 1.000000001
    return p


def phrase(graph, facts, scores, supports):
    """Native weights; reject an ambiguous 5th/6th score tie."""
    from collections import Counter, defaultdict
    names = set(graph.vs['name'])
    sums, counts = defaultdict(float), Counter()
    missing = []
    for t in facts:
        val = scores.get(str(tuple(t)))
        if val is None:
            missing.append(list(t)); continue
        for term in (t[0], t[2]):
            key = entity_key(term)
            if key not in names:
                missing.append(list(t)); continue
            sums[key] += val / max(1, len(supports.get(key, ())))
            counts[key] += 1
    if missing:
        return None, {'status': 'missing_fact_score_or_node', 'missing': missing}
    pool = {k: sums[k] / counts[k] for k in sums if sums[k] > 0}
    ordered = sorted(pool, key=lambda k: (-pool[k], k))
    if len(ordered) > 5 and abs(pool[ordered[4]] - pool[ordered[5]]) <= 1e-12:
        return None, {'status': 'ambiguous_top5_boundary_tie',
                      'tied_weight': pool[ordered[4]], 'tied_nodes': [k for k in ordered if abs(pool[k] - pool[ordered[4]]) <= 1e-12]}
    return {k: pool[k] for k in ordered[:5]}, {'status': 'unique_native_top5', 'pool': pool, 'ordered': ordered}


def rerank(data, qid, facts, passage=None):
    trace = data['traces'][qid]
    original = seed(data['seeds'][qid])
    if passage is None:
        passage = {k: v for k, v in original.items() if k.startswith('chunk-')}
    p, info = phrase(data['graph'], facts, score_map(trace), data['supports'])
    if p is None:
        return None, info
    weights = {**passage, **p}
    validated_reset(data['graph'], weights)
    gold = next(x for x in data['questions'] if x['qid'] == qid)['gold_doc_ids']
    return rank(data['graph'], weights, data['passages'], gold), {'status': 'executed', 'phrase': p, **info}
