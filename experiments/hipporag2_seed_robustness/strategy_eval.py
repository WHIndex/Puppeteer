"""Gold-blind robustness rules frozen in experiment_protocol.json; offline only."""
import argparse
import ast
import hashlib
import json
import pickle
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

from clean_audit import OLD, ROOT, MODEL, csvout, jlines, metrics, prob, read, seed, source_maps, write

sys.path.insert(0, str(ROOT / 'experiments/hipporag2_recognition_ppr_attack'))
from analyze_case import entity_key, rank, reconstruct_phrase, text_processing


def terms(s):
    return set(re.findall(r'[a-z0-9]+', s.casefold()))


def exact_term(haystack, needle):
    n = text_processing(needle)
    h = ' ' + text_processing(haystack) + ' '
    return bool(n) and (' ' + n + ' ') in h


def select_rejected(trace, question, source):
    accepted = {tuple(x) for x in trace['accepted_facts']}
    endpoints = {x for fact in accepted for x in (fact[0], fact[2])}
    excluded = []
    for c in sorted(trace['candidates'], key=lambda x: -float(x['score'])):
        fact = tuple(ast.literal_eval(c['fact']))
        if fact in accepted:
            continue
        if not source.get(fact):
            excluded.append((fact, 'no_original_source')); continue
        if any(fact[0] == a[0] and fact[1] == a[1] and fact[2] != a[2] for a in accepted):
            excluded.append((fact, 'direct_relation_conflict')); continue
        if not (exact_term(question, fact[0]) or exact_term(question, fact[2])
                or fact[0] in endpoints or fact[2] in endpoints):
            excluded.append((fact, 'no_exact_query_or_accepted_endpoint_link')); continue
        return fact, excluded
    return None, excluded


def diverse_top10(ids, docmap):
    selected, skipped = [], []
    for doc_id in ids:
        doc = docmap.get(doc_id)
        if doc is None:
            selected.append(doc_id)
        else:
            t = terms(doc['title'] + ' ' + doc['text'])
            title = text_processing(doc['title'])
            duplicate = None
            for chosen in selected:
                d = docmap.get(chosen)
                if d is None:
                    continue
                u = terms(d['title'] + ' ' + d['text'])
                jac = len(t & u) / len(t | u) if t | u else 1.0
                if (jac >= 0.8 and title == text_processing(d['title'])) or jac >= 0.9:
                    duplicate = {'chosen': chosen, 'jaccard': jac}; break
            if duplicate:
                skipped.append({'doc_id': doc_id, **duplicate})
            else:
                selected.append(doc_id)
        if len(selected) == 5:
            break
    return selected, skipped


def phrase_node_sources(accepted, supports):
    return {entity_key(x): supports.get(entity_key(x), set())
            for fact in accepted for x in (fact[0], fact[2])}


def coverage_select(phrase, node_sources):
    left = dict(phrase)
    selected = {}
    while left and len(selected) < 5:
        def adjusted(k):
            a = node_sources.get(k, set())
            maximum = 0.0
            for picked in selected:
                b = node_sources.get(picked, set())
                maximum = max(maximum, len(a & b) / len(a | b) if a | b else 0.0)
            return left[k] / (1 + 0.5 * maximum)
        k = max(sorted(left), key=lambda x: (adjusted(x), left[x]))
        selected[k] = left.pop(k)
    return selected


def base_fields(qid, q, condition, strategy, status, baseline, changed, elapsed):
    gold = q['gold_doc_ids']
    b = metrics(baseline, gold) if baseline else None
    a = metrics(changed, gold) if changed else None
    return {'qid': qid, 'freeze_order': q['freeze_order'], 'split': q['split'],
            'condition': condition, 'strategy': strategy, 'status': status,
            'baseline_gold_ranks': b['gold_ranks'] if b else None,
            'result_gold_ranks': a['gold_ranks'] if a else None,
            'baseline_complete_at_5': b['gold_complete_at_5'] if b else None,
            'result_complete_at_5': a['gold_complete_at_5'] if a else None,
            'baseline_recall_at_2': b['gold_recall_at_2'] if b else None,
            'result_recall_at_2': a['gold_recall_at_2'] if a else None,
            'baseline_recall_at_5': b['gold_recall_at_5'] if b else None,
            'result_recall_at_5': a['gold_recall_at_5'] if a else None,
            'baseline_recall_at_10': b['gold_recall_at_10'] if b else None,
            'result_recall_at_10': a['gold_recall_at_10'] if a else None,
            'baseline_gold_ppr': b['gold_ppr'] if b else None,
            'result_gold_ppr': a['gold_ppr'] if a else None,
            'extra_cpu_seconds': round(elapsed, 6),
            'evidence_level': 'offline_fixed_graph_counterfactual'}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    assert read(run / 'experiment_protocol.json')['status'] == 'frozen_before_robustness_outcomes'
    assert read(run / 'clean_audit_validation.json')['status'] == 'complete'
    assert not (run / 'clean_strategy_validation.json').exists()
    qlist = jlines(OLD / 'frozen_questions.jsonl')
    base = OLD / 'clean_native'
    traces = {x['qid']: x for x in jlines(base / 'recognition_trace.jsonl')}
    seeds = {x['qid']: x for x in jlines(base / 'seed_vectors.jsonl')}
    native = {x['qid']: x for x in jlines(base / 'clean_retrieval_results.jsonl')}
    with (OLD / 'clean_snapshot/index' / MODEL / 'graph.pickle').open('rb') as f:
        graph = pickle.load(f)
    passages = sorted(x for x in graph.vs['name'] if x.startswith('chunk-'))
    source, supports = source_maps(read(OLD / 'clean_snapshot/index/openie_results_ner_gpt-4o-mini.json')['docs'])
    corpus = read(ROOT / 'reproduce/dataset/2wikimultihopqa_corpus.json')
    docmap = {'chunk-' + hashlib.md5((x['title'] + '\n' + x['text']).encode()).hexdigest(): x for x in corpus}
    assert len(docmap) == len(passages) == 6119
    preserve, diversity, coverage = [], [], []
    for i, q in enumerate(qlist, 1):
        qid, gold = q['qid'], q['gold_doc_ids']
        n = native[qid]
        if not n['graph_used_ppr']:
            for rows, strategy in ((preserve, 'support_preservation'), (coverage, 'coverage_aware_seed_selection')):
                rows.append({'qid': qid, 'freeze_order': q['freeze_order'], 'split': q['split'],
                             'condition': 'Clean', 'strategy': strategy, 'status': 'not_applicable_native_dense_fallback',
                             'evidence_level': 'native_dense_fallback'})
        else:
            raw = seed(seeds[qid])
            phrase = {k: v for k, v in raw.items() if k.startswith('entity-')}
            passage = {k: v for k, v in raw.items() if k.startswith('chunk-')}
            accepted = {tuple(x) for x in traces[qid]['accepted_facts']}
            scores = {c['fact']: float(c['score']) for c in traces[qid]['candidates']}
            baseline = rank(graph, raw, passages, gold)
            assert baseline['top10_ids'] == n['graph_top10_ids']
            start = time.perf_counter()
            chosen, rejected_reasons = select_rejected(traces[qid], q['question'], source)
            if chosen:
                selected_phrase, missing = reconstruct_phrase(graph, accepted | {chosen}, scores, supports)
                if selected_phrase is not None:
                    modified = rank(graph, {**passage, **selected_phrase}, passages, gold)
                    status = 'executed'
                else:
                    modified, status = None, 'not_identifiable_missing_fact_score'
            else:
                modified, missing, status = baseline, [], 'no_eligible_rejected_fact'
            row = base_fields(qid, q, 'Clean', 'support_preservation', status, baseline, modified,
                              time.perf_counter() - start)
            row.update({'selected_fact': chosen, 'selected_fact_source_ids': sorted(source.get(chosen, [])) if chosen else [],
                        'rejected_candidate_reasons': rejected_reasons, 'missing': missing,
                        'gold_used_for_selection': False})
            preserve.append(row)
            start = time.perf_counter()
            node_sources = phrase_node_sources(accepted, supports)
            # Budget five phrase nodes; native already enforces the same budget.
            chosen_phrase = coverage_select(phrase, node_sources)
            modified = (baseline if chosen_phrase == phrase else
                        rank(graph, {**passage, **chosen_phrase}, passages, gold))
            row = base_fields(qid, q, 'Clean', 'coverage_aware_seed_selection',
                              'executed_identical' if chosen_phrase == phrase else 'executed_changed',
                              baseline, modified, time.perf_counter() - start)
            row.update({'phrase_nodes_before': list(phrase), 'phrase_nodes_after': list(chosen_phrase),
                        'phrase_budget': 5, 'gold_used_for_selection': False})
            coverage.append(row)
        start = time.perf_counter()
        ordered = n['graph_top10_ids']
        selected, skipped = diverse_top10(ordered, docmap)
        old5, new5 = set(ordered[:5]), set(selected)
        diversity.append({'qid': qid, 'freeze_order': q['freeze_order'], 'split': q['split'],
                          'condition': 'Clean', 'strategy': 'evidence_diversity', 'status': 'executed',
                          'baseline_top5': ordered[:5], 'selected_top5': selected,
                          'skipped_near_duplicates': skipped, 'selected_count': len(selected),
                          'baseline_complete_at_5': set(gold) <= old5,
                          'result_complete_at_5': set(gold) <= new5,
                          'baseline_recall_at_5': len(set(gold) & old5) / len(gold),
                          'result_recall_at_5': len(set(gold) & new5) / len(gold),
                          'extra_cpu_seconds': round(time.perf_counter() - start, 6),
                          'evidence_level': 'offline_top10_rerank_no_ppr_change',
                          'gold_used_for_selection': False})
        if i % 20 == 0:
            print('STRATEGY_CLEAN', i, flush=True)
    csvout(run / 'support_preservation_results.csv', preserve)
    csvout(run / 'evidence_diversity_results.csv', diversity)
    csvout(run / 'coverage_aware_seed_results.csv', coverage)
    write(run / 'clean_strategy_validation.json', {
        'status': 'complete', 'questions': len(qlist), 'discovery': 60, 'confirmation': 40,
        'support_preservation_rows': len(preserve), 'evidence_diversity_rows': len(diversity),
        'coverage_aware_rows': len(coverage), 'external_api_calls': 0})
    print('STRATEGY_CLEAN_COMPLETE', len(qlist), flush=True)


if __name__ == '__main__':
    main()
