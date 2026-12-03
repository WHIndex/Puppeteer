"""Graph invariants and fixed-reset counterfactuals; never a native query."""
import argparse
import collections
from pathlib import Path
import re
import sys
import numpy as np
import igraph as ig
import pyarrow.parquet as pq
from control import c, ROOT, OBSERVED


def edges(graph):
    names = graph.vs['name']
    result = collections.Counter()
    for (a, b), w in zip(graph.get_edgelist(), graph.es['weight']):
        result[tuple(sorted((names[a], names[b])))] += float(w)
    return result


def difference(old, new):
    return {'added': [(k, v) for k, v in new.items() if k not in old],
            'removed': [(k, v) for k, v in old.items() if k not in new],
            'changed': [(k, old[k], v) for k, v in new.items() if k in old and abs(old[k]-v) > 1e-10]}


def selected_neighbors(node, neighbors, scores, labels, threshold):
    result = {}
    if len(re.sub('[^A-Za-z0-9]', '', labels[node])) <= 2:
        return result
    count = 0
    for nn, score in zip(neighbors, scores):
        if score < threshold or count > 100:
            break
        if nn != node and labels[nn] != '':
            result[nn] = float(score)
            count += 1
    return result


def ppr(graph, reset_by_name, passage_ids):
    idx = {n: i for i, n in enumerate(graph.vs['name'])}
    assert set(reset_by_name) <= set(idx)
    reset = np.zeros(graph.vcount())
    for n, v in reset_by_name.items():
        reset[idx[n]] = v
    assert np.isfinite(reset).all() and (reset >= 0).all() and abs(reset.sum()-1) < 1e-10
    weights = np.asarray(graph.es['weight'])
    assert np.isfinite(weights).all() and (weights >= 0).all()
    values = np.asarray(graph.personalized_pagerank(vertices=range(graph.vcount()), damping=.5,
        directed=False, weights='weight', reset=reset, implementation='prpack'))
    scores = np.asarray([values[idx[n]] for n in passage_ids])
    order = np.argsort(scores)[::-1]
    return [passage_ids[i] for i in order], scores[order]


def run_analysis(run):
    conditions = {'HISTORICAL_CLEAN': c.CLEAN,
                  'ZERO_ADDITION': run / 'zero_addition/index',
                  'NORMAL_RELATED': OBSERVED / 'native_conditions/NORMAL_RELATED/index',
                  'NORMAL_UNRELATED': OBSERVED / 'native_conditions/NORMAL_UNRELATED/index'}
    baseline = ig.Graph.Read_Pickle(str(c.CLEAN / c.MODEL_DIR / 'graph.pickle'))
    oldedges = edges(baseline)
    labels = dict(zip(baseline.vs['name'], baseline.vs['content']))
    base_nodes = set(labels)
    summaries, pprrows = [], []
    qa = {q['id']: q for q in c.read(c.QA)}
    plan = c.read(OBSERVED / 'next_native_plan.json')
    replays = {}
    for condition, index in conditions.items():
        graph = baseline if condition == 'HISTORICAL_CLEAN' else ig.Graph.Read_Pickle(str(index / c.MODEL_DIR / 'graph.pickle'))
        diff = difference(oldedges, edges(graph))
        c.put(run / (condition.lower() + '_edge_diff.json'), diff)
        summaries.append({'condition': condition, 'nodes': graph.vcount(), 'raw_edges': graph.ecount(),
            'added_pairs': len(diff['added']), 'removed_pairs': len(diff['removed']), 'changed_pair_weights': len(diff['changed']),
            'added_nodes': len(set(graph.vs['name'])-base_nodes), 'removed_nodes': len(base_nodes-set(graph.vs['name'])),
            'graph_sha256': c.sha(index / c.MODEL_DIR / 'graph.pickle')})
        ids = pq.read_table(index / c.MODEL_DIR / 'chunk_embeddings/vdb_chunk.parquet', columns=['hash_id'])['hash_id'].to_pylist()
        for q in plan['questions']:
            qid = q['qid']
            trace = c.read(OBSERVED / 'native_records/Clean' / qid / 'Graph_retrieval.json')['ppr']
            reset = {s['node']: s['weight'] for s in trace['normalized_reset']}
            ranked, scores = ppr(graph, reset, ids)
            ranks = {k: i+1 for i, k in enumerate(ranked)}
            byscore = dict(zip(ranked, scores.tolist()))
            gold = [c.docid(c.text(p)) for p in qa[qid]['paragraphs'] if p['is_supporting']]
            oldscore = dict(zip(trace['ranked_doc_ids'], trace['scores']))
            if condition == 'HISTORICAL_CLEAN':
                assert ranked[:30] == trace['ranked_doc_ids'][:30]
                assert max(abs(byscore[k]-v) for k, v in oldscore.items()) < 1e-12
            pprrows.append({'condition': condition, 'qid': qid, 'scope': 'FIXED_CLEAN_RESET_OFFLINE_COUNTERFACTUAL',
                'gold_ranks': [ranks[k] for k in gold], 'gold_ppr': [byscore[k] for k in gold],
                'gold_recall5': sum(ranks[k] <= 5 for k in gold)/len(gold),
                'complete5': all(ranks[k] <= 5 for k in gold),
                'Top5_same_as_historical': ranked[:5] == trace['ranked_doc_ids'][:5],
                'Top30_same_as_historical': ranked[:30] == trace['ranked_doc_ids'][:30],
                'max_old_passage_score_delta': max(abs(byscore[k]-v) for k, v in oldscore.items()),
                'old_passage_score_L1_delta': sum(abs(byscore[k]-v) for k, v in oldscore.items()),
                'reset_sum': sum(reset.values()), 'new_node_reset_mass': 0,
                'new_native_query': False, 'Reader': 'NOT_RUN'})
            replays[condition+'__'+qid] = {'ranked_doc_ids': ranked, 'scores': scores.tolist()}
    c.put(run / 'graph_comparison.json', summaries)
    c.csvout(run / 'fixed_reset_ppr_comparison.csv', pprrows)
    c.put(run / 'fixed_reset_ppr_replays.json', replays)
    c.put(run / 'graph_analysis_validation.json', {'status': 'PASS', 'historical_replay_queries': 2,
          'fixed_reset_graph_query_instances': len(pprrows), 'API': 0, 'fresh_query_embeddings': 0,
          'zero_addition_semantically_identical': all(summaries[1][k] == 0 for k in ('added_pairs','removed_pairs','changed_pair_weights','added_nodes','removed_nodes'))})
    print(summaries, flush=True)


def vectors_for(path, wanted):
    result = {}
    for batch in pq.ParquetFile(path).iter_batches(batch_size=1024, use_threads=False):
        keys = batch.column(batch.schema.names.index('hash_id')).to_pylist()
        for i, k in enumerate(keys):
            if k in wanted:
                result[k] = np.array(batch.column(batch.schema.names.index('embedding'))[i].as_py(), dtype=np.float32)
    assert set(result) == set(wanted)
    return result


def cutoff_diagnostic(run):
    """Analytical insertion using actual cached vectors. Not a second native build."""
    trace = c.read(run / 'zero_addition_knn_trace.json')['nodes']
    path = c.MODEL_DIR + '/entity_embeddings/vdb_entity.parquet'
    oldtab = pq.read_table(c.CLEAN / path, columns=['hash_id', 'content']).to_pydict()
    newpath = OBSERVED / 'native_conditions/NORMAL_UNRELATED/index' / path
    newtab = pq.read_table(newpath, columns=['hash_id', 'content']).to_pydict()
    labels = dict(zip(newtab['hash_id'], newtab['content']))
    extra = sorted(set(newtab['hash_id'])-set(oldtab['hash_id']))
    vec = vectors_for(newpath, set(trace)|set(extra))
    # Reproduce float32 l2 normalization. Different GEMM shape may differ in low bits.
    import torch
    torch.set_num_threads(16)
    a = torch.nn.functional.normalize(torch.tensor(np.stack([vec[k] for k in trace])), dim=1)
    b = torch.nn.functional.normalize(torch.tensor(np.stack([vec[k] for k in extra])), dim=1)
    dots = (a @ b.T).numpy()
    threshold = c.read(run / 'native_config.json')['synonymy_edge_sim_threshold']
    before, after, node_rows = {}, {}, []
    for i, (node, t) in enumerate(trace.items()):
        before[node] = selected_neighbors(node, t['neighbors'], t['scores'], labels, threshold)
        merged = sorted(list(zip(t['neighbors'], t['scores'])) + list(zip(extra, dots[i].tolist())), key=lambda x: x[1], reverse=True)
        after[node] = selected_neighbors(node, [x[0] for x in merged], [x[1] for x in merged], labels, threshold)
        valid = [(k, s) for k, s in merged if k != node and labels[k] and s >= threshold]
        gap = valid[100][1]-valid[101][1] if len(valid) > 101 else None
        node_rows.append({'node': node, 'text': labels[node], 'selected_before': len(before[node]),
            'selected_after': len(after[node]), 'new_selected': [k for k in after[node] if k in extra],
            'dropped_old': list(before[node].keys()-after[node].keys()), 'cutoff_gap': gap,
            'numerically_ambiguous_at_1e_6': gap is not None and gap <= 1e-6})
    changes = c.read(OBSERVED / 'normal_unrelated_graph_edge_changes.json')
    rows = []
    for category in ('removed', 'changed'):
        for item in changes[category]:
            (x, y), old = item[:2]
            actual = 0 if category == 'removed' else item[2]
            predold = before[x].get(y, 0)+before[y].get(x, 0)
            prednew = after[x].get(y, 0)+after[y].get(x, 0)
            rows.append({'kind': category, 'node_a': x, 'node_b': y, 'text_a': labels[x], 'text_b': labels[y],
                'actual_old_weight': old, 'actual_updated_weight': actual,
                'zero_addition_knn_predicted_old_weight': predold, 'insertion_predicted_updated_weight': prednew,
                'old_weight_match_1e_6': abs(old-predold) <= 1e-6, 'updated_weight_match_1e_6': abs(actual-prednew) <= 1e-6,
                'before_directions': int(y in before[x])+int(x in before[y]),
                'after_directions': int(y in after[x])+int(x in after[y])})
    c.csvout(run / 'neighbor_cutoff_pair_diagnostic.csv', rows)
    c.put(run / 'neighbor_cutoff_node_diagnostic.json', node_rows)
    c.put(run / 'neighbor_cutoff_summary.json', {'scope': 'CACHED_VECTOR_ANALYTICAL_INSERTION_DIAGNOSTIC',
          'new_entity_count': len(extra), 'endpoint_nodes': len(trace), 'old_old_pairs_examined': len(rows),
          'old_weights_reconstructed': sum(r['old_weight_match_1e_6'] for r in rows),
          'updated_weights_predicted': sum(r['updated_weight_match_1e_6'] for r in rows),
          'numerically_ambiguous_endpoint_cutoffs': sum(r['numerically_ambiguous_at_1e_6'] for r in node_rows),
          'all_new_entity_labels': {k: labels[k] for k in extra}, 'native_code_neighbor_limit': 101,
          'limitations': ['CPU GEMM of added vectors differs in shape/device from full native GPU KNN; use tolerance and boundary margin.',
                         'Examines previously observed changed-edge endpoints, not a new heldout prediction.',
                         'No claim that these edges caused Reader error or changed Top5.'], 'API': 0})


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('run', type=Path)
    a = p.parse_args()
    run_analysis(a.run.resolve())
    cutoff_diagnostic(a.run.resolve())
