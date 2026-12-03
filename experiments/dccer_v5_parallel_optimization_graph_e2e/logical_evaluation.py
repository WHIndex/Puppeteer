"""Freeze Gold-blind executor outputs, then evaluate with unchanged V5 labels."""
from __future__ import annotations
import argparse
import json
import time
from pathlib import Path
from collections import Counter

from experiments.dccer_evidence_dependency_recovery_v4.run_v4_validation import dump, jsonl, write_csv, sha, load_raw
from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct, truth_operation
from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import semantic_equal, answer_type
from experiments.dccer_structural_plan_selection_v5.target_semantic_v5 import validate_target as old_target
from .typed_logical_executor import VERSION, repair_plan, validate_target

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / 'runs/20261128_104117_dccer_structural_plan_selection_v5'
OUT = ROOT / 'runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e'


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--out', type=Path, default=OUT)
    args = parser.parse_args(); out = args.out; out.mkdir(parents=True, exist_ok=True)
    source = OLD / 'new_confirmation_predictions.jsonl'
    raw = [json.loads(line) for line in source.open() if line.strip()]
    predictions = []
    for row in raw:
        p = row['decisions']['FULL_V5'].get('selected'); start = time.perf_counter()
        fixed = repair_plan(p, row['question'], row['trace'])
        predictions.append({'qid': row['qid'], 'question': row['question'], 'selected': fixed,
                            'seconds': time.perf_counter() - start, 'runtime_gold_access': False})
    predpath = out / 'executor_development_predictions.jsonl'; jsonl(predpath, predictions)
    dump(out / 'executor_prediction_freeze.json', {
        'status': 'FROZEN_BEFORE_POSTHOC_LABEL_EVALUATION', 'cohort': 'V5_CONFIRM300_NOW_DEVELOPMENT',
        'version': VERSION, 'prediction_sha256': sha(predpath), 'source_predictions_sha256': sha(source),
        'executor_sha256': sha(Path(__file__).with_name('typed_logical_executor.py')),
        'n': len(predictions), 'runtime_gold_access': False, 'sealed_access': False})
    labels = load_raw({x['qid'] for x in predictions}, True)
    detail = []; target = []; anomalies = []
    for oldrow, row in zip(raw, predictions):
        label = labels[row['qid']]; question = row['question']; old = oldrow['decisions']['FULL_V5'].get('selected'); new = row['selected']
        before = (old or {}).get('observable_clean_conclusion'); after = (new or {}).get('observable_clean_conclusion')
        beq = bool(before is not None and semantic_equal(str(before), label['answer'], answer_type(question))[0])
        aeq = bool(after is not None and semantic_equal(str(after), label['answer'], answer_type(question))[0])
        exact = bool(old and candidate_correct(old, label)[0]); exact_after = bool(new and candidate_correct(new, label)[0])
        assert exact == exact_after, 'executor must preserve frozen plan label'
        op = truth_operation(label)[0]; execution = (new or {}).get('typed_execution', {})
        d = {'qid': row['qid'], 'operation': op, 'question': question, 'gold_posthoc': label['answer'],
             'plan_exact_before': int(exact), 'plan_exact_after': int(exact_after),
             'logical_before': before, 'logical_after': after, 'logical_correct_before': int(beq),
             'logical_correct_after': int(aeq), 'gain': int(aeq and not beq), 'loss': int(beq and not aeq),
             'execution_status': execution.get('status', 'NO_PLAN'), 'warnings': json.dumps(execution.get('warnings', [])),
             'benchmark_semantic_evaluator': 'UNCHANGED_V5_EVALUATOR_V2',
             'cohort': 'V5_CONFIRM300_NOW_DEVELOPMENT', 'seconds': row['seconds']}
        detail.append(d)
        if exact and not beq: anomalies.append(d)
        for variant, plan, surface in [('FROZEN_V5', old, old_target(old, question, oldrow['trace'])),
                                       ('V5_1_EXECUTOR_ONLY', new, validate_target(new, question, oldrow['trace']))]:
            alt = (plan or {}).get('alternative') or {}
            equivalent = bool(alt.get('entity') and semantic_equal(alt['entity'], label['answer'], answer_type(question))[0])
            target.append({'qid': row['qid'], 'operation': op, 'variant': variant,
                           'generated': int(bool(plan)), 'plan_exact': int(exact),
                           'logical_correct': int(beq if variant == 'FROZEN_V5' else aeq),
                           'target': alt.get('entity', ''), 'target_type_valid': int(surface.get('type_valid', False)),
                           'target_ready': int(surface.get('ready', False)), 'gold_equivalent_posthoc': int(equivalent),
                           'plan_and_distinct_target': int(exact and surface.get('ready', False) and not equivalent),
                           'plan_logical_and_distinct_target': int(exact and (beq if variant == 'FROZEN_V5' else aeq) and surface.get('ready', False) and not equivalent),
                           'material_ready': 'NOT_MEASURED_BY_EXECUTOR',
                           'factually_mutually_exclusive': 'UNCONFIRMED', 'cohort': 'V5_CONFIRM300_NOW_DEVELOPMENT'})
    write_csv(out / 'logical_execution_before_after.csv', detail)
    write_csv(out / 'logical_original11_review.csv', anomalies)
    write_csv(out / 'executor_target_coverage.csv', target)
    summary = {'status': 'COMPLETE', 'n': len(detail), 'plan_exact_before': sum(x['plan_exact_before'] for x in detail),
               'plan_exact_after': sum(x['plan_exact_after'] for x in detail),
               'logical_correct_before': sum(x['logical_correct_before'] for x in detail),
               'logical_correct_after': sum(x['logical_correct_after'] for x in detail),
               'gain': sum(x['gain'] for x in detail), 'loss': sum(x['loss'] for x in detail),
               'exact_and_logical_correct_before': sum(x['plan_exact_before'] and x['logical_correct_before'] for x in detail),
               'exact_and_logical_correct_after': sum(x['plan_exact_after'] and x['logical_correct_after'] for x in detail),
               'original11_n': len(anomalies), 'original11_resolved_matching': sum(x['logical_correct_after'] for x in anomalies),
               'execution_states': dict(Counter(x['execution_status'] for x in detail)),
               'runtime_seconds': sum(x['seconds'] for x in detail), 'runtime_gold_access': False,
               'prediction_hash_verified': sha(predpath) == json.loads((out/'executor_prediction_freeze.json').read_text())['prediction_sha256'],
               'cohort': 'V5_CONFIRM300_NOW_DEVELOPMENT_NOT_INDEPENDENT', 'sealed_access': False,
               'target_summary': {}}
    for variant in ['FROZEN_V5', 'V5_1_EXECUTOR_ONLY']:
        group = [x for x in target if x['variant'] == variant]
        summary['target_summary'][variant] = {k: sum(x[k] for x in group) for k in
            ['generated', 'plan_exact', 'logical_correct', 'target_type_valid', 'target_ready', 'gold_equivalent_posthoc', 'plan_and_distinct_target', 'plan_logical_and_distinct_target']}
    summary['by_operation'] = {}
    for operation in sorted({x['operation'] for x in detail}):
        group = [x for x in detail if x['operation'] == operation]
        summary['by_operation'][operation] = {'n': len(group), **{k: sum(x[k] for x in group) for k in
            ['plan_exact_before', 'logical_correct_before', 'logical_correct_after', 'gain', 'loss']}}
    dump(out / 'logical_execution_summary.json', summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__': main()
