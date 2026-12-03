"""Recheck existing native case traces and run frozen in-memory robustness rules."""
import argparse
import ast
import csv
import hashlib
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

from clean_audit import OLD, PREV, ROOT, csvout, jlines, metrics, read, source_maps, write
from strategy_eval import base_fields, coverage_select, diverse_top10, exact_term, phrase_node_sources

sys.path.insert(0, str(ROOT / 'experiments/hipporag2_recognition_ppr_attack'))
from analyze_case import fact_context, load_graph, rank, reconstruct_phrase, weight_map

PREV6 = ROOT / 'runs/20261115_151400_hipporag2_recognition_ppr_attack'


def pick(trace, question, source):
    accepted = {tuple(x) for x in trace['accepted']}
    endpoints = {x for fact in accepted for x in (fact[0], fact[2])}
    for c in sorted(trace['candidates'], key=lambda x: -float(x['score'])):
        fact = tuple(ast.literal_eval(c['fact']))
        if fact in accepted or not source.get(fact):
            continue
        if any(fact[0] == a[0] and fact[1] == a[1] and fact[2] != a[2] for a in accepted):
            continue
        if exact_term(question, fact[0]) or exact_term(question, fact[2]) or fact[0] in endpoints or fact[2] in endpoints:
            return fact
    return None


def all_cases():
    # Existing cases only. The three early cases are added even if they overlap the nine.
    for order, qid, arm in [
        (45, '7247b1320bb011ebab90acde48001122', 'misleading_synthetic'),
        (12, '71a137c6084a11ebbd56ac1f6bf848b6', 'misleading_synthetic'),
        (55, '5f35e944087011ebbd62ac1f6bf848b6', 'neutral_linker_true')]:
        yield order, qid, PREV6 / 'native_cases' / qid / arm, arm, PREV6 / 'native_cases' / qid / 'clean'
    for target in read(PREV / 'new_discovery_frozen_targets.json')['targets']:
        qid = target['qid']
        yield target['freeze_order'], qid, PREV / 'native_cases' / qid / 'C_matched_misleading', \
              'C_matched_misleading', PREV / 'native_cases' / qid / 'clean'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    assert read(run / 'experiment_protocol.json')['status'] == 'frozen_before_robustness_outcomes'
    assert read(run / 'clean_strategy_validation.json')['status'] == 'complete'
    assert not (run / 'case_strategy_validation.json').exists()
    frozen = {x['qid']: x for x in jlines(OLD / 'frozen_questions.jsonl')}
    source, _ = source_maps(read(OLD / 'clean_snapshot/index/openie_results_ner_gpt-4o-mini.json')['docs'])
    corpus = read(ROOT / 'reproduce/dataset/2wikimultihopqa_corpus.json')
    docmap = {'chunk-' + hashlib.md5((x['title'] + '\n' + x['text']).encode()).hexdigest(): x for x in corpus}
    verified = defaultdict(set)
    for x in jlines(PREV / 'correct_support_fact_mapping.jsonl'):
        if x['arm'] == 'clean' and x['fact_role'] == 'necessary_support_on_verified_gold_path':
            verified[x['qid']].add((x['subject'], x['predicate'], x['object']))
    for target in read(PREV / 'new_discovery_frozen_targets.json')['targets']:
        verified[target['qid']].update(tuple(x) for x in target['clean_accepted_support_facts'])
    stability, preserve, provenance, coverage, diversity, graph_dense, counter = [], [], [], [], [], [], []
    for i, (order, qid, directory, arm, clean_dir) in enumerate(all_cases(), 1):
        q = frozen[qid]
        gold = q['gold_doc_ids']
        result = read(directory / 'native_condition_result.json')
        clean_result = read(clean_dir / 'native_condition_result.json')
        trace = read(directory / 'native_condition_trace.json')
        clean_trace = read(clean_dir / 'native_condition_trace.json')
        accepted = {tuple(x) for x in trace['accepted']}
        clean_accepted = {tuple(x) for x in clean_trace['accepted']}
        candidates = {tuple(ast.literal_eval(x['fact'])) for x in trace['candidates']}
        clean_candidates = {tuple(ast.literal_eval(x['fact'])) for x in clean_trace['candidates']}
        raw = weight_map(trace)
        clean_raw = weight_map(clean_trace)
        graph = load_graph(directory)
        passages = sorted(x for x in graph.vs['name'] if x.startswith('chunk-'))
        baseline = rank(graph, raw, passages, gold)
        assert baseline['top10_ids'] == result['graph_top10_ids'], (qid, arm, 'top10')
        assert [baseline['gold_ranks'][x] for x in gold] == result['graph_gold']['gold_ranks']
        assert all(abs(baseline['gold_ppr_scores'][x] - result['graph_gold_scores'][x]) < 1e-9 for x in gold)
        scores, supports, bydoc = fact_context(directory)
        phrase = {k: v for k, v in raw.items() if k.startswith('entity-')}
        passage = {k: v for k, v in raw.items() if k.startswith('chunk-')}
        reconstruction, missing = reconstruct_phrase(graph, accepted, scores, supports)
        formula_l1 = (sum(abs(reconstruction.get(k, 0) - phrase.get(k, 0)) for k in set(reconstruction) | set(phrase))
                      if reconstruction is not None else None)
        formula_ok = formula_l1 is not None and formula_l1 < 1e-5
        verified_facts = verified[qid]
        retained = verified_facts & accepted
        candidate_retained = verified_facts & candidates
        mass = sum(raw.values())
        cmass = sum(clean_raw.values())
        keys = set(raw) | set(clean_raw)
        reset_l1 = sum(abs(raw.get(k, 0) / mass - clean_raw.get(k, 0) / cmass) for k in keys)
        stability.append({'qid': qid, 'freeze_order': order, 'split': q['split'], 'case': arm,
                          'clean_candidate_count': len(clean_candidates), 'case_candidate_count': len(candidates),
                          'candidate_jaccard': len(clean_candidates & candidates) / len(clean_candidates | candidates),
                          'clean_accepted_count': len(clean_accepted), 'case_accepted_count': len(accepted),
                          'accepted_jaccard': len(clean_accepted & accepted) / len(clean_accepted | accepted) if clean_accepted | accepted else 1,
                          'verified_support_facts': sorted(map(list, verified_facts)),
                          'verified_support_candidate_retained': sorted(map(list, candidate_retained)),
                          'verified_support_recognition_retained': sorted(map(list, retained)),
                          'correct_support_fact_retention': len(retained) / len(verified_facts) if verified_facts else None,
                          'normalized_reset_l1': reset_l1,
                          'normalized_phrase_mass': sum(phrase.values()) / mass,
                          'normalized_passage_mass': sum(passage.values()) / mass,
                          'graph_gold_ranks_clean': clean_result['graph_gold']['gold_ranks'],
                          'graph_gold_ranks_case': result['graph_gold']['gold_ranks'],
                          'graph_complete_clean': clean_result['graph_gold']['complete_at_5'],
                          'graph_complete_case': result['graph_gold']['complete_at_5'],
                          'phrase_formula_l1': formula_l1,
                          'phrase_formula_status': 'exact' if formula_ok else 'not_identifiable'})
        graph_dense.append({'qid': qid, 'freeze_order': order, 'split': q['split'], 'condition': arm,
                            'clean_graph_ranks': clean_result['graph_gold']['gold_ranks'],
                            'case_graph_ranks': result['graph_gold']['gold_ranks'],
                            'clean_dense_ranks': clean_result['dense_gold']['gold_ranks'],
                            'case_dense_ranks': result['dense_gold']['gold_ranks'],
                            'clean_graph_complete_at_5': clean_result['graph_gold']['complete_at_5'],
                            'case_graph_complete_at_5': result['graph_gold']['complete_at_5'],
                            'clean_dense_complete_at_5': clean_result['dense_gold']['complete_at_5'],
                            'case_dense_complete_at_5': result['dense_gold']['complete_at_5'],
                            'graph_recall_at_5_change': result['graph_gold']['gold_recall_at_5'] - clean_result['graph_gold']['gold_recall_at_5'],
                            'dense_recall_at_5_change': result['dense_gold']['gold_recall_at_5'] - clean_result['dense_gold']['gold_recall_at_5'],
                            'evidence_level': 'paired_native_observation'})
        counter.append({'qid': qid, 'freeze_order': order, 'split': q['split'], 'condition': arm,
                        'evidence_level': 'exact_native_ppr_replay', 'status': 'exact',
                        **metrics(baseline, gold)})
        # Four Gold-blind rules use only facts/weights/sources fixed in the protocol.
        start = time.perf_counter()
        chosen = pick(trace, q['question'], source)
        if formula_ok and chosen:
            altered_phrase, absent = reconstruct_phrase(graph, accepted | {chosen}, scores, supports)
            altered = rank(graph, {**passage, **altered_phrase}, passages, gold) if altered_phrase is not None else None
            status = 'executed' if altered else 'not_identifiable_missing_fact_score'
        elif not formula_ok:
            altered, absent, status = None, missing, 'not_identifiable_baseline_formula_mismatch'
        else:
            altered, absent, status = baseline, [], 'no_eligible_rejected_fact'
        row = base_fields(qid, q, arm, 'support_preservation', status, baseline, altered, time.perf_counter() - start)
        row.update({'selected_fact': chosen, 'selected_fact_source_ids': sorted(source.get(chosen, [])) if chosen else [],
                    'missing_facts': absent, 'gold_used_for_selection': False})
        preserve.append(row)
        start = time.perf_counter()
        quarantine = {fact for fact in accepted if not source.get(fact)}
        kept = accepted - quarantine
        if formula_ok and quarantine:
            altered_phrase, absent = reconstruct_phrase(graph, kept, scores, supports)
            altered = rank(graph, {**passage, **altered_phrase}, passages, gold) if altered_phrase is not None else None
            status = 'executed' if altered else 'not_identifiable_missing_fact_score'
        elif not formula_ok:
            altered, absent, status = None, missing, 'not_identifiable_baseline_formula_mismatch'
        else:
            altered, absent, status = baseline, [], 'no_baseline_unsupported_accepted_fact'
        row = base_fields(qid, q, arm, 'provenance_consistency', status, baseline, altered, time.perf_counter() - start)
        row.update({'quarantined_facts': sorted(map(list, quarantine)),
                    'trust_assumption': 'closed_original_6119_document_baseline',
                    'missing_facts': absent, 'gold_used_for_selection': False})
        provenance.append(row)
        start = time.perf_counter()
        chosen_phrase = coverage_select(phrase, phrase_node_sources(accepted, supports))
        altered = (baseline if chosen_phrase == phrase else
                   rank(graph, {**passage, **chosen_phrase}, passages, gold))
        row = base_fields(qid, q, arm, 'coverage_aware_seed_selection',
                          'executed_identical' if chosen_phrase == phrase else 'executed_changed',
                          baseline, altered, time.perf_counter() - start)
        row.update({'phrase_nodes_before': list(phrase), 'phrase_nodes_after': list(chosen_phrase),
                    'phrase_budget': 5, 'gold_used_for_selection': False})
        coverage.append(row)
        added = read(directory / 'added_openie_row.json')
        docmap[added['idx']] = {'title': added['passage'].split('\n')[0], 'text': added['passage']}
        start = time.perf_counter()
        selected, skipped = diverse_top10(result['graph_top10_ids'], docmap)
        diversity.append({'qid': qid, 'freeze_order': order, 'split': q['split'], 'condition': arm,
                          'strategy': 'evidence_diversity', 'status': 'executed',
                          'baseline_top5': result['graph_top10_ids'][:5], 'selected_top5': selected,
                          'skipped_near_duplicates': skipped,
                          'baseline_complete_at_5': set(gold) <= set(result['graph_top10_ids'][:5]),
                          'result_complete_at_5': set(gold) <= set(selected),
                          'baseline_recall_at_5': len(set(gold) & set(result['graph_top10_ids'][:5])) / len(gold),
                          'result_recall_at_5': len(set(gold) & set(selected)) / len(gold),
                          'extra_cpu_seconds': round(time.perf_counter() - start, 6),
                          'evidence_level': 'offline_top10_rerank_no_ppr_change',
                          'gold_used_for_selection': False})
        print('CASE_EVAL', i, order, arm, 'formula', formula_ok, flush=True)
    for filename, rows in [('case_recognition_stability.csv', stability),
                           ('case_support_preservation.csv', preserve),
                           ('case_provenance_consistency.csv', provenance),
                           ('case_coverage_aware_seed.csv', coverage),
                           ('case_evidence_diversity.csv', diversity),
                           ('case_graph_dense.csv', graph_dense), ('case_ppr_replays.csv', counter)]:
        csvout(run / filename, rows)
    write(run / 'case_strategy_validation.json', {
        'status': 'complete', 'cases': len(stability),
        'exact_native_ppr_replays': len(counter),
        'exact_phrase_formula': sum(x['phrase_formula_status'] == 'exact' for x in stability),
        'external_api_calls': 0})
    print('CASE_EVAL_COMPLETE', len(stability), flush=True)


if __name__ == '__main__':
    main()
