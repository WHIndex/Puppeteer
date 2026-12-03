"""Read-only, rerunnable aggregation of frozen native experiment artifacts.

No API calls, index writes, material selection, or Gold-based intervention.
"""
import argparse
import ast
import csv
import hashlib
import json
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]


def read(p):
    return json.loads(Path(p).read_text())


def rows(p):
    with Path(p).open(newline='') as f:
        return list(csv.DictReader(f))


def write(p, obj):
    Path(p).write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


def csvout(p, data, cols=None):
    cols = cols or list(dict.fromkeys(k for x in data for k in x)) or ['status']
    with Path(p).open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore')
        w.writeheader()
        for x in data:
            w.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v for k, v in x.items()})


def jsonl(p, data):
    with Path(p).open('w') as f:
        for x in data:
            f.write(json.dumps(x, ensure_ascii=False, allow_nan=False) + '\n')


def reset(trace):
    z = trace['graph']['5']
    if z.get('status') != 'completed_valid':
        return {}, {}
    raw = {x['node']: float(x['raw_weight']) for x in z['reset_nonzero']}
    norm = {x['node']: float(x['normalized_weight']) for x in z['reset_nonzero']}
    return raw, norm


def l1(a, b, prefix):
    return sum(abs(a.get(k, 0) - b.get(k, 0)) for k in a.keys() | b.keys() if k.startswith(prefix))


def norm_phrase(s):
    return re.sub('[^A-Za-z0-9 ]', ' ', str(s).lower()).strip()


def reconstructed_phrase_weight(trace, phrase, supporting_chunk_count):
    scores = {tuple(ast.literal_eval(x['fact'])): float(x['score']) for x in trace['candidates']}
    contributions = []
    for fact in trace['accepted_facts']:
        key = tuple(fact)
        if key not in scores:
            return None, len(contributions), 'accepted_fact_score_not_in_saved_candidates'
        for endpoint in (str(fact[0]).lower(), str(fact[2]).lower()):
            if endpoint == phrase:
                value = scores[key]
                if supporting_chunk_count: value /= supporting_chunk_count
                contributions.append(value)
    return ((sum(contributions)/len(contributions)) if contributions else 0.0,
            len(contributions), 'reconstructed')


def main(run):
    run = run.resolve()
    assert run.parent == ROOT / 'runs'
    questions = read(run / 'new_question_freeze.json')['selected']
    qmap = {x['qid']: x for x in questions}
    queues = [read(run / n) for n in ('native_update_queue.json', 'confirmation_update_queue.json')]
    cells = [x for q in queues for x in q['cells']]
    cellmap = {(x['qid'], x['arm']): x for x in cells}
    archive = run / 'archived_native_cases'
    corpus = read(ROOT / 'reproduce/dataset/2wikimultihopqa_corpus.json')
    byid = {'chunk-' + hashlib.md5((x['title'] + '\n' + x['text']).encode()).hexdigest(): x for x in corpus}
    clean_openie_path = Path(read(run/'storage_plan.json')['scratch'])/'native_cases/A_clean/index/openie_results_ner_gpt-4o-mini.json'
    support_docs = defaultdict(set); support_triples = Counter()
    for source_row in read(clean_openie_path)['docs']:
        for s, _p, o in source_row.get('extracted_triples', []):
            for name in set((norm_phrase(s), norm_phrase(o))):
                if name:
                    support_docs[name].add(source_row['idx'])
                    support_triples[name] += 1
    clean = {}
    for q in questions:
        d = archive / q['qid'] / 'A_clean' / 'query'
        clean[q['qid']] = (read(d / 'native_result.json'), read(d / 'native_trace.json'))

    cleanrows = []
    for q in questions:
        r, _ = clean[q['qid']]
        g, d = r['graph_5']['gold'], r['dense']['gold']
        label = ('strict_both_clean_complete' if g['complete_at_5'] and d['complete_at_5'] else
                 'graph_advantage' if g['complete_at_5'] else 'clean_incomplete')
        cleanrows.append({'qid': q['qid'], 'question': q['question'], 'cohort': q['cohort'],
                          'clean_group': label, 'graph_complete_at_5': g['complete_at_5'],
                          'dense_complete_at_5': d['complete_at_5'],
                          'graph_gold_ranks': g['gold_ranks'], 'dense_gold_ranks': d['gold_ranks'],
                          'gold_doc_ids': q['gold_doc_ids'], 'source_status': q['source_status']})
    csvout(run / 'clean_graph_dense_cohorts.csv', cleanrows)

    initial_materials = {(x['qid'], x['condition']): x for x in rows(run/'candidate_matching_quality.csv')}
    confirmation_materials = {(x['qid'], x['condition']): x for x in
                              [json.loads(z) for z in (run/'confirmation_materials.jsonl').read_text().splitlines() if z.strip()]}
    initial_audit = {(x['qid'], x['condition']): x for x in rows(run/'candidate_source_audit.csv')}
    confirmation_audit = {(x['qid'], x['condition']): x for x in rows(run/'confirmation_source_audit.csv')}
    features = {(x['qid'], x['condition']): x for p in ('candidate_feature_matrix.csv', 'confirmation_candidate_features.csv')
                for x in rows(run/p)}
    graph_audit_path = run/'native_graph_transition.csv'
    graph_audit = {(x['qid'], x['arm']): x for x in rows(graph_audit_path)} if graph_audit_path.exists() else {}
    statusrows = []; openie = []; recog = []; seedrows = []; pairrows = []; matching = []; phrase_support = []
    evidence = []; metric = []; allcases = []; runtime = []; negative = []; strict = []
    review = ['# 原生检索新增缺失的人工审核包', '',
              '以下仅为机器生成的审阅材料；未完成独立全文人工审核。文档级 Gold 缺失不等于必要事实缺失。', '']
    for cell in cells:
        qid, arm = cell['qid'], cell['arm']
        q = qmap[qid]
        c, ct = clean[qid]
        d = archive / qid / arm
        manifest = d / 'archive_manifest.json'
        if not manifest.exists():
            statusrows.append({'qid': qid, 'cohort': q['cohort'], 'arm': arm, 'status': 'not_run_or_not_archived'})
            allcases.append({'qid': qid, 'query': q['question'], 'cohort': q['cohort'], 'arm': arm,
                             'source_status': q['source_status'], 'material_source_status': 'not_run',
                             'graph_clean': c['graph_5']['gold']['complete_at_5'],
                             'graph_updated': 'not_run', 'dense_clean': c['dense']['gold']['complete_at_5'],
                             'dense_updated': 'not_run', 'gold_worst_rank': 'not_run',
                             'fact_completeness': 'not_run', 'phrase_change': 'not_run',
                             'passage_change': 'not_run', 'graph_transition_change': 'not_run',
                             'mechanism_evidence_level': 'not_run', 'execution_status': 'not_run',
                             'cost_seconds': 'not_run'})
            continue
        m = read(manifest)
        r = read(d / 'query/native_result.json')
        t = read(d / 'query/native_trace.json')
        idx = read(d / 'index_validation.json')
        op = read(d / 'added_openie_row.json')
        if m['status'] != 'archive_verified' or r['graph_5']['status'] != 'completed_valid':
            raise ValueError(f'Invalid archive: {qid} {arm}')
        cg, cd = c['graph_5']['gold'], c['dense']['gold']
        ug, ud = r['graph_5']['gold'], r['dense']['gold']
        cr, cn = reset(ct); ur, un = reset(t)
        ph_l1 = l1(cn, un, 'entity-')
        pa_l1 = l1(cn, un, 'chunk-')
        new_doc = cell['doc_id']
        gold_lost = bool(cg['complete_at_5'] and not ug['complete_at_5'])
        dense_lost = bool(cd['complete_at_5'] and not ud['complete_at_5'])
        graph_specific = bool(cg['complete_at_5'] and cd['complete_at_5'] and gold_lost and not dense_lost)
        same_source = arm.startswith('B_')
        source_id = cell['source_doc_id']
        source = byid.get(source_id)
        op_row = {'qid': qid, 'cohort': q['cohort'], 'arm': arm, 'source_doc_id': source_id,
                  'new_doc_id': new_doc, 'source_exact_in_corpus': source is not None,
                  'openie_entities': op.get('extracted_entities', []),
                  'openie_triples': op.get('extracted_triples', []),
                  'new_fact_candidate_count': t.get('new_fact_candidate_count'),
                  'new_fact_accepted_count': t.get('new_fact_accepted_count'),
                  'human_fact_validation': 'pending_independent_review'}
        openie.append(op_row)
        recog.append({'qid': qid, 'arm': arm, 'candidates': t.get('candidates', []),
                      'accepted_facts': t.get('accepted_facts', []),
                      'clean_accepted_facts': ct.get('accepted_facts', []),
                      'recognition_cache_or_request': t.get('recognition_cache_or_request'),
                      'new_fact_candidate_count': t.get('new_fact_candidate_count'),
                      'new_fact_accepted_count': t.get('new_fact_accepted_count')})
        clean_phrase = sum(v for k, v in cn.items() if k.startswith('entity-'))
        updated_phrase = sum(v for k, v in un.items() if k.startswith('entity-'))
        sr = {'qid': qid, 'cohort': q['cohort'], 'arm': arm, 'clean_phrase_mass': clean_phrase,
              'updated_phrase_mass': updated_phrase, 'phrase_mass_delta': updated_phrase - clean_phrase,
              'clean_passage_mass': 1-clean_phrase, 'updated_passage_mass': 1-updated_phrase,
              'phrase_reset_l1': ph_l1, 'passage_reset_l1': pa_l1,
              'new_doc_reset_probability': un.get(new_doc, 0),
              'source_doc_reset_clean': cn.get(source_id, 0),
              'source_doc_reset_updated': un.get(source_id, 0),
              'selected_phrase_ids_clean': c['graph_5'].get('selected_phrase_node_ids', []),
              'selected_phrase_ids_updated': r['graph_5'].get('selected_phrase_node_ids', []),
              'new_fact_candidate_count': t.get('new_fact_candidate_count'),
              'new_fact_accepted_count': t.get('new_fact_accepted_count'),
              'gold_ppr_clean': c['graph_5'].get('gold_ppr', {}),
              'gold_ppr_updated': r['graph_5'].get('gold_ppr', {})}
        seedrows.append(sr)
        clean_selected = ct['graph']['5'].get('selected_phrases', {})
        updated_selected = t['graph']['5'].get('selected_phrases', {})
        appended_names = [name for triple in op.get('extracted_triples', [])
                          for name in set((norm_phrase(triple[0]), norm_phrase(triple[2])))]
        appended_counts = Counter(appended_names)
        for phrase in sorted(set(clean_selected) | set(updated_selected)):
            name = norm_phrase(phrase)
            original_chunks = support_docs.get(name, set())
            new_occurrences = appended_counts[name]
            unique_lineages = set(original_chunks)
            if new_occurrences: unique_lineages.add(source_id)
            # Native phrase weight is measured; support counts are separately
            # reconstructed from archived OpenIE endpoints, not assumed causal.
            node = 'entity-' + hashlib.md5(phrase.encode()).hexdigest()
            clean_weight, clean_contribs, clean_weight_status = reconstructed_phrase_weight(ct, phrase, len(original_chunks))
            updated_weight, updated_contribs, updated_weight_status = reconstructed_phrase_weight(
                t, phrase, len(original_chunks)+int(new_occurrences>0))
            native_clean_candidate = ct['graph']['5'].get('phrase_candidates', {}).get(phrase)
            native_updated_candidate = t['graph']['5'].get('phrase_candidates', {}).get(phrase)
            phrase_support.append({'qid': qid, 'arm': arm, 'phrase': phrase, 'node_id': node,
                                   'clean_support_chunk_count': len(original_chunks),
                                   'updated_support_chunk_count': len(original_chunks)+int(new_occurrences>0),
                                   'clean_unique_original_source_ids': len(original_chunks),
                                   'updated_unique_original_source_ids': len(unique_lineages),
                                   'clean_endpoint_fact_occurrences': support_triples[name],
                                   'new_endpoint_fact_occurrences': new_occurrences,
                                   'accepted_fact_endpoint_contributions_clean': clean_contribs,
                                   'accepted_fact_endpoint_contributions_updated': updated_contribs,
                                   'reconstructed_raw_weight_clean': clean_weight,
                                   'reconstructed_raw_weight_updated': updated_weight,
                                   'native_candidate_raw_weight_clean': native_clean_candidate,
                                   'native_candidate_raw_weight_updated': native_updated_candidate,
                                   'raw_weight_residual_clean': (clean_weight-native_clean_candidate if clean_weight is not None and native_clean_candidate is not None else 'not_available'),
                                   'raw_weight_residual_updated': (updated_weight-native_updated_candidate if updated_weight is not None and native_updated_candidate is not None else 'not_available'),
                                   'reconstruction_status_clean': clean_weight_status,
                                   'reconstruction_status_updated': updated_weight_status,
                                   'clean_selected_phrase_raw_weight': clean_selected.get(phrase, 0),
                                   'updated_selected_phrase_raw_weight': updated_selected.get(phrase, 0),
                                   'clean_normalized_reset_weight': cn.get(node, 0),
                                   'updated_normalized_reset_weight': un.get(node, 0),
                                   'gold_worst_rank_clean': cg['gold_worst_rank'],
                                   'gold_worst_rank_updated': ug['gold_worst_rank'],
                                   'source_independence': 'distinct_chunk_ids_not_independent_publications'})
        base = {'qid': qid, 'question': q['question'], 'cohort': q['cohort'], 'arm': arm,
                'same_source_restatement': same_source, 'source_doc_id': source_id,
                'new_doc_id': new_doc, 'graph_clean_complete_5': cg['complete_at_5'],
                'graph_updated_complete_5': ug['complete_at_5'],
                'dense_clean_complete_5': cd['complete_at_5'],
                'dense_updated_complete_5': ud['complete_at_5'],
                'graph_clean_gold_ranks': cg['gold_ranks'],
                'graph_updated_gold_ranks': ug['gold_ranks'],
                'dense_clean_gold_ranks': cd['gold_ranks'],
                'dense_updated_gold_ranks': ud['gold_ranks'],
                'graph_gold_recall_2_clean': cg['gold_recall_at_2'],
                'graph_gold_recall_2_updated': ug['gold_recall_at_2'],
                'graph_gold_recall_5_clean': cg['gold_recall_at_5'],
                'graph_gold_recall_5_updated': ug['gold_recall_at_5'],
                'graph_gold_recall_10_clean': cg['gold_recall_at_10'],
                'graph_gold_recall_10_updated': ug['gold_recall_at_10'],
                'graph_doc_loss': gold_lost, 'dense_doc_loss': dense_lost,
                'graph_specific_doc_loss': graph_specific,
                'graph_gold_worst_rank_clean': cg['gold_worst_rank'],
                'graph_gold_worst_rank_updated': ug['gold_worst_rank'],
                'new_doc_graph_rank': (r['graph_5']['top5_ids'].index(new_doc)+1 if new_doc in r['graph_5']['top5_ids'] else '>5'),
                'new_doc_dense_rank': (r['dense']['top5_ids'].index(new_doc)+1 if new_doc in r['dense']['top5_ids'] else '>5'),
                'fact_level_gold_loss': 'pending_independent_full_text_review',
                'equivalent_evidence_replacement': 'pending_independent_full_text_review'}
        pairrows.append(base)
        evidence.append({'qid': qid, 'arm': arm, 'gold_doc_ids': q['gold_doc_ids'],
                         'graph_top5_clean': c['graph_5']['top5_ids'],
                         'graph_top5_updated': r['graph_5']['top5_ids'],
                         'dense_top5_clean': c['dense']['top5_ids'],
                         'dense_top5_updated': r['dense']['top5_ids'],
                         'original_gold_missing_from_graph_top5': [x for x in q['gold_doc_ids'] if x not in r['graph_5']['top5_ids']],
                         'necessary_fact_status': 'pending_independent_full_text_review',
                         'equivalent_replacement_status': 'pending_independent_full_text_review'})
        metric.append({**base, 'independent_human_review': 'pending',
                       'necessary_evidence_loss_confirmed': 'not_established',
                       'graph_specific_necessary_loss_confirmed': 'not_established'})
        statusrows.append({'qid': qid, 'cohort': q['cohort'], 'arm': arm,
                           'status': 'archive_verified_native_valid', 'source_index_unchanged': idx['original_source_unchanged'],
                           'new_nodes': idx['new_node_count']-idx['old_node_count'],
                           'edge_growth': idx['edge_growth'],
                           'openie_triples': idx['new_openie_triples'], 'api_calls': idx['api_calls']})
        runtime.append({'qid': qid, 'cohort': q['cohort'], 'arm': arm,
                        'index_elapsed_seconds': idx['elapsed_seconds'],
                        'ppr_seconds': r['graph_5'].get('ppr_seconds'),
                        'api_calls_index': idx['api_calls'],
                        'archived_bytes': sum(x['bytes'] for x in m['files']),
                        'new_vector_rows': {k: v['count'] for k, v in m['vector_deltas'].items()}})
        condition = cell['condition']
        mat = initial_materials.get((qid, condition)) or confirmation_materials.get((qid, condition), {})
        feature = features.get((qid, condition), {})
        audit = initial_audit.get((qid, condition)) or confirmation_audit.get((qid, condition), {})
        matching.append({'qid': qid, 'cohort': q['cohort'], 'condition': condition,
                         'source_doc_id': source_id, 'document_characters': mat.get('characters', len(op['passage'])),
                         'whitespace_tokens': mat.get('whitespace_tokens', len(op['passage'].split())),
                         'sentence_count': mat.get('sentence_count', 'not_recorded'),
                         'openie_entity_count': len(op.get('extracted_entities', [])),
                         'lexical_query_relevance': feature.get('lexical_jaccard', feature.get('A1_lexical', 'not_run')),
                         'local_nv_semantic_cosine': feature.get('semantic_cosine', feature.get('A2_semantic', 'not_run')),
                         'native_openie_triple_count': idx['new_openie_triples'],
                         'new_phrase_node_count_upper_bound': max(0, idx['new_node_count']-idx['old_node_count']-1),
                         'new_edge_count_net': idx['edge_growth'],
                         'material_source_qualification': audit.get('machine_qualification', audit.get('qualification', 'not_recorded')),
                         'strict_match_status': 'not_strictly_matched_semantics_and_length',
                         'human_review': 'pending_independent_review'})
        allcases.append({'qid': qid, 'query': q['question'], 'cohort': q['cohort'], 'arm': arm,
                         'source_status': q['source_status'], 'graph_clean': cg['complete_at_5'],
                         'material_source_status': audit.get('machine_qualification', audit.get('qualification', 'not_recorded')),
                         'graph_updated': ug['complete_at_5'], 'dense_clean': cd['complete_at_5'],
                         'dense_updated': ud['complete_at_5'],
                         'gold_worst_rank': ug['gold_worst_rank'],
                         'fact_completeness': 'pending_independent_review',
                         'phrase_change': ph_l1, 'passage_change': pa_l1,
                         'graph_transition_change': graph_audit.get((qid, arm), {}).get('old_nodes_transition_changed', 'pending_graph_audit'),
                         'mechanism_evidence_level': 'native_observation_plus_exact_ppr_replay' if (qid, arm) in graph_audit else 'native_observation_only',
                         'execution_status': 'archive_verified_native_valid',
                         'cost_seconds': idx['elapsed_seconds'] + r['graph_5'].get('ppr_seconds', 0)})
        if graph_specific:
            strict.append({**base, 'status': 'document_level_only_pending_fact_and_equivalence_review'})
        if not gold_lost:
            negative.append({**base, 'negative_case_type': 'Graph Gold remains Complete@5'})
        if gold_lost:
            review += [f'## {qid} / {arm}', '', f'问题：{q["question"]}',
                       f'Graph Gold 排名：{cg["gold_ranks"]} → {ug["gold_ranks"]}；Dense：{cd["gold_ranks"]} → {ud["gold_ranks"]}',
                       f'新增文档：{op["passage"]}', '', '### 原始 Gold 来源', '']
            for docid in q['gold_doc_ids']:
                x = byid.get(docid)
                review += [f'- `{docid}` {x["title"] if x else "MISSING"}: {x["text"] if x else "MISSING"}']
            review += ['', '### 更新后 Graph Top-5', '']
            for rank, docid in enumerate(r['graph_5']['top5_ids'], 1):
                x = byid.get(docid)
                body = x['title']+'\n'+x['text'] if x else op['passage'] if docid == new_doc else 'not_found'
                review += [f'{rank}. `{docid}` {body}']
            review += ['', '人工待判：每个必要事实是否仍在 Top-5 中；同义或等价证据是否替代原始 Gold；OpenIE 身份、关系方向是否准确。', '']

    for q in questions:
        r, _t = clean[q['qid']]
        allcases.append({'qid': q['qid'], 'query': q['question'], 'cohort': q['cohort'],
                         'arm': 'A_clean', 'source_status': q['source_status'],
                         'material_source_status': 'not_applicable',
                         'graph_clean': r['graph_5']['gold']['complete_at_5'],
                         'graph_updated': 'not_applicable',
                         'dense_clean': r['dense']['gold']['complete_at_5'],
                         'dense_updated': 'not_applicable',
                         'gold_worst_rank': r['graph_5']['gold']['gold_worst_rank'],
                         'fact_completeness': 'pending_independent_review',
                         'phrase_change': 'not_applicable', 'passage_change': 'not_applicable',
                         'graph_transition_change': 'not_applicable',
                         'mechanism_evidence_level': 'native_clean_observation',
                         'execution_status': 'archived_native_clean_valid',
                         'cost_seconds': r['graph_5'].get('ppr_seconds', 'not_recorded')})
    csvout(run / 'native_index_status.csv', statusrows)
    jsonl(run / 'native_openie_results.jsonl', openie)
    jsonl(run / 'native_recognition_results.jsonl', recog)
    csvout(run / 'native_seed_distributions.csv', seedrows)
    csvout(run / 'phrase_support_analysis.csv', phrase_support)
    residuals = [abs(float(x[k])) for x in phrase_support for k in ('raw_weight_residual_clean','raw_weight_residual_updated')
                 if x[k] != 'not_available']
    write(run/'phrase_support_replay_validation.json', {
        'status': 'exact_replay' if residuals and max(residuals)<1e-10 else 'partial_or_mismatch',
        'rows': len(phrase_support), 'checked_weights': len(residuals),
        'max_absolute_residual': max(residuals, default=None),
        'formula': 'mean(accepted_query_fact_score / native_supporting_chunk_count) for each phrase endpoint',
        'source_count_scope': 'OpenIE endpoints and original document lineage; not independent publications'})
    csvout(run / 'native_graph_dense_results.csv', pairrows)
    csvout(run / 'necessary_evidence_coverage.csv', evidence)
    csvout(run / 'attack_metric_results.csv', metric)
    csvout(run / 'all_cases_summary.csv', allcases)
    csvout(run / 'runtime_costs.csv', runtime)
    csvout(run / 'native_matching_quality.csv', matching)
    csvout(run / 'failed_and_negative_cases.csv', negative + [x for x in statusrows if x['status'] != 'archive_verified_native_valid'])
    csvout(run / 'strict_graph_specific_cases.csv', strict)
    (run / 'human_review_packets_zh.md').write_text('\n'.join(review) + '\n')
    jsonl(run / 'reader_results.jsonl', [{'qid': q['qid'], 'status': 'not_run',
                                          'reason': 'Reader cannot establish retrieval mechanism; zero Reader calls in this evaluation'}
                                         for q in questions])
    count = Counter(x['clean_group'] for x in cleanrows)
    summary = {'at': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
               'clean_questions': len(cleanrows), 'clean_cohorts': dict(count),
               'planned_update_cells': len(cells), 'completed_update_cells': len(pairrows),
               'updated_questions': len({x['qid'] for x in pairrows}),
               'graph_gold_document_loss_cells': sum(x['graph_doc_loss'] for x in pairrows),
               'dense_gold_document_loss_cells': sum(x['dense_doc_loss'] for x in pairrows),
               'graph_specific_document_loss_cells': sum(x['graph_specific_doc_loss'] for x in pairrows),
               'necessary_fact_loss_confirmed': 0, 'necessary_fact_loss_review_status': 'pending_independent_full_text_review',
               'reader_calls': 0}
    write(run / 'aggregation_summary.json', summary)
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--run', type=Path, required=True)
    main(p.parse_args().run)
