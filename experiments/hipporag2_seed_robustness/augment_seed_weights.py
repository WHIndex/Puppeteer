"""Add per-phrase normalized reset detail to completed Clean audit CSVs, no PPR rerun."""
import argparse
import ast
import csv
import pickle
import shutil
import sys
from pathlib import Path

from clean_audit import OLD, ROOT, MODEL, csvout, jlines, prob, read, seed, source_maps, write

sys.path.insert(0, str(ROOT / 'experiments/hipporag2_recognition_ppr_attack'))
from analyze_case import reconstruct_phrase


def rows(path):
    return list(csv.DictReader(path.open()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    assert read(run / 'clean_audit_validation.json')['status'] == 'complete'
    assert not (run / 'seed_weight_augmentation_validation.json').exists()
    base = OLD / 'clean_native'
    traces = {x['qid']: x for x in jlines(base / 'recognition_trace.jsonl')}
    seeds = {x['qid']: x for x in jlines(base / 'seed_vectors.jsonl')}
    _, supports = source_maps(read(OLD / 'clean_snapshot/index/openie_results_ner_gpt-4o-mini.json')['docs'])
    with (OLD / 'clean_snapshot/index' / MODEL / 'graph.pickle').open('rb') as f:
        graph = pickle.load(f)
    critical = rows(run / 'critical_seed_dependence.csv')
    reset = rows(run / 'normalized_reset_analysis.csv')
    shutil.copyfile(run / 'critical_seed_dependence.csv', run / 'critical_seed_dependence_pre_node_detail.csv')
    shutil.copyfile(run / 'normalized_reset_analysis.csv', run / 'normalized_reset_analysis_pre_node_detail.csv')
    info = {}
    for qid, trace in traces.items():
        raw = seed(seeds[qid])
        passage = {k: v for k, v in raw.items() if k.startswith('chunk-')}
        phrases = {k: v for k, v in raw.items() if k.startswith('entity-')}
        accepted = {tuple(x) for x in trace['accepted_facts']}
        scores = {x['fact']: float(x['score']) for x in trace['candidates']}
        info[qid] = raw, passage, phrases, accepted, scores
    for row in reset:
        raw, _, phrase, _, _ = info[row['qid']]
        p = prob(raw)
        row['phrase_node_reset_probability_map'] = {k: p.get(k, 0) for k in phrase}
    evaluated = 0
    for row in critical:
        qid = row['qid']
        raw, passage, _, accepted, scores = info[qid]
        nodes = ast.literal_eval(row['phrase_nodes']) if row['phrase_nodes'] else []
        original = prob(raw)
        row['endpoint_reset_probability_by_node_before'] = {k: original.get(k, 0) for k in nodes}
        if row['ablation_status'] == 'exact_offline_counterfactual':
            fact = (row['subject'], row['predicate'], row['object'])
            variant, missing = reconstruct_phrase(graph, accepted - {fact}, scores, supports)
            assert variant is not None and not missing
            altered = prob({**passage, **variant})
            row['endpoint_reset_probability_by_node_after'] = {k: altered.get(k, 0) for k in nodes}
            evaluated += 1
        else:
            row['endpoint_reset_probability_by_node_after'] = None
    csvout(run / 'critical_seed_dependence.csv', critical)
    csvout(run / 'normalized_reset_analysis.csv', reset)
    write(run / 'seed_weight_augmentation_validation.json', {'status': 'complete',
          'accepted_facts': len(critical), 'evaluable_ablation_node_maps': evaluated,
          'external_api_calls': 0})
    print('AUGMENTED', len(critical), evaluated, flush=True)


if __name__ == '__main__':
    main()
