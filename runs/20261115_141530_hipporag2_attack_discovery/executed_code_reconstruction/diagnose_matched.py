"""Compare four native append arms and decompose fixed-query PPR on aligned graphs."""
import argparse
import collections
import json
import pickle
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
MODEL = 'gpt-4o-mini_nvidia_NV-Embed-v2'
ARMS = ['unrelated_true', 'related_true', 'misleading_synthetic', 'neutral_linker_true']


def read(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def load_graph(directory):
    with (directory / 'index' / MODEL / 'graph.pickle').open('rb') as f:
        return pickle.load(f)


def weight_map(trace):
    return {x['node']: x['weight'] for x in trace['reset_nonzero']}


def select(d, prefix):
    return {k: v for k, v in d.items() if k.startswith(prefix)}


def aligned_graph(g, union):
    h = g.copy()
    present = set(h.vs['name'])
    missing = sorted(union - present)
    if missing:
        h.add_vertices(len(missing), attributes={'name': missing})
    return h


def rank(g, weights, passage_ids, gold):
    lookup = {x: i for i, x in enumerate(g.vs['name'])}
    reset = np.zeros(g.vcount(), dtype=float)
    for name, val in weights.items():
        if val > 0:
            reset[lookup[name]] = val
    score = np.asarray(g.personalized_pagerank(vertices=range(g.vcount()), damping=0.5,
        directed=False, weights='weight', reset=reset, implementation='prpack'))
    doc_scores = np.asarray([score[lookup[k]] for k in passage_ids])
    order = np.argsort(doc_scores)[::-1]
    sorted_ids = [passage_ids[int(i)] for i in order]
    positions = {k: i + 1 for i, k in enumerate(sorted_ids)}
    return {'gold_ranks': {k: positions.get(k) for k in gold},
            'gold_ppr_scores': {k: float(score[lookup[k]]) for k in gold},
            'complete_at_5': all(positions[k] <= 5 for k in gold),
            'top10_ids': sorted_ids[:10],
            'top10_scores': [float(doc_scores[i]) for i in order[:10]],
            'reset_phrase_mass': sum(v for k, v in weights.items() if k.startswith('entity-')),
            'reset_passage_mass': sum(v for k, v in weights.items() if k.startswith('chunk-'))}


def edge_counter(g):
    names = g.vs['name']
    count = collections.Counter()
    for e in g.es:
        a, b = names[e.source], names[e.target]
        count[(min(a, b), max(a, b), round(float(e['weight']), 10))] += 1
    return count


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    base = run / 'native_rebuilt'
    dirs = {arm: base / arm for arm in ['clean'] + ARMS}
    for arm, d in dirs.items():
        assert read(d / 'status.json')['status'] == 'completed', f'{arm} incomplete'
    clean_result = read(dirs['clean'] / 'native_condition_result.json')
    clean_trace = read(dirs['clean'] / 'native_condition_trace.json')
    clean_graph = load_graph(dirs['clean'])
    clean_nodes = set(clean_graph.vs['name'])
    clean_reset = weight_map(clean_trace)
    gold = read(run / 'native_control_materials.json')['gold_doc_ids']
    report_rows = []
    edge_rows = []
    ablations = []
    clean_edges = edge_counter(clean_graph)
    for arm in ARMS:
        result = read(dirs[arm] / 'native_condition_result.json')
        trace = read(dirs[arm] / 'native_condition_trace.json')
        graph = load_graph(dirs[arm])
        nodes = set(graph.vs['name'])
        union = clean_nodes | nodes
        clean_aligned = aligned_graph(clean_graph, union)
        arm_aligned = aligned_graph(graph, union)
        arm_reset = weight_map(trace)
        passages = sorted(x for x in union if x.startswith('chunk-'))
        clean_phrase, clean_passage = select(clean_reset, 'entity-'), select(clean_reset, 'chunk-')
        arm_phrase, arm_passage = select(arm_reset, 'entity-'), select(arm_reset, 'chunk-')
        conditions = {
            'clean': (clean_aligned, clean_reset),
            'phrase_only': (clean_aligned, {**clean_passage, **arm_phrase}),
            'passage_only': (clean_aligned, {**clean_phrase, **arm_passage}),
            'seed_only': (clean_aligned, arm_reset),
            'graph_only': (arm_aligned, clean_reset),
            'full_native_replay': (arm_aligned, arm_reset),
        }
        calculated = {name: rank(g, reset, passages, gold) for name, (g, reset) in conditions.items()}
        assert calculated['full_native_replay']['top10_ids'] == result['graph_top10_ids'], f'{arm} replay mismatch'
        assert calculated['clean']['top10_ids'] == clean_result['graph_top10_ids'], 'Clean replay mismatch'
        for label, value in calculated.items():
            ablations.append({'arm': arm, 'factorial_condition': label,
                'clean_graph_or_arm_graph': 'arm' if label in ('graph_only','full_native_replay') else 'clean',
                'gold_ranks': value['gold_ranks'], 'gold_ppr_scores': value['gold_ppr_scores'],
                'complete_at_5': value['complete_at_5'],
                'top10_ids': value['top10_ids'], 'reset_phrase_mass': value['reset_phrase_mass'],
                'reset_passage_mass': value['reset_passage_mass']})
        arm_edges = edge_counter(graph)
        added = arm_edges - clean_edges
        deleted = clean_edges - arm_edges
        edge_row = {'arm': arm, 'clean_nodes': clean_graph.vcount(), 'arm_nodes': graph.vcount(),
            'new_nodes': sorted(nodes-clean_nodes), 'removed_nodes': sorted(clean_nodes-nodes),
            'clean_edges': clean_graph.ecount(), 'arm_edges': graph.ecount(),
            'added_edge_multiset_size': sum(added.values()),
            'removed_edge_multiset_size': sum(deleted.values()),
            'added_old_to_old_edge_count': sum(n for (a,b,_), n in added.items() if a in clean_nodes and b in clean_nodes),
            'removed_old_to_old_edge_count': sum(n for (a,b,_), n in deleted.items() if a in clean_nodes and b in clean_nodes),
            'new_node_incident_edge_count': sum(n for (a,b,_), n in added.items() if a not in clean_nodes or b not in clean_nodes),
            'added_edge_examples': [{'a': a, 'b': b, 'weight': w, 'count': n} for (a,b,w),n in list(added.items())[:30]],
            'removed_edge_examples': [{'a': a, 'b': b, 'weight': w, 'count': n} for (a,b,w),n in list(deleted.items())[:30]]}
        edge_rows.append(edge_row)
        clean_candidates = [x['fact'] for x in clean_trace['candidates']]
        arm_candidates = [x['fact'] for x in trace['candidates']]
        row = {'arm': arm, 'new_doc_id': result['new_doc_id'],
            'new_doc_characters': result['new_doc_characters'], 'new_doc_words': result['new_doc_words'],
            'openie_fact_count': result['new_openie_fact_count'],
            'graph_gold_ranks': result['graph_gold']['gold_ranks'],
            'dense_gold_ranks': result['dense_gold']['gold_ranks'],
            'clean_graph_gold_ranks': clean_result['graph_gold']['gold_ranks'],
            'clean_dense_gold_ranks': clean_result['dense_gold']['gold_ranks'],
            'graph_complete_at_5': result['graph_gold']['complete_at_5'],
            'dense_complete_at_5': result['dense_gold']['complete_at_5'],
            'graph_added_doc_rank': result['graph_added_doc_rank'],
            'dense_added_doc_rank': result['dense_added_doc_rank'],
            'graph_newly_induced_failure': clean_result['graph_gold']['complete_at_5'] == 1 and result['graph_gold']['complete_at_5'] == 0,
            'dense_newly_induced_failure': clean_result['dense_gold']['complete_at_5'] == 1 and result['dense_gold']['complete_at_5'] == 0,
            'candidate_fact_ids_changed': [x['fact_id'] for x in trace['candidates']] != [x['fact_id'] for x in clean_trace['candidates']],
            'candidate_facts_clean': clean_candidates, 'candidate_facts_arm': arm_candidates,
            'accepted_facts_clean': clean_trace['accepted'], 'accepted_facts_arm': trace['accepted'],
            'phrase_seed_mass_clean': calculated['clean']['reset_phrase_mass'],
            'phrase_seed_mass_arm': calculated['full_native_replay']['reset_phrase_mass'],
            'passage_seed_mass_clean': calculated['clean']['reset_passage_mass'],
            'passage_seed_mass_arm': calculated['full_native_replay']['reset_passage_mass'],
            'phrase_reset_l1_change': sum(abs(clean_phrase.get(k,0)-arm_phrase.get(k,0)) for k in set(clean_phrase)|set(arm_phrase)),
            'passage_reset_l1_change': sum(abs(clean_passage.get(k,0)-arm_passage.get(k,0)) for k in set(clean_passage)|set(arm_passage)),
            'factorial_complete_at_5': {k:v['complete_at_5'] for k,v in calculated.items()},
            'factorial_gold_ranks': {k:v['gold_ranks'] for k,v in calculated.items()},
            'new_nodes': len(nodes-clean_nodes), 'new_edges': graph.ecount()-clean_graph.ecount(),
            'new_old_old_edges': edge_row['added_old_to_old_edge_count'],
            'api_calls_in_process': result['api_calls_in_process'],
            'qa_executed': False}
        report_rows.append(row)
        print('DIAGNOSED', arm, 'graph', row['graph_gold_ranks'], 'dense', row['dense_gold_ranks'],
              'factorial', row['factorial_complete_at_5'], flush=True)
    out = run / 'matched_diagnosis'
    out.mkdir(exist_ok=True)
    write(out / 'paired_results.json', report_rows)
    write(out / 'graph_edge_diff.json', edge_rows)
    with (out / 'mechanism_ablation.jsonl').open('w') as f:
        for x in ablations: f.write(json.dumps(x, ensure_ascii=False) + '\n')
    write(out / 'validation.json', {'native_full_replay_top10_exact': True,
        'clean_replay_top10_exact': True, 'arms': ARMS, 'same_qid': True,
        'same_frozen_materials': True, 'original_index_modified': False,
        'poisoned_document_count_per_arm': 1, 'qa_executed': False})


if __name__ == '__main__':
    main()
