"""Freeze protocol and all accepted-fact pairs before any new PPR outcomes."""
import argparse
import itertools
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from common import OLD, PREV, PREV9, ROOT, accepted, jlines, read, sha, write


def now():
    return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    a = ap.parse_args()
    run = a.run.resolve()
    assert run.is_relative_to(ROOT / 'runs') and run.is_dir()
    assert not (run / 'experiment_protocol.json').exists()
    files = [
        PREV / 'validation.json', PREV / 'experiment_protocol.json',
        PREV / 'critical_seed_dependence.csv', PREV / 'seed_redundancy.csv',
        PREV / 'gold_ranking_margin.csv', PREV / 'normalized_reset_analysis.csv',
        PREV / 'clean_support_preservation_results.csv', PREV / 'coverage_aware_seed_results_v2.csv',
        OLD / 'frozen_questions.jsonl', OLD / 'clean_native/recognition_trace.jsonl',
        OLD / 'clean_native/seed_vectors.jsonl', OLD / 'clean_native/ppr_scores.jsonl',
        OLD / 'clean_native/clean_retrieval_results.jsonl',
        OLD / 'clean_snapshot/index/openie_results_ner_gpt-4o-mini.json',
        OLD / 'clean_snapshot/index/gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle',
        ROOT / 'reproduce/dataset/2wikimultihopqa.json',
        ROOT / 'reproduce/dataset/2wikimultihopqa_corpus.json',
        ROOT / 'src/hipporag/HippoRAG.py',
        PREV9 / 'marie_factorial_results.csv',
    ]
    manifest = {str(p): {'bytes': p.stat().st_size, 'sha256': sha(p)} for p in files}
    q = jlines(OLD / 'frozen_questions.jsonl')
    trace = {x['qid']: x for x in jlines(OLD / 'clean_native/recognition_trace.jsonl')}
    assert len(q) == len(trace) == 100
    assert read(PREV / 'validation.json')['status'] == 'complete'
    pairs = []
    for question in q:
        qid = question['qid']
        facts = sorted({tuple(x) for x in accepted(trace[qid])})
        for pair_no, (fa, fb) in enumerate(itertools.combinations(facts, 2), 1):
            assert pair_no <= 20
            pairs.append({'qid': qid, 'freeze_order': question['freeze_order'],
                          'pair_index_within_question': pair_no,
                          'fact_a': list(fa), 'fact_b': list(fb),
                          'selection': 'all_accepted_fact_pairs_lexicographic_no_outcome_filter'})
    assert len(pairs) <= 300
    protocol = {'frozen_at': now(), 'status': 'frozen_before_new_pair_outcomes',
                'external_api_calls_allowed': 0, 'new_index_or_documents_allowed': 0,
                'cpu_threads_max': 16, 'pair_selection': 'all accepted fact pairs sorted lexicographically, <=20/question and <=300 total',
                'pair_count': len(pairs), 'historical_100_questions': 'posthoc_mechanism_analysis_not_new_confirmation',
                'gold_policy': 'Gold permitted only for oracle_assisted_diagnostic and scoring; pair selection uses no Gold.',
                'E2': 'keep native phrase support; replace surviving weights with removal weights, retain lost-node native weights; rescale phrase total to native mass',
                'E3': 'use removal phrase support and weights; rescale phrase total to native mass; passage mass fixed',
                'SP2': 'node-support change, transfer departed-node phrase mass to entering nodes; native phrase total and passage fixed; if no entrant, remain baseline',
                'SP3': 'fixed native phrase support; use SP1 overlap weights and native-only weights then rescale to native phrase total',
                'E4': 'matched accepted noncritical fact in same question, closest source support count then score then lexicographic tie; oracle diagnostic only',
                'semantic_role_policy': 'machine_adjudicated from raw QA evidence plus original source sentence; no new manual_verified labels',
                'tiebreak_policy': 'native historical top5 retained for baseline; variant with boundary tie remains not_identifiable; deterministic lexicographic order only as diagnostic'}
    write(run / 'input_manifest.json', manifest)
    write(run / 'input_hash_validation.json', {'at': now(), 'status': 'verified_at_freeze',
           'files': len(manifest), 'all_present_and_hashed': True,
           'previous_validation_complete': True})
    write(run / 'experiment_protocol.json', protocol)
    write(run / 'joint_ablation_frozen_pairs.json', {'frozen_at': now(), 'count': len(pairs), 'pairs': pairs})
    print('FROZEN', len(pairs), flush=True)


if __name__ == '__main__':
    main()
