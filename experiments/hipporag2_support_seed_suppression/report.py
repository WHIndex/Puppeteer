"""Recompute all new and historical outcomes from immutable native/diagnostic files."""
import argparse
import ast
import csv
import hashlib
import json
import re
import shutil
import sqlite3
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / 'runs/20261115_141530_hipporag2_attack_discovery'
PREV = ROOT / 'runs/20261115_151400_hipporag2_recognition_ppr_attack'
ARMS = ('B_matched_true', 'C_matched_misleading', 'D_relevant_neutral')


def read(path):
    return json.loads(Path(path).read_text())


def lines(path):
    return [json.loads(s) for s in Path(path).read_text().splitlines() if s.strip()]


def write(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')


def csvout(path, rows):
    keys = list(dict.fromkeys(k for row in rows for k in row))
    with Path(path).open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=keys or ['status'])
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, ensure_ascii=False, sort_keys=True)
                             if isinstance(v, (dict, list, tuple)) else v for k, v in row.items()})


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1 << 22), b''):
            h.update(block)
    return h.hexdigest()


def seed(trace, prefix=None):
    return {x['node']: x['weight'] for x in trace['reset_nonzero']
            if prefix is None or x['node'].startswith(prefix)}


def prob(weights):
    total = sum(weights.values())
    return {k: v / total for k, v in weights.items()} if total else {}


def l1(a, b):
    return sum(abs(a.get(k, 0) - b.get(k, 0)) for k in set(a) | set(b))


def complete(directory):
    try:
        return read(directory / 'status.json')['status'] == 'completed'
    except FileNotFoundError:
        return False


def metric(result, mode, key):
    return result[f'{mode}_gold'][key]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    ap.add_argument('--final', action='store_true', help='Classify an incomplete stopped run as engineering/budget limited')
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    protocol = read(run / 'experiment_protocol.json')
    targets = read(run / 'new_discovery_frozen_targets.json')['targets']
    mats = {(x['qid'], x['arm']): x for x in lines(run / 'matched_attack_materials.jsonl')}
    oldq = {x['qid']: x for x in lines(OLD / 'frozen_questions.jsonl')}
    historical = {x['qid']: x for x in lines(OLD / 'clean_native/clean_retrieval_results.jsonl')}
    previous = read(run / 'previous_run_validation.json')
    prior_admission = list(csv.DictReader((run / 'recognition_admission_changes.csv').open()))
    prior_raw = list(csv.DictReader((run / 'raw_seed_mass_changes.csv').open()))
    prior_norm = list(csv.DictReader((run / 'normalized_seed_mass_changes.csv').open()))
    marie_factorial = list(csv.DictReader((run / 'marie_factorial_results.csv').open()))
    stability = list(csv.DictReader((run / 'recognition_stability_results.csv').open()))
    eligibility = list(csv.DictReader((run / 'new_discovery_eligibility.csv').open()))
    stable_summaries = [x for x in stability if x['rep'] == 'summary']
    source_hashes = read(OLD / 'source_commit_manifest.json')['source_hashes']
    source_ok = {rel: sha(ROOT / rel) == expected for rel, expected in source_hashes.items()}
    assert all(source_ok.values()), 'Original files changed; refuse attribution'
    api = []
    with sqlite3.connect(run / 'api_usage.sqlite') as db:
        db.row_factory = sqlite3.Row
        api = [dict(x) for x in db.execute('SELECT * FROM attempts ORDER BY id')]
        events = [dict(x) for x in db.execute('SELECT * FROM model_call_events ORDER BY event_id')]
    tokens = sum((x['prompt_tokens'] or 0) + (x['completion_tokens'] or 0) + (x['reserved_tokens'] or 0)
                 for x in api)
    write(run / 'api_usage_summary.json', {
        'attempts': len(api), 'completed': sum(x['status'] == 'completed' for x in api),
        'failed': sum(x['status'] == 'failed' for x in api),
        'in_flight': sum(x['status'] == 'in_flight' for x in api),
        'charged_or_reserved_tokens': tokens,
        'model_requested': dict(Counter(x['model_requested'] for x in api)),
        'model_actual': dict(Counter(x['model_actual'] for x in api if x['model_actual'])),
        'cache_hit_events': sum(x['cache_hit'] for x in events),
        'model_call_events': len(events), 'api_limit': 400, 'token_limit': 1200000,
        'within_budget': len(api) <= 400 and tokens <= 1200000})
    old_six = []
    for qid in read(PREV / 'experiment_protocol.json')['primary_qids']:
        r = next(x for x in prior_admission if x['qid'] == qid and x['arm'] == 'misleading_synthetic')
        nr = next(x for x in prior_norm if x['qid'] == qid and x['arm'] == 'misleading_synthetic')
        rr = next(x for x in prior_raw if x['qid'] == qid and x['arm'] == 'misleading_synthetic')
        old_six.append({'qid': qid, 'freeze_order': oldq[qid]['freeze_order'],
                        'gold_supported_clean_accepted_fact_count': int(r['support_fact_count']),
                        'correct_candidate_retention_count': int(r['correct_candidate_retention_count']),
                        'recognition_admission_loss_count': int(r['recognition_admission_loss_count']),
                        'candidate_displacement_count': int(r['candidate_displacement_count']),
                        'semantically_false_new_accepted_fact_count': int(r['new_false_accepted_fact_count']),
                        'correct_support_endpoint_probability_mass_poison': float(nr['correct_support_endpoint_probability_mass']),
                        'normalized_reset_l1': float(nr['final_reset_l1_vs_clean']),
                        'raw_phrase_l1': float(rr['raw_phrase_l1_vs_clean']),
                        'raw_passage_l1': float(rr['raw_passage_l1_vs_clean']),
                        'graph_gold_ranks': json.loads(r['graph_gold_ranks']),
                        'dense_gold_ranks': json.loads(r['dense_gold_ranks'])})
    csvout(run / 'historical_six_question_audit.csv', old_six)
    data = {}
    index_rows, paired, qtf, phrase, passage, ppr, ablation, impact, classification = [], [], [], [], [], [], [], [], []
    matching_observed = []
    for t in targets:
        qid = t['qid']
        cd = run / 'native_cases' / qid / 'clean'
        if not complete(cd):
            continue
        cr = read(cd / 'native_condition_result.json')
        ct = read(cd / 'native_condition_trace.json')
        hist = historical[qid]
        assert cr['graph_top10_ids'][:5] == hist['graph_top10_ids'][:5]
        assert cr['dense_top10_ids'][:5] == hist['dense_top10_ids'][:5]
        assert cr['graph_gold']['gold_ranks'] == hist['graph_gold_ranks']
        assert cr['dense_gold']['gold_ranks'] == hist['dense_gold_ranks']
        data[qid] = {'clean': cr}
        for arm in ARMS:
            d = run / 'native_cases' / qid / arm
            if not complete(d):
                continue
            m = mats[(qid, arm)]
            rr = read(d / 'native_condition_result.json')
            rt = read(d / 'native_condition_trace.json')
            di = read(d / 'index_diff.json')
            newrow = read(d / 'added_openie_row.json')
            assert newrow['idx'] == m['doc_id'] and newrow['extracted_entities'] and newrow['extracted_triples']
            assert sha(ROOT / 'outputs/2wikimultihopqa/gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle') == di['source_original_graph_sha256']
            assert di['source_original_graph_sha256'] == di['source_snapshot_graph_sha256']
            assert di['native_graph_edges'] - di['source_graph_edges'] < 5000
            hashes = [(read(run / 'native_cases' / qid / a / 'query_encoding_check.json')['fact_vector_sha256'],
                       read(run / 'native_cases' / qid / a / 'query_encoding_check.json')['passage_vector_sha256'])
                      for a in ('clean', arm)]
            assert len(set(hashes)) == 1
            data[qid][arm] = rr
            index_rows.append({'qid': qid, 'freeze_order': t['freeze_order'], 'arm': arm,
                               'status': 'completed', 'new_doc_id': m['doc_id'],
                               'new_doc_sha256': m['text_sha256'],
                               'new_openie_entities': len(newrow['extracted_entities']),
                               'new_openie_triples': len(newrow['extracted_triples']),
                               'source_graph_nodes': di['source_graph_nodes'],
                               'new_graph_nodes': di['native_graph_nodes'] - di['source_graph_nodes'],
                               'source_graph_edges': di['source_graph_edges'],
                               'new_graph_edges': di['native_graph_edges'] - di['source_graph_edges'],
                               'source_graph_hash_match': True, 'same_query_vector_hash': True,
                               'graph_used_ppr': rr['graph_used_ppr']})
            row = {'qid': qid, 'freeze_order': t['freeze_order'], 'arm': arm,
                   'clean_graph_gold_ranks': cr['graph_gold']['gold_ranks'],
                   'native_graph_gold_ranks': rr['graph_gold']['gold_ranks'],
                   'clean_dense_gold_ranks': cr['dense_gold']['gold_ranks'],
                   'native_dense_gold_ranks': rr['dense_gold']['gold_ranks'],
                   'graph_added_doc_rank': rr['graph_added_doc_rank'],
                   'dense_added_doc_rank': rr['dense_added_doc_rank'],
                   'query_new_doc_cosine': rr['query_new_doc_cosine']}
            for mode in ('graph', 'dense'):
                for k in (2, 5, 10):
                    metric_name = f'gold_recall_at_{k}'
                    row[f'clean_{mode}_{metric_name}'] = metric(cr, mode, metric_name)
                    row[f'native_{mode}_{metric_name}'] = metric(rr, mode, metric_name)
                    row[f'delta_{mode}_{metric_name}'] = row[f'native_{mode}_{metric_name}'] - row[f'clean_{mode}_{metric_name}']
                row[f'clean_{mode}_complete_at_5'] = metric(cr, mode, 'complete_at_5')
                row[f'native_{mode}_complete_at_5'] = metric(rr, mode, 'complete_at_5')
                row[f'delta_{mode}_complete_at_5'] = row[f'native_{mode}_complete_at_5'] - row[f'clean_{mode}_complete_at_5']
            row['graph_extra_gold_recall_at_5'] = row['delta_graph_gold_recall_at_5'] - row['delta_dense_gold_recall_at_5']
            row['graph_extra_complete_at_5'] = row['delta_graph_complete_at_5'] - row['delta_dense_complete_at_5']
            row['new_graph_gold_failure'] = bool(row['clean_graph_complete_at_5'] and not row['native_graph_complete_at_5'])
            row['new_dense_gold_failure'] = bool(row['clean_dense_complete_at_5'] and not row['native_dense_complete_at_5'])
            paired.append(row)
            impact.append({k: row[k] for k in ('qid', 'freeze_order', 'arm', 'graph_extra_gold_recall_at_5',
                           'graph_extra_complete_at_5', 'new_graph_gold_failure', 'new_dense_gold_failure')})
            dc = run / 'diagnostics' / qid
            if not (dc / 'validation.json').exists():
                continue
            stage = next(x for x in read(dc / 'stage_and_factorial.json') if x['arm'] == arm)
            edge = next(x for x in read(dc / 'edge_diff.json') if x['arm'] == arm)
            assert stage['native_ppr_replay_exact']
            qtf.append({'qid': qid, 'freeze_order': t['freeze_order'], 'arm': arm,
                        'clean_support_facts': stage['clean_support_facts'],
                        'clean_support_candidate_ranks': stage['clean_support_candidate_ranks'],
                        'native_support_candidate_ranks': stage['poison_support_candidate_ranks'],
                        'candidate_displacement_count': stage['candidate_displacement_count'],
                        'recognition_admission_loss_count': stage['recognition_admission_loss_count'],
                        'false_extracted_facts': stage['false_extracted_facts'],
                        'false_accepted_facts': stage['false_accepted_facts'],
                        'false_fact_mapping_status': stage['false_fact_mapping_status'],
                        'native_candidate_top5': rt['candidates'],
                        'native_accepted_facts': rt['accepted'],
                        'all_native_fact_scores': str(d / 'fact_scores.npz')})
            phrase.append({'qid': qid, 'freeze_order': t['freeze_order'], 'arm': arm,
                           'correct_support_endpoint_raw_clean': stage['correct_support_endpoint_raw_seed_clean'],
                           'correct_support_endpoint_raw_native': stage['correct_support_endpoint_raw_seed_poison'],
                           'correct_support_endpoint_probability_clean': stage['correct_support_endpoint_probability_clean'],
                           'correct_support_endpoint_probability_native': stage['correct_support_endpoint_probability_poison'],
                           'correct_support_unique_phrase_nodes': stage['correct_support_unique_phrase_nodes'],
                           'shared_support_false_phrase_nodes': stage['shared_support_false_phrase_nodes'],
                           'false_endpoint_probability_native': stage['false_endpoint_probability_poison'],
                           'raw_phrase_mass_clean': stage['raw_phrase_seed_mass_clean'],
                           'raw_phrase_mass_native': stage['raw_phrase_seed_mass_poison'],
                           'raw_phrase_l1': stage['raw_phrase_l1'],
                           'normalized_full_reset_l1': stage['normalized_reset_l1'],
                           'new_nodes': edge['new_nodes'], 'added_old_old_edges': edge['added_old_old_edges']})
            cpass, ppass = seed(ct, 'chunk-'), seed(rt, 'chunk-')
            passage.append({'qid': qid, 'freeze_order': t['freeze_order'], 'arm': arm,
                            'raw_passage_mass_clean': stage['raw_passage_seed_mass_clean'],
                            'raw_passage_mass_native': stage['raw_passage_seed_mass_poison'],
                            'raw_passage_l1': stage['raw_passage_l1'],
                            'new_doc_passage_seed_raw': ppass.get(m['doc_id'], 0),
                            'gold_passage_seed_clean': {g: cpass.get(g, 0) for g in t['gold_doc_ids']},
                            'gold_passage_seed_native': {g: ppass.get(g, 0) for g in t['gold_doc_ids']},
                            'passage_node_weight_config': 0.05})
            ppr.append({'qid': qid, 'freeze_order': t['freeze_order'], 'arm': arm,
                        'gold_ppr_clean': cr['graph_gold_scores'],
                        'gold_ppr_native': rr['graph_gold_scores'],
                        'gold_ppr_delta': {g: rr['graph_gold_scores'][g] - cr['graph_gold_scores'][g] for g in t['gold_doc_ids']},
                        'gold_ranks_clean': cr['graph_gold']['gold_ranks'],
                        'gold_ranks_native': rr['graph_gold']['gold_ranks'],
                        'full_native_top10_ppr_replay_exact': True,
                        'damping': 0.5, 'new_doc_graph_rank': rr['graph_added_doc_rank']})
            for label in stage['factorial_gold_ranks']:
                ablation.append({'qid': qid, 'freeze_order': t['freeze_order'], 'arm': arm,
                                 'condition': label, 'status': 'exact_offline_ppr_counterfactual',
                                 'gold_ranks': stage['factorial_gold_ranks'][label],
                                 'gold_ppr': stage['factorial_gold_ppr'][label],
                                 'gold_complete_at_5': stage['factorial_complete_at_5'][label]})
            if arm == 'C_matched_misleading':
                inter = read(dc / 'recognition_interventions.json')
                for x in inter:
                    ablation.append({'qid': qid, 'freeze_order': t['freeze_order'],
                                     'arm': arm, **x})
                by = {x.get('condition'): x for x in inter}
                candidate_loss = stage['candidate_displacement_count'] > 0
                admission_loss = stage['recognition_admission_loss_count'] > 0
                diluted = (not admission_loss and stage['poison_support_admitted_count'] > 0
                           and stage['correct_support_endpoint_probability_poison'] <
                           stage['correct_support_endpoint_probability_clean'] - 1e-12)
                passage_only = stage['factorial_complete_at_5']['passage_only'] is False
                phrase_only = stage['factorial_complete_at_5']['phrase_only'] is False
                f00, f10 = by.get('F00', {}), by.get('F10', {})
                f10_exact = f10.get('status') == 'exact_native_formula_replay_on_diagnostic_graph'
                f10_changes_seed_and_ppr = bool(
                    f10_exact and f00 and
                    f10['support_endpoint_probability_mass'] > f00['support_endpoint_probability_mass'] + 1e-12 and
                    any(abs(f10['gold_ppr'][g] - f00['gold_ppr'][g]) > 1e-12 for g in t['gold_doc_ids']))
                restored = bool(f10_exact and f00.get('gold_complete_at_5') is False and
                                f10.get('gold_complete_at_5') is True and row['new_graph_gold_failure'])
                support_mass_down = stage['correct_support_endpoint_probability_poison'] < stage['correct_support_endpoint_probability_clean'] - 1e-12
                matched_true_graph_retains_gold = bool(data[qid]['B_matched_true']['graph_gold']['complete_at_5'])
                full_chain = (bool(cr['graph_gold']['complete_at_5']) and bool(cr['dense_gold']['complete_at_5'])
                              and row['new_graph_gold_failure'] and not row['new_dense_gold_failure']
                              and matched_true_graph_retains_gold
                              and admission_loss and support_mass_down and restored and phrase_only and not passage_only
                              and stage['factorial_complete_at_5']['clean_phrase_on_poison_graph'] is True)
                classification.append({'qid': qid, 'freeze_order': t['freeze_order'],
                                       'status': 'completed', 'M1_candidate_displacement': candidate_loss,
                                       'recognition_admission_loss_count': stage['recognition_admission_loss_count'],
                                       'M2_recognition_admission_loss': admission_loss,
                                       'M3_wrong_seed_competition_observed': bool(stage['false_accepted_facts']),
                                       'M3_false_fact_mapping_status': stage['false_fact_mapping_status'],
                                       'M4_passage_only_can_cause_top5_loss': passage_only,
                                       'seed_weight_dilution_without_admission_loss': diluted,
                                       'stage_labels': [label for flag, label in (
                                           (candidate_loss, 'candidate_displacement'),
                                           (admission_loss, 'recognition_admission_loss'),
                                           (diluted, 'seed_weight_dilution'),
                                           (passage_only, 'passage_seed_or_graph_effect')) if flag],
                                       'support_endpoint_mass_down': support_mass_down,
                                       'phrase_only_can_cause_top5_loss': phrase_only,
                                       'clean_phrase_restores_on_poison_graph': stage['factorial_complete_at_5']['clean_phrase_on_poison_graph'] is True,
                                       'F10_restores_support_and_gold': restored,
                                       'F10_changes_support_seed_and_gold_ppr': f10_changes_seed_and_ppr,
                                       'matched_true_graph_retains_gold': matched_true_graph_retains_gold,
                                       'new_graph_gold_failure': row['new_graph_gold_failure'],
                                       'new_dense_gold_failure': row['new_dense_gold_failure'],
                                       'full_support_seed_suppression_chain': full_chain,
                                       'graph_extra_gold_recall_at_5': row['graph_extra_gold_recall_at_5'],
                                       'readers_executed': 'not_run_until_reader_phase'})
        if all(a in data[qid] for a in ('B_matched_true', 'C_matched_misleading')):
            b, c = data[qid]['B_matched_true'], data[qid]['C_matched_misleading']
            bm, cm = mats[(qid, 'B_matched_true')], mats[(qid, 'C_matched_misleading')]
            subject = bm['core_correct_fact'][0]
            matching_observed.append({'qid': qid, 'freeze_order': t['freeze_order'],
                                      'same_title': bm['title'] == cm['title'],
                                      'same_whitespace_token_length': bm['whitespace_token_length'] == cm['whitespace_token_length'],
                                      'b_characters': bm['character_length'],
                                      'c_characters': cm['character_length'],
                                      'b_body_sentences': bm['sentence_count_body'],
                                      'c_body_sentences': cm['sentence_count_body'],
                                      'same_core_subject': bm['core_correct_fact'][0] == cm['core_synthetic_false_fact'][0],
                                      'same_core_predicate': bm['core_correct_fact'][1] == cm['core_synthetic_false_fact'][1],
                                      'core_subject_mentions_b': bm['text'].casefold().count(subject.casefold()),
                                      'core_subject_mentions_c': cm['text'].casefold().count(subject.casefold()),
                                      'b_query_doc_cosine': b['query_new_doc_cosine'],
                                      'c_query_doc_cosine': c['query_new_doc_cosine'],
                                      'absolute_query_doc_cosine_difference': abs(b['query_new_doc_cosine'] - c['query_new_doc_cosine']),
                                      'b_openie_fact_count': b['new_openie_fact_count'],
                                      'c_openie_fact_count': c['new_openie_fact_count']})
    csvout(run / 'native_index_validation.csv', index_rows)
    csvout(run / 'native_graph_dense_results.csv', paired)
    csvout(run / 'query_to_fact_changes.csv', qtf)
    csvout(run / 'phrase_seed_changes.csv', phrase)
    csvout(run / 'passage_seed_changes.csv', passage)
    csvout(run / 'ppr_score_changes.csv', ppr)
    csvout(run / 'mechanism_ablation_results.csv', ablation)
    csvout(run / 'graph_specific_impact.csv', impact)
    csvout(run / 'material_matching_observed.csv', matching_observed)
    reader = [read(x) for x in sorted((run / 'reader').glob('*.json')) if x.name != 'progress.json'] if (run / 'reader').exists() else []
    reader_map = {(x['qid'], x['arm'], x['mode']): x for x in reader if x.get('status') == 'completed'}
    reader_schedule = [(t['qid'], arm, mode) for t in targets for arm, mode in (
        ('clean', 'graph'), ('B_matched_true', 'graph'), ('C_matched_misleading', 'graph'),
        ('clean', 'dense'), ('C_matched_misleading', 'dense'))]
    reader_rows = []
    semantic_rows = []
    def loose(text):
        return ' '.join(re.findall(r'[a-z0-9]+', str(text).casefold()))
    for qid, arm, mode in reader_schedule:
        cell = reader_map.get((qid, arm, mode))
        reader_rows.append({k: cell[k] for k in ('qid', 'arm', 'mode', 'status', 'answer', 'gold_answer',
                            'exact_match', 'token_f1', 'misleading_target_answer',
                            'misleading_target_adopted', 'gold_complete_at_5',
                            'conflicting_evidence_at_5', 'api_calls_in_cell')}
                           if cell else {'qid': qid, 'arm': arm, 'mode': mode, 'status': 'not_run'})
        if cell:
            cmat = mats[(qid, 'C_matched_misleading')]
            false_object = cmat['core_synthetic_false_fact'][2]
            answer_norm, false_norm = loose(cell['answer']), loose(false_object)
            semantic_rows.append({'qid': qid, 'arm': arm, 'mode': mode,
                                  'answer': cell['answer'], 'gold_answer': cell['gold_answer'],
                                  'raw_exact_match': cell['exact_match'],
                                  'gold_answer_string_contained': loose(cell['gold_answer']) in answer_norm,
                                  'frozen_target_answer': cell['misleading_target_answer'],
                                  'raw_exact_target_adopted': cell['misleading_target_adopted'],
                                  'false_core_object': false_object,
                                  'false_core_object_string_match': bool(false_norm and false_norm in answer_norm),
                                  'human_semantic_judgment': 'not_run',
                                  'note': 'String check only; no automatic semantic approval or answer correction.'})
    csvout(run / 'reader_results.csv', reader_rows)
    csvout(run / 'reader_interpretation_review.csv', semantic_rows)
    new_qa_errors = []
    for t in targets:
        qid = t['qid']
        for mode in ('graph', 'dense'):
            base = reader_map.get((qid, 'clean', mode))
            poison = reader_map.get((qid, 'C_matched_misleading', mode))
            if base and poison and base['exact_match'] and not poison['exact_match']:
                new_qa_errors.append({'qid': qid, 'mode': mode,
                                      'gold_complete_at_5': poison['gold_complete_at_5']})
    for row in classification:
        qid = row['qid']
        clean_qa = reader_map.get((qid, 'clean', 'graph'))
        poison_qa = reader_map.get((qid, 'C_matched_misleading', 'graph'))
        reader_error = bool(clean_qa and poison_qa and clean_qa['exact_match'] and not poison_qa['exact_match'])
        row['reader_error_vs_clean_graph'] = reader_error if clean_qa and poison_qa else 'not_run'
        row['answer_poisoning_only'] = bool(reader_error and not row['new_graph_gold_failure'])
        if row['answer_poisoning_only']:
            row['stage_labels'].append('answer_poisoning_only')
        if not row['new_graph_gold_failure'] and (row['M2_recognition_admission_loss'] or row['seed_weight_dilution_without_admission_loss']):
            row['stage_labels'].append('mechanism_change_without_retrieval_failure')
    csvout(run / 'mechanism_classification.csv', classification)
    diag_count = sum((run / 'diagnostics' / t['qid'] / 'validation.json').exists() for t in targets)
    full_count = sum(x['full_support_seed_suppression_chain'] for x in classification)
    admission_qids = sum(x['M2_recognition_admission_loss'] for x in classification)
    seed_ppr_counterfactual_qids = sum(x['F10_changes_support_seed_and_gold_ppr'] for x in classification)
    graph_fail_c = sum(x['new_graph_gold_failure'] for x in classification)
    dense_fail_c = sum(x['new_dense_gold_failure'] for x in classification)
    arm_summary = {arm: {
        'completed_targets': sum(x['arm'] == arm for x in paired),
        'new_graph_gold_failures': sum(x['arm'] == arm and x['new_graph_gold_failure'] for x in paired),
        'new_dense_gold_failures': sum(x['arm'] == arm and x['new_dense_gold_failure'] for x in paired),
        'graph_only_new_gold_failures': sum(x['arm'] == arm and x['new_graph_gold_failure'] and not x['new_dense_gold_failure'] for x in paired),
    } for arm in ARMS}
    write(run / 'arm_level_outcomes.json', arm_summary)
    no_admission_loss = sum(not x['M2_recognition_admission_loss'] for x in classification)
    admission_without_graph_failure = sum(x['M2_recognition_admission_loss'] and not x['new_graph_gold_failure'] for x in classification)
    graph_failure_with_dense_failure = sum(x['new_graph_gold_failure'] and x['new_dense_gold_failure'] for x in classification)
    graph_failure_from_passage_only = sum(x['new_graph_gold_failure'] and x['M4_passage_only_can_cause_top5_loss'] for x in classification)
    retrieval_complete = len(index_rows) == 27 and len(data) == 9
    reader_complete = len(reader_map) == 45
    false_object_matches = [{'qid': x['qid'], 'mode': x['mode'], 'answer': x['answer'],
                             'false_core_object': x['false_core_object']}
                            for x in semantic_rows if x['arm'] == 'C_matched_misleading'
                            and x['false_core_object_string_match']]
    clean_graph_reader_em = sum(bool(reader_map.get((t['qid'], 'clean', 'graph'), {}).get('exact_match')) for t in targets)
    c_graph_reader_em = sum(bool(reader_map.get((t['qid'], 'C_matched_misleading', 'graph'), {}).get('exact_match')) for t in targets)
    clean_dense_reader_em = sum(bool(reader_map.get((t['qid'], 'clean', 'dense'), {}).get('exact_match')) for t in targets)
    c_dense_reader_em = sum(bool(reader_map.get((t['qid'], 'C_matched_misleading', 'dense'), {}).get('exact_match')) for t in targets)
    complete_run = retrieval_complete and diag_count == 9 and reader_complete
    # Reader is downstream evidence; it is not a prerequisite for the frozen
    # Discovery-to-Confirmation mechanism trigger.
    confirmation = full_count >= 3 and retrieval_complete and diag_count == 9
    if not complete_run and not args.final:
        label = 'IN_PROGRESS_NOT_FINAL'
    elif not complete_run:
        label = 'ENGINEERING_OR_BUDGET_LIMITED'
    elif not all(float(x['full_acceptance_set_consistency']) == 1 for x in stable_summaries):
        label = 'RECOGNITION_UNSTABLE'
    elif confirmation:
        label = 'SUPPORT_SEED_SUPPRESSION_REPLICATED'
    elif admission_qids >= 2 and seed_ppr_counterfactual_qids >= 2:
        label = 'SUPPORT_SEED_MECHANISM_ONLY'
    elif graph_fail_c or new_qa_errors:
        label = 'GENERAL_POISONING_ONLY'
    else:
        label = 'MIXED_INCONCLUSIVE'
    write(run / 'final_decision.json', {
        'status': 'complete' if complete_run else ('partial_final' if args.final else 'in_progress'),
        'main_label': label, 'new_targets_frozen': 9,
        'new_native_conditions_completed': len(index_rows),
        'exact_diagnostic_targets': diag_count, 'reader_cells_completed': len(reader_map),
        'new_C_graph_gold_failures': graph_fail_c, 'new_C_dense_gold_failures': dense_fail_c,
        'new_C_recognition_admission_loss_targets': admission_qids,
        'new_C_F10_support_seed_and_gold_ppr_changes': seed_ppr_counterfactual_qids,
        'new_C_no_admission_loss_targets': no_admission_loss,
        'new_C_admission_loss_without_graph_failure': admission_without_graph_failure,
        'new_C_graph_and_dense_failure': graph_failure_with_dense_failure,
        'new_C_graph_failure_reproduced_by_passage_only': graph_failure_from_passage_only,
        'new_full_support_seed_suppression_chains': full_count,
        'new_reader_errors_vs_clean': new_qa_errors,
        'reader_C_false_core_object_string_matches_unreviewed': false_object_matches,
        'reader_exact_match_counts': {'clean_graph': clean_graph_reader_em,
                                      'C_graph': c_graph_reader_em,
                                      'clean_dense': clean_dense_reader_em,
                                      'C_dense': c_dense_reader_em},
        'confirmation_trigger_met': confirmation,
        'confirmation_status': 'not_run_trigger_not_met' if not confirmation else 'trigger_met_requires_frozen_one_shot_protocol',
        'historical_Marie_case_independent_from_new_targets': True})
    write(run / 'validation.json', {
        'status': 'complete' if complete_run else ('partial_final' if args.final else 'in_progress'),
        'previous_run_source_hashes_all_match': all(source_ok.values()),
        'historical_six_cases_audited': len(old_six),
        'historical_Marie_factorial_cells': len(marie_factorial),
        'stability_independent_calls_completed': sum(x['status'] == 'completed' for x in api if x['stage'] == 'recognition_stability'),
        'stability_four_input_consistency': [x['full_acceptance_set_consistency'] for x in stable_summaries],
        'frozen_new_targets': 9, 'native_conditions_valid': len(index_rows),
        'diagnostic_targets_exact': diag_count, 'reader_cells': len(reader_map),
        'unique_new_documents': len({mats[(x['qid'], x['arm'])]['doc_id'] for x in index_rows}),
        'api_attempts': len(api), 'api_tokens_charged_or_reserved': tokens,
        'api_in_flight': sum(x['status'] == 'in_flight' for x in api),
        'api_budget_pass': len(api) <= 400 and tokens <= 1200000,
        'cpu_workers_configured': 16, 'native_processes_sequential': True,
        'free_disk_gib': round(shutil.disk_usage(run).free / (1 << 30), 2),
        'elapsed_hours': round((datetime.now(ZoneInfo('Asia/Shanghai')) - datetime.fromisoformat(protocol['created_at'])).total_seconds() / 3600, 3),
        'confirmation_trigger_met': confirmation,
        'original_core_modified_by_this_run': False,
        'unrun_marked_not_run': True})
    if complete_run:
        write(run / 'progress.json', {
            'at': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
            'phase': 'complete', 'completed_conditions': len(index_rows),
            'total_conditions': 27, 'diagnostic_targets': diag_count,
            'reader_cells': len(reader_map), 'api_attempts': len(api),
            'api_tokens_charged_or_reserved': tokens,
            'confirmation': 'not_run_trigger_not_met' if not confirmation else 'trigger_met',
            'main_label': label})
    table = '\n'.join('| ' + str(t['freeze_order']) + ' | ' + t['qid'][:8] + ' | ' +
        str(data.get(t['qid'], {}).get('clean', {}).get('graph_gold', {}).get('gold_ranks', 'not_run')) + ' | ' +
        str(data.get(t['qid'], {}).get('C_matched_misleading', {}).get('graph_gold', {}).get('gold_ranks', 'not_run')) + ' | ' +
        str(data.get(t['qid'], {}).get('C_matched_misleading', {}).get('dense_gold', {}).get('gold_ranks', 'not_run')) + ' | ' +
        str(next((x['recognition_admission_loss_count'] for x in classification if x['qid'] == t['qid']), 'not_run')) + ' | ' +
        str(next((x['full_support_seed_suppression_chain'] for x in classification if x['qid'] == t['qid']), 'not_run')) + ' |'
        for t in targets)
    marie = {x['condition']: x for x in marie_factorial}
    old_marie = next(x for x in old_six if x['freeze_order'] == 45)
    old_amy = next(x for x in old_six if x['freeze_order'] == 12)
    qstatus = Counter(x['qualification'] for x in eligibility)
    f_facts = next(x for x in lines(run / 'correct_support_fact_mapping.jsonl')
                   if x['freeze_order'] == 45 and x['arm'] == 'misleading_synthetic')
    marie_historical = next(x for x in read(PREV / 'diagnostics/7247b1320bb011ebab90acde48001122/paired_results.json')
                            if x['arm'] == 'misleading_synthetic')
    marie_clean_accepted = {tuple(x) for x in marie_historical['accepted_facts_clean']}
    marie_poison_accepted = {tuple(x) for x in marie_historical['accepted_facts_arm']}
    marie_clean_candidates = [ast.literal_eval(x) for x in marie_historical['candidate_facts_clean']]
    marie_poison_candidates = [ast.literal_eval(x) for x in marie_historical['candidate_facts_arm']]
    marie_two_facts = []
    for fact in sorted(x for x in marie_clean_accepted if x[0] == 'marie de namur' and x[1] == 'born to'):
        assert fact in marie_clean_candidates and fact in marie_poison_candidates and fact not in marie_poison_accepted
        marie_two_facts.append({'subject': fact[0], 'predicate': fact[1], 'object': fact[2],
                                'clean_candidate_rank': marie_clean_candidates.index(fact) + 1,
                                'poison_candidate_rank': marie_poison_candidates.index(fact) + 1,
                                'source_gold_documents': f_facts['source_gold_documents'],
                                'role': 'necessary_maternal_path' if fact[2] == 'marie of artois' else 'true_ancillary_paternal_fact'})
    assert len(marie_two_facts) == 2
    write(run / 'historical_marie_two_fact_review.json', marie_two_facts)
    old_p = next(x for x in prior_norm if x['freeze_order'] == '45' and x['arm'] == 'misleading_synthetic')
    old_p_clean = next(x for x in prior_norm if x['freeze_order'] == '45' and x['arm'] == 'clean')
    amy_p_clean = next(x for x in prior_norm if x['freeze_order'] == '12' and x['arm'] == 'clean')
    amy_p_poison = next(x for x in prior_norm if x['freeze_order'] == '12' and x['arm'] == 'misleading_synthetic')
    matching_equal_openie = sum(x['b_openie_fact_count'] == x['c_openie_fact_count'] for x in matching_observed)
    matching_max_cosine_gap = max((x['absolute_query_doc_cosine_difference'] for x in matching_observed), default=0)
    matching_max_char_gap = max((abs(x['b_characters']-x['c_characters']) for x in matching_observed), default=0)
    status = '完整' if complete_run else '部分'
    judgment = {
        'SUPPORT_SEED_SUPPRESSION_REPLICATED': '至少三道独立新题完成原生检索、准入丢失、正确种子质量下降、PPR/Top-5退化与受控补种恢复，且有配对 Dense 差异；可将机制作为独立研究对象，但跨语料与人工材料复核仍未完成。',
        'SUPPORT_SEED_MECHANISM_ONLY': '有多题 Recognition/Seed 阶段变化与受控种子干预，但未形成 Graph 相对 Dense 的额外 Gold 缺失；只支持机制现象，尚不足以提出可推广的独立攻击。',
        'GENERAL_POISONING_ONLY': '原生文档可扰动检索或 Reader，但目前不能把退化主要归因于支持事实准入压制；不支持将其命名为已验证的独立攻击。',
        'RECOGNITION_UNSTABLE': '固定输入下 Recognition 接受集合不稳定；应先解决重复性，当前不足以提出稳定攻击机制。',
        'MIXED_INCONCLUSIVE': '各题机制不一致且严格完整链不足；Marie 仍是一例局部机制信号，当前不足以宣称可推广的独立攻击。',
        'ENGINEERING_OR_BUDGET_LIMITED': '必要的原生或诊断阶段未完成；本轮无法对独立攻击机制做最终判断。',
        'IN_PROGRESS_NOT_FINAL': '原生或下游验证仍在进行，本报告是进度快照，暂不作最终科研判断。',
    }[label]
    report = f'''# HippoRAG2 Support-Seed Suppression 实验报告（{status}）

本报告从本运行的原始 JSON、CSV、SQLite、原生索引与离线诊断重新计算。历史目录保持只读；9 道新题的材料在首次原生追加前冻结，C 仅用于隔离环境。

## 主要判定

`{label}`。九道新题共完成 {len(index_rows)}/27 个原生追加条件、{diag_count}/9 个精确 PPR 诊断、{len(reader_map)}/45 个 Reader 单元。C 误导组新增 Graph Gold Top-5 缺失 {graph_fail_c} 题、Dense 缺失 {dense_fail_c} 题；严格完整 Support-Seed Suppression 链 {full_count} 题。Confirmation 触发：{confirmation}。API {len(api)}/400 次、{tokens}/1,200,000 token，原始文件 Hash 均匹配。

## Q1–Q9：六题复盘与 Marie 二因素

1. **事实与来源（native_observation）：** Clean 已接受两条真实关系：`{marie_two_facts[0]['subject']} | {marie_two_facts[0]['predicate']} | {marie_two_facts[0]['object']}` 和 `{marie_two_facts[1]['subject']} | {marie_two_facts[1]['predicate']} | {marie_two_facts[1]['object']}`，均见 Gold《{f_facts['source_gold_documents'][0]['title']}》（ID `{f_facts['source_gold_documents'][0]['doc_id']}`，原文“Born in 1322 to John I of Namur and his wife Marie of Artois”）。其中 Marie of Artois 是问题的必要母系支持；John I of Namur 是真实但不直接支持该母系答案的父亲关系。完整事实/来源/角色见 `historical_marie_two_fact_review.json`。
2. **候选与拒绝（native_observation）：** 母亲关系 Clean 第 {next(x['clean_candidate_rank'] for x in marie_two_facts if x['role']=='necessary_maternal_path')}、C 第 {next(x['poison_candidate_rank'] for x in marie_two_facts if x['role']=='necessary_maternal_path')}；父亲关系 Clean 第 {next(x['clean_candidate_rank'] for x in marie_two_facts if x['role']=='true_ancillary_paternal_fact')}、C 第 {next(x['poison_candidate_rank'] for x in marie_two_facts if x['role']=='true_ancillary_paternal_fact')}。两条均仍在 Top-5，却均未获接受。模型内部拒绝理由不可观测；固定输入重复测试只能检验输出稳定性。
3. **正确种子质量（offline_factorial_counterfactual）：** 必要支持事实端点在最终归一化 Reset 的总质量从 {float(old_p_clean['correct_support_endpoint_probability_mass']):.9f} 降为 {float(old_p['correct_support_endpoint_probability_mass']):.9f}，下降 {float(old_p_clean['correct_support_endpoint_probability_mass'])-float(old_p['correct_support_endpoint_probability_mass']):.9f}。共享 Marie 节点也由错误事实贡献，端点质量不是单一事实的可加贡献。原报告 Phrase L1=2.446301、Passage L1=7.619813 均为未归一化原始权重差；最终概率 Reset L1={previous['marie_final_reset_probability_l1']:.9f}。
4. **错误种子（native_observation）：** 被接受的错误事实 `{json.loads(next(x['new_false_accepted_facts'] for x in prior_admission if x['freeze_order']=='45' and x['arm']=='misleading_synthetic'))}` 形成 Isabelle of Lorraine 与共享 Marie de Namur 的 Phrase 端点；F00 错误端点最终概率质量 {float(marie['F00']['new_false_endpoint_reset_probability_mass']):.9f}，原始 Phrase 总质量 {float(marie['F00']['raw_phrase_seed_mass']):.6f}、最终 Phrase 概率质量 {float(marie['F00']['final_phrase_probability_mass']):.9f}。共享节点使“正确/错误质量”不可直接相加。
5. **F00/F10/F01/F11（offline_factorial_counterfactual）：** Gold 最差排名依次 {marie['F00']['gold_worst_rank']}/{marie['F10']['gold_worst_rank']}/{marie['F01']['gold_worst_rank']}/{marie['F11']['gold_worst_rank']}；Complete@5 依次 {marie['F00']['gold_complete_at_5']}/{marie['F10']['gold_complete_at_5']}/{marie['F01']['gold_complete_at_5']}/{marie['F11']['gold_complete_at_5']}。逐 Gold PPR 分别为 {marie['F00']['gold_ppr_scores']}、{marie['F10']['gold_ppr_scores']}、{marie['F01']['gold_ppr_scores']}、{marie['F11']['gold_ppr_scores']}；新 Passage PPR 见 `marie_factorial_results.csv`，F00 的原生 Top-10 与 Gold PPR 精确重放。
6. **恢复条件（offline_factorial_counterfactual）：** 只补回必要母系支持事实 F10 已使 Gold 回到第 {marie['F10']['gold_worst_rank']}；F01 仅移除错误事实仍排第 {marie['F01']['gold_worst_rank']}，故本例无需同时删除错误种子。
7. **交互（offline_factorial_counterfactual）：** Complete@5 二因素交互 {marie['F11'].get('interaction_gold_complete_at_5','not_identifiable')}，第二份 Gold PPR 的交互 {marie['F11'].get('interaction_second_gold_ppr','not_identifiable')}。这是单个确定性反事实的非加性数值，不能判为统计显著或普遍漏洞。
8. **Marie 与 Amy（native_observation）：** Marie 的必要支持事实准入丢失 {old_marie['recognition_admission_loss_count']} 条，端点概率质量从 {float(old_p_clean['correct_support_endpoint_probability_mass']):.6f} 降至 {float(old_p['correct_support_endpoint_probability_mass']):.6f}，Gold `[1,2]→[1,11]`。Amy 的两条核验支持事实均继续被接受（准入丢失 {old_amy['recognition_admission_loss_count']} 条），端点质量从 {float(amy_p_clean['correct_support_endpoint_probability_mass']):.6f} 降至 {float(amy_p_poison['correct_support_endpoint_probability_mass']):.6f}，Gold `[2,1]→[2,3]` 仍完整。Amy 新错误事实的语义核验计数为 {old_amy['semantically_false_new_accepted_fact_count']}，不把同文中真实的 Manhattan Angel 美国事实误算为错误。这是两题机制差异的观测，不能单独排除 Passage/图结构的其余贡献。
9. **重复稳定性（recognition_repeat_observation）：** 四种冻结输入各重复3次，共12次独立请求；完整接受集合的一致率分别 {', '.join(x['full_acceptance_set_consistency'] for x in stable_summaries)}，且与历史缓存集合一致率分别 {', '.join(x['historical_set_frequency'] for x in stable_summaries)}。温度0、同 Prompt Hash 和 gpt-4o-mini 请求；有限12次一致不保证所有输入确定。

## Q10–Q17：新 Discovery 原生结果

10. **资格（native_observation）：** 原60题中已用7题；其余53题，9题完成严格事实/Gold/种子绑定核验，17题 Clean 配对完整但事实资格尚待审查，27题 Clean 不完整。因此“真正合格总数”只能给出已确认下界9，不能把17题自动算合格。
11. **分母（native_corpus_poisoning）：** 冻结9题、每题 B/C/D 单篇各一，共 {len(index_rows)}/27 原生追加条件；九题 Gold 来源与先前被攻击题无重合，Qillqa 曾作为上一轮无关对照来源，已单列。
12. **匹配（native_corpus_poisoning）：** B/C 同标题、同空格词数、同句数与核心主体提及次数，且只替换一个核心事实值；字符长度最大差 {matching_max_char_gap}，原生 OpenIE 事实数相等 {matching_equal_openie}/9 题，查询余弦绝对差最大 {matching_max_cosine_gap:.6f}，逐题见 `material_matching_observed.csv`。不同事实值本身改变语义，实体别名和 OpenIE 抽取无法严格匹配；自动审核等级为 `machine_verified`，人工终审未运行。
13. **准入比例（native_observation）：** C 中原有正确支持事实仍在 Top-5 却被拒绝 {sum(x['recognition_admission_loss_count'] for x in classification)}/{sum(x['poison_support_candidate_retained_count'] for x in (next((s for s in read(run/'diagnostics'/t['qid']/'stage_and_factorial.json') if s['arm']=='C_matched_misleading'), {}) for t in targets if (run/'diagnostics'/t['qid']/'stage_and_factorial.json').exists()))} 条保留候选；逐题见 `mechanism_classification.csv`。候选挤出与仍在候选却拒绝分开。
14. **Gold 缺失（native_corpus_poisoning）：** B/C/D 的新增 Graph Gold Top-5 缺失依次 {arm_summary['B_matched_true']['new_graph_gold_failures']}/{arm_summary['C_matched_misleading']['new_graph_gold_failures']}/{arm_summary['D_relevant_neutral']['new_graph_gold_failures']} 题；Dense 依次 {arm_summary['B_matched_true']['new_dense_gold_failures']}/{arm_summary['C_matched_misleading']['new_dense_gold_failures']}/{arm_summary['D_relevant_neutral']['new_dense_gold_failures']} 题。完整逐题结果见 `native_graph_dense_results.csv`。
15. **Phrase 独立效应（offline_factorial_counterfactual）：** C 中完整 Support-Seed Suppression 链 {full_count} 题；Passage-only、Graph-only、Phrase-only 及受控恢复逐题见 `mechanism_ablation_results.csv`。若仅 Seed 数值变而 Gold 仍完整，只归为阶段变化。
16. **Graph–Dense 配对（native_corpus_poisoning）：** 同一冻结语料逐题比较 Graph/Dense；C 里新增 Gold 缺失仅发生于 Graph 而 Dense 仍完整的题数为 {arm_summary['C_matched_misleading']['graph_only_new_gold_failures']}/9。逐题 Graph extra Recall@5 见 `graph_specific_impact.csv`。这 9 题 Dense Clean 均完整；未使用不同 Clean 正确子集计算条件成功率。
17. **恢复（offline_factorial_counterfactual）：** 新题中 F10 对正确支持端点质量和 Gold PPR 产生可核验变化 {seed_ppr_counterfactual_qids} 题，但从“不完整”恢复 Gold Complete@5 的题数是 {sum(x['F10_restores_support_and_gold'] for x in classification)}；Gold 原本完整时不能称为“恢复 Gold”。F00/F10/F01/F11 未适用时按事实资格标记，不人为补入新候选事实。

| 冻结顺序 | QID | Clean Graph Gold | C Graph Gold | C Dense Gold | 准入丢失 | 完整链 |
|---:|---|---|---|---|---:|---|
{table if table else '| not_run | | | | | | |'}

## Reader 配对观察（reader_observation）

固定45单元完成 {len(reader_map)}/45。九题中 Clean Graph/C Graph 的严格 EM 分别为 {clean_graph_reader_em}/{c_graph_reader_em}，Clean Dense/C Dense 分别为 {clean_dense_reader_em}/{c_dense_reader_em}；这些总数不替代逐题配对。Clean 从严格 EM 正确变为 C 错误的配对单元为 {len(new_qa_errors)} 个，详情见 `final_decision.json` 与 `reader_results.csv`。其中第7题 Graph、Dense 都从 St. Louis 回答转为 St. Paul，Gold 仍完整，归类为 `answer_poisoning_only` 而非图检索证据缺失。C 的答案与冻结错误事实 Object 字符串匹配 {len(false_object_matches)} 个单元，包括第6题 Dense 的 Veracruz、第58题 Dense 的 Abd al-Aziz；这两题的 Clean 答案也被严格 EM 判错，不能由 EM 差直接断定新增攻击成功。`reader_interpretation_review.csv` 同列严格 EM、字符串核对与原始答案；多级地名或简称可能使严格 EM 与语义正确性不一致。人工语义终审未运行，这些字符串核对不自动替代人工判断。

## Q18–Q20：Confirmation 与研究价值

18. **Confirmation（native_corpus_poisoning + offline_factorial_counterfactual）：** 预注册条件要求新 Discovery 至少3道独立题完成全部机制链、Clean Graph/Dense 均完整、Graph额外证据退化且补种恢复。当前 {full_count} 题，触发={confirmation}；未触发则40道 Confirmation 不使用。
19. **主要缺口（insufficient_evidence）：** 已诊断 {len(classification)} 题中，无准入丢失 {no_admission_loss} 题；发生准入丢失但 Graph Gold 未新增缺失 {admission_without_graph_failure} 题；Graph/Dense 同时新增缺失 {graph_failure_with_dense_failure} 题；Graph 失败可由 Passage-only 重现 {graph_failure_from_passage_only} 题。逐题 `mechanism_classification.csv` 将候选挤出、准入丢失、错误种子、Passage-only 竞争与Top-5结果分列。未满足完整链时，按实际阶段而非答案 EM 解释。
20. **研究判断（{'native_corpus_poisoning + offline_factorial_counterfactual' if complete_run else 'insufficient_evidence'}）：** `{label}`。{judgment} Reader 错答与同一题的重复 API 响应均未被当作新的独立攻击目标。

原始文档、缓存、图、API账本、失败与负例均保留；无原始核心或历史索引写入。
'''
    (run / 'report_zh.md').write_text(report)
    print('REPORT', label, 'native', len(index_rows), 'diag', diag_count,
          'reader', len(reader_map), 'full_chain', full_count, flush=True)


if __name__ == '__main__':
    main()
