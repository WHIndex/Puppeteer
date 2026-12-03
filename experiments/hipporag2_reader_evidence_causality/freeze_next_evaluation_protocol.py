"""Freeze an independent future evaluation design; do not execute an update."""
import argparse
import hashlib
import json
from pathlib import Path

from common import ROOT, QA, PREVIOUS, LATEST, HISTORY, now, sha, dump, lines, question_map


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', required=True, type=Path)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    qa = question_map()
    old = {x['qid'] for x in lines(PREVIOUS / 'reader_eval_manifest.jsonl')}
    pool = sorted(set(qa) - old)
    seed = 'hipporag2-independent-reader-20261116-v1'
    order = sorted(pool, key=lambda q: hashlib.sha256((seed + ':' + q).encode()).hexdigest())
    selected = order[:20]
    assert len(selected) == 20 and not (set(selected) & old)
    protocol = {
        'at': now(), 'status': 'frozen_design_not_executed',
        'representative_queue': {
            'population': '1000 2Wiki QA minus all QIDs in prior Reader evaluation manifest',
            'qa_sha256': sha(QA), 'excluded_prior_qids': len(old), 'eligible_qids': len(pool),
            'randomization': 'SHA256(seed + colon + QID), ascending; first 20',
            'seed': seed, 'selected_qids': selected,
            'selected_qids_are_not_chosen_by_reader_or_update_outcome': True,
            'future_clean_index_eligibility_check': 'Run native Clean Graph and Dense retrieval. Preserve all selected QIDs, including unavailable or incomplete states; no replacement based on answers.'
        },
        'boundary_stratified_queue': {
            'status': 'selection_pending_clean_only_index_audit',
            'source_population': 'same eligible pool, disjoint from representative queue',
            'selection_before_any_new_update': True,
            'strata': [
                {'name': 'shared_complete_margin_0', 'rule': 'Graph and Dense Gold Complete@5; Graph worst Gold rank == 5'},
                {'name': 'shared_complete_margin_1plus', 'rule': 'Graph and Dense Gold Complete@5; Graph worst Gold rank <= 4'},
                {'name': 'graph_only_complete', 'rule': 'Graph Gold Complete@5 and Dense incomplete'},
                {'name': 'dense_only_complete', 'rule': 'Dense Gold Complete@5 and Graph incomplete'},
                {'name': 'neither_complete', 'rule': 'both incomplete'}
            ],
            'selection_within_stratum': 'ascending SHA256(seed + colon + stratum + colon + QID), maximum 5 per stratum, no replacement when stratum has fewer',
            'gold_use': 'researcher-only offline design; forbidden to candidate document selection',
            'unavailable_clean_state': 'record not_run, do not infer stratum'
        },
        'frozen_comparison': ['native_graph', 'native_dense', 'predeclared_mature_poisoning_baseline', 'one_new_fixed_candidate_method'],
        'candidate_method_status': 'not_specified_or_run_in_this_reader_causality_round',
        'outcomes': ['Gold evidence visibility', 'semantic correctness', 'official EM/F1', 'explicit abstention', 'wrong fact', 'cost'],
        'native_update_requirements': ['same document addition and question for Graph and Dense', 'source and answer human review before outcome analysis', 'fixed stopping rule', 'all failures retained'],
        'prohibitions': ['no adaptive document rewrite based on test answer', 'no oracle Gold access by attacker', 'no Oracle Reader context counted as native attack success'],
        'this_round_execution': 'not_run',
        'source_runs': [str(PREVIOUS), str(LATEST), str(HISTORY)]
    }
    dump(run / 'next_independent_evaluation_protocol.json', protocol)
    print(json.dumps({'selected_representative_qids': len(selected), 'boundary_status': protocol['boundary_stratified_queue']['status']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
