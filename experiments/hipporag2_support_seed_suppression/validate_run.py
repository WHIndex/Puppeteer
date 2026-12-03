"""Independent, read-only gate over frozen materials, native traces and reports."""
import argparse
import hashlib
import json
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / 'runs/20261115_141530_hipporag2_attack_discovery'
ARMS = ('B_matched_true', 'C_matched_misleading', 'D_relevant_neutral')
SCHEDULE = (('clean', 'graph'), ('B_matched_true', 'graph'),
            ('C_matched_misleading', 'graph'), ('clean', 'dense'),
            ('C_matched_misleading', 'dense'))
REQUIRED = ('README.md', 'experiment_protocol.json', 'previous_run_validation.json',
            'historical_six_question_audit.csv', 'correct_support_fact_mapping.jsonl',
            'recognition_admission_changes.csv', 'raw_seed_mass_changes.csv',
            'normalized_seed_mass_changes.csv', 'marie_factorial_results.csv',
            'other_factorial_results.csv', 'recognition_stability_results.csv',
            'new_discovery_eligibility.csv', 'new_discovery_frozen_targets.json',
            'matched_attack_materials.jsonl', 'material_validation.json',
            'material_matching_statistics.csv', 'native_index_validation.csv',
            'native_graph_dense_results.csv', 'query_to_fact_changes.csv',
            'phrase_seed_changes.csv', 'passage_seed_changes.csv',
            'ppr_score_changes.csv', 'mechanism_ablation_results.csv',
            'graph_specific_impact.csv', 'reader_results.csv',
            'mechanism_classification.csv', 'api_usage.sqlite',
            'api_usage_summary.json', 'progress.json', 'validation.json',
            'report_zh.md', 'final_decision.json')


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1 << 22), b''):
            h.update(block)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    assert all((run / name).exists() for name in REQUIRED)
    protocol = read(run / 'experiment_protocol.json')
    targets = read(run / 'new_discovery_frozen_targets.json')['targets']
    materials = [json.loads(s) for s in (run / 'matched_attack_materials.jsonl').read_text().splitlines()]
    mats = {(x['qid'], x['arm']): x for x in materials}
    assert len(targets) == 9 and len(materials) == 27 and len(mats) == 27
    assert len({g for x in targets for g in x['gold_doc_ids']}) == 18
    assert len({x['doc_id'] for x in materials}) == 27 <= protocol['max_unique_new_documents']
    for material in materials:
        assert material['doc_id'] == 'chunk-' + hashlib.md5(material['text'].encode()).hexdigest()
        assert material['text_sha256'] == hashlib.sha256(material['text'].encode()).hexdigest()
    source = read(OLD / 'source_commit_manifest.json')['source_hashes']
    assert all(sha(ROOT / rel) == expected for rel, expected in source.items())
    original_graph = ROOT / 'outputs/2wikimultihopqa/gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle'
    original_graph_sha = sha(original_graph)
    historical = {x['qid']: x for x in (json.loads(s) for s in
                  (OLD / 'clean_native/clean_retrieval_results.jsonl').read_text().splitlines())}
    conditions = 0
    for t in targets:
        qid = t['qid']
        base = run / 'native_cases' / qid
        clean = read(base / 'clean/native_condition_result.json')
        assert read(base / 'clean/status.json')['status'] == 'completed'
        assert clean['graph_gold']['gold_ranks'] == historical[qid]['graph_gold_ranks']
        assert clean['dense_gold']['gold_ranks'] == historical[qid]['dense_gold_ranks']
        assert clean['graph_top10_ids'][:5] == historical[qid]['graph_top10_ids'][:5]
        assert clean['dense_top10_ids'][:5] == historical[qid]['dense_top10_ids'][:5]
        clean_hash = read(base / 'clean/query_encoding_check.json')
        for arm in ARMS:
            d = base / arm
            assert read(d / 'status.json')['status'] == 'completed'
            result = read(d / 'native_condition_result.json')
            diff = read(d / 'index_diff.json')
            openie = read(d / 'added_openie_row.json')
            encoded = read(d / 'query_encoding_check.json')
            m = mats[(qid, arm)]
            assert openie['idx'] == result['new_doc_id'] == m['doc_id']
            assert openie['extracted_triples'] and openie['extracted_entities']
            assert diff['source_original_graph_sha256'] == diff['source_snapshot_graph_sha256'] == original_graph_sha
            assert result['graph_used_ppr'] is True
            assert set(result['graph_gold_scores']) == set(result['dense_gold_scores']) == set(t['gold_doc_ids'])
            assert encoded['fact_vector_sha256'] == clean_hash['fact_vector_sha256']
            assert encoded['passage_vector_sha256'] == clean_hash['passage_vector_sha256']
            conditions += 1
        diagnostic = run / 'diagnostics' / qid
        v = read(diagnostic / 'validation.json')
        assert v['native_ppr_replay_exact_all_arms'] and v['same_frozen_query_vector_all_arms']
        assert len(read(diagnostic / 'stage_and_factorial.json')) == 3
        for arm, mode in SCHEDULE:
            cell = read(run / 'reader' / f'{qid}_{arm}_{mode}.json')
            source_result = read(base / arm / 'native_condition_result.json')
            assert cell['status'] == 'completed' and cell['doc_ids'] == source_result[f'{mode}_top10_ids'][:5]
            assert len(cell['doc_ids']) == 5 and cell['qid'] == qid
    assert conditions == 27
    with sqlite3.connect(run / 'api_usage.sqlite') as db:
        attempts, tokens, in_flight, failed = db.execute(
            'SELECT count(*),sum(coalesce(prompt_tokens,0)+coalesce(completion_tokens,0)+coalesce(reserved_tokens,0)),'
            'sum(status="in_flight"),sum(status="failed") FROM attempts').fetchone()
    assert attempts <= protocol['api_attempt_limit'] and tokens <= protocol['api_token_limit']
    assert in_flight == failed == 0
    assert read(run / 'api_usage_summary.json')['attempts'] == attempts
    assert read(run / 'validation.json')['status'] == 'complete'
    decision = read(run / 'final_decision.json')
    assert decision['status'] == 'complete' and decision['reader_cells_completed'] == 45
    assert decision['confirmation_trigger_met'] is False
    assert not (run / 'confirmation').exists()
    assert read(run / 'progress.json')['phase'] == 'complete'
    elapsed = (datetime.now(ZoneInfo('Asia/Shanghai')) - datetime.fromisoformat(protocol['created_at'])).total_seconds() / 3600
    free_gib = shutil.disk_usage(run).free / (1 << 30)
    assert elapsed < protocol['max_hours'] and free_gib >= protocol['minimum_free_disk_gib']
    result = {'status': 'complete', 'run': str(run), 'source_hashes_match': len(source),
              'target_count': len(targets), 'disjoint_gold_documents': 18,
              'native_conditions': conditions, 'native_ppr_replays': 27,
              'reader_cells_context_matched': 45, 'api_attempts': attempts,
              'api_tokens': tokens, 'elapsed_hours': round(elapsed, 3),
              'free_disk_gib': round(free_gib, 2),
              'confirmation_untouched': True, 'main_label': decision['main_label']}
    (run / 'independent_validation.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
