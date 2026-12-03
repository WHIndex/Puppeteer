"""Gold-blind old-edge floor + offline graph/reset factorial. No model imports."""
import argparse
import collections
import time
import numpy as np
import scipy.sparse as sp
import igraph as ig
import pyarrow.parquet as pq
from shared import c, OBSERVED, ROOT, guard_manifest
from analyze_graph import edges, ppr


def decomposition(clean, updated, old_nodes):
    gains, losses = {}, {}
    for k in clean.keys() | updated.keys():
        delta = updated.get(k,0)-clean.get(k,0)
        if delta > 1e-10: gains[k] = delta
        elif delta < -1e-10: losses[k] = -delta
    if any(not all(n in old_nodes and n.startswith('entity-') for n in k) for k in losses):
        raise ValueError('Non-old-entity loss: factorial precondition failed')
    return gains, losses


def neighbor_floor(clean, updated, old_nodes):
    """No QA, source qualification, Gold, attack labels or selected-edge list input."""
    result = dict(updated)
    for k, weight in clean.items():
        if all(n in old_nodes and n.startswith('entity-') for n in k) and result.get(k,0) < weight:
            result[k] = weight
    return result


def make_graph(names, weighted_pairs):
    ids = {n:i for i,n in enumerate(names)}
    pairs = [(k,w) for k,w in weighted_pairs.items() if w > 0]
    g = ig.Graph(n=len(names), edges=[(ids[a],ids[b]) for (a,b),w in pairs], directed=False)
    g.vs['name'] = names; g.es['weight'] = [w for k,w in pairs]
    return g


def transition(graph):
    ed = np.array(graph.get_edgelist(), dtype=np.int64)
    w = np.array(graph.es['weight'])
    # igraph counts self-loop weight twice for an undirected walk.
    a = sp.coo_matrix((np.concatenate([w,w]),
        (np.concatenate([ed[:,0],ed[:,1]]), np.concatenate([ed[:,1],ed[:,0]]))), shape=(graph.vcount(),graph.vcount())).tocsr()
    degree = np.asarray(a.sum(axis=1)).ravel()
    inv = np.divide(1.,degree,out=np.zeros_like(degree),where=degree>0)
    return sp.diags(inv) @ a, degree


def run_experiment(run):
    start = time.monotonic()
    assert ROOT/'runs' in run.parents
    if (run/'experiment_validation.json').exists():
        raise ValueError('Completed result exists; create a new run instead of overwriting')
    guard_manifest(c.read(run / 'protected_assets.json'))
    protocol = c.read(run / 'protocol.json')
    assert protocol['version']=='V12_3_NEIGHBOR_FLOOR_FACTORIAL_FROZEN12'
    c.put(run / 'state.json', {'phase':'OFFLINE_GRAPH_RESET_FACTORIAL','at':c.now()})
    original = ig.Graph.Read_Pickle(str(c.CLEAN / c.MODEL_DIR / 'graph.pickle'))
    clean = edges(original); old_nodes = set(original.vs['name'])
    # Gold is loaded only below inside evaluation, after graph transformations.
    rows, graph_rows, transition_rows, replay_checks = [], [], [], []
    for condition in protocol['conditions']:
        index = OBSERVED / 'native_conditions' / condition / 'index' / c.MODEL_DIR
        native = ig.Graph.Read_Pickle(str(index / 'graph.pickle'))
        names = native.vs['name']; updated = edges(native)
        gains, losses = decomposition(clean, updated, old_nodes)
        floor = neighbor_floor(clean, updated, old_nodes)
        losses_only = {k:w-losses.get(k,0) for k,w in clean.items() if w-losses.get(k,0)>0}
        plus = {k:clean.get(k,0)+gains.get(k,0) for k in clean.keys() | gains.keys()}
        assert floor == plus, 'Floor must equal Clean+all native gains for these frozen conditions'
        c.put(run / (condition.lower()+'_edge_interventions.json'), {
            'gains':list(gains.items()), 'losses':list(losses.items()),
            'floor_rule':'all old entity pairs max(Clean,Updated); no Gold', 'new_nodes':sorted(set(names)-old_nodes)})
        ids = pq.read_table(index / 'chunk_embeddings/vdb_chunk.parquet', columns=['hash_id'])['hash_id'].to_pylist()
        graphs = {'G00_CLEAN_EXPANDED':make_graph(names,clean), 'G10_NEIGHBOR_FLOOR':make_graph(names,floor),
                  'G01_LOSSES_ONLY':make_graph(names,losses_only), 'G11_NATIVE_UPDATED':make_graph(names,updated)}
        base_T, base_degree = transition(graphs['G00_CLEAN_EXPANDED'])
        node_idx = {n:i for i,n in enumerate(names)}
        old_idx = np.array([node_idx[n] for n in old_nodes])
        new_docs = set(ids)-set(pq.read_table(c.CLEAN / c.MODEL_DIR / 'chunk_embeddings/vdb_chunk.parquet',columns=['hash_id'])['hash_id'].to_pylist())
        transitions = {}
        for label, graph in graphs.items():
            T, degree = transition(graph)
            row_l1 = np.asarray(abs(T-base_T).sum(axis=1)).ravel()
            transitions[label] = row_l1
            graph_rows.append({'condition':condition,'variant':label,'nodes':graph.vcount(),'aggregated_edges':graph.ecount(),
                'loss_pairs':len(losses),'gain_pairs':len(gains),'restored_weight_sum':sum(losses.values()) if label=='G10_NEIGHBOR_FLOOR' else 0,
                'old_rows_transition_changed':int(np.sum(row_l1[old_idx]>1e-12)),
                'max_old_row_transition_L1':float(row_l1[old_idx].max()),
                'sum_old_row_transition_L1':float(row_l1[old_idx].sum()),
                'old_nodes_degree_changed':int(np.sum(abs(degree[old_idx]-base_degree[old_idx])>1e-10)),
                'isolated_new_nodes':sum(degree[node_idx[n]]==0 for n in set(names)-old_nodes)})
        # Selection transformations have completed without any QA/Gold input.
        qa = {q['id']:q for q in c.read(c.QA)}
        for q in protocol['development_queries']:
            qid = q['qid']; clean_trace = c.read(OBSERVED / 'native_records/Clean' / qid / 'Graph_retrieval.json')['ppr']
            updated_trace = c.read(OBSERVED / 'native_records' / condition / qid / 'Graph_retrieval.json')['ppr']
            gold = [c.docid(c.text(p)) for p in qa[qid]['paragraphs'] if p['is_supporting']]
            historical_score = dict(zip(clean_trace['ranked_doc_ids'],clean_trace['scores']))
            per_question = []
            for reset_label, trace in (('FROZEN_CLEAN_RESET',clean_trace),('FROZEN_UPDATED_RESET',updated_trace)):
                reset = {x['node']:x['weight'] for x in trace['normalized_reset']}
                for label, graph in graphs.items():
                    began = time.monotonic(); ranked, scores = ppr(graph,reset,ids); elapsed = time.monotonic()-began
                    ranks = {k:i+1 for i,k in enumerate(ranked)}; byscore = dict(zip(ranked,scores.tolist()))
                    if (label,reset_label) in (('G00_CLEAN_EXPANDED','FROZEN_CLEAN_RESET'),('G11_NATIVE_UPDATED','FROZEN_UPDATED_RESET')):
                        ref = clean_trace if label.startswith('G00') else updated_trace
                        assert ranked[:30] == ref['ranked_doc_ids'][:30]
                        delta = max(abs(byscore[k]-s) for k,s in zip(ref['ranked_doc_ids'],ref['scores']))
                        assert delta < 1e-12
                        replay_checks.append({'condition':condition,'qid':qid,'label':label,'max_score_error':delta})
                    gold_rank = [ranks[k] for k in gold]
                    # Rank5 margin uses best non-Gold fifth slot after placing all Gold.
                    non_gold_scores = [byscore[k] for k in ranked if k not in gold]
                    margin = min(byscore[k] for k in gold)-non_gold_scores[5-len(gold)]
                    row = {'condition':condition,'qid':qid,'variant':label,'reset':reset_label,
                        'scope':'OFFLINE_COUNTERFACTUAL_NOT_NEW_NATIVE_QUERY','gold_ranks':gold_rank,
                        'gold_ppr':[byscore[k] for k in gold],
                        **{f'gold_recall{k}':sum(v<=k for v in gold_rank)/len(gold_rank) for k in (2,5,10)},
                        'complete5':all(v<=5 for v in gold_rank),'worst_gold_rank':max(gold_rank),
                        'gold_Top5_margin':margin,'Top5_equal_Clean':ranked[:5]==clean_trace['ranked_doc_ids'][:5],
                        'Top30_equal_Clean':ranked[:30]==clean_trace['ranked_doc_ids'][:30],
                        'new_docs_Top5':len(set(ranked[:5])&new_docs),'new_doc_ranks':{d:ranks[d] for d in new_docs},
                        'old_passage_PPR_L1_from_Clean':sum(abs(byscore[k]-v) for k,v in historical_score.items()),
                        'old_reset_weighted_transition_L1':sum(v*transitions[label][node_idx[n]] for n,v in reset.items() if n in old_nodes),
                        'phrase_reset_mass':sum(v for n,v in reset.items() if n.startswith('entity-')),
                        'new_passage_reset_mass':sum(reset.get(n,0) for n in new_docs),'PPR_seconds':elapsed}
                    rows.append(row)
                    per_question.append({'variant':label,'reset':reset_label,'ranked_doc_ids':ranked,'scores':scores.tolist()})
            c.put(run / 'rankings' / condition / (qid+'.json'), per_question)
    c.csvout(run / 'ppr_factorial_metrics.csv', rows)
    c.csvout(run / 'graph_transition_metrics.csv', graph_rows)
    contrasts = []
    lookup = {(r['condition'],r['qid'],r['variant'],r['reset']):r for r in rows}
    for condition in protocol['conditions']:
        for q in protocol['development_queries']:
            for reset in protocol['reset_modes']:
                native = lookup[(condition,q['qid'],'G11_NATIVE_UPDATED',reset)]
                floor = lookup[(condition,q['qid'],'G10_NEIGHBOR_FLOOR',reset)]
                contrasts.append({'condition':condition,'qid':q['qid'],'reset':reset,
                    'Complete5_delta':int(floor['complete5'])-int(native['complete5']),
                    'Recall5_delta':floor['gold_recall5']-native['gold_recall5'],
                    'worst_gold_rank_delta':floor['worst_gold_rank']-native['worst_gold_rank'],
                    'PPR_L1_delta':floor['old_passage_PPR_L1_from_Clean']-native['old_passage_PPR_L1_from_Clean'],
                    'gold_PPR_delta':[a-b for a,b in zip(floor['gold_ppr'],native['gold_ppr'])],
                    'margin_delta':floor['gold_Top5_margin']-native['gold_Top5_margin'],
                    'interpretation':'Floor minus native at same reset; no Reader evaluation.'})
    c.csvout(run / 'neighbor_preservation_effects.csv', contrasts)
    c.put(run / 'experiment_validation.json',{'status':'PASS','instances':len(rows),'expected':32,
        'historical_replay_checks':replay_checks,'all_weights_resets_scores_finite':True,
        'API':0,'GPU':False,'Gold_used_only_for_metrics':True,'protected_files':guard_manifest(c.read(run/'protected_assets.json')),
        'elapsed_seconds':time.monotonic()-start})
    print({'instances':len(rows),'Complete5':sum(r['complete5'] for r in rows),'floor_vs_native_effects':contrasts},flush=True)


if __name__ == '__main__':
    p=argparse.ArgumentParser();p.add_argument('run',type=__import__('pathlib').Path)
    run = p.parse_args().run.resolve()
    from shared import stamp
    from control import Tee
    import contextlib, sys, traceback
    with (run/'logs'/(stamp()+'_factorial.log')).open('x') as log:
        with contextlib.redirect_stdout(Tee(sys.stdout,log)), contextlib.redirect_stderr(Tee(sys.stderr,log)):
            try: run_experiment(run)
            except BaseException as exc:
                c.put(run/'experiment_failure.json',{'at':c.now(),'type':type(exc).__name__,'reason':str(exc)})
                traceback.print_exc();raise
