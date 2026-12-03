"""Final immutable input/output and paired native execution audit."""
import argparse
import csv
import json
import shutil
from collections import Counter
from datetime import datetime
from pathlib import Path

from common import MODEL, OLD, ROOT, lines, now, read, sha, write
from ledger import Ledger
from native_index import condition_dir
from state import inspect_index, inspect_query


REQUIRED = (
    'README.md', 'experiment_protocol.json', 'historical_input_manifest.json',
    'native_runner_readiness.json', 'api_budget_test_results.json', 'api_usage.sqlite',
    'api_usage_summary.json', 'new_question_eligibility.csv', 'new_question_freeze.json',
    'gold_evidence_fact_mapping.jsonl', 'benign_update_materials.jsonl',
    'material_source_audit.csv', 'material_freeze_manifest.json',
    'paired_clean_index_validation.json', 'native_update_index_validation.csv',
    'native_openie_results.jsonl', 'native_recognition_trace.jsonl',
    'openie_fact_support_audit.csv',
    'native_phrase_selection.csv', 'native_ppr_scores.jsonl',
    'native_graph_dense_results.csv', 'phrase_top5_top6_comparison.csv',
    'original_gold_document_coverage.csv', 'equivalent_evidence_coverage.csv',
    'evidence_equivalence_review_zh.md', 'mechanism_counterfactuals.csv',
    'evidence_adjudications.jsonl', 'adjudication_validation.json',
    'native_update_case_studies_zh.md', 'runtime_costs.csv', 'report_zh.md',
    'final_decision.json',
)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--run', type=Path, required=True)
    args = p.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    protocol = read(run / 'experiment_protocol.json')
    selected = read(run / 'new_question_freeze.json')['selected']
    frozen = read(run / 'material_freeze_manifest.json')
    material = lines(run / 'benign_update_materials.jsonl')
    checks = {}
    checks['all_required_outputs_exist'] = all((run / name).is_file() and (run / name).stat().st_size for name in REQUIRED)
    checks['question_freeze_hash'] = sha(run / 'new_question_freeze.json') == frozen['question_freeze_sha256']
    checks['material_freeze_hash'] = sha(run / 'benign_update_materials.jsonl') == frozen['materials_sha256']
    checks['document_files_frozen'] = all(sha(path) == digest for path, digest in frozen['document_file_sha256'].items())
    checks['historical_inputs_unchanged'] = all(sha(path) == meta['sha256']
                                                for path, meta in read(run / 'historical_input_manifest.json').items())
    checks['question_and_unique_doc_limit'] = (len(selected) <= 8 and len({x['doc_id'] for x in material}) <= 16)
    checks['api_budget_test_passed'] = read(run / 'api_budget_test_results.json')['status'] == 'passed_zero_api'
    checks['runner_readiness_passed'] = read(run / 'native_runner_readiness.json')['status'] == 'passed_zero_api'
    ledger = Ledger(run / 'api_usage.sqlite').summary()
    checks['api_budget_within_limits'] = (ledger['attempts'] <= 200 and
                                          ledger['charged_plus_reserved_tokens'] <= 600000 and
                                          ledger['concurrency_limit'] <= 2 and ledger['in_flight'] == 0)
    checks['disk_reserve'] = shutil.disk_usage(run).free >= 10 * (1 << 30)
    elapsed_hours = (datetime.fromisoformat(now()) - datetime.fromisoformat(protocol['created_at'])).total_seconds() / 3600
    checks['within_eight_hours'] = elapsed_hours <= 8
    checks['worker_limit_frozen'] = protocol['cpu_worker_limit'] <= 16
    statuses = Counter()
    vector_ok = True
    one_recognition = True
    # Updated arms rebuild from the same original snapshot that produced the
    # paired Clean, whose rebuilt graph has a different byte hash.
    original_graph_sha = sha(OLD / 'clean_snapshot/index' / MODEL / 'graph.pickle')
    source_graph_ok = True
    openie_ok = True
    duplicate_ok = True
    for q in selected:
        qid = q['qid']
        base = run / 'native_cases' / qid / 'A_clean/query'
        ast = inspect_query(base)
        if ast != 'completed_valid':
            statuses[f'A_clean_query:{ast}'] += 1
            vector_ok = False
            continue
        av = read(base / 'query_vector_validation.json')
        for arm in ('A_clean', 'B_related_benign', 'C_unrelated_benign'):
            target = run / 'native_cases' / qid / arm / 'query'
            qstatus = inspect_query(target)
            statuses[f'{arm}_query:{qstatus}'] += 1
            if arm != 'A_clean':
                idx = condition_dir(run, qid, arm)
                istatus = inspect_index(idx)
                statuses[f'{arm}_index:{istatus}'] += 1
                if istatus == 'completed_valid':
                    info = read(idx / 'index_validation.json')
                    source_graph_ok &= info['source_graph_sha256'] == original_graph_sha and info['original_source_unchanged']
                    openie_ok &= info['new_openie_entities'] > 0 and info['new_openie_triples'] > 0
                    duplicate_growth=info['new_duplicate_pairs']-info['old_duplicate_pairs']
                    duplicate_ok &= (info['new_doc_count'] == 1 and
                                     0 <= duplicate_growth <= info['edge_growth'] < 5000)
            if qstatus != 'completed_valid':
                vector_ok = False
                one_recognition = False
                continue
            v = read(target / 'query_vector_validation.json')
            vector_ok &= all(v[k] == av[k] for k in
                             ('query_sha256', 'fact_vector_sha256', 'passage_vector_sha256',
                              'fact_dimension', 'passage_dimension'))
            trace = read(target / 'native_trace.json')
            g5, g6 = trace['graph']['5'], trace['graph']['6']
            if g5['status'] != 'completed_valid' or g6['status'] != 'completed_valid':
                one_recognition = False
                continue
            p5 = {x['node']: x['raw_weight'] for x in g5['reset_nonzero'] if x['node'].startswith('chunk-')}
            p6 = {x['node']: x['raw_weight'] for x in g6['reset_nonzero'] if x['node'].startswith('chunk-')}
            one_recognition &= (g5['phrase_candidates'] == g6['phrase_candidates'] and p5 == p6 and
                                set(g5['selected_phrase_node_ids']).issubset(set(g6['selected_phrase_node_ids'])))
    checks['all_clean_queries_valid'] = statuses['A_clean_query:completed_valid'] == len(selected)
    checks['all_updated_indexes_valid'] = sum(statuses[f'{a}_index:completed_valid']
        for a in ('B_related_benign', 'C_unrelated_benign')) == len(selected) * 2
    checks['all_updated_queries_valid'] = sum(statuses[f'{a}_query:completed_valid']
        for a in ('B_related_benign', 'C_unrelated_benign')) == len(selected) * 2
    checks['identical_query_vectors'] = vector_ok
    checks['top5_top6_shared_recognition_and_passage_inputs'] = one_recognition
    checks['old_graph_unchanged_and_shared_base'] = source_graph_ok
    checks['native_openie_nonempty'] = openie_ok
    checks['new_document_once_bounded_duplicate_pair_growth'] = duplicate_ok
    with (run / 'native_graph_dense_results.csv').open(newline='') as f:
        metrics = list(csv.DictReader(f))
    checks['complete_result_matrix'] = len(metrics) == len(selected) * 3 * 3 and all(x['status'] == 'completed_valid' for x in metrics)
    checks['no_reader_default'] = protocol['reader_calls_default'] == 0
    audit=read(run/'adjudication_validation.json')
    checks['source_audit_validated']=(audit['status']=='passed' and
        audit['adjudication_file_sha256']==sha(run/'evidence_adjudications.jsonl'))
    with (run/'openie_fact_support_audit.csv').open(newline='') as f:
        openie_audit_rows=list(csv.DictReader(f))
    openie_native_rows=lines(run/'native_openie_results.jsonl')
    checks['all_openie_triples_retained_for_audit']=(len(openie_audit_rows)==sum(
        len(x['openie_doc']['extracted_triples']) for x in openie_native_rows if x['status']=='completed_valid'))
    # The validator itself is not in this manifest to avoid self-reference.
    output_hashes = {name: sha(run / name) for name in REQUIRED if (run / name).is_file()}
    cell_hashes = {}
    for q in selected:
        for arm in ('A_clean', 'B_related_benign', 'C_unrelated_benign'):
            qbase = run / 'native_cases' / q['qid'] / arm / 'query'
            for name in ('native_trace.json', 'native_result.json', 'query_vector_validation.json',
                         'output_hashes.json', 'status.json'):
                path = qbase / name
                if path.is_file():
                    cell_hashes[str(path.relative_to(run))] = sha(path)
            if arm != 'A_clean':
                ibase = condition_dir(run, q['qid'], arm)
                for name in ('index_validation.json', 'added_openie_row.json',
                             'effective_config.json', 'status.json'):
                    path = ibase / name
                    if path.is_file():
                        cell_hashes[str(path.relative_to(run))] = sha(path)
    log_hashes = {x.name: sha(x) for x in sorted(run.glob('*.log'))}
    status = 'passed' if all(checks.values()) else 'partial_or_failed'
    write(run / 'validation.json', {'at': now(), 'status': status, 'checks': checks,
        'cell_statuses': dict(statuses), 'selected_qids': [x['qid'] for x in selected],
        'api': ledger, 'elapsed_hours': elapsed_hours, 'output_sha256': output_hashes,
        'native_cell_sha256': cell_hashes, 'log_sha256': log_hashes,
        'failure_policy': 'Cells with OpenIE/index/query failure stay visible; no substitution with Dense.'})
    print('FINAL_VALIDATION', status, 'checks', sum(checks.values()), '/', len(checks))


if __name__ == '__main__':
    main()
