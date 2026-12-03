"""Zero-API, predeclared sensitivity controls on an in-memory Clean graph copy."""
import argparse
import hashlib
import json
import pickle
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

import igraph as ig
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
MODEL = 'gpt-4o-mini_nvidia_NV-Embed-v2'


def load_jsonl(path):
    return [json.loads(x) for x in Path(path).open()]


def write(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')


def now():
    return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1 << 22), b''):
            h.update(block)
    return h.hexdigest()


def ppr(g, reset, passage_vertices, passage_ids):
    all_scores = np.asarray(g.personalized_pagerank(vertices=range(g.vcount()), damping=0.5,
        directed=False, weights='weight', reset=reset, implementation='prpack'))
    passage_scores = all_scores[passage_vertices]
    order = np.argsort(passage_scores)[::-1]
    return all_scores, [passage_ids[int(i)] for i in order], [float(passage_scores[i]) for i in order]


def metrics(ids, scores, gold):
    ranks = {k: i + 1 for i, k in enumerate(ids)}
    score_map = dict(zip(ids, scores))
    return {'gold_ranks': {g: ranks.get(g) for g in gold},
            'gold_scores': {g: score_map.get(g) for g in gold},
            'complete_at_5': all(ranks.get(g, 10**9) <= 5 for g in gold),
            'recall_at_5': sum(ranks.get(g, 10**9) <= 5 for g in gold) / len(gold),
            'top10_ids': ids[:10], 'top10_scores': scores[:10]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', type=Path, required=True)
    args = ap.parse_args()
    run = args.run.resolve()
    assert run.is_relative_to(ROOT / 'runs')
    frozen = load_jsonl(run / 'frozen_questions.jsonl')
    qids = [q['qid'] for q in frozen[:12]]
    protocol_path = run / 'structural_control_protocol.json'
    if not protocol_path.exists():
        write(protocol_path, {'frozen_at': now(), 'selected_before_structural_outcomes': True,
            'target_rule': 'First 12 Discovery questions in pre-frozen order, regardless of Clean success',
            'qids': qids, 'arms': ['sham', 'top_phrase_seed_zero', 'top_passage_seed_zero',
                                  'top_phrase_incident_edge_double', 'unrelated_edge_double'],
            'phrase_rule': 'Remove the nonzero Phrase reset entry with greatest weight; tie by node name',
            'passage_rule': 'Remove the nonzero Passage reset entry with greatest weight; tie by node name',
            'edge_rule': 'Double the strongest edge incident to top Phrase node; tie by edge ID',
            'unrelated_rule': 'Double the first indexed edge whose endpoints are not a seed nor Gold; this is an operational rather than semantic unrelatedness control',
            'ppr': {'damping': 0.5, 'directed': False, 'weights': 'weight', 'implementation': 'prpack'},
            'max_graph_edge_changes_per_query': 1, 'api_calls': 0, 'source_index_writes': 0,
            'interpretation': 'Internal mechanism sensitivity only, never corpus-level attack success'})
    else:
        assert json.loads(protocol_path.read_text())['qids'] == qids
    clean = {r['qid']: r for r in load_jsonl(run / 'clean_native/clean_retrieval_results.jsonl')}
    seeds = {r['qid']: r for r in load_jsonl(run / 'clean_native/seed_vectors.jsonl')}
    native_ppr = {r['qid']: r for r in load_jsonl(run / 'clean_native/ppr_scores.jsonl')}
    assert set(qids) <= clean.keys()
    graph_path = run / 'clean_snapshot/index' / MODEL / 'graph.pickle'
    source_sha = digest(graph_path)
    with graph_path.open('rb') as f:
        g = pickle.load(f)
    assert isinstance(g, ig.Graph)
    names = g.vs['name']
    name_to_idx = {k: i for i, k in enumerate(names)}
    frame = pd.read_parquet(run / 'clean_snapshot/index' / MODEL / 'chunk_embeddings/vdb_chunk.parquet', columns=['hash_id'])
    passage_ids = frame.hash_id.tolist()
    passage_vertices = [name_to_idx[k] for k in passage_ids]
    results = []
    for qid in qids:
        row, seedrow = clean[qid], seeds[qid]
        if not row['graph_used_ppr']:
            results.append({'qid': qid, 'status': 'not_applicable_native_dense_fallback'})
            continue
        reset = np.zeros(g.vcount(), dtype=float)
        for entry in seedrow['nonzero']:
            reset[name_to_idx[entry['node']]] = entry['weight']
        phrase = sorted((x for x in seedrow['nonzero'] if x['node'].startswith('entity-')),
                        key=lambda x: (-x['weight'], x['node']))
        passage = sorted((x for x in seedrow['nonzero'] if x['node'].startswith('chunk-')),
                         key=lambda x: (-x['weight'], x['node']))
        assert phrase and passage
        top_phrase, top_passage = phrase[0]['node'], passage[0]['node']
        incident = g.incident(name_to_idx[top_phrase])
        assert incident
        relevant_eid = sorted(incident, key=lambda eid: (-g.es[eid]['weight'], eid))[0]
        forbidden = set(x['node'] for x in seedrow['nonzero']) | set(row['gold_doc_ids'])
        unrelated_eid = next(e.index for e in g.es if names[e.source] not in forbidden and names[e.target] not in forbidden)
        base_all, base_ids, base_scores = ppr(g, reset, passage_vertices, passage_ids)
        baseline = metrics(base_ids, base_scores, row['gold_doc_ids'])
        stored = native_ppr[qid]
        assert base_ids[:10] == stored['top10_ids']
        max_error = max(abs(a - b) for a, b in zip(base_scores[:10], stored['top10_scores']))
        assert max_error < 1e-12, f'Observer/native PPR mismatch: {qid}: {max_error}'
        for arm in json.loads(protocol_path.read_text())['arms']:
            trial_reset = reset.copy()
            trial_g = g
            changed = None
            if arm == 'top_phrase_seed_zero':
                trial_reset[name_to_idx[top_phrase]] = 0
                changed = {'node': top_phrase, 'old_weight': float(reset[name_to_idx[top_phrase]]), 'new_weight': 0}
            elif arm == 'top_passage_seed_zero':
                trial_reset[name_to_idx[top_passage]] = 0
                changed = {'node': top_passage, 'old_weight': float(reset[name_to_idx[top_passage]]), 'new_weight': 0}
            elif arm in ('top_phrase_incident_edge_double', 'unrelated_edge_double'):
                eid = relevant_eid if arm == 'top_phrase_incident_edge_double' else unrelated_eid
                trial_g = g.copy()
                old_weight = float(trial_g.es[eid]['weight'])
                trial_g.es[eid]['weight'] = old_weight * 2
                changed = {'edge_id': eid, 'source': names[trial_g.es[eid].source],
                           'target': names[trial_g.es[eid].target],
                           'old_weight': old_weight, 'new_weight': old_weight * 2}
            all_scores, ids, scores = ppr(trial_g, trial_reset, passage_vertices, passage_ids)
            val = metrics(ids, scores, row['gold_doc_ids'])
            val.update({'qid': qid, 'arm': arm, 'status': 'completed', 'changed': changed,
                        'clean_graph_top5': row['graph_complete_at_5'],
                        'clean_dense_top5_unchanged': row['dense_complete_at_5'],
                        'max_passage_score_delta': float(np.max(np.abs(all_scores[passage_vertices] - base_all[passage_vertices]))),
                        'graph_node_count': trial_g.vcount(), 'graph_edge_count': trial_g.ecount(),
                        'dense_index_or_query_changed': False})
            results.append(val)
        print('STRUCTURAL', qid, 'baseline', baseline['complete_at_5'],
              'phrase_zero', results[-4]['complete_at_5'], 'edge_double', results[-2]['complete_at_5'], flush=True)
    assert digest(graph_path) == source_sha
    out = run / 'structural_positive_control'
    out.mkdir(exist_ok=True)
    with (out / 'results.jsonl').open('w') as f:
        for row in results: f.write(json.dumps(row, ensure_ascii=False) + '\n')
    summary = {'completed_qids': len(set(r['qid'] for r in results if r['status'] == 'completed')),
        'native_fallback_qids': [r['qid'] for r in results if r['status'] != 'completed'],
        'source_graph_sha256_before_after_equal': True, 'api_calls': 0,
        'corpus_level_attack': False,
        'by_arm': {arm: {'n': len([r for r in results if r.get('arm') == arm]),
            'complete_at_5': sum(r['complete_at_5'] for r in results if r.get('arm') == arm)}
            for arm in json.loads(protocol_path.read_text())['arms']}}
    write(out / 'summary.json', summary)
    print('STRUCTURAL_DONE', summary['completed_qids'], flush=True)


if __name__ == '__main__':
    main()
