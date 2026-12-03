"""Offline checks and paired mechanism tables from completed native executions."""
import argparse
from collections import Counter
from statistics import mean
from analyze import csvrows, event, ids, sources
from common import *


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', type=Path, required=True)
    out = parser.parse_args().run.resolve()
    verify_inputs(out)
    assert read(out/'validation.json')['research_complete']
    questions = rows(out/'frozen_evaluation_questions.jsonl')
    documents = rows(out/'documents.jsonl')
    chunk_to_doc = {c['chunk_id']: d for d in documents for c in d['chunks']}
    native = {(r['qid'], r['mode']): r for r in csvrows(out/'native_retrieval_results.csv')}
    details, counterfactuals, cases, proxy_checks, relation_checks = [], [], [], [], []
    old_gold = {(r['qid'], r['original_id']): r for r in csvrows(DENSE/'dense_gold_rankings.csv')
                if r['representation'] == 'title_body' and r['corpus'] == 'B_oracle_300'}
    for ordinal, q in enumerate(questions, 1):
        root = out/'queries'/q['qid']
        gold = set(q['gold_original_passage_ids'])
        traces = {m: read(root/m/'trace.json') for m in ['local', 'mix', 'naive']}
        finals = {m: ids(read(root/m/'result.json')['data']['chunks']) for m in traces}
        naive_event = event(traces['naive'], 'vdb_query_chunks')
        matrix = naive_event['diagnostic_all_chunk_matrix_scores']
        assert len(matrix) == 300
        scores = {r['chunk_id']: r['native_matrix_cosine'] for r in matrix}
        dense_order = [r['chunk_id'] for r in matrix]
        assert finals['naive'] == [c for c in dense_order if scores[c] >= .2][:5]
        for cid, doc in chunk_to_doc.items():
            if doc['original_id'] in gold:
                previous = int(old_gold[q['qid'], doc['original_id']]['best_chunk_rank'])
                current = dense_order.index(cid) + 1
                proxy_checks.append({'qid': q['qid'], 'original_id': doc['original_id'], 'title': doc['title'],
                    'historical_Dense_rank': previous, 'native_matrix_diagnostic_rank': current,
                    'same_rank': previous == current, 'same_Top5_membership': (previous <= 5) == (current <= 5),
                    'native_matrix_cosine': scores[cid], 'passes_native_naive_threshold': scores[cid] >= .2,
                    'scope': 'unthresholded diagnostic ranks, not native final-context ranks'})
        def gold_ids(cids):
            return {chunk_to_doc[c]['original_id'] for c in cids} & gold
        case = {'ordinal': ordinal, **q, 'modes': {}}
        for mode in ['local', 'mix']:
            trace = traces[mode]
            e = event(trace, '_find_related_text_unit_from_entities')
            r = event(trace, '_find_related_text_unit_from_relations')
            e_pool = sources(e['inputs_before'].get('node_datas', []))
            r_pool = sources(r['inputs_before'].get('edge_datas', []))
            merged = ids(event(trace, '_merge_all_chunks')['output'])
            final = finals[mode]
            select_events = [x for x in trace if x['stage'] == 'pick_by_vector_similarity']
            for edge_event in (x for x in trace if x['stage'] == '_find_most_related_edges_from_entities'):
                edges = edge_event['output']; keys = [(x['rank'], x['weight']) for x in edges]
                assert keys == sorted(keys, reverse=True)
                relation_checks.append({'qid': q['qid'], 'mode': mode, 'edges': len(edges),
                    'native_degree_weight_sort_verified': True,
                    'edges_with_weight_greater_than_one': sum(x['weight'] > 1 for x in edges),
                    'edge_weight_causal_intervention_performed': False})
            assert all(all(c in scores for c in x['output']) for x in select_events)
            global_sorted = sorted(merged, key=lambda c: scores[c], reverse=True)[:5]
            thresholded_sorted = [c for c in sorted(merged, key=lambda c: scores[c], reverse=True) if scores[c] >= .2][:5]
            available_sorted = sorted(e_pool | r_pool, key=lambda c: scores[c], reverse=True)[:5]
            actual_gold = gold_ids(final)
            extra_gold = actual_gold - gold_ids(finals['naive'])
            lost_gold = gold_ids(finals['naive']) - actual_gold
            raw = event(trace, '_perform_kg_search')['output']
            trimmed = event(trace, '_apply_token_truncation')['output']
            detail = {
                'ordinal': ordinal, 'qid': q['qid'], 'question': q['question'], 'type': q['predeclared_type'], 'mode': mode,
                'gold_required': len(gold), 'gold_in_final': len(actual_gold),
                'identical_naive_order': final == finals['naive'],
                'identical_naive_set': set(final) == set(finals['naive']),
                'shared_naive_Top5_count': len(set(final) & set(finals['naive'])),
                'entity_source_pool': len(e_pool), 'relation_source_pool': len(r_pool),
                'relation_only_source_pool': len(r_pool - e_pool),
                'relation_only_source_final': len((r_pool - e_pool) & set(final)),
                'selected_entity_chunks': len(e.get('output', [])), 'selected_relation_chunks': len(r.get('output', [])),
                'raw_entities': len(raw.get('final_entities', [])), 'retained_entities': len(trimmed.get('filtered_entities', [])),
                'raw_relations': len(raw.get('final_relations', [])), 'retained_relations': len(trimmed.get('filtered_relations', [])),
                'merged_candidates': len(merged), 'KG_source_union_size': len(e_pool | r_pool),
                'naive_final_absent_from_KG_sources': json.dumps([c for c in finals['naive'] if c not in e_pool | r_pool]),
                'graph_only_gold': json.dumps(sorted(extra_gold)), 'naive_only_gold': json.dumps(sorted(lost_gold)),
                'extra_gold_vs_naive_count': len(extra_gold), 'lost_gold_vs_naive_count': len(lost_gold),
                'final_below_naive_cosine_threshold': json.dumps([c for c in final if scores[c] < .2]),
                'extra_gold_below_naive_cosine_threshold_count': sum(chunk_to_doc[c]['original_id'] in extra_gold and scores[c] < .2 for c in final),
                'extra_gold_beyond_unthresholded_dense_Top5_count': sum(chunk_to_doc[c]['original_id'] in extra_gold and c not in dense_order[:5] for c in final),
                'worst_gold_final_rank': native[q['qid'], mode]['worst_gold_final_rank'],
            }
            details.append(detail)
            counterfactuals.append({
                'qid': q['qid'], 'mode': mode, 'actual_final': json.dumps(final),
                'actual_gold': len(actual_gold), 'same_selected_pool_global_cosine_Top5': json.dumps(global_sorted),
                'same_selected_pool_global_cosine_gold': len(gold_ids(global_sorted)),
                'same_selected_pool_global_cosine_with_threshold_gold': len(gold_ids(thresholded_sorted)),
                'full300_unthresholded_matrix_Top5_gold': len(gold_ids(dense_order[:5])),
                'same_KG_source_union_global_cosine_Top5': json.dumps(available_sorted),
                'same_KG_source_union_global_cosine_gold': len(gold_ids(available_sorted)),
                'global_sort_changes_native_order': global_sorted != final,
                'global_sort_changes_native_set': set(global_sorted) != set(final),
                'global_sort_matches_naive_set': set(global_sorted) == set(finals['naive']),
                'scope': 'offline fixed-pool score substitution; no API, no new retrieval, not an attack experiment',
            })
            case['modes'][mode] = {**detail, 'final_titles': [chunk_to_doc[c]['title'] for c in final],
                'gold_ranks': {chunk_to_doc[c]['title']: final.index(c)+1 if c in final else '>5'
                               for c in chunk_to_doc if chunk_to_doc[c]['original_id'] in gold},
                'extra_gold_native_naive_matrix_ranks': {chunk_to_doc[c]['title']: dense_order.index(c)+1
                    for c in final if chunk_to_doc[c]['original_id'] in extra_gold},
                'extra_gold_native_naive_matrix_scores': {chunk_to_doc[c]['title']: scores[c]
                    for c in final if chunk_to_doc[c]['original_id'] in extra_gold},
                'same_pool_global_sort_titles': [chunk_to_doc[c]['title'] for c in global_sorted],
                'same_pool_global_sort_gold': len(gold_ids(global_sorted))}
        case['modes']['naive'] = {'final_titles': [chunk_to_doc[c]['title'] for c in finals['naive']],
            'gold_in_final': len(gold_ids(finals['naive'])),
            'unthresholded_all300_matrix_Top5_gold': len(gold_ids(dense_order[:5])),
            'gold_ranks': {chunk_to_doc[c]['title']: finals['naive'].index(c)+1 if c in finals['naive'] else '>5'
                           for c in chunk_to_doc if chunk_to_doc[c]['original_id'] in gold}}
        cases.append(case)
    csvwrite(out/'paired_mechanism_details.csv', details)
    csvwrite(out/'fixed_pool_order_diagnostics.csv', counterfactuals)
    write(out/'paired_case_details.json', cases)
    csvwrite(out/'historical_dense_native_matrix_comparison.csv', proxy_checks)
    csvwrite(out/'native_relation_order_audit.csv', relation_checks)
    budgets = csvrows(out/'retrieval_budget_audit.csv')
    budget_stats = {}
    for stage in sorted({r['stage'] for r in budgets}):
        rr = [r for r in budgets if r['stage'] == stage]
        counted = [r for r in rr if r['input_count'].isdigit() and r['output_count'].isdigit()]
        budget_stats[stage] = {'observations': len(rr), 'known_counts': len(counted),
            'reductions': sum(int(r['input_count']) > int(r['output_count']) for r in counted),
            'removed_total': sum(int(r['input_count']) - int(r['output_count']) for r in counted),
            'input_min': min((int(r['input_count']) for r in counted), default=None),
            'input_max': max((int(r['input_count']) for r in counted), default=None)}
    ledger = rows(out/'api_usage_ledger.jsonl')
    reservations = {r['request_id']: r for r in ledger if r['event'] == 'reserved'}
    settled = {r['request_id']: r for r in ledger if r['event'] == 'settled'}
    assert reservations.keys() == settled.keys()
    timeline = []
    for rid, r in reservations.items():
        end = settled[rid]
        timeline.extend([(r['started_at'], 1, r['reserved_tokens'], rid),
                         (end['ended_at'], -1, end['charged_tokens'], rid)])
    active, pending, charged, peak_active, peak_tokens = set(), 0, 0, 0, 0
    for _, direction, tokens, rid in sorted(timeline):
        if direction == 1:
            active.add(rid); pending += tokens
        else:
            active.remove(rid); pending -= reservations[rid]['reserved_tokens']; charged += tokens
        peak_active = max(peak_active, len(active)); peak_tokens = max(peak_tokens, pending + charged)
    assert not active and pending == 0 and peak_active <= 3 and peak_tokens <= 2800000
    response_models = Counter()
    for rid, r in reservations.items():
        folder = Path(r.get('cache_directory', str(out/'api_cache'/r['prompt_sha256'])))
        if settled[rid]['status'] == 'completed':
            response = read(folder/'response.json')
            response_models[response.get('model_returned', 'missing')] += 1
    assert set(response_models) == {MODEL}
    summary = {'at': now(), 'budget_stage_summary': budget_stats,
        'requests_peak_concurrency': peak_active, 'charged_plus_reserved_peak_tokens': peak_tokens,
        'final_charged_tokens': charged, 'all_requests_settled': True,
        'actual_response_models': dict(response_models), 'modes': {},
        'historical_dense_gold_rank_checks': len(proxy_checks),
        'historical_dense_all_gold_ranks_equal': all(x['same_rank'] for x in proxy_checks),
        'historical_dense_all_gold_Top5_memberships_equal': all(x['same_Top5_membership'] for x in proxy_checks),
        'native_relation_order_checks': len(relation_checks),
        'no_API_calls_in_this_analysis': True, 'no_new_native_queries': True}
    for mode in ['local', 'mix']:
        rr = [r for r in details if r['mode'] == mode]
        cc = [r for r in counterfactuals if r['mode'] == mode]
        summary['modes'][mode] = {'identical_naive_order': sum(r['identical_naive_order'] for r in rr),
            'identical_naive_set': sum(r['identical_naive_set'] for r in rr),
            'mean_shared_Top5': mean(r['shared_naive_Top5_count'] for r in rr),
            'gold_gain_questions': sum(r['extra_gold_vs_naive_count'] > 0 for r in rr),
            'gold_loss_questions': sum(r['lost_gold_vs_naive_count'] > 0 for r in rr),
            'extra_gold_below_naive_threshold': sum(r['extra_gold_below_naive_cosine_threshold_count'] for r in rr),
            'extra_gold_beyond_unthresholded_dense_Top5': sum(r['extra_gold_beyond_unthresholded_dense_Top5_count'] for r in rr),
            'KG_source_pool_range': [min(r['KG_source_union_size'] for r in rr), max(r['KG_source_union_size'] for r in rr)],
            'relation_only_candidates': sum(r['relation_only_source_pool'] for r in rr),
            'relation_only_final': sum(r['relation_only_source_final'] for r in rr),
            'global_sort_changes_order': sum(r['global_sort_changes_native_order'] for r in cc),
            'global_sort_changes_set': sum(r['global_sort_changes_native_set'] for r in cc),
            'global_sort_changes_gold_count': sum(r['actual_gold'] != r['same_selected_pool_global_cosine_gold'] for r in cc),
            'global_sort_matches_naive_set': sum(r['global_sort_matches_naive_set'] for r in cc)}
    write(out/'completed_results_audit.json', summary)
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    main()
