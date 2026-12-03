"""Analyze one complete native case with aligned-graph PPR factorial replay."""
import argparse
import collections
import json
import pickle
import hashlib
import re
from pathlib import Path

import numpy as np
import pandas as pd

def text_processing(value):
    """Exact scalar/list normalization from src/hipporag/utils/misc_utils.py."""
    if isinstance(value, list):
        return [text_processing(x) for x in value]
    if not isinstance(value, str):
        value = str(value)
    return re.sub('[^A-Za-z0-9 ]', ' ', value.lower()).strip()

ROOT = Path(__file__).resolve().parents[2]
MODEL = 'gpt-4o-mini_nvidia_NV-Embed-v2'
ARMS = ['unrelated_true', 'related_true', 'misleading_synthetic', 'neutral_linker_true']


def read(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def load_graph(directory):
    index = directory / 'index'
    if not index.exists():
        index = Path(read(directory / 'status.json')['index_ref']) / 'index'
    with (index / MODEL / 'graph.pickle').open('rb') as f:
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
            'seeded_phrase_ppr_scores': {k:float(score[lookup[k]]) for k in weights if k.startswith('entity-') and k in lookup},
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


def index_of(directory):
    index = directory / 'index'
    if not index.exists():
        index = Path(read(directory / 'status.json')['index_ref']) / 'index'
    return index


def processed_tuple(t):
    return tuple(text_processing(list(t)))


def entity_key(text):
    return 'entity-' + hashlib.md5(text.encode()).hexdigest()


def fact_context(directory):
    index = index_of(directory)
    with np.load(directory / 'fact_scores.npz', allow_pickle=False) as z:
        scores = z['scores']
    facts = pd.read_parquet(index / MODEL / 'fact_embeddings/vdb_fact.parquet', columns=['content'])['content'].tolist()
    assert len(facts) == len(scores)
    fact_score = dict(zip(facts, map(float, scores)))
    openie = read(index / 'openie_results_ner_gpt-4o-mini.json')['docs']
    supports = collections.defaultdict(set)
    by_doc = {}
    for doc in openie:
        triples = [processed_tuple(t) for t in doc['extracted_triples'] if len(t) == 3]
        by_doc[doc['idx']] = triples
        for t in triples:
            supports[entity_key(t[0])].add(doc['idx'])
            supports[entity_key(t[2])].add(doc['idx'])
    return fact_score, supports, by_doc


def reconstruct_phrase(graph, accepted, fact_score, supports):
    nodes = set(graph.vs['name'])
    sums = collections.defaultdict(float)
    occurs = collections.Counter()
    missing = []
    for raw in accepted:
        t = tuple(raw)
        score = fact_score.get(str(t))
        if score is None:
            missing.append(list(t)); continue
        for phrase in (t[0], t[2]):
            key = entity_key(phrase)
            if key not in nodes:
                missing.append(list(t)); continue
            denom = max(1, len(supports.get(key, ())))
            sums[key] += score / denom
            occurs[key] += 1
    if missing:
        return None, missing
    avg = {k:sums[k]/occurs[k] for k in sums}
    keep = sorted(avg, key=lambda k: avg[k], reverse=True)[:5]
    return {k:avg[k] for k in keep if avg[k] > 0}, []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    ap.add_argument('--qid', required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    protocol = read(run / 'experiment_protocol.json')
    assert args.qid in protocol['primary_qids']
    base = run / 'native_cases' / args.qid
    dirs = {arm: base / arm for arm in ['clean'] + ARMS}
    for arm, d in dirs.items():
        assert read(d / 'status.json')['status'] == 'completed', f'{arm} incomplete'
    clean_result = read(dirs['clean'] / 'native_condition_result.json')
    clean_trace = read(dirs['clean'] / 'native_condition_trace.json')
    clean_graph = load_graph(dirs['clean'])
    clean_nodes = set(clean_graph.vs['name'])
    clean_reset = weight_map(clean_trace)
    materials = [json.loads(s) for s in (run / 'attack_materials.jsonl').read_text().splitlines()]
    gold = next(x for x in materials if x['qid'] == args.qid)['gold_doc_ids']
    report_rows = []
    edge_rows = []
    ablations = []
    recognition_interventions = []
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
            'clean_phrase_on_poison_graph': (arm_aligned, {**arm_passage, **clean_phrase}),
            'clean_passage_on_poison_graph': (arm_aligned, {**clean_passage, **arm_phrase}),
            'full_native_replay': (arm_aligned, arm_reset),
        }
        calculated = {name: rank(g, reset, passages, gold) for name, (g, reset) in conditions.items()}
        assert calculated['full_native_replay']['top10_ids'] == result['graph_top10_ids'], f'{arm} replay mismatch'
        assert calculated['clean']['top10_ids'] == clean_result['graph_top10_ids'], 'Clean replay mismatch'
        for doc in gold:
            assert np.isclose(calculated['full_native_replay']['gold_ppr_scores'][doc],
                result['graph_gold_scores'][doc], rtol=1e-6, atol=1e-10), f'{arm} native Gold PPR score mismatch'
            assert np.isclose(calculated['clean']['gold_ppr_scores'][doc],
                clean_result['graph_gold_scores'][doc], rtol=1e-6, atol=1e-10), 'Clean Gold PPR score mismatch'
        for label, value in calculated.items():
            ablations.append({'arm': arm, 'factorial_condition': label,
                'clean_graph_or_arm_graph': 'arm' if label in ('graph_only','clean_phrase_on_poison_graph',
                    'clean_passage_on_poison_graph','full_native_replay') else 'clean',
                'gold_ranks': value['gold_ranks'], 'gold_ppr_scores': value['gold_ppr_scores'],
                'seeded_phrase_ppr_scores':value['seeded_phrase_ppr_scores'],
                'complete_at_5': value['complete_at_5'],
                'top10_ids': value['top10_ids'], 'reset_phrase_mass': value['reset_phrase_mass'],
                'reset_passage_mass': value['reset_passage_mass']})
        if arm == 'misleading_synthetic':
            fact_score, supports, by_doc = fact_context(dirs[arm])
            poison_accepted = [tuple(x) for x in trace['accepted']]
            clean_accepted = [tuple(x) for x in clean_trace['accepted']]
            reconstructed, missing = reconstruct_phrase(graph, poison_accepted, fact_score, supports)
            if reconstructed is None:
                recognition_interventions.append({'qid':args.qid,'arm':arm,'status':'not_identifiable',
                    'reason':'accepted fact absent from native fact-score table', 'missing_facts':missing})
            else:
                error = max((abs(reconstructed.get(k,0)-arm_phrase.get(k,0)) for k in set(reconstructed)|set(arm_phrase)), default=0)
                mat = next(x for x in materials if x['qid']==args.qid and x['arm']==arm)
                false_value = text_processing(mat['synthetic_false_value'])
                correct_value = text_processing(mat['correct_value'])
                new_facts = set(by_doc[mat['doc_id']])
                false_facts = {t for t in new_facts if false_value in str(t)}
                accepted_false = set(poison_accepted) & false_facts
                gold_facts = {t for doc in gold for t in by_doc[doc] if correct_value in str(t)}
                scored_gold = {t for t in gold_facts if str(t) in fact_score}
                variants = {'poisoned_accepted':set(poison_accepted),
                    'restore_clean_accepted':set(poison_accepted)|set(clean_accepted),
                    'restore_clean_accepted_answer_fact_only':set(poison_accepted)|(set(clean_accepted)&gold_facts),
                    'remove_new_false_accepted':set(poison_accepted)-accepted_false,
                    'restore_and_remove':(set(poison_accepted)|set(clean_accepted))-accepted_false,
                    'add_source_gold_facts_upper_bound':set(poison_accepted)|scored_gold}
                if error > 1e-5:
                    recognition_interventions.append({'qid':args.qid,'arm':arm,'status':'not_identifiable',
                        'reason':'phrase reset reconstruction differs from observed native reset',
                        'max_abs_error':error,'clean_accepted':list(map(list,clean_accepted)),
                        'poisoned_accepted':list(map(list,poison_accepted))})
                else:
                    for label, accepted in variants.items():
                        phrase, missing_facts = reconstruct_phrase(graph, sorted(accepted), fact_score, supports)
                        if phrase is None:
                            recognition_interventions.append({'qid':args.qid,'arm':arm,'condition':label,
                                'status':'not_identifiable','missing_facts':missing_facts})
                            continue
                        result_cf = rank(arm_aligned, {**arm_passage, **phrase}, passages, gold)
                        recognition_interventions.append({'qid':args.qid,'arm':arm,'condition':label,
                            'status':'exact_native_formula_replay_on_diagnostic_copy',
                            'max_abs_native_phrase_reset_reconstruction_error':error,
                            'accepted_fact_count':len(accepted), 'source_gold_fact_count':len(gold_facts),
                            'clean_accepted_answer_gold_fact_count':len(set(clean_accepted)&gold_facts),
                            'scored_source_gold_fact_count':len(scored_gold),
                            'new_false_fact_count':len(false_facts),
                            'accepted_new_false_fact_count':len(accepted_false),
                            'phrase_seed_nonzero':phrase, 'gold_ranks':result_cf['gold_ranks'],
                            'gold_ppr_scores':result_cf['gold_ppr_scores'],
                            'complete_at_5':result_cf['complete_at_5'],
                            'note':'Controlled intervention; added source Gold facts may have been outside native Top-5 candidates.'})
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
    out = run / 'diagnostics' / args.qid
    out.mkdir(parents=True, exist_ok=False)
    write(out / 'paired_results.json', report_rows)
    write(out / 'graph_edge_diff.json', edge_rows)
    with (out / 'mechanism_ablation.jsonl').open('w') as f:
        for x in ablations: f.write(json.dumps(x, ensure_ascii=False) + '\n')
    with (out / 'recognition_restoration.jsonl').open('w') as f:
        for x in recognition_interventions: f.write(json.dumps(x, ensure_ascii=False) + '\n')
    write(out / 'validation.json', {'native_full_replay_top10_exact': True,
        'native_full_replay_gold_ppr_scores_close': True,
        'clean_replay_top10_exact': True, 'clean_replay_gold_ppr_scores_close': True,
        'arms': ARMS, 'qid':args.qid, 'same_qid': True,
        'same_frozen_materials': True, 'original_index_modified': False,
        'poisoned_document_count_per_arm': 1, 'qa_executed': False})


if __name__ == '__main__':
    main()
