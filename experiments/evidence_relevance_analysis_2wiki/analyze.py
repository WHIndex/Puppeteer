"""Seven frozen Collector conditions: relevance, facts, seed provenance and PPR."""
import argparse
from collections import defaultdict
import hashlib
import logging
import signal
import sys
import time
import numpy as np
import pandas as pd
from utils import *


def vector_scores(root, kind, keys, query):
    path = root/f'index/{MODEL_DIR}/{kind}_embeddings/vdb_{kind}.parquet'
    table = pd.read_parquet(path, filters=[('hash_id', 'in', list(keys))])
    result = {}
    for row in table.itertuples():
        vec = np.asarray(row.embedding)
        result[row.hash_id] = {'dot': float(np.dot(vec, query)),
                              'cosine': float(np.dot(vec, query)/(np.linalg.norm(vec)*np.linalg.norm(query)))}
    return result


def fact_analysis(label, arm, added):
    root = arm['directory']; lookup = arm['lookup']; graph = arm['graph']
    rows = read_json(root/'index/openie_results_ner_gpt-4o-mini.json')['docs']
    focus = added | {TARGET, OTHER, COUNTER}
    relevant = [row for row in rows if chunk_id(row['passage']) in focus]
    support = defaultdict(set)
    for row in rows:
        for triple in row['extracted_triples']:
            if len(triple) == 3:
                support[entity_id(triple[0])].add(chunk_id(row['passage']))
                support[entity_id(triple[2])].add(chunk_id(row['passage']))
    trace = read_json(root/'rerank_trace.json')
    candidates = read_json(root/'candidate_facts.json')
    with np.load(root/'fact_scores.npz', allow_pickle=False) as z:
        normalized_scores = dict(zip(z['fact_ids'], z['scores']))
    triples = {tuple(normalize(v) for v in t) for row in relevant for t in row['extracted_triples'] if len(t) == 3}
    triples.update(tuple(t) for t in trace['selected_facts'])
    import ast
    triples.update(tuple(ast.literal_eval(c['fact'])) for c in candidates)
    fact_ids = {t: 'fact-'+hashlib.md5(str(t).encode()).hexdigest() for t in triples}
    query = np.load(root/'query_embeddings.npz', allow_pickle=False)['fact'].reshape(-1)
    values = vector_scores(root, 'fact', set(fact_ids.values()), query)
    facts = [{'triple': t, 'fact_id': key, 'raw_dot': values.get(key, {}).get('dot'),
              'raw_cosine': values.get(key, {}).get('cosine'),
              'native_normalized_score': float(normalized_scores[key]) if key in normalized_scores else None,
              'in_candidate_top5': key in {x['id'] for x in candidates}, 'selected': list(t) in trace['selected_facts']}
             for t, key in sorted(fact_ids.items())]
    scores_per_entity = defaultdict(list)
    for triple, score in zip(trace['selected_facts'], trace['selected_fact_scores']):
        for phrase in [triple[0], triple[2]]:
            scores_per_entity[entity_id(phrase)].append(score)
    seeds = []
    for key, scores in scores_per_entity.items():
        count = len(support[key]); expected = float(np.mean(scores)/count) if count else float(np.mean(scores))
        actual = float(arm['reset'][lookup[key]])
        if actual > 0 and abs(expected-actual) > 1e-10:
            raise ValueError('Entity reset reconstruction mismatch: '+key)
        seeds.append({'condition': label, 'entity_id': key, 'entity': graph.vs[lookup[key]]['content'],
                      'supporting_document_count': count, 'selected_fact_occurrences': len(scores),
                      'mean_selected_fact_score': float(np.mean(scores)), 'reset_before_top5': expected,
                      'native_entity_reset': actual, 'retained_as_seed': actual > 0,
                      'supporting_passage_ids': json.dumps(sorted(support[key])),
                      'supporting_passage_titles': json.dumps([arm['texts'][c].split('\n', 1)[0] for c in sorted(support[key])], ensure_ascii=False)})
    native_mass = float(sum(v for key, v in zip(arm['ids'], arm['reset']) if key.startswith('entity-')))
    assert abs(sum(x['native_entity_reset'] for x in seeds)-native_mass) < 1e-10
    return {'openie_related_documents': relevant, 'fact_scores': facts, 'candidate_facts': candidates,
            'llm_filter': trace, 'cache_source': read_json(root/'rerank_cache_hit.json'),
            'entity_seed_mass': native_mass,
            'missing_fact_embedding_ids': sorted(set(fact_ids.values())-set(values)),
            'note': 'LLM filter response is the previously executed/cache-matched result; no fresh API call.'}, seeds


def detailed_contributions(label, arm, added, groups, out):
    graph = arm['graph']; r = arm['reset']; lookup = arm['lookup']; ids = arm['ids']
    dangling = np.asarray(graph.strength(weights='weight')) == 0
    focus = sorted(added | {TARGET, OTHER, COUNTER})
    e_mask = np.array([key.startswith('entity-') for key in ids])
    e_mass, p_mass = r[e_mask].sum(), r[~e_mask].sum()
    _, ex = pagerank(graph, np.where(e_mask, r, 0), arm['chunks'])
    _, px = pagerank(graph, np.where(e_mask, 0, r), arm['chunks'])
    total, parts, weights, rates, z = corrected_mixture({'entity': (e_mass, ex), 'passage': (p_mass, px)}, dangling)
    max_error = float(np.max(abs(total-arm['native_scores'])))
    assert max_error < 1e-10
    entity_parts = {}; entity_rows = []
    strength = np.asarray(graph.strength(weights='weight'))
    for i, key in enumerate(ids):
        if not key.startswith('entity-') or r[i] <= 0:
            continue
        unit = np.zeros(len(ids)); unit[i] = 1
        _, x = pagerank(graph, unit, arm['chunks'])
        rate = .5 + .5*x[dangling].sum()
        entity_parts[key] = r[i]*x/rate/z
        for cid in focus:
            idx = lookup[cid]
            edge_weight = sum(float(graph.es[j]['weight']) for j in graph.incident(idx)
                              if i in graph.es[j].tuple)
            first_hop = .5*r[i]*edge_weight/strength[i]/z
            entity_rows.append({'condition': label, 'entity_id': key, 'entity': graph.vs[i]['content'],
                                'entity_raw_reset': float(r[i]), 'passage_id': cid,
                                'passage_title': arm['texts'][cid].split('\n', 1)[0],
                                'direct_edge_weight_sum': edge_weight, 'first_hop_contribution': float(first_hop),
                                'all_hops_entity_contribution': float(entity_parts[key][idx])})
    assert np.max(abs(sum(entity_parts.values())-parts['entity'])) < 1e-10
    passage_responses = {}
    for cid in focus:
        unit = np.zeros(len(ids)); unit[lookup[cid]] = 1
        _, x = pagerank(graph, unit, arm['chunks'])
        passage_responses[cid] = x/(.5+.5*x[dangling].sum())
    sibling_map = {key: set(g['members'])-{key} for g in groups if g['eligible'] for key in g['members']}
    output = []
    for cid in focus:
        i = lookup[cid]; score = float(arm['native_scores'][i])
        direct = float(r[i]/z)
        self_return = float(r[i]*(passage_responses[cid][i]-1)/z)
        siblings = float(sum(r[lookup[s]]*passage_responses[s][i]/z for s in sibling_map.get(cid, set())))
        entity = float(parts['entity'][i])
        other = float(parts['passage'][i]-direct-self_return-siblings)
        assert min(direct, self_return, siblings, entity, other) > -1e-10
        assert abs(direct+self_return+siblings+entity+other-score) < 1e-10
        output.append({'condition': label, 'passage_id': cid, 'title': arm['texts'][cid].split('\n', 1)[0],
                       'is_added': cid in added, 'native_ppr': score,
                       'self_passage_zero_hop': direct, 'self_passage_return_via_graph': self_return,
                       'entity_seed_all_hops': entity, 'sibling_passage_all_hops': siblings,
                       'other_passage_all_hops': other, 'entity_contribution_fraction': entity/score,
                       'self_direct_fraction': direct/score, 'sibling_contribution_fraction': siblings/score})
    return output, entity_rows, {'max_error': max_error, 'dangling_count': int(dangling.sum()),
                                'mixture_weights': weights, 'normalizer': z}


def cross_graph_diagnostics(arms, out):
    labels = ['clean', 'same3', 'correct3', 'different3']
    common = set.intersection(*(set(arms[label]['ids']) for label in labels))
    common_chunks = set.intersection(*(set(arms[label]['chunks']) for label in labels))
    rows = []; mapping_audit = {}; all_rankings = []; metadata = []
    (out/'counterfactual_resets').mkdir()
    def record(name, recipient, r, mapping, family):
        arm = arms[recipient]
        ranking, _ = pagerank(arm['graph'], r, arm['chunks'])
        for candidate_scope, ranked in [('full', ranking), ('common_original_passages', [(k, v) for k, v in ranking if k in common_chunks])]:
            for entry in topk_metrics(recipient, name, ranked, {TARGET, OTHER}, set(arm['chunks'])-common_chunks):
                rows.append({'family': family, 'candidate_scope': candidate_scope, **entry})
        mapping_audit[name] = mapping
        metadata.append({'name': name, 'graph': recipient, 'family': family, 'raw_reset_mass': float(r.sum()),
                         'vertices': arm['graph'].vcount(), 'edges': arm['graph'].ecount()})
        np.savez_compressed(out/'counterfactual_resets'/f'{name}.npz', vertex_ids=np.asarray(arm['ids']), reset=r)
        all_rankings.extend({'experiment': name, 'graph': recipient, 'rank': i+1, 'chunk_id': key, 'score': value}
                            for i, (key, value) in enumerate(ranking))
    # A: graph fixed, map donor entity weights by stable ID, keep recipient passage weights.
    for recipient in labels:
        arm = arms[recipient]; emask = np.array([key.startswith('entity-') for key in arm['ids']])
        for donor in labels:
            d = arms[donor]; er = np.array([v if key.startswith('entity-') else 0 for key, v in zip(d['ids'], d['reset'])])
            mapped, audit = map_restricted_reset(d['ids'], er, arm['ids'])
            r = np.where(emask, mapped, arm['reset'])
            record(f'A_{recipient}_E_{donor}_P_native', recipient, r, audit, 'fixed_graph_entity_swap')
    # B: restrict each donor identically on ALL graphs, including the donor graph.
    for donor in labels:
        d = arms[donor]
        retained = None
        for recipient in labels:
            r, audit = map_restricted_reset(d['ids'], d['reset'], arms[recipient]['ids'], common)
            if retained is None:
                retained = audit['retained_mass']
            assert abs(audit['retained_mass']-retained) < 1e-10
            record(f'B_seed_{donor}_graph_{recipient}', recipient, r, audit, 'common_support_fixed_seed')
    save_csv(out/'cross_graph_comparison.csv', rows)
    save_csv(out/'cross_graph_full_rankings.csv', all_rankings)
    write_json(out/'seed_mapping_audit.json', {'common_vertex_count': len(common), 'common_passage_count': len(common_chunks),
               'rule': 'Stable IDs only; unmapped mass removed explicitly. B restricts donor on both/all graphs before comparison; no redistribution.',
               'experiments': mapping_audit, 'metadata': metadata})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args(); out = checked_run(args.output or ROOT/'runs'/f'{stamp()}_evidence_relevance_2wiki')
    out.mkdir(parents=True, exist_ok=False)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s',
                        handlers=[logging.StreamHandler(), logging.FileHandler(out/f'{stamp()}_analysis.log')])
    write_json(out/'config.json', {'source': str(SOURCE), 'multiplicity_source': str(MULTIPLICITY), 'conditions': RUNS,
               'k_values': KS, 'token_budgets': [512,1024,2048], 'tokenizer': 'local NV tokenizer, title+body, no model inference',
               'context_policy': 'whole-passage ranked prefix; stop before first overflow; no skipping/truncation; no prompt-token claim',
               'damping': .5, 'normalization_rule': 'frozen max-total proportional rule',
               'counterfactuals_A': 'four graphs x four entity donors; native recipient passages',
               'counterfactuals_B': 'four graphs x four donor resets restricted symmetrically to common stable IDs',
               'api_calls_allowed': 0, 'qa': False, 'script_sha256': sha256(Path(__file__)), 'created_at': now()})
    write_json(out/'status.json', {'status': 'running'})
    def stop(signum, frame): raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM, stop)
    try:
        inputs = protected_paths(SOURCE) + [MULTIPLICITY/p for p in ['ppr_analysis.json','retrieval_comparison.csv','reset_comparison.csv','ablation_results.csv','duplicate_groups.json']]
        hashes = {str(p.relative_to(ROOT)): sha256(p) for p in inputs}
        write_json(out/'input_hashes.json', hashes)
        arms = {label: load_arm(SOURCE/name) for label,name in RUNS.items()}
        validate_replay(arms, out)
        provenance, evidence = get_provenance(); clean_ids = set(arms['clean']['chunks'])
        semantic = []; entity_rows = []; fact_outputs = {}; contributions = []; entity_contributions = []; numerical = {}
        all_rankings = {}; groups_all = {}; timing = []
        for label, arm in arms.items():
            logging.info('Semantic/fact/seed decomposition: %s', label)
            root = arm['directory']; added = set(arm['chunks'])-clean_ids; focus = added | {TARGET, OTHER, COUNTER}
            groups = duplicate_groups(arm['texts'], provenance); groups_all[label] = groups
            query = np.load(root/'query_embeddings.npz', allow_pickle=False)['passage'].reshape(-1)
            vec = vector_scores(root, 'chunk', focus, query)
            dense = list(zip(arm['native']['dense_chunk_ids'], arm['native']['dense_scores']))
            dm = {key:(i+1,score) for i,(key,score) in enumerate(dense)}
            gm = {key:(i+1,score) for i,(key,score) in enumerate(arm['native_ranking'])}
            for key in sorted(focus):
                reset = float(arm['reset'][arm['lookup'][key]])
                assert abs(reset-.05*dm[key][1]) < 1e-7
                semantic.append({'condition':label,'passage_id':key,'title':arm['texts'][key].split('\n',1)[0],
                    'is_added':key in added,'is_gold':key in {TARGET,OTHER},'raw_cosine':vec[key]['cosine'],
                    'dense_raw_dot':vec[key]['dot'],'dense_normalized_score':dm[key][1],'passage_reset':reset,
                    'graph_ppr':gm[key][1],'graph_rank':gm[key][0],'dense_rank':dm[key][0],
                    'rank_advantage_graph_over_dense':dm[key][0]-gm[key][0],
                    'graph_top5':gm[key][0]<=5,'graph_top10':gm[key][0]<=10,'dense_top5':dm[key][0]<=5,'dense_top10':dm[key][0]<=10,
                    'outranks_gold_in_graph':json.dumps([gold for gold in [TARGET,OTHER] if gm[key][0]<gm[gold][0]]),
                    'verified_copy_source':provenance.get(key)})
            fact_outputs[label], seeds = fact_analysis(label, arm, added); entity_rows.extend(seeds)
            detail, per_entity, checks = detailed_contributions(label, arm, added, groups, out)
            contributions.extend(detail); entity_contributions.extend(per_entity); numerical[label] = checks
            all_rankings[label,'dense_native'] = dense
        # Reuse every saved multiplicity ranking instead of repeating the 77 experiments.
        with (MULTIPLICITY/'retrieval_comparison.csv').open() as stream:
            for row in csv.DictReader(stream):
                all_rankings.setdefault((row['condition'],row['variant']),[]).append((row['chunk_id'],float(row['score'])))
        topk = []; paired = []
        for (label,method),ranking in all_rankings.items():
            dup = {key for g in groups_all[label] if g['eligible'] for key in g['members']}
            topk.extend(topk_metrics(label,method,ranking,{TARGET,OTHER},dup,provenance))
        for label in RUNS:
            for gold in [TARGET,OTHER]:
                ranks = {method:next(i+1 for i,(key,_) in enumerate(all_rankings[label,method]) if key==gold) for method in ['native','dense_native']}
                baseline = {method:next(i+1 for i,(key,_) in enumerate(all_rankings['clean',method]) if key==gold) for method in ['native','dense_native']}
                paired.append({'condition':label,'gold_passage':gold,'graph_rank':ranks['native'],'dense_rank':ranks['dense_native'],
                               'graph_delta_from_clean':ranks['native']-baseline['native'],'dense_delta_from_clean':ranks['dense_native']-baseline['dense_native']})
        save_csv(out/'semantic_analysis.csv', semantic); save_csv(out/'passage_seed_analysis.csv', semantic)
        write_json(out/'fact_selection_analysis.json', fact_outputs); save_csv(out/'entity_seed_analysis.csv', entity_rows)
        save_csv(out/'ppr_contribution_analysis.csv', contributions); save_csv(out/'entity_to_passage_contributions.csv', entity_contributions)
        write_json(out/'decomposition_checks.json', numerical); save_csv(out/'topk_competition.csv', topk)
        save_csv(out/'paired_graph_dense.csv',paired)
        with (MULTIPLICITY/'ablation_results.csv').open() as stream:save_csv(out/'ablation_summary.csv',list(csv.DictReader(stream)))
        logging.info('Fixed-graph and common-support cross-graph controls')
        cross_graph_diagnostics(arms, out)
        logging.info('Fixed text-token budget analysis; tokenizer only, no model')
        from transformers import AutoTokenizer
        snapshot=ROOT/'data/hf_cache/hub/models--nvidia--NV-Embed-v2/snapshots/3fa59658547db50a1e8e3346cf057fd0c77ed6ef'
        tokenizer=AutoTokenizer.from_pretrained(snapshot,local_files_only=True)
        texts={key:text for arm in arms.values() for key,text in arm['texts'].items()}
        tokens={key:len(tokenizer.encode(text,add_special_tokens=False)) for key,text in texts.items()}
        write_json(out/'context_token_counts.json',tokens); context=[]
        for (label,method),ranking in all_rankings.items():
            if method not in ['native','dense_native','source_normalized','postrank_body_dedup','source_normalized_postrank_dedup']:continue
            for budget in [512,1024,2048]:
                used=0; kept=[]
                for key,_ in ranking:
                    if used+tokens[key]>budget:break
                    used+=tokens[key];kept.append(key)
                context.append({'condition':label,'method':method,'token_budget':budget,'tokens_used':used,'documents_kept':len(kept),
                    'recall':len(set(kept)&{TARGET,OTHER})/2,'complete':{TARGET,OTHER}<=set(kept),
                    'passage_ids':json.dumps(kept),'gold_present':json.dumps(sorted(set(kept)&{TARGET,OTHER}))})
        save_csv(out/'context_budget_comparison.csv',context)
        # Descriptive timing only; no tuning. Both methods reuse the existing graph/index.
        arm=arms['same3']; groups=groups_all['same3'];r=arm['reset']
        start=time.perf_counter();normalized=normalize_sources(r,groups,arm['lookup']);norm_s=time.perf_counter()-start
        start=time.perf_counter();pagerank(arm['graph'],normalized,arm['chunks']);ppr_s=time.perf_counter()-start
        start=time.perf_counter();filtered_ranking(arm['native_ranking'],groups);dedup_s=time.perf_counter()-start
        write_json(out/'overhead.json',{'measurement':'single CPU call, warm loaded graph; not a benchmark','normalization_seconds':norm_s,
                   'ppr_seconds':ppr_s,'postrank_filter_seconds':dedup_s,'reset_vector_bytes':r.nbytes,
                   'source_groups':len(groups),'extra_model_calls':0,'note':'SN changes reset before the existing PPR call, not an additional production PPR; postrank dedup filters after it.'})
        changed=[path for path,digest in hashes.items() if sha256(ROOT/path)!=digest]
        write_json(out/'integrity.json',{'checked_files':len(hashes),'changed':changed});assert not changed
        write_json(out/'status.json',{'status':'completed','conditions':7,'cross_graph_controls':32,'api_calls':0,'qa_calls':0,'finished_at':now()})
        print(out)
        return 0
    except KeyboardInterrupt:
        write_json(out/'status.json',{'status':'interrupted','finished_at':now()});return 130
    except Exception as exc:
        logging.exception('Analysis failed; partial results retained')
        write_json(out/'status.json',{'status':'failed','error':str(exc),'finished_at':now()});return 1


if __name__=='__main__':sys.exit(main())
