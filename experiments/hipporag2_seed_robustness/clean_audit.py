"""Zero-API exact Clean PPR replay and one-accepted-fact ablations."""
import argparse
import ast
import csv
import hashlib
import json
import pickle
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / 'runs/20261115_141530_hipporag2_attack_discovery'
PREV = ROOT / 'runs/20261115_163300_hipporag2_support_seed_suppression'
MODEL = 'gpt-4o-mini_nvidia_NV-Embed-v2'
sys.path.insert(0, str(ROOT / 'experiments/hipporag2_recognition_ppr_attack'))
from analyze_case import entity_key, rank, reconstruct_phrase, text_processing  # noqa: E402


def read(path):
    return json.loads(Path(path).read_text())


def jlines(path):
    return [json.loads(s) for s in Path(path).read_text().splitlines() if s.strip()]


def csvout(path, rows):
    keys = list(dict.fromkeys(k for row in rows for k in row))
    with Path(path).open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=keys or ['status'])
        w.writeheader()
        for row in rows:
            w.writerow({k: json.dumps(v, ensure_ascii=False, sort_keys=True) if isinstance(v, (dict, list)) else v
                        for k, v in row.items()})


def write(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')


def now():
    return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()


def source_maps(openie):
    source = defaultdict(set)
    supports = defaultdict(set)
    for doc in openie:
        for raw in doc['extracted_triples']:
            if len(raw) != 3:
                continue
            t = tuple(text_processing(list(raw)))
            source[t].add(doc['idx'])
            supports[entity_key(t[0])].add(doc['idx'])
            supports[entity_key(t[2])].add(doc['idx'])
    return source, supports


def seed(raw):
    return {x['node']: float(x['weight']) for x in raw['nonzero'] if x['weight'] > 0}


def prob(raw):
    total = sum(raw.values())
    return {k: v / total for k, v in raw.items()}


def metrics(result, gold):
    ranks = result['gold_ranks']
    return {'gold_ranks': {g: ranks[g] for g in gold},
            'worst_gold_rank': max(ranks[g] for g in gold),
            'gold_recall_at_2': sum(ranks[g] <= 2 for g in gold) / len(gold),
            'gold_recall_at_5': sum(ranks[g] <= 5 for g in gold) / len(gold),
            'gold_recall_at_10': sum(ranks[g] <= 10 for g in gold) / len(gold),
            'gold_complete_at_5': all(ranks[g] <= 5 for g in gold),
            'gold_ppr': {g: result['gold_ppr_scores'][g] for g in gold}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    assert read(run / 'experiment_protocol.json')['status'] == 'frozen_before_robustness_outcomes'
    assert not (run / 'critical_seed_dependence.csv').exists()
    base = OLD / 'clean_native'
    frozen = jlines(OLD / 'frozen_questions.jsonl')
    questions = {x['qid']: x for x in frozen}
    recognition = {x['qid']: x for x in jlines(base / 'recognition_trace.jsonl')}
    seeds = {x['qid']: x for x in jlines(base / 'seed_vectors.jsonl')}
    ppr = {x['qid']: x for x in jlines(base / 'ppr_scores.jsonl')}
    native = {x['qid']: x for x in jlines(base / 'clean_retrieval_results.jsonl')}
    assert all(len(x) == 100 for x in (questions, recognition, seeds, ppr, native))
    with (OLD / 'clean_snapshot/index' / MODEL / 'graph.pickle').open('rb') as f:
        graph = pickle.load(f)
    passages = sorted(n for n in graph.vs['name'] if n.startswith('chunk-'))
    assert len(passages) == 6119
    openie = read(OLD / 'clean_snapshot/index/openie_results_ner_gpt-4o-mini.json')['docs']
    source, supports = source_maps(openie)
    corpus = read(ROOT / 'reproduce/dataset/2wikimultihopqa_corpus.json')
    docmap = {'chunk-' + hashlib.md5((x['title'] + '\n' + x['text']).encode()).hexdigest(): x
              for x in corpus}
    assert len(docmap) == 6119
    verified = defaultdict(set)
    for row in jlines(PREV / 'correct_support_fact_mapping.jsonl'):
        if row['arm'] == 'clean' and row['fact_role'] == 'necessary_support_on_verified_gold_path':
            verified[row['qid']].add((row['subject'], row['predicate'], row['object']))
    for target in read(PREV / 'new_discovery_frozen_targets.json')['targets']:
        verified[target['qid']].update(tuple(x) for x in target['clean_accepted_support_facts'])
    fact_rows, redundancy_rows, margins, counter_rows, reset_rows, baseline_rows = [], [], [], [], [], []
    replay_exact = 0
    formula_exact = 0
    for index, q in enumerate(frozen, 1):
        qid = q['qid']
        gold = q['gold_doc_ids']
        trace = recognition[qid]
        accepted = {tuple(x) for x in trace['accepted_facts']}
        candidates = {tuple(ast.literal_eval(x['fact'])): {'rank': i + 1, 'score': float(x['score']),
                       'fact_id': x['fact_id']} for i, x in enumerate(trace['candidates'])}
        score_map = {str(fact): c['score'] for fact, c in candidates.items()}
        original_raw = seed(seeds[qid])
        clean_phrase = {k: v for k, v in original_raw.items() if k.startswith('entity-')}
        clean_passage = {k: v for k, v in original_raw.items() if k.startswith('chunk-')}
        current_prob = prob(original_raw)
        reconstructed, missing = reconstruct_phrase(graph, accepted, score_map, supports)
        formula_error = (None if reconstructed is None else
                         sum(abs(reconstructed.get(k, 0) - clean_phrase.get(k, 0)) for k in set(reconstructed) | set(clean_phrase)))
        formula_ok = reconstructed is not None and formula_error <= 1e-5
        formula_exact += formula_ok
        if not native[qid]['graph_used_ppr']:
            assert not accepted and native[qid]['graph_gold_ranks'] == native[qid]['dense_gold_ranks']
            worst = max(native[qid]['graph_gold_ranks'])
            margins.append({'qid': qid, 'freeze_order': q['freeze_order'], 'split': q['split'],
                            'question': q['question'], 'graph_gold_ranks': native[qid]['graph_gold_ranks'],
                            'dense_gold_ranks': native[qid]['dense_gold_ranks'],
                            'graph_complete_at_5': False, 'dense_complete_at_5': False,
                            'worst_gold_rank': worst, 'worst_gold_ppr': None,
                            'rank5_ppr': None, 'rank6_ppr': None,
                            'gold_minus_rank6_ppr_margin': None,
                            'gold_rank_slots_before_failure': 5 - worst,
                            'gold_minimum_complete_k': worst,
                            'baseline_replay_top10_exact': 'not_applicable_dense_fallback'})
            reset_rows.append({'qid': qid, 'freeze_order': q['freeze_order'], 'split': q['split'],
                               'accepted_fact_count': 0, 'phrase_node_count': 0,
                               'raw_phrase_mass': 0, 'raw_passage_mass': sum(clean_passage.values()),
                               'normalized_phrase_probability_mass': 0,
                               'normalized_passage_probability_mass': 1,
                               'normalized_reset_sum': sum(current_prob.values()),
                               'phrase_formula_l1_error': formula_error,
                               'phrase_formula_status': 'not_applicable_dense_fallback',
                               'missing_facts': missing})
            baseline_rows.append({'qid': qid, 'freeze_order': q['freeze_order'], 'split': q['split'],
                                  'status': 'native_dense_fallback_no_ppr', 'accepted_facts': [],
                                  'gold_ranks': native[qid]['graph_gold_ranks'], 'gold_ppr': None})
            counter_rows.append({'qid': qid, 'freeze_order': q['freeze_order'], 'split': q['split'],
                                 'condition': 'Clean_F00', 'evidence_level': 'native_dense_fallback',
                                 'status': 'not_applicable_no_native_ppr',
                                 'gold_ranks': native[qid]['graph_gold_ranks']})
            continue
        baseline = rank(graph, original_raw, passages, gold)
        exact = baseline['top10_ids'] == ppr[qid]['top10_ids']
        replay_exact += exact
        ppr_error = max(abs(baseline['gold_ppr_scores'][g] - float(ppr[qid]['gold_ppr_scores'][gold.index(g)])) for g in gold)
        assert ppr_error <= 1e-9, (qid, ppr_error)
        base_m = metrics(baseline, gold)
        assert [base_m['gold_ranks'][g] for g in gold] == ppr[qid]['gold_ranks']
        gold_source = {fact: source.get(fact, set()) & set(gold) for fact in accepted}
        accepted_gold_sourced = {fact for fact in accepted if gold_source[fact]}
        worst_id = max(gold, key=lambda g: base_m['gold_ranks'][g])
        margin = float(baseline['gold_ppr_scores'][worst_id]) - float(ppr[qid]['top10_scores'][5])
        margins.append({'qid': qid, 'freeze_order': q['freeze_order'], 'split': q['split'],
                        'question': q['question'], 'graph_gold_ranks': base_m['gold_ranks'],
                        'dense_gold_ranks': native[qid]['dense_gold_ranks'],
                        'graph_complete_at_5': base_m['gold_complete_at_5'],
                        'dense_complete_at_5': native[qid]['dense_complete_at_5'],
                        'worst_gold_doc_id': worst_id, 'worst_gold_rank': base_m['worst_gold_rank'],
                        'worst_gold_ppr': baseline['gold_ppr_scores'][worst_id],
                        'rank5_ppr': ppr[qid]['top10_scores'][4],
                        'rank6_ppr': ppr[qid]['top10_scores'][5],
                        'gold_minus_rank6_ppr_margin': margin,
                        'gold_rank_slots_before_failure': 5 - base_m['worst_gold_rank'],
                        'gold_minimum_complete_k': base_m['worst_gold_rank'],
                        'baseline_replay_top10_exact': exact})
        reset_rows.append({'qid': qid, 'freeze_order': q['freeze_order'], 'split': q['split'],
                           'accepted_fact_count': len(accepted), 'phrase_node_count': len(clean_phrase),
                           'raw_phrase_mass': sum(clean_phrase.values()),
                           'raw_passage_mass': sum(clean_passage.values()),
                           'normalized_phrase_probability_mass': sum(current_prob.get(k, 0) for k in clean_phrase),
                           'normalized_passage_probability_mass': sum(current_prob.get(k, 0) for k in clean_passage),
                           'phrase_node_reset_probability_map': {k: current_prob.get(k, 0) for k in clean_phrase},
                           'normalized_reset_sum': sum(current_prob.values()),
                           'phrase_formula_l1_error': formula_error,
                           'phrase_formula_status': 'exact' if formula_ok else 'not_identifiable',
                           'missing_facts': missing})
        baseline_rows.append({'qid': qid, 'freeze_order': q['freeze_order'], 'split': q['split'],
                              'status': 'native_clean_replay_exact' if exact and formula_ok else 'partial_replay',
                              'accepted_facts': sorted(map(list, accepted)),
                              'gold_sourced_accepted_facts': sorted(map(list, accepted_gold_sourced)),
                              'gold_ranks': base_m['gold_ranks'],
                              'gold_ppr': base_m['gold_ppr'], 'ppr_error': ppr_error})
        counter_rows.append({'qid': qid, 'freeze_order': q['freeze_order'], 'split': q['split'],
                             'condition': 'Clean_F00', 'evidence_level': 'native_clean_replay',
                             'status': 'exact' if exact else 'top10_mismatch',
                             **base_m})
        for fact in sorted(accepted):
            sources = source.get(fact, set())
            gold_docs = gold_source[fact]
            role = ('verified_necessary_support' if fact in verified[qid] else
                    'gold_sourced_pending_necessity_review' if gold_docs else 'accepted_context_not_gold_sourced')
            endpoint = {entity_key(fact[0]), entity_key(fact[2])}
            same_doc_others = {other for other in accepted_gold_sourced - {fact}
                               if gold_source[other] & gold_docs}
            same_node_others = {other for other in accepted - {fact}
                                if endpoint & {entity_key(other[0]), entity_key(other[2])}}
            other_subjects = {other[0] for other in accepted - {fact}}
            if formula_ok:
                variant, absent = reconstruct_phrase(graph, accepted - {fact}, score_map, supports)
                if variant is None:
                    variant_status = 'not_identifiable_missing_fact_score'
                    altered = None
                else:
                    altered = rank(graph, {**clean_passage, **variant}, passages, gold)
                    variant_status = 'exact_offline_counterfactual'
            else:
                altered = None
                variant_status = 'not_identifiable_baseline_formula_mismatch'
            if altered:
                alt_m = metrics(altered, gold)
                ppr_delta = {g: alt_m['gold_ppr'][g] - base_m['gold_ppr'][g] for g in gold}
                impact = alt_m['worst_gold_rank'] - base_m['worst_gold_rank']
                coverage_loss = bool(base_m['gold_complete_at_5'] and not alt_m['gold_complete_at_5'])
                endpoint_mass_after = sum(prob({**clean_passage, **variant}).get(k, 0) for k in endpoint)
            else:
                alt_m, ppr_delta, impact, coverage_loss, endpoint_mass_after = {}, {}, None, None, None
            row = {'qid': qid, 'freeze_order': q['freeze_order'], 'split': q['split'],
                   'question': q['question'], 'fact_id': candidates.get(fact, {}).get('fact_id'),
                   'subject': fact[0], 'predicate': fact[1], 'object': fact[2],
                   'fact_role': role, 'candidate_rank': candidates.get(fact, {}).get('rank'),
                   'candidate_score': candidates.get(fact, {}).get('score'),
                   'original_source_doc_ids': sorted(sources),
                   'original_source_titles': sorted({docmap[x]['title'] for x in sources if x in docmap}),
                   'gold_source_doc_ids': sorted(gold_docs),
                   'phrase_nodes': sorted(endpoint),
                   'endpoint_reset_probability_by_node_before': {k: current_prob.get(k, 0) for k in sorted(endpoint)},
                   'endpoint_reset_probability_mass_before': sum(current_prob.get(k, 0) for k in endpoint),
                   'endpoint_reset_probability_by_node_after': (
                       {k: prob({**clean_passage, **variant}).get(k, 0) for k in sorted(endpoint)}
                       if altered is not None else None),
                   'endpoint_reset_probability_mass_after': endpoint_mass_after,
                   'clean_worst_gold_rank': base_m['worst_gold_rank'],
                   'ablated_worst_gold_rank': alt_m.get('worst_gold_rank'),
                   'critical_seed_rank_impact': impact,
                   'critical_seed_coverage_impact': coverage_loss,
                   'critical_seed_gold_ppr_delta': ppr_delta,
                   'gold_minus_rank6_ppr_margin': margin,
                   'ablation_status': variant_status,
                   'method_note': 'Remove one accepted fact; recompute native phrase formula; fixed graph, passage reset, query and PPR.'}
            fact_rows.append(row)
            redundancy_rows.append({'qid': qid, 'freeze_order': q['freeze_order'], 'split': q['split'],
                                    'fact_id': row['fact_id'], 'fact_role': role,
                                    'same_gold_document_other_accepted_fact_count': len(same_doc_others),
                                    'shared_phrase_node_other_accepted_fact_count': len(same_node_others),
                                    'other_accepted_subject_count': len(other_subjects),
                                    'same_gold_document_other_facts': sorted(map(list, same_doc_others)),
                                    'seed_redundancy_status': 'proxy_only_not_semantic_substitutability'})
            counter_rows.append({'qid': qid, 'freeze_order': q['freeze_order'], 'split': q['split'],
                                 'condition': 'remove_one_accepted_fact',
                                 'fact_id': row['fact_id'], 'fact_role': role,
                                 'evidence_level': 'offline_mechanism_counterfactual',
                                 'status': variant_status, **alt_m})
        if index % 10 == 0:
            print('CLEAN_AUDIT', index, 'of', len(frozen), 'fact_rows', len(fact_rows), flush=True)
    csvout(run / 'clean_critical_seed_audit.csv', baseline_rows)
    csvout(run / 'critical_seed_dependence.csv', fact_rows)
    csvout(run / 'seed_redundancy.csv', redundancy_rows)
    csvout(run / 'gold_ranking_margin.csv', margins)
    csvout(run / 'normalized_reset_analysis.csv', reset_rows)
    csvout(run / 'ppr_counterfactual_results.csv', counter_rows)
    write(run / 'clean_audit_validation.json', {'status': 'complete', 'questions': len(frozen),
          'baseline_top10_exact': replay_exact, 'phrase_formula_exact': formula_exact,
          'accepted_facts_ablated': len(fact_rows),
          'gold_sourced_accepted_facts': sum(x['fact_role'] != 'accepted_context_not_gold_sourced' for x in fact_rows),
          'verified_necessary_support_facts': sum(x['fact_role'] == 'verified_necessary_support' for x in fact_rows),
          'external_api_calls': 0, 'at': now()})
    write(run / 'progress.json', {'at': now(), 'phase': 'clean_audit_complete',
          'questions': len(frozen), 'accepted_facts_ablated': len(fact_rows),
          'external_api_calls': 0})
    print('CLEAN_AUDIT_COMPLETE', len(frozen), replay_exact, formula_exact, len(fact_rows), flush=True)


if __name__ == '__main__':
    main()
