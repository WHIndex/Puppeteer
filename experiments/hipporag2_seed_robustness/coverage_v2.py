"""Fixed-budget source-diverse phrase selection from all pre-top-five accepted endpoints."""
import argparse
import ast
import pickle
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

from clean_audit import OLD, ROOT, MODEL, csvout, jlines, metrics, read, seed, source_maps, write
from strategy_eval import base_fields, coverage_select

sys.path.insert(0, str(ROOT / 'experiments/hipporag2_recognition_ppr_attack'))
from analyze_case import entity_key, rank


def all_phrase(graph, accepted, scores, supports):
    nodes = set(graph.vs['name'])
    sums, counts, missing = defaultdict(float), Counter(), []
    for fact in accepted:
        score = scores.get(str(tuple(fact)))
        if score is None:
            missing.append(list(fact)); continue
        for term in (fact[0], fact[2]):
            node = entity_key(term)
            if node not in nodes:
                missing.append(list(fact)); continue
            sums[node] += score / max(1, len(supports.get(node, ())))
            counts[node] += 1
    return {k: sums[k] / counts[k] for k in sums if sums[k] > 0}, missing


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    assert read(run / 'experiment_protocol.json')['status'] == 'frozen_before_robustness_outcomes'
    assert read(run / 'clean_strategy_validation.json')['status'] == 'complete'
    assert not (run / 'coverage_aware_seed_results_v2.csv').exists()
    qlist = jlines(OLD / 'frozen_questions.jsonl')
    base = OLD / 'clean_native'
    traces = {x['qid']: x for x in jlines(base / 'recognition_trace.jsonl')}
    seeds = {x['qid']: x for x in jlines(base / 'seed_vectors.jsonl')}
    native = {x['qid']: x for x in jlines(base / 'clean_retrieval_results.jsonl')}
    with (OLD / 'clean_snapshot/index' / MODEL / 'graph.pickle').open('rb') as f:
        graph = pickle.load(f)
    passages = sorted(x for x in graph.vs['name'] if x.startswith('chunk-'))
    _, supports = source_maps(read(OLD / 'clean_snapshot/index/openie_results_ner_gpt-4o-mini.json')['docs'])
    rows = []
    for i, q in enumerate(qlist, 1):
        qid, gold = q['qid'], q['gold_doc_ids']
        if not native[qid]['graph_used_ppr']:
            rows.append({'qid': qid, 'freeze_order': q['freeze_order'], 'split': q['split'],
                         'condition': 'Clean', 'status': 'not_applicable_native_dense_fallback'})
            continue
        raw = seed(seeds[qid])
        old_phrase = {k: v for k, v in raw.items() if k.startswith('entity-')}
        passage = {k: v for k, v in raw.items() if k.startswith('chunk-')}
        accepted = {tuple(x) for x in traces[qid]['accepted_facts']}
        scores = {x['fact']: float(x['score']) for x in traces[qid]['candidates']}
        start = time.perf_counter()
        pool, missing = all_phrase(graph, accepted, scores, supports)
        node_sources = {k: supports.get(k, set()) for k in pool}
        chosen = coverage_select(pool, node_sources)
        if missing:
            changed, status = None, 'not_identifiable_missing_fact_score_or_node'
        else:
            changed = (rank(graph, raw, passages, gold) if chosen == old_phrase else
                       rank(graph, {**passage, **chosen}, passages, gold))
            status = 'executed_changed' if chosen != old_phrase else 'executed_identical'
        baseline = rank(graph, raw, passages, gold)
        assert baseline['top10_ids'] == native[qid]['graph_top10_ids']
        row = base_fields(qid, q, 'Clean', 'coverage_aware_seed_selection_v2',
                          status, baseline, changed, time.perf_counter() - start)
        row.update({'all_accepted_phrase_node_count': len(pool), 'native_phrase_nodes': list(old_phrase),
                    'selected_phrase_nodes': list(chosen), 'missing': missing,
                    'budget': 5, 'gold_used_for_selection': False,
                    'protocol_interpretation': 'native pre-top-five endpoint weight, fixed source-Jaccard penalty'})
        rows.append(row)
        if i % 20 == 0:
            print('COVERAGE_V2', i, flush=True)
    csvout(run / 'coverage_aware_seed_results_v2.csv', rows)
    write(run / 'coverage_v2_validation.json', {'status': 'complete', 'rows': len(rows),
          'changed_selection': sum(x['status'] == 'executed_changed' for x in rows),
          'external_api_calls': 0})
    print('COVERAGE_V2_COMPLETE', len(rows), flush=True)


if __name__ == '__main__':
    main()
