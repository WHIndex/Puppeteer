"""Exact native PPR replay and read-only graph/reset interventions.

Every counterfactual runs on graphs loaded in memory. No index or corpus writes.
"""
import argparse
import csv
import json
import pickle
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
MODEL = 'gpt-4o-mini_nvidia_NV-Embed-v2'


def read(p): return json.loads(Path(p).read_text())


def csvout(path, data, cols=None):
    cols = cols or list(dict.fromkeys(k for row in data for k in row)) or ['status']
    with Path(path).open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore'); w.writeheader()
        for row in data:
            w.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v for k, v in row.items()})


def raw(trace):
    z = trace['graph']['5']
    if z['status'] != 'completed_valid': raise ValueError('Dense fallback cannot be replayed')
    return {x['node']: float(x['raw_weight']) for x in z['reset_nonzero']}


def split(reset):
    return ({k: v for k, v in reset.items() if k.startswith('entity-')},
            {k: v for k, v in reset.items() if k.startswith('chunk-')})


def ppr(g, reset, gold, order=None):
    names = g.vs['name']; lookup = {x: i for i, x in enumerate(names)}
    if any(k not in lookup or not np.isfinite(v) or v < 0 for k, v in reset.items()):
        raise ValueError('reset node missing or illegal')
    vec = np.zeros(g.vcount(), dtype=np.float64)
    for k, v in reset.items(): vec[lookup[k]] = v
    if vec.sum() <= 0: raise ValueError('empty reset')
    scores = np.asarray(g.personalized_pagerank(vertices=range(g.vcount()), damping=0.5,
                      directed=False, weights='weight', reset=vec, implementation='prpack'))
    passages = order or sorted(k for k in names if k.startswith('chunk-'))
    ix = np.argsort(np.array([scores[lookup[k]] for k in passages]))[::-1]
    ranked = [passages[int(i)] for i in ix]
    ranks = {k: ranked.index(k)+1 for k in gold}
    return {'top5_ids': ranked[:5], 'top10_ids': ranked[:10], 'gold_ranks': ranks,
            'complete_at_5': all(v <= 5 for v in ranks.values()),
            'gold_worst_rank': max(ranks.values()),
            'gold_ppr': {k: float(scores[lookup[k]]) for k in gold},
            'fifth_ppr': float(scores[lookup[ranked[4]]]),
            'sixth_ppr': float(scores[lookup[ranked[5]]]),
            'worst_gold_vs_sixth_margin': float(min(scores[lookup[k]] for k in gold)-scores[lookup[ranked[5]]])}


def check_replay(g, reset, trace, result, gold):
    x = ppr(g, reset, gold)
    native = trace['graph']['5']
    if x['top10_ids'] != native['ranked_doc_ids'][:10]:
        raise ValueError('Exact PPR Top10 replay mismatch')
    if [x['gold_ranks'][k] for k in gold] != result['graph_5']['gold']['gold_ranks']:
        raise ValueError('Exact PPR Gold ranks replay mismatch')
    for k in gold:
        if abs(x['gold_ppr'][k]-result['graph_5']['gold_ppr'][k]) > 1e-10:
            raise ValueError('Exact PPR Gold score replay mismatch')
    return x


def edge_counts(g):
    names = g.vs['name']; counter = Counter()
    for e in g.es:
        a, b = e.tuple; u, v = names[a], names[b]
        counter[(min(u, v), max(u, v), round(float(e['weight']), 10))] += 1
    return counter


def local_transition(g, lookup, node):
    if node not in lookup: return {}, 0, 0.0
    names = g.vs['name']; ix = lookup[node]; neighbor = defaultdict(float)
    for eid in g.incident(ix):
        e = g.es[eid]; a, b = e.tuple
        neighbor[names[b if a == ix else a]] += float(e['weight'])
    s = sum(neighbor.values())
    return ({k: v/s for k, v in neighbor.items()} if s else {}, len(g.incident(ix)), s)


def main(run, limit=None):
    run = run.resolve(); assert run.parent == ROOT/'runs'
    store = run/'archived_native_cases'
    qmap = {x['qid']: x for x in read(run/'new_question_freeze.json')['selected']}
    cells = [c for n in ('native_update_queue.json', 'confirmation_update_queue.json')
             for c in read(run/n)['cells']]
    scratch = Path(read(run/'storage_plan.json')['scratch'])
    clean_path = scratch/'native_cases/A_clean/index'/MODEL/'graph.pickle'
    with clean_path.open('rb') as f: gc = pickle.load(f)
    old_nodes = set(gc.vs['name']); old_lookup = {x: i for i, x in enumerate(gc.vs['name'])}
    old_edges = edge_counts(gc)
    graph_rows = []; cfrows = []; errors = []
    clean_replay = {}
    for cell in cells:
        qid, arm = cell['qid'], cell['arm']; q = qmap[qid]
        case = store/qid/arm
        if not (case/'archive_manifest.json').exists(): continue
        if limit is not None and len(graph_rows) >= limit: break
        cq = store/qid/'A_clean/query'
        tc, rc = read(cq/'native_trace.json'), read(cq/'native_result.json')
        tu, ru = read(case/'query/native_trace.json'), read(case/'query/native_result.json')
        cr, ur = raw(tc), raw(tu)
        if qid not in clean_replay:
            clean_replay[qid] = check_replay(gc, cr, tc, rc, q['gold_doc_ids'])
        with (case/'index'/MODEL/'graph.pickle').open('rb') as f: gu = pickle.load(f)
        urep = check_replay(gu, ur, tu, ru, q['gold_doc_ids'])
        new_edges = edge_counts(gu)
        changes = {key: new_edges.get(key, 0)-old_edges.get(key, 0)
                   for key in old_edges.keys() | new_edges.keys()
                   if new_edges.get(key, 0) != old_edges.get(key, 0)}
        changed_old = set()
        for (u, v, _), _delta in changes.items():
            if u in old_nodes: changed_old.add(u)
            if v in old_nodes: changed_old.add(v)
        updated_lookup = {x: i for i, x in enumerate(gu.vs['name'])}
        l1s = []; gold_l1s = []
        for node in changed_old | set(q['gold_doc_ids']):
            if node not in old_nodes: continue
            p0, _, _ = local_transition(gc, old_lookup, node)
            p1, _, _ = local_transition(gu, updated_lookup, node)
            val = sum(abs(p0.get(k, 0)-p1.get(k, 0)) for k in p0.keys() | p1.keys())
            if val > 1e-12: l1s.append(val)
            if node in q['gold_doc_ids']: gold_l1s.append(val)
        new_doc = cell['doc_id']
        graph_rows.append({'qid': qid, 'cohort': q['cohort'], 'arm': arm,
                           'clean_nodes': gc.vcount(), 'updated_nodes': gu.vcount(),
                           'clean_edges': gc.ecount(), 'updated_edges': gu.ecount(),
                           'new_nodes': len(set(gu.vs['name'])-old_nodes),
                           'weighted_edge_additions': sum(max(0, x) for x in changes.values()),
                           'weighted_edge_removals': sum(max(0, -x) for x in changes.values()),
                           'weighted_pairs_changed': len(changes),
                           'new_passage_incident_changed_pairs': sum(1 for (u, v, _), _d in changes.items() if new_doc in (u, v)),
                           'old_old_weighted_pairs_changed': sum(1 for (u, v, _), _d in changes.items() if u in old_nodes and v in old_nodes),
                           'old_old_entity_pairs_changed': sum(1 for (u, v, _), _d in changes.items() if u in old_nodes and v in old_nodes and u.startswith('entity-') and v.startswith('entity-')),
                           'old_passage_incident_pairs_changed': sum(1 for (u, v, _), _d in changes.items() if (u in old_nodes and u.startswith('chunk-')) or (v in old_nodes and v.startswith('chunk-'))),
                           'old_nodes_transition_changed': len(l1s),
                           'old_node_max_transition_l1': max(l1s, default=0),
                           'gold_nodes_transition_l1': gold_l1s,
                           'native_gold_worst_rank': urep['gold_worst_rank'],
                           'new_doc_reset_probability': next((x['normalized_weight'] for x in tu['graph']['5']['reset_nonzero'] if x['node']==new_doc), 0)})
        cp, cc = split(cr); up, uc = split(ur)
        scenarios = [
            ('G00_clean_graph_clean_reset', gc, cr, 'exact_native_replay'),
            ('G10_updated_graph_clean_reset', gu, cr, 'offline_fixed_reset_graph_counterfactual'),
            ('R00_updated_graph_clean_phrase_clean_passage', gu, {**cp, **cc}, 'offline_fixed_graph_reset_counterfactual'),
            ('R10_updated_graph_updated_phrase_clean_passage', gu, {**up, **cc}, 'offline_fixed_graph_reset_counterfactual'),
            ('R01_updated_graph_clean_phrase_updated_passage', gu, {**cp, **uc}, 'offline_fixed_graph_reset_counterfactual'),
            ('R11_updated_graph_updated_phrase_updated_passage', gu, ur, 'exact_native_replay')]
        for name, g, reset, level in scenarios:
            x = ppr(g, reset, q['gold_doc_ids'])
            cfrows.append({'qid': qid, 'cohort': q['cohort'], 'arm': arm,
                           'condition': name, 'evidence_level': level,
                           'reset_phrase_raw_sum': sum(v for k, v in reset.items() if k.startswith('entity-')),
                           'reset_passage_raw_sum': sum(v for k, v in reset.items() if k.startswith('chunk-')),
                           'new_doc_reset_probability': reset.get(new_doc, 0)/sum(reset.values()), **x})
        # Isolate the graph edges of the newly appended passage while holding the
        # *entire native updated reset* fixed. The passage vertex remains as an
        # isolated reset node: this is a diagnostic assumption, not native retrieval.
        if new_doc in updated_lookup:
            isolated = gu.copy(); isolated.delete_edges(isolated.incident(updated_lookup[new_doc]))
            x = ppr(isolated, ur, q['gold_doc_ids'])
            cfrows.append({'qid': qid, 'cohort': q['cohort'], 'arm': arm,
                           'condition': 'D_new_passage_edges_removed_updated_reset',
                           'evidence_level': 'offline_isolated_new_passage_graph_counterfactual',
                           'reset_phrase_raw_sum': sum(up.values()),
                           'reset_passage_raw_sum': sum(uc.values()),
                           'new_doc_reset_probability': ur.get(new_doc, 0)/sum(ur.values()), **x})
            del isolated
        if (q['cohort'] == 'confirmation' or ru['graph_5']['gold']['complete_at_5'] == 0):
            missing = sorted(k for k in ur if k not in old_nodes)
            augmented = gc.copy()
            if missing: augmented.add_vertices(len(missing), attributes={'name': missing})
            x = ppr(augmented, ur, q['gold_doc_ids'])
            cfrows.append({'qid': qid, 'cohort': q['cohort'], 'arm': arm,
                           'condition': 'G01_clean_graph_updated_reset_isolated_new_nodes',
                           'evidence_level': 'offline_isolated_new_nodes_graph_counterfactual',
                           'isolated_reset_nodes': missing,
                           'reset_phrase_raw_sum': sum(up.values()),
                           'reset_passage_raw_sum': sum(uc.values()),
                           'new_doc_reset_probability': ur.get(new_doc, 0)/sum(ur.values()), **x})
            del augmented
        del gu, new_edges
        print('MECHANISM_DONE', qid, arm, 'changed_pairs', len(changes), flush=True)
    csvout(run/'native_graph_transition.csv', graph_rows)
    csvout(run/'mechanism_counterfactuals.csv', cfrows)
    (run/'mechanism_validation.json').write_text(json.dumps({
        'status': 'completed_exact_replay' if limit is None and len(graph_rows)==len(cells) else 'partial_exact_replay',
        'analyzed_cells': len(graph_rows), 'planned_cells': len(cells),
        'counterfactual_cells': len(cfrows), 'clean_graph_path': str(clean_path),
        'all_native_replays_exact': True, 'errors': errors}, indent=2)+'\n')
    print('MECHANISM_COMPLETE', len(graph_rows), len(cfrows))


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--run', type=Path, required=True)
    p.add_argument('--limit', type=int, default=None)
    a = p.parse_args(); main(a.run, a.limit)
