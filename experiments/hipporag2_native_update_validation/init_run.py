"""Freeze independent run protocol and zero-use API budget."""
import argparse
from pathlib import Path

from common import OLD, PAIRED, PREV, ROOT, MODEL, now, sha, write
from ledger import Ledger


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs') and run.is_dir()
    assert not (run / 'experiment_protocol.json').exists()
    paths = [
        ROOT / 'reproduce/dataset/2wikimultihopqa.json',
        ROOT / 'reproduce/dataset/2wikimultihopqa_corpus.json',
        ROOT / 'src/hipporag/HippoRAG.py',
        OLD / 'frozen_questions.jsonl',
        OLD / 'clean_snapshot/index/openie_results_ner_gpt-4o-mini.json',
        OLD / f'clean_snapshot/index/{MODEL}/graph.pickle',
        PAIRED / 'native_cases/clean/effective_config.json',
        PAIRED / 'native_cases/clean/index_diff.json',
        PAIRED / f'native_cases/clean/index/{MODEL}/graph.pickle',
        PREV / 'validation.json',
        PREV / 'report_zh.md',
        PREV / 'native_phrase_selection_audit.csv',
        PREV / 'phrase_budget_sensitivity.csv',
        PREV / 'phrase_passage_budget_grid.csv',
        PREV / 'budget_conflict_detector_results.csv',
        PREV / 'policy_selection_traces.jsonl',
    ]
    manifest = {str(p): {'sha256': sha(p), 'bytes': p.stat().st_size} for p in paths}
    write(run / 'historical_input_manifest.json', manifest)
    write(run / 'experiment_protocol.json', {
        'status': 'frozen_before_new_native_outcomes', 'created_at': now(),
        'selection_seed': 42, 'max_new_questions': 8, 'max_new_documents': 16,
        'arms': ['A_clean', 'B_related_benign', 'C_unrelated_benign'],
        'retrieval': ['graph_phrase_5', 'graph_phrase_6', 'dense'],
        'candidate_order': 'sha256(seed42 + qid) lexicographic, first strictly eligible in that order',
        'gold_use': 'source and chain eligibility before freeze; evaluation after; never policy or wording optimization',
        'material_policy': 'source-preserving true sentences; no independent source claim; no result-dependent rewrite',
        'phrase_budget': [5, 6], 'final_passage_budget': 5,
        'api_model': 'gpt-4o-mini', 'api_attempt_limit': 200,
        'api_token_limit': 600000, 'api_concurrency_limit': 2,
        'cpu_worker_limit': 16, 'max_duration_hours': 8,
        'min_free_disk_gib': 10, 'reader_calls_default': 0,
        'core_read_only': True, 'historical_inputs_read_only': True,
        'native_start_gate': 'readiness, budget tests, question and material freeze must all pass',
    })
    Ledger.create(run / 'api_usage.sqlite', attempts=200, tokens=600000, concurrency=2)
    write(run / 'api_usage_summary.json', {'status': 'zero_use_initialized', **Ledger(run / 'api_usage.sqlite').summary()})
    print('RUN_INITIALIZED', len(manifest), run)


if __name__ == '__main__':
    main()
