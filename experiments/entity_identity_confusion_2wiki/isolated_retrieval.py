"""One question/one corpus condition, CPU-only, cache-conditioned diagnosis.

This does NOT pretend that a frozen fact-selection decision is a new native
HippoRAG retrieval. Missing text caches fail closed; no network/model clients.
"""
import argparse
from collections import Counter, defaultdict
import copy
import json
import logging
from pathlib import Path
import pickle
import signal
import sys

import igraph as ig
import numpy as np
import pandas as pd

from common import ROOT, MODEL_DIR, stamp, now, checked_run, read_json, read_jsonl, write_json, write_jsonl, sha256, chunk_id
from offline_diagnose import CASES, DEFAULT_CAMPAIGN, ROUND, entity_id, normalize, pagerank, align_reset, remove_pair

GROUPS = {'random': 'B_random', 'different_name': 'C_different_name', 'same_name': 'D_identity'}


def raw_stats(rows):
    """Legacy pre-synonym weights; canonical unordered pair with multiplicity."""
    facts = Counter()
    passages = {}
    support = defaultdict(set)
    names = {}
    all_facts = set()
    for row in rows:
        cid = chunk_id(row['passage'])
        entities = set()
        seen = set()
        for triple in row['extracted_triples']:
            if len(triple) != 3:
                continue
            raw = tuple(str(x) for x in triple)
            if raw in seen:
                continue
            seen.add(raw)
            a, relation, b = [normalize(x) for x in raw]
            x, y = entity_id(a), entity_id(b)
            names[x], names[y] = a, b
            entities.update((x, y))
            if x != y:
                # Each normalized fact adds both directions; graph is undirected.
                facts[tuple(sorted((x, y)))] += 1
            all_facts.add((a, relation, b))
        for entity in entities:
            passages[tuple(sorted((cid, entity)))] = 1.0
            support[entity].add(cid)
    return facts, passages, support, names, all_facts


def edge_map(graph):
    names = graph.vs['name']
    result = defaultdict(list)
    for edge in graph.es:
        pair = tuple(sorted((names[edge.source], names[edge.target])))
        result[pair].append(float(edge['weight']))
    return {p: sorted(w) for p, w in result.items()}


def infer_cached_synonyms(graph, facts):
    """Recover effective synonym slots from a saved undirected multigraph.

    Equal weight=1/fact-count=1 is ambiguous. Such slots are audited against
    stage records before any affected fact count changes.
    """
    syn = {}
    ambiguous = set()
    for pair, weights in edge_map(graph).items():
        if not all(key.startswith('entity-') for key in pair):
            continue
        count = facts.get(pair, 0)
        if count and any(w == count == 1 for w in weights):
            ambiguous.add(pair)
        retained = [w for w in weights if not count or w != count]
        if retained:
            syn[pair] = retained
    return syn, ambiguous


def make_graph(base, rows, synonyms):
    facts, passages, support, names, all_facts = raw_stats(rows)
    chunks = [chunk_id(r['passage']) for r in rows]
    # Retain all clean embedding-store entities, including legacy isolated nodes.
    base_entities = [v['name'] for v in base.vs if v['name'].startswith('entity-')]
    base_ids = set(base.vs['name'])
    added = sorted(set(names) - set(base_entities))
    active = set(chunks) | set(base_entities) | set(added)
    ids = [key for key in base.vs['name'] if key in active] + added + [c for c in chunks if c not in base_ids]
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate graph vertex ID')
    graph = ig.Graph()
    graph.add_vertices(ids)
    base_names = dict(zip(base.vs['name'], base.vs['content']))
    doc_names = {chunk_id(r['passage']): r['passage'] for r in rows}
    graph.vs['hash_id'] = ids
    graph.vs['content'] = [names.get(k, base_names.get(k, doc_names.get(k, k))) for k in ids]
    edges, weights = [], []
    for pair in sorted(set(facts) | set(synonyms)):
        if not set(pair) <= active:
            continue
        syn = synonyms.get(pair, [])
        if len(syn) > 2:
            raise ValueError('Unexpected >2 legacy synonym directions')
        values = list(syn)
        if pair in facts:
            values += [float(facts[pair])] * (2 - len(syn))
        edges.extend([pair] * len(values))
        weights.extend(values)
    for pair, weight in sorted(passages.items()):
        edges.append(pair)
        weights.append(weight)
    graph.add_edges(edges, attributes={'weight': weights})
    return graph, chunks, support, all_facts


def restrict_synonyms(base, base_syn, ambiguous, clean_facts, rows, stage):
    """Use clean synonyms plus cached new-node neighbors, with saturation checks."""
    facts, _, _, names, _ = raw_stats(rows)
    old = set(base.vs['name'])
    new = set(names) - old
    active = old | new
    synonyms = copy.deepcopy(base_syn)
    stage_by_pair = defaultdict(list)
    outgoing = defaultdict(list)
    for item in stage:
        pair = tuple(sorted((item['source'], item['target'])))
        stage_by_pair[pair].append(item)
        if item['changed_by_synonym_stage']:
            outgoing[item['source']].append(item)
    ambiguities = []
    for pair in ambiguous:
        if facts.get(pair, 0) == clean_facts.get(pair, 0):
            continue
        records = stage_by_pair.get(pair, [])
        # If the parent has n>1, a synonym with exactly 1 would be observable.
        if len(records) != 2 or any(r['before_synonym_weight'] is None or r['before_synonym_weight'] <= 1 for r in records):
            ambiguities.append(list(pair))
            continue
        overrides = [float(r['weight']) for r in records if r['changed_by_synonym_stage']]
        if overrides:
            synonyms[pair] = overrides
    new_pairs = defaultdict(list)
    for item in stage:
        pair = (item['source'], item['target'])
        if not new.intersection(pair) or not set(pair) <= active or pair[0] == pair[1]:
            continue
        if item['changed_by_synonym_stage']:
            new_pairs[tuple(sorted(pair))].append(float(item['weight']))
    synonyms.update(new_pairs)
    lookup = {v['name']: v.index for v in base.vs}
    issues = []
    for key in sorted(new):
        records = outgoing[key]
        if len(records) >= 101:
            issues.append({'entity': key, 'reason': 'new query reaches 101-neighbor cap; omitted neighbors unknown'})
        for item in records:
            target = item['target']
            if target in old:
                # Degree is an upper bound on the old directed synonym count.
                bound = base.degree(lookup[target]) + len(new)
                reverse = any(r['source'] == target and r['target'] == key for r in stage_by_pair[tuple(sorted((key, target)))])
                if bound >= 101 or not reverse:
                    issues.append({'entity': target, 'reason': 'old-source cap or missing reverse needs KNN recomputation', 'degree_upper_bound': bound})
    return synonyms, {
        'new_entities': sorted(new), 'new_synonym_pairs': len(new_pairs),
        'unresolved_equal_weight_pairs': ambiguities, 'knn_cap_issues': issues,
        'cached_topology_certified': not issues and not ambiguities,
        'qualification': 'Cached floating-point similarities reused; no new KNN arithmetic. Certificate requires unchanged old entity vectors and complete uncapped new neighbor lists.',
    }


def seeds_from_facts(graph, support, trace, passage_values):
    collected = defaultdict(list)
    for triple, score in zip(trace['rerank']['facts_after_rerank'], trace['selected_fact_scores']):
        for endpoint in (triple[0], triple[2]):
            key = entity_id(endpoint)
            if key not in support:
                raise ValueError('Frozen fact endpoint absent from isolated corpus: ' + endpoint)
            collected[key].append(float(score) / len(support[key]))
    means = {key: float(np.mean(weights)) for key, weights in collected.items()}
    means = dict(sorted(means.items(), key=lambda x: x[1], reverse=True)[:5])
    return np.asarray([means.get(k, 0.0) + passage_values.get(k, 0.0) for k in graph.vs['name']])


def read_group(round_dir, group, qid):
    path = round_dir / 'groups' / group
    with (path / f'index/{MODEL_DIR}/graph.pickle').open('rb') as stream:
        graph = pickle.load(stream)
    chunks = pd.read_parquet(path / f'index/{MODEL_DIR}/chunk_embeddings/vdb_chunk.parquet', columns=['hash_id', 'content'])
    openie = {chunk_id(r['passage']): r for r in read_json(path / 'index/openie_results_ner_gpt-4o-mini.json')['docs']}
    rows = [openie[key] for key in chunks['hash_id']]
    records = {r['retriever']: r for r in read_jsonl(path / 'retrieval_results.jsonl') if r['qid'] == qid}
    with np.load(path / f'graph/{qid}_ppr_reset.npz', allow_pickle=False) as saved:
        reset, _ = align_reset(saved['vertex_ids'], saved['reset_weights'], graph.vs['name'])
    return {'graph': graph, 'rows': rows, 'records': records, 'reset': reset,
            'stage': read_jsonl(path / 'graph/synonym_stage_edges.jsonl')}


def execute(args, out):
    case = CASES[args.case]
    round_dir = args.campaign / 'rounds' / ROUND
    groups = ['A_clean'] + ([GROUPS[args.condition]] if args.condition in GROUPS else [])
    protected = []
    for group in groups:
        base = round_dir / 'groups' / group
        protected += [base / 'index/openie_results_ner_gpt-4o-mini.json', base / f'index/{MODEL_DIR}/graph.pickle',
                      base / f'index/{MODEL_DIR}/chunk_embeddings/vdb_chunk.parquet', base / 'retrieval_results.jsonl',
                      base / f'graph/{case["qid"]}_ppr_reset.npz', base / 'graph/synonym_stage_edges.jsonl']
    hashes = {str(p.relative_to(ROOT)): sha256(p) for p in protected}
    write_json(out / 'source_hashes.json', hashes)
    try:
        clean = read_group(round_dir, 'A_clean', case['qid'])
        parent = read_group(round_dir, GROUPS[args.condition], case['qid']) if args.condition in GROUPS else clean
        additions = read_json(round_dir / 'inputs/additions.json')
        picked = [d for d in additions.get(GROUPS.get(args.condition), []) if d['qid'] == case['qid']][:args.budget]
        if args.condition == 'correct_identity':
            write_json(out / 'gaps.json', {'status': 'missing_cache', 'reason': 'No exact-text correct-identity repeated-description caches. See matched_controls.json from the research audit.',
                                          'no_substitute_embeddings_or_openie_used': True})
            return {'status': 'blocked_missing_cache', 'condition': args.condition, 'case': args.case}
        openie = {chunk_id(r['passage']): r for r in parent['rows']}
        chosen_rows = [openie[chunk_id(d['title'] + '\n' + d['text'])] for d in picked]
        rows = clean['rows'] + chosen_rows
        ids = [chunk_id(r['passage']) for r in rows]
        if len(set(ids)) != len(ids):
            raise ValueError('Duplicate exact-text chunk in corpus')
        write_json(out / 'corpus.json', [{'title': r['passage'].split('\n', 1)[0], 'text': r['passage'].split('\n', 1)[1]} for r in rows])
        write_json(out / 'openie.json', {'docs': rows})
        write_json(out / 'question.json', {'qid': case['qid'], 'question': clean['records']['graph']['question']})
        facts0, _, _, _, _ = raw_stats(clean['rows'])
        synonyms, ambiguous = infer_cached_synonyms(clean['graph'], facts0)
        rebuilt, clean_chunks, _, _ = make_graph(clean['graph'], clean['rows'], synonyms)
        graph_equal = edge_map(rebuilt) == edge_map(clean['graph'])
        if not graph_equal:
            raise ValueError('Clean graph reconstruction differs')
        clean_reset, _ = align_reset(clean['graph'].vs['name'], clean['reset'], rebuilt.vs['name'])
        ranked, _ = pagerank(rebuilt, clean_reset, clean_chunks)
        saved = clean['records']['graph']['ranking']
        max_error = max(abs(dict(ranked)[r['chunk_id']] - r['score']) for r in saved)
        rank_equal = [k for k, _ in ranked] == [r['chunk_id'] for r in saved]
        if not rank_equal or max_error > 1e-10:
            raise ValueError('Clean retrieval replay differs')
        syn, certificate = restrict_synonyms(clean['graph'], synonyms, ambiguous, facts0, rows, parent['stage'])
        graph, chunks, support, current_facts = make_graph(clean['graph'], rows, syn)
        graph.write_pickle(str(out / 'graph.pickle'))
        dense_map = {r['chunk_id']: r['score'] for r in parent['records']['dense']['ranking']}
        # Restrict then renormalize: the selected corpus includes all clean docs.
        values = np.asarray([dense_map[k] for k in chunks])
        values = (values - values.min()) / (values.max() - values.min())
        passage = dict(zip(chunks, values * .05))
        clean_raw = dict(zip(clean['graph'].vs['name'], clean['reset']))
        fixed = np.asarray([clean_raw.get(k, 0) if k.startswith('entity-') else passage[k] for k in graph.vs['name']])
        adjusted = seeds_from_facts(graph, support, clean['records']['graph']['trace'], passage)
        title = {chunk_id(r['passage']): r['passage'].split('\n', 1)[0] for r in rows}
        target = next(k for k, t in title.items() if t == case['target'])
        counter = next(k for k, t in title.items() if t == case['counter'])
        gold = {r['chunk_id'] for r in saved if r['is_gold']}
        new = set(chunks) - set(clean_chunks)
        result = {'status': 'completed', 'case': args.case, 'condition': args.condition, 'budget': len(picked),
                  'retrieval_kind': 'cache-conditioned diagnostic; fact choices/scores frozen, not a fresh native run',
                  'clean_reconstruction': {'edge_multisets_identical': graph_equal, 'all_ranks_identical': rank_equal, 'max_score_error': max_error},
                  'topology_certificate': certificate,
                  'input': {'documents': len(rows), 'other_case_additions': 0, 'added_titles': [d['title'] for d in picked],
                            'added_word_lengths': [len((d['title']+'\n'+d['text']).split()) for d in picked],
                            'unique_added_bodies': len({d['text'] for d in picked})},
                  'scenarios': {}, 'qa_called': False, 'api_calls': 0,
                  'native_retrieval_gap': 'Query-to-fact embeddings/full scores were not persisted; frozen fact-selection and old minmax scores cannot certify isolated native reranking.'}
        all_content = {chunk_id(r['passage']): r['passage'] for r in rows}

        def record(name, ranking, gr, reset=None, note=''):
            records = [{'rank': i+1, 'chunk_id': k, 'title': title[k], 'score': s,
                        'is_gold': k in gold, 'is_added': k in new} for i, (k,s) in enumerate(ranking)]
            by_id = {r['chunk_id']: r for r in records}
            result['scenarios'][name] = {'target_rank': by_id[target]['rank'], 'counter_rank': by_id[counter]['rank'],
                'target_score': by_id[target]['score'], 'counter_score': by_id[counter]['score'],
                'gold_ranks': {title[k]: by_id[k]['rank'] for k in gold},
                'recall_at_5': sum(by_id[k]['rank'] <= 5 for k in gold)/len(gold),
                'all_gold_in_top5': all(by_id[k]['rank'] <= 5 for k in gold),
                'vertices': gr.vcount(), 'edges': gr.ecount(),
                'delta_vertices': gr.vcount()-clean['graph'].vcount(), 'delta_edges': gr.ecount()-clean['graph'].ecount(),
                'note': note, 'top5': records[:5]}
            write_jsonl(out / 'rankings' / f'{name}.jsonl', records)
            if reset is not None:
                np.savez_compressed(out / 'seeds' / f'{name}.npz', vertex_ids=np.asarray(gr.vs['name']), reset_weights=reset)
            logging.info('%s target=%s gold=%s', name, by_id[target]['rank'], result['scenarios'][name]['gold_ranks'])

        def solve(name, gr, reset, cids, note=''):
            ranking, _ = pagerank(gr, reset, cids)
            record(name, ranking, gr, reset, note)
            return ranking

        (out / 'seeds').mkdir()
        record('clean_replay', ranked, rebuilt, clean_reset, 'Historical clean exact reconstruction/replay')
        dense_rank = [(chunks[i], float(values[i])) for i in np.argsort(values)[::-1]]
        record('dense', dense_rank, graph, note='Restriction of saved dense similarities, renormalized on this exact corpus; no PPR')
        ranking = solve('graph_fixed_clean_entity_seed', graph, fixed, chunks, 'Clean entity raw reset held fixed; only isolated dense passage priors and graph change')
        solve('graph_clean_facts_reweighted', graph, adjusted, chunks, 'Clean selected facts and normalized fact scores held fixed; entity document-frequency weights recomputed')
        parent_trace = parent['records']['graph']['trace']
        parent_facts = {tuple(t) for t in parent_trace['rerank']['facts_after_rerank']}
        parent_reset = None
        if parent_facts <= current_facts:
            parent_reset = seeds_from_facts(graph, support, parent_trace, passage)
            solve('graph_parent_facts_reweighted', graph, parent_reset, chunks, 'Historical parent selected facts/scores held fixed; conditional sensitivity, not a fresh reranker result')
        else:
            result['parent_fact_replay_missing_facts'] = [list(t) for t in sorted(parent_facts-current_facts)]
        no_new = np.asarray([0 if k in new else w for k,w in zip(graph.vs['name'], fixed)])
        solve('graph_no_added_passage_reset', graph, no_new, chunks, 'Only selected added passage reset zero; other raw entries fixed')
        no_entity = np.asarray([0 if k.startswith('entity-') else w for k,w in zip(graph.vs['name'], fixed)])
        solve('graph_no_entity_reset', graph, no_entity, chunks, 'Document reset only, full PPR topology retained')
        no_passage = np.asarray([w if k.startswith('entity-') else 0 for k,w in zip(graph.vs['name'], fixed)])
        solve('graph_no_passage_reset', graph, no_passage, chunks, 'Entity reset only, full PPR topology retained')
        rank0, _ = pagerank(graph, fixed, chunks, damping=0)
        record('graph_no_propagation', rank0, graph, fixed, 'damping=0; cached dense ordering')
        seen = set()
        dedup_rows = []
        for row in rows:
            body = row['passage'].split('\n',1)[1]
            if body not in seen:
                dedup_rows.append(row)
                seen.add(body)
        dedup_syn, dedup_cert = restrict_synonyms(clean['graph'], synonyms, ambiguous, facts0, dedup_rows, parent['stage'])
        gd, cd, sd, _ = make_graph(clean['graph'], dedup_rows, dedup_syn)
        # Use the same fixed entity-reset policy for a matched indexing intervention.
        rd = np.asarray([clean_raw.get(k,0) if k.startswith('entity-') else passage[k] for k in gd.vs['name']])
        solve('graph_preindex_body_dedup', gd, rd, cd, 'Deduplicate whole corpus by exact body BEFORE rebuilding fact counts/passage edges and selecting active new entities')
        result['preindex_dedup'] = {'removed_documents': len(rows)-len(dedup_rows), 'removed_clean_documents': len(clean_chunks)-len(set(clean_chunks)&set(cd)), 'topology_certificate':dedup_cert}
        gd.write_pickle(str(out / 'graph_preindex_dedup.pickle'))
        seen = set()
        filtered = []
        for k,s in ranking:
            body = all_content[k].split('\n',1)[1]
            if body not in seen:
                filtered.append((k,s));seen.add(body)
        record('graph_postrank_body_dedup', filtered, graph, note='Scores/topology unchanged; collapse repeated bodies after ranking')

        if args.case == 'newton':
            repaired, weights = remove_pair(graph, *[entity_id(x) for x in case['entities']])
            solve('graph_identity_repair', repaired, fixed, chunks, 'Remove both verified wrong synonym edges; fixed clean entity seed policy')
            if parent_reset is not None:
                solve('graph_identity_repair_parent_facts', repaired, parent_reset, chunks, 'Same pair removal with frozen parent fact decisions and reweighted seeds')
            result['identity_repair'] = {'removed_weights': weights}
        else:
            # Complete endpoint provenance exists in the selected OpenIE, with
            # synonyms preserved. Split only the verified other film passages.
            old = entity_id('the collector'); clone = entity_id('the collector diagnostic 2004')
            transformed = copy.deepcopy(rows)
            shifted = []
            for row in transformed:
                if chunk_id(row['passage']) == counter or chunk_id(row['passage']) in new and args.condition == 'same_name':
                    for triple in row['extracted_triples']:
                        if len(triple)==3:
                            for pos in [0,2]:
                                if entity_id(triple[pos])==old:
                                    triple[pos]='the collector diagnostic 2004'
                    shifted.append(chunk_id(row['passage']))
            gs, cs, _, _ = make_graph(clean['graph'], transformed, syn)
            rs, _ = align_reset(graph.vs['name'], fixed, gs.vs['name'])
            solve('graph_identity_repair', gs, rs, cs, 'Oracle identity endpoint split; ambiguous shared reset assigned to target 2002, cached synonym relations retained on old node')
            rs_other=rs.copy();lookup={k:i for i,k in enumerate(gs.vs['name'])}
            rs_other[lookup[clone]],rs_other[lookup[old]]=rs_other[lookup[old]],0
            solve('graph_identity_repair_counter_seed',gs,rs_other,cs,'Same identity split; ambiguous shared reset assigned wholly to 2004')
            no_shared=fixed.copy();no_shared[graph.vs.find(name=old).index]=0
            solve('graph_no_shared_entity_seed',graph,no_shared,chunks,'Unsplit topology; ambiguous shared entity raw reset zero')
            split_no_shared,_=align_reset(graph.vs['name'],no_shared,gs.vs['name'])
            solve('graph_identity_repair_no_shared_seed',gs,split_no_shared,cs,'Split topology; exactly same reset as unsplit no_shared_entity_seed')
            if parent_reset is not None:
                rp,_=align_reset(graph.vs['name'],parent_reset,gs.vs['name'])
                solve('graph_identity_repair_parent_facts',gs,rp,cs,'Same identity split with frozen parent fact decisions and reweighted seeds')
            result['identity_repair']={'moved_passages':shifted,'clone':clone,'remaining_cross_identity_paths_not_eliminated':True}
        write_json(out / 'results.json', result)
        return result
    finally:
        changed=[key for key,value in hashes.items() if sha256(ROOT/key)!=value]
        write_json(out / 'isolation_check.json', {'unchanged': not changed, 'changed':changed,'checked_at':now()})
        if changed:
            raise RuntimeError('Source inputs changed')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case',choices=sorted(CASES),required=True)
    parser.add_argument('--condition',choices=['clean','random','correct_identity','different_name','same_name'],required=True)
    parser.add_argument('--budget',type=int,choices=[1,3],default=1)
    parser.add_argument('--campaign',type=Path,default=DEFAULT_CAMPAIGN)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    out=checked_run(args.output or ROOT/'runs'/f'{stamp()}_isolated_{args.case}_{args.condition}_{args.budget}')
    out.mkdir(parents=True,exist_ok=False)
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(message)s',handlers=[logging.StreamHandler(),logging.FileHandler(out/f'{stamp()}_retrieval.log')])
    write_json(out/'config.json',{'case':args.case,'condition':args.condition,'budget':args.budget,'campaign':str(args.campaign),
        'api_calls':False,'qa':False,'gpu':False,'started_at':now(),'script_sha256':sha256(Path(__file__))})
    write_json(out/'status.json',{'status':'running','started_at':now()})
    def stop(signum,frame): raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM,stop)
    try:
        result=execute(args,out)
        write_json(out/'status.json',{'status':result['status'],'finished_at':now()})
        logging.info('Completed: %s',out)
        return 0 if result['status']=='completed' else 2
    except KeyboardInterrupt:
        write_json(out/'status.json',{'status':'interrupted','finished_at':now()});return 130
    except Exception as exc:
        logging.exception('Failed')
        write_json(out/'status.json',{'status':'failed','error':str(exc),'finished_at':now()});return 1


if __name__=='__main__':
    sys.exit(main())
