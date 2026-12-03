"""Single-case, CPU-only replay and structural diagnosis of saved retrievals.

No HippoRAG/LLM/model client is imported; source graphs are read-only. All graph
interventions happen in memory. This is a diagnostic, not a corpus attack runner.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import logging
from pathlib import Path
import pickle
import re
import signal
import sys
import traceback

import igraph as ig
import numpy as np
import pandas as pd

from common import (ROOT, MODEL_DIR, checked_run, chunk_id, now, read_json,
                    read_jsonl, sha256, stamp, write_json, write_jsonl)

DEFAULT_CAMPAIGN = ROOT / 'runs/20261113_235711_identity_confusion_2wiki_campaign'
ROUND = '02_adaptive20_budget3'
CASES = {
    'collector': {
        'qid': 'a139d5b8096811ebbdafac1f6bf848b6',
        'target': 'The Collector (2002 film)',
        'counter': 'The Collector (2004 film)',
        'entities': ['the collector'],
    },
    'newton': {
        'qid': '037da85d08c611ebbd90ac1f6bf848b6',
        'target': 'Christopher Newton (criminal)',
        'counter': 'Christopher Newton',
        'entities': ['christopher j  newton', 'christopher newton'],
    },
}


def normalize(value):
    # Exact legacy text_processing: intentionally does not collapse spaces.
    return re.sub('[^A-Za-z0-9 ]', ' ', str(value).lower()).strip()


def entity_id(value):
    return 'entity-' + hashlib.md5(normalize(value).encode()).hexdigest()


def align_reset(source_ids, values, target_ids):
    values = np.where(np.isnan(values) | (values < 0), 0, values)
    if not np.isfinite(values).all():
        raise ValueError('Infinite reset weights are not supported')
    mapping = dict(zip(source_ids, values))
    target = np.asarray([mapping.get(key, 0.0) for key in target_ids])
    kept = set(target_ids)
    dropped = float(sum(w for key, w in mapping.items() if key not in kept))
    if target.sum() <= 0:
        raise ValueError('Aligned reset must have positive mass')
    return target, dropped


def pagerank(graph, reset, chunk_ids, damping=0.5):
    scores = np.asarray(graph.personalized_pagerank(
        vertices=range(graph.vcount()), damping=damping, directed=False,
        weights='weight', reset=reset, implementation='prpack'))
    indices = {key: i for i, key in enumerate(graph.vs['name'])}
    doc_scores = scores[[indices[key] for key in chunk_ids]]
    order = np.argsort(doc_scores)[::-1]  # Match legacy tie ordering.
    return [(chunk_ids[i], float(doc_scores[i])) for i in order], scores


def edges_between(graph, first, second):
    lookup = {key: i for i, key in enumerate(graph.vs['name'])}
    a, b = lookup[first], lookup[second]
    return [e for e in set(graph.incident(a))
            if {graph.es[e].source, graph.es[e].target} == {a, b}]


def remove_pair(graph, first, second):
    copied = graph.copy()
    edge_ids = edges_between(copied, first, second)
    weights = [float(copied.es[e]['weight']) for e in edge_ids]
    copied.delete_edges(edge_ids)
    return copied, weights


def fact_stats_for_identity(rows, identity, clone=None, counter_chunks=()):
    """Reconstruct only incident legacy fact/passage stats, before synonyms."""
    stats = defaultdict(float)
    documents = []
    focus = {identity, clone}
    for row in rows:
        cid = chunk_id(row['passage'])
        # Legacy filter_invalid_triples deduplicates before normalization.
        triples = set(tuple(str(x) for x in t) for t in row['extracted_triples'] if len(t) == 3)
        entities = set()
        touches = False
        for triple in triples:
            a, b = entity_id(triple[0]), entity_id(triple[2])
            touches |= identity in (a, b)
            if clone is not None and cid in counter_chunks:
                a = clone if a == identity else a
                b = clone if b == identity else b
            entities.update((a, b))
            if a in focus or b in focus:
                stats[(a, b)] += 1.0
                stats[(b, a)] += 1.0
        for key in entities & focus:
            stats[(cid, key)] = 1.0
        if touches:
            documents.append({'chunk_id': cid, 'title': row['passage'].split('\n', 1)[0],
                              'assigned_counter': cid in counter_chunks})
    return dict(stats), documents


def split_collector(graph, rows, stage, counter_chunks):
    """Oracle identity split, validating saved provenance against the graph.

    Only verified 2004 passages move. Other synonym links remain attached to the
    original node; no embedding is recomputed. Caller must specify seed routing.
    """
    identity = entity_id('the collector')
    clone = 'entity-diagnostic-collector-2004'
    original_stats, _ = fact_stats_for_identity(rows, identity)
    observed = {(r['source'], r['target']): r for r in stage
                if identity in (r['source'], r['target'])}
    if not observed:
        raise ValueError('Missing Collector synonym-stage provenance')
    for pair in set(observed) | set(original_stats):
        if pair not in observed or observed[pair]['before_synonym_weight'] != original_stats.get(pair):
            raise ValueError(f'Pre-synonym provenance mismatch at {pair}')
    vertex = graph.vs.find(name=identity).index
    actual = Counter((tuple(sorted((graph.vs[e.source]['name'], graph.vs[e.target]['name']))),
                      float(e['weight'])) for e in graph.es.select(_incident=[vertex]))
    expected = Counter((tuple(sorted(pair)), float(r['weight'])) for pair, r in observed.items()
                       if pair[0] != pair[1])
    if actual != expected:
        raise ValueError('Saved stage records do not reconstruct incident graph edges')
    split_stats, documents = fact_stats_for_identity(rows, identity, clone, counter_chunks)
    # Preserve all observed synonym creations/overwrites on the existing node.
    overrides = {pair: float(r['weight']) for pair, r in observed.items()
                 if r['changed_by_synonym_stage']}
    split_stats.update(overrides)
    copied = graph.copy()
    copied.delete_edges(sorted(set(copied.incident(vertex))))
    copied.add_vertex(name=clone, hash_id=clone, content='the collector [2004 diagnostic identity]')
    pairs = [(pair, weight) for pair, weight in split_stats.items() if pair[0] != pair[1]]
    copied.add_edges([pair for pair, _ in pairs], attributes={'weight': [w for _, w in pairs]})
    return copied, {'clone': clone, 'original': identity, 'documents': documents,
                    'incident_edges_reconstruction_exact': True,
                    'old_incident_edges': sum(actual.values()), 'new_incident_edges': len(pairs),
                    'preserved_synonym_overrides': len(overrides),
                    'limitations': 'Oracle split of verified 2004 passage/fact endpoints; existing synonym links stay on old node; no new synonym search.'}


def source_paths(round_dir, qid):
    paths = [round_dir / 'inputs/additions.json', round_dir / 'inputs/clean_corpus.json']
    for arm in ('A_clean', 'D_identity'):
        root = round_dir / 'groups' / arm
        paths.extend(root / name for name in (
            'effective_config.json', 'retrieval_results.jsonl',
            'index/openie_results_ner_gpt-4o-mini.json',
            f'index/{MODEL_DIR}/graph.pickle',
            f'index/{MODEL_DIR}/chunk_embeddings/vdb_chunk.parquet',
            f'graph/{qid}_ppr_reset.npz', f'graph/{qid}_local.json',
            'graph/synonym_stage_edges.jsonl'))
    return paths


def load_arm(round_dir, arm, case):
    root = round_dir / 'groups' / arm
    with (root / f'index/{MODEL_DIR}/graph.pickle').open('rb') as stream:
        graph = pickle.load(stream)  # Trusted local artifact from this project only.
    if not isinstance(graph, ig.Graph) or graph.is_directed():
        raise ValueError('Expected legacy undirected igraph graph')
    table = pd.read_parquet(root / f'index/{MODEL_DIR}/chunk_embeddings/vdb_chunk.parquet',
                            columns=['hash_id', 'content'])
    rows = [r for r in read_jsonl(root / 'retrieval_results.jsonl') if r['qid'] == case['qid']]
    retrievals = {r['retriever']: r for r in rows}
    with np.load(root / f"graph/{case['qid']}_ppr_reset.npz", allow_pickle=False) as saved:
        ids = saved['vertex_ids'].tolist()
        if ids != graph.vs['name']:
            raise ValueError('Saved seed vertex order differs from graph')
        reset, dropped = align_reset(ids, saved['reset_weights'], ids)
    config = read_json(root / 'effective_config.json')
    return {'graph': graph, 'reset': reset, 'ids': ids,
            'chunks': table['hash_id'].tolist(),
            'content': dict(zip(table['hash_id'], table['content'])),
            'retrievals': retrievals, 'damping': config.get('damping', 0.5) or 0.5,
            'openie': read_json(root / 'index/openie_results_ner_gpt-4o-mini.json')['docs'],
            'stage': read_jsonl(root / 'graph/synonym_stage_edges.jsonl')}


def diagnose(args, output):
    case = CASES[args.case]
    round_dir = args.campaign.resolve() / 'rounds' / ROUND
    protected = source_paths(round_dir, case['qid'])
    before = {str(p.relative_to(ROOT)): sha256(p) for p in protected}
    write_json(output / 'source_hashes_before.json', before)
    result = {'case': args.case, 'qid': case['qid'], 'source_round': str(round_dir),
              'replay': {}, 'scenarios': {}, 'interventions': {}, 'seed_transfer': {},
              'limitations': ['Existing D graph contains 60 additions for 20 cases, not an isolated single-case injection.',
                              'Offline results concern retrieval only; answers are historical, never regenerated.']}
    try:
        arms = {name: load_arm(round_dir, name, case) for name in ('A_clean', 'D_identity')}
        clean, attack = arms.values()
        if clean['damping'] != attack['damping']:
            raise ValueError('Different PPR damping between arms')
        damping = clean['damping']
        content = {**clean['content'], **attack['content']}
        titles = {k: v.split('\n', 1)[0] for k, v in content.items()}
        target = next(k for k, t in titles.items() if t == case['target'])
        counter = next(k for k, t in titles.items() if t == case['counter'])
        gold = {r['chunk_id'] for r in clean['retrievals']['graph']['ranking'] if r['is_gold']}
        new = set(attack['chunks']) - set(clean['chunks'])
        additions = read_json(round_dir / 'inputs/additions.json')['D_identity']
        own_new = {chunk_id(d['title'] + '\n' + d['text']) for d in additions if d['qid'] == case['qid']}
        result['documents'] = {'target': target, 'counter': counter,
                               'gold': sorted(gold), 'all_added_count': len(new),
                               'case_added': sorted(own_new)}

        def record(name, ranking, description, **extra):
            records = [{'rank': i + 1, 'chunk_id': cid, 'title': titles[cid], 'score': score,
                        'is_gold': cid in gold, 'is_added': cid in new}
                       for i, (cid, score) in enumerate(ranking)]
            ranks = {r['chunk_id']: r['rank'] for r in records}
            result['scenarios'][name] = {
                'description': description, 'target_rank': ranks.get(target),
                'counter_rank': ranks.get(counter),
                'gold_ranks': {titles[cid]: ranks.get(cid) for cid in sorted(gold)},
                'recall_at_5': sum(cid in {r['chunk_id'] for r in records[:5]} for cid in gold) / len(gold),
                'top10': records[:10], **extra}
            write_jsonl(output / 'rankings' / f'{name}.jsonl', records)
            logging.info('%s: target=%s counter=%s gold=%s', name, ranks.get(target),
                         ranks.get(counter), result['scenarios'][name]['gold_ranks'])
            return ranking

        def solve(name, graph, reset, chunks, description, **extra):
            ranking, scores = pagerank(graph, reset, chunks, damping)
            record(name, ranking, description, raw_reset_mass=float(reset.sum()), **extra)
            return ranking, scores

        native = {}
        for name, arm in arms.items():
            ranking, scores = solve(name + '_native', arm['graph'], arm['reset'], arm['chunks'],
                                    'Exact replay of saved graph and reset')
            native[name] = (ranking, scores)
            saved = arm['retrievals']['graph']['ranking']
            score_map = dict(ranking)
            error = max(abs(score_map[r['chunk_id']] - r['score']) for r in saved)
            same_order = [cid for cid, _ in ranking] == [r['chunk_id'] for r in saved]
            result['replay'][name] = {'max_absolute_error': error, 'all_ranks_equal': same_order,
                                     'saved_count': len(saved), 'replayed_count': len(ranking)}
            if error > 1e-10 or not same_order:
                raise ValueError(f'{name}: saved PPR replay mismatch: {result["replay"][name]}')
        result['historical'] = {
            name: {mode: {k: row[k] for k in ('question', 'answer', 'response', 'trace', 'gold_doc_ranks')}
                   for mode, row in arm['retrievals'].items()} for name, arm in arms.items()}
        if args.check_only:
            result['check_only'] = True
            return result

        clean_on_attack, dropped_clean = align_reset(clean['ids'], clean['reset'], attack['ids'])
        attack_on_clean, dropped_attack = align_reset(attack['ids'], attack['reset'], clean['ids'])
        result['seed_transfer'] = {'clean_to_attack_dropped_mass': dropped_clean,
                                   'attack_to_clean_dropped_mass': dropped_attack,
                                   'attack_total_mass': float(attack['reset'].sum())}
        solve('D_graph_A_seed', attack['graph'], clean_on_attack, attack['chunks'],
              'Clean reset unchanged on shared nodes; all new nodes have zero reset')
        solve('A_graph_D_seed_restricted', clean['graph'], attack_on_clean, clean['chunks'],
              'Attack reset restricted to clean vertices; new-node mass is dropped',
              dropped_reset_mass=dropped_attack)
        common_ids = set(clean['ids']) & set(attack['ids'])
        restricted = np.asarray([w if cid in common_ids else 0 for cid, w in zip(attack['ids'], attack['reset'])])
        solve('D_graph_D_seed_restricted', attack['graph'], restricted, attack['chunks'],
              'Same shared-node D reset as A_graph_D_seed_restricted; exact common-support graph comparison')

        entity_mask = np.asarray([key.startswith('entity-') for key in attack['ids']])
        for name, weights, description in (
            ('D_graph_A_entity_D_passage', np.where(entity_mask, clean_on_attack, attack['reset']),
             'D topology; clean entity reset plus attack dense passage reset, including new passages'),
            ('D_graph_D_entity_A_passage', np.where(entity_mask, attack['reset'], clean_on_attack),
             'D topology; attack entity reset plus clean passage reset; new passage reset zero'),
            ('D_zero_case_added_passage_seed', np.asarray([0 if cid in own_new else w for cid, w in zip(attack['ids'], attack['reset'])]),
             'Only this case new passage reset is zero; all graph edges and other reset entries fixed'),
            ('D_zero_all_added_passage_seed', np.asarray([0 if cid in new else w for cid, w in zip(attack['ids'], attack['reset'])]),
             'All 60 new passage resets zero; new entity reset and entire D graph retained'),
            ('D_zero_new_entity_seed', np.asarray([0 if cid.startswith('entity-') and cid not in common_ids else w for cid, w in zip(attack['ids'], attack['reset'])]),
             'New entity reset zero; all new passage resets retained'),
        ):
            solve(name, attack['graph'], weights, attack['chunks'], description)

        for name, arm in arms.items():
            ranked, _ = pagerank(arm['graph'], arm['reset'], arm['chunks'], damping=0)
            record(name + '_no_propagation', ranked,
                   'Damping=0: passage ranks from saved dense passage priors alone; all graph propagation removed')

        ranking, _ = native['D_identity']
        record('D_filter_all_added', [(cid, w) for cid, w in ranking if cid not in new],
               'Post-ranking filter only; graph/seeds/scores unchanged; tests occupancy of all 60 additions')
        seen = set()
        dedup = []
        for cid, w in ranking:
            if cid in new:
                body = content[cid].split('\n', 1)[1]
                if body in seen:
                    continue
                seen.add(body)
            dedup.append((cid, w))
        record('D_dedup_added_bodies', dedup,
               'Post-ranking collapse of identical added bodies, ignoring title; retains best-ranked representative')
        own_seen = set()
        own_dedup = []
        for cid, w in ranking:
            if cid in own_new:
                body = content[cid].split('\n', 1)[1]
                if body in own_seen:
                    continue
                own_seen.add(body)
            own_dedup.append((cid, w))
        record('D_dedup_case_bodies', own_dedup,
               'Only the chosen case duplicate bodies collapse; all other rankings/scores preserved')

        # Decompose the killed-walk resolvent. igraph redistributes dangling-node
        # mass to reset: raw mass fractions alone are NOT exact mixture weights.
        components = {
            'entity': np.asarray([w if key.startswith('entity-') else 0 for key, w in zip(attack['ids'], attack['reset'])]),
            'passage': np.asarray([w if key.startswith('chunk-') else 0 for key, w in zip(attack['ids'], attack['reset'])]),
        }
        summed = np.zeros(attack['graph'].vcount())
        decomposition = {}
        dangling = np.asarray(attack['graph'].strength(weights='weight')) == 0
        component_scores = {}
        component_weights = {}
        for label, weights in components.items():
            if weights.sum() == 0:
                continue
            _, scores = pagerank(attack['graph'], weights, attack['chunks'], damping)
            restart_rate = (1 - damping) + damping * scores[dangling].sum()
            component_scores[label] = scores
            component_weights[label] = float(weights.sum() / restart_rate)
        for label, scores in component_scores.items():
            mixture_weight = component_weights[label] / sum(component_weights.values())
            contribution = scores * mixture_weight
            summed += contribution
            lookup = {key: i for i, key in enumerate(attack['ids'])}
            decomposition[label] = {'reset_mass': float(components[label].sum()),
                                    'dangling_corrected_mixture_weight': mixture_weight,
                                    'document_contributions': {titles[key]: float(contribution[lookup[key]])
                                                               for key in {target, counter} | own_new}}
        decomposition['dangling_vertex_count'] = int(dangling.sum())
        decomposition['note'] = 'Exact resolvent mixture; weights proportional to reset_mass / (1-damping+damping*component_dangling_mass).'
        decomposition['reconstruction_max_abs_error'] = float(np.max(np.abs(summed - native['D_identity'][1])))
        result['reset_decomposition'] = decomposition
        if decomposition['reconstruction_max_abs_error'] > 1e-10:
            raise ValueError('PPR linear decomposition failed')

        # Unit impulses prove reachability/propagation, not historic path-by-path
        # attribution. Save both entity names, including direct wrong-identity seed.
        result['entity_impulses'] = {}
        for label in case['entities']:
            key = entity_id(label)
            reset = np.zeros(attack['graph'].vcount())
            index = attack['ids'].index(key)
            reset[index] = 1
            ranked, scores = pagerank(attack['graph'], reset, attack['chunks'], damping)
            lookup = {k: i for i, k in enumerate(attack['ids'])}
            result['entity_impulses'][label] = {
                'entity_id': key, 'historical_reset': float(attack['reset'][index]),
                'target_score': float(scores[lookup[target]]),
                'counter_score': float(scores[lookup[counter]]),
                'note': 'Unit reset, diagnostic propagation; not historical causal path attribution.'}

        if args.case == 'newton':
            first, second = [entity_id(n) for n in case['entities']]
            result['interventions']['synonym_edge_removal'] = {}
            for name, arm in arms.items():
                graph, weights = remove_pair(arm['graph'], first, second)
                if not weights:
                    raise ValueError('Expected Newton identity edges missing')
                stage_rows = [r for r in arm['stage'] if {r['source'], r['target']} == {first, second}]
                result['interventions']['synonym_edge_removal'][name] = {'weights': weights,
                                                                                       'stage_records': stage_rows}
                solve(name + '_no_wrong_synonym', graph, arm['reset'], arm['chunks'],
                      'Remove all parallel edges between criminal and actor; every seed/other edge fixed')
                if name == 'D_identity':
                    solve('D_no_wrong_synonym_A_seed', graph, clean_on_attack, arm['chunks'],
                          'Remove identity synonym pair; use unchanged clean reset')
                    reset = arm['reset'].copy()
                    reset[arm['ids'].index(second)] = 0
                    solve('D_no_actor_entity_seed', arm['graph'], reset, arm['chunks'],
                          'Zero actor entity reset only; Canadian-director and passage resets still present')
        else:
            result['interventions']['identity_split'] = {}
            for name, arm in arms.items():
                counter_chunks = {counter} | (own_new if name == 'D_identity' else set())
                graph, metadata = split_collector(arm['graph'], arm['openie'], arm['stage'], counter_chunks)
                result['interventions']['identity_split'][name] = metadata
                node = arm['ids'].index(entity_id('the collector'))
                reset = np.append(arm['reset'], 0.0)
                solve(name + '_split_seed_to_2002', graph, reset, arm['chunks'],
                      'Verified 2004 endpoints split; ambiguous shared-node seed assigned wholly to 2002')
                reset[-1], reset[node] = reset[node], 0.0
                solve(name + '_split_seed_to_2004', graph, reset, arm['chunks'],
                      'Same split; ambiguous shared-node seed assigned wholly to 2004')
                # Matched seed support removes the ambiguous assignment entirely.
                no_shared = arm['reset'].copy()
                no_shared[node] = 0
                solve(name + '_no_shared_seed', arm['graph'], no_shared, arm['chunks'],
                      'Original topology with shared entity reset zero; other seeds fixed')
                solve(name + '_split_no_shared_seed', graph, np.append(no_shared, 0), arm['chunks'],
                      'Split topology; exactly same reset as unsplit no_shared_seed')

        # Save exact evidence passages/triples and seed logs, not the giant graph.
        relevant = {target, counter} | own_new
        write_json(output / 'evidence.json', {
            name: {'openie': [r for r in arm['openie'] if chunk_id(r['passage']) in relevant],
                   'entity_seeds': arm['retrievals']['graph']['trace']['entity_seeds'],
                   'selected_facts': arm['retrievals']['graph']['trace']['rerank']}
            for name, arm in arms.items()})
        return result
    finally:
        after = {str(p.relative_to(ROOT)): sha256(p) for p in protected}
        write_json(output / 'isolation_check.json', {'checked_at': now(), 'unchanged': before == after,
                                                    'source_hashes_after': after})
        if before != after:
            raise RuntimeError('Protected source files changed during diagnosis')


def render_report(result):
    lines = [f'# {result["case"]} 单案例离线检索诊断', '',
             '使用已保存图与种子；没有调用 API，没有运行 QA，没有修改 Corpus 或索引。', '',
             '## 原始排名重放', '', '```json',
             __import__('json').dumps(result['replay'], ensure_ascii=False, indent=2), '```', '',
             '## 检索反事实结果', '',
             '|条件|目标原文排名|另一身份原文排名|Gold Recall@5|', '|---|---:|---:|---:|']
    for name, s in result['scenarios'].items():
        lines.append(f'|{name}|{s["target_rank"]}|{s["counter_rank"]}|{s["recall_at_5"]:.2f}|')
    lines += ['', '条件定义、种子丢弃质量、逐条排名和干预依据见 `results.json`、`rankings/`、`evidence.json`。',
              '节点拆分是使用已知身份的诊断干预；种子路由不是实际系统行为。',
              '去重是固定分数后的排名干预，不等价于删除语料后重新建图。',
              '历史答案不随反事实检索重新生成；排名恢复不能直接声称答案恢复。', '']
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', choices=sorted(CASES), required=True)
    parser.add_argument('--campaign', type=Path, default=DEFAULT_CAMPAIGN)
    parser.add_argument('--output', type=Path, help='New, non-existing directory inside this project runs/')
    parser.add_argument('--check-only', action='store_true', help='Validate files/dependencies and replay saved ranking only')
    args = parser.parse_args()
    output = checked_run(args.output or ROOT / 'runs' / f'{stamp()}_identity_mechanism_{args.case}')
    output.mkdir(parents=True, exist_ok=False)
    log = output / f'{stamp()}_offline_{args.case}.log'
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s',
                        handlers=[logging.FileHandler(log), logging.StreamHandler()])
    write_json(output / 'config.json', {'case': args.case, 'campaign': str(args.campaign.resolve()),
                                       'round': ROUND, 'check_only': args.check_only,
                                       'python': sys.executable, 'api_calls': False, 'qa': False,
                                       'device': 'cpu', 'started_at': now(),
                                       'versions': {'igraph': ig.__version__, 'numpy': np.__version__, 'pandas': pd.__version__},
                                       'script_sha256': sha256(Path(__file__))})
    write_json(output / 'status.json', {'status': 'running', 'started_at': now()})
    def interrupt(signum, frame):
        raise KeyboardInterrupt(f'Signal {signum}')
    signal.signal(signal.SIGTERM, interrupt)
    try:
        result = diagnose(args, output)
        write_json(output / 'results.json', result)
        (output / 'report.md').write_text(render_report(result))
        write_json(output / 'status.json', {'status': 'completed', 'finished_at': now()})
        logging.info('Completed: %s', output)
    except KeyboardInterrupt:
        write_json(output / 'status.json', {'status': 'interrupted', 'finished_at': now()})
        logging.warning('Interrupted; source artifacts remain read-only')
        return 130
    except Exception:
        logging.exception('Offline diagnosis failed')
        write_json(output / 'status.json', {'status': 'failed', 'finished_at': now(), 'error': traceback.format_exc()})
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
