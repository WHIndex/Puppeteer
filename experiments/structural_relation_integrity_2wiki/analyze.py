"""Evaluate all frozen cases and counterfactuals; never use gold in selection."""
import argparse,pickle
from collections import defaultdict
from shared import *


def gold_documents(label):
    titles={x[0] for x in label['supporting_facts']}
    return {chunk_id(t+'\n'+' '.join(sentences)):t+'\n'+' '.join(sentences) for t,sentences in label['context'] if t in titles}


def metric(qid,question,cohort,condition,method,ranking,gold,k,status='completed'):
    order={r[0]:i+1 for i,r in enumerate(ranking)};top={r[0] for r in ranking[:k]};hits=set(gold)&top
    return {'qid':qid,'question':question,'cohort':cohort,'condition':condition,'method':method,'k':k,'status':status,
        'gold_count':len(gold),'recall':len(hits)/len(gold),'complete':int(hits==set(gold)),
        'worst_gold_rank':max(order[g] for g in gold),'gold_ranks':json.dumps({g:order[g] for g in gold}),
        'added_documents':0,'claim':'Clean retrieval only, no observed addition-caused failure'}


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=checked_run(a.run);setup_log(out,'analysis')
    assert read_json(out/'baseline_gate.json')['passed'] and read_json(out/'synthetic_gate.json')['passed']
    baseline=Path(read_json(out/'baseline_latest.json')['path']);new=Path(read_json(out/'new_clean_latest.json')['path'])
    with (out/'clean_index'/MODEL_DIR/'graph.pickle').open('rb') as f:graph=pickle.load(f)
    ids=graph.vs['name'];lookup={k:i for i,k in enumerate(ids)}
    table=pd.read_parquet(out/'clean_index'/MODEL_DIR/'chunk_embeddings/vdb_chunk.parquet',columns=['hash_id','content'])
    chunks=table.hash_id.tolist();texts=dict(zip(table.hash_id,table.content))
    openie={r['idx']:r for r in read_json(out/'clean_index/openie_results_ner_gpt-4o-mini.json')['docs']}
    history=load_history('A_clean');labels=read_json(out/'evaluation_labels.json');cases=read_jsonl(out/'candidate_queries.jsonl')
    results=[];pairs=[];counter=[];seedstats=[];casesaved=[];cacheused=[];replaychecks=[]
    for cohort,qs,root in [('historical20_baseline',read_json(out/'baseline_queries.json'),baseline),('frozen_new5',cases,new)]:
        for q in qs:
            qid=q['qid'];folder=root/qid/'repeat1';state=read_json(folder/'status.json')
            if state['status']!='completed':
                for method in ['graph','dense']:
                    for k in [5,10]:results.append({'qid':qid,'question':q['question'],'cohort':cohort,'condition':'clean','method':method,'k':k,'status':state['status']})
                continue
            gold=gold_documents(labels[qid]) if cohort=='frozen_new5' else {g:texts[g] for g in history['queries'][qid]['gold']}
            assert set(gold)<=set(chunks) and all(texts[g]==text for g,text in gold.items())
            rankings={m:read_json(folder/f'{m}_ranking.json') for m in ['graph','dense']}
            response=read_json(folder/'used_filter_response.json');request=read_json(folder/'actual_filter_request.json')
            cacheused.append({'cohort':cohort,'qid':qid,'condition':'clean','seed':request['seed'],'temperature':request['temperature'],
                'request_key':response['request_key'],'source_file':response['source_file'],'source_sha256':response['source_sha256'],
                'response_sha256':response['response_sha256'],'request_file':str(folder/'actual_filter_request.json'),
                'response_file':str(folder/'used_filter_response.json'),'associated_run':response['associated_run']})
            for method,ranking in rankings.items():
                for k in [5,10]:results.append(metric(qid,q['question'],cohort,'clean',method,ranking,gold,k))
            if cohort!='frozen_new5':continue
            with np.load(folder/'reset.npz',allow_pickle=False) as z:
                assert list(z['ids'])==ids;r=z['reset'].copy();entity=z['entity'].copy();passage=z['passage'].copy()
            rank,score=pagerank(graph,r,chunks);native_scores=dict(rankings['graph']);err=max(abs(native_scores[key]-v) for key,v in rank)
            assert err<1e-12;replaychecks.append({'qid':qid,'max_native_replay_error':err,'ppr_used':True})
            e_rank,e_score=pagerank(graph,entity,chunks);p_rank,p_score=pagerank(graph,passage,chunks)
            raworder=np.argsort(np.asarray([passage[lookup[key]] for key in chunks]))[::-1]
            raw_rank=[(chunks[i],float(passage[lookup[chunks[i]]])) for i in raworder]
            mixture=entity.sum()/(entity.sum()+passage.sum())
            linerr=float(np.max(np.abs(score-(mixture*e_score+(1-mixture)*p_score))))
            seedstats.append({'qid':qid,'entity_raw_sum':float(entity.sum()),'passage_raw_sum':float(passage.sum()),
                'entity_nonzero_nodes':int(np.count_nonzero(entity)),'passage_nonzero_nodes':int(np.count_nonzero(passage)),
                'entity_mixture_weight':float(mixture),'mixture_reconstruction_max_error':linerr,
                'note':'Source-only diagnostics renormalize remaining reset; not corpus perturbations. Weighted source-only PPR does not exactly reconstruct native PPR; do not interpret these terms as an exact additive causal decomposition.'})
            diagnostics={'native':rank,'entity_only_same_graph':e_rank,'passage_only_same_graph':p_rank,'no_propagation_passage_reset':raw_rank}
            for method,ranking in diagnostics.items():
                for k in [5,10]:counter.append(metric(qid,q['question'],cohort,'same_clean_graph',method,ranking,gold,k))
                save_csv(out/'diagnostic_rankings'/f'{qid}_{method}.csv',[{'rank':i+1,'id':key,'score':float(v)} for i,(key,v) in enumerate(ranking)])
            graphpos={v[0]:i+1 for i,v in enumerate(rankings['graph'])};densepos={v[0]:i+1 for i,v in enumerate(rankings['dense'])};densescores={v[0]:v[1:] for v in rankings['dense']}
            for gid,text in gold.items():
                pairs.append({'qid':qid,'title':text.split('\n',1)[0],'id':gid,'graph_rank':graphpos[gid],'dense_rank':densepos[gid],
                    'graph_ppr':native_scores[gid],'dense_normalized':densescores[gid][0],'dense_cosine':densescores[gid][1],
                    'weighted_entity_only_diagnostic':float(mixture*e_score[lookup[gid]]),'weighted_passage_only_diagnostic':float((1-mixture)*p_score[lookup[gid]]),
                    'warning':'Not exact additive components (see mixture residual in seed_changes.json). Score units differ; rank gaps alone do not prove structural failure'})
            focus={entity_id(normalize(t[j])) for gid in gold for t in openie[gid]['extracted_triples'] if len(t)==3 for j in [0,2]}
            adjacent=[]
            for e in graph.es:
                left,right=ids[e.source],ids[e.target]
                if left in focus and right in focus:adjacent.append({'source':left,'target':right,'weight':float(e['weight'])})
            case={'qid':qid,'question':q['question'],'category':q['category'],'clean_corpus_docs':len(chunks),
                'baseline_complete5':set(gold)<={key for key,_ in rankings['graph'][:5]},
                'gold_openie':[openie[gid] for gid in sorted(gold)],'dataset_evidence_chain':labels[qid]['evidences'],
                'selected_facts':read_json(folder/'rerank_trace.json'),'source_file':str(folder),
                'focus_graph_edges':adjacent,'scope':'No corpus addition executed; graph edges do not label provenance/predicate; no claim these edges are wrong'}
            casesaved.append(case)
    # Audit actual untyped projections: multiplicity is not automatically a semantic error.
    pairfacts=defaultdict(lambda:{'predicates':set(),'directed_pairs':set(),'docs':set(),'triples':set()})
    for row in openie.values():
        for triple in row['extracted_triples']:
            if len(triple)!=3:continue
            s,p,o=(normalize(v) for v in triple);key=tuple(sorted([s,o]));x=pairfacts[key]
            x['predicates'].add(p);x['directed_pairs'].add((s,o));x['docs'].add(row['idx']);x['triples'].add((s,p,o))
    multiple=[{'endpoints':list(key),'predicates':sorted(x['predicates']),'directions':[list(k) for k in sorted(x['directed_pairs'])],
        'passages':sorted(x['docs']),'triples':[list(k) for k in sorted(x['triples'])]} for key,x in sorted(pairfacts.items()) if len(x['predicates'])>1 or len(x['directed_pairs'])>1]
    write_jsonl(out/'clean_relation_projection_collisions.jsonl',multiple)
    write_json(out/'graph_changes.json',{'real_corpus_additions_executed':0,'clean_graph_sha256':sha256(out/'clean_index'/MODEL_DIR/'graph.pickle'),
        'nodes':graph.vcount(),'edges':graph.ecount(),'directed':graph.is_directed(),'edge_attributes':graph.es.attributes(),
        'clean_unordered_entity_pairs':len(pairfacts),'pairs_with_multiple_predicate_strings':sum(len(x['predicates'])>1 for x in pairfacts.values()),
        'pairs_with_both_subject_object_orders':sum(len(x['directed_pairs'])>1 for x in pairfacts.values()),
        'caution':'Predicates may be paraphrases or inverse-equivalent facts. Counts measure projection collisions, not verified erroneous associations.',
        'synthetic_graph_repairs':'controlled_unit_tests.json contains full before/after nodes and edges; oracle diagnostic only',
        'missing_real_controlled_arms':'addition_preflight.json'})
    save_csv(out/'retrieval_comparison.csv',results);save_csv(out/'paired_gold_ranks.csv',pairs);save_csv(out/'ppr_counterfactuals.csv',counter)
    write_json(out/'seed_changes.json',{'real_addition_reset_comparisons_executed':0,'new_clean_seed_diagnostics':seedstats,
        'synthetic':'Unit tests contain exact equal-reset type/direction repairs and zero-shared-seed identity split plus allocation sensitivity'})
    write_jsonl(out/'case_evidence.jsonl',casesaved);write_json(out/'native_replay_checks.json',replaychecks);write_jsonl(out/'used_cache_provenance.jsonl',cacheused)
    audit=read_json(out/'cache_consistency_audit.json');audit.update(baseline_gate=read_json(out/'baseline_gate.json'),actual_unique_query_cohort_pairs=len(cacheused),
        baseline20_seed=42,new5_seed=None,new5_parameter_trace='protocol_parameter_revision.json',
        failures_preserved=['sandbox socket import failure','temperature 0.0 vs 0 digest compatibility failure','bitwise PPR equality too strict (4.6e-17)','seed42 vs original full1000 null seed; explicitly switched cohort protocol before successful outcomes'],
        actual_cache_provenance='used_cache_provenance.jsonl',new_online_calls=0,phase='completed')
    write_json(out/'cache_consistency_audit.json',audit)
    additions=read_jsonl(out/'frozen_source_additions.jsonl');gaps=[]
    available={kind:set(pd.read_parquet(out/'clean_index'/MODEL_DIR/f'{kind}_embeddings/vdb_{kind}.parquet',columns=['hash_id']).hash_id) for kind in ['chunk','entity','fact']}
    for item in additions:
        wanted=previous.required_rows([item['openie_row']])
        gaps.append({'qid':item['qid'],'condition':item['condition'],'document':item['title'] or item['text'].strip().split('\n',1)[0],'source':item['source_openie'],
            'exact_OpenIE_available':True,'missing_local_vector_counts':{kind:len(keys-available[kind]) for kind,keys in wanted.items()},
            'required_online_openie_calls_for_this_cached_doc':0,'required_fact_filter_calls':'unknown until new candidate facts computed; 0 if exact request hits, otherwise 1; not called'})
    write_json(out/'minimum_followup.json',{'status':'real_addition_experiment_not_ready','candidate_cases':5,
        'matched_source_pairs':sum(c['matched_pair_found'] for c in read_json(out/'addition_preflight.json')['cases']),
        'available_frozen_additions':gaps,
        'minimal_next_experiment':'For one already frozen, clean-complete case, obtain one verified ordinary relation-control document to pair with the existing source document; freeze text and parameters before any retrieval feedback. Exact OpenIE/embedding preflight, then one Clean/control/test graph+dense evaluation with fixed-reset graph and fixed-graph reset diagnostics.',
        'API_budget_not_fabricated':'For each genuinely uncached ordinary document the legacy OpenIE path normally needs NER+triple calls (2); each novel filter request needs 1. Actual total cannot be fixed before missing documents are frozen. No automatic API calls.',
        'no_new_case_selection_or_failure_search':True})
    logging.info('Analysis complete: %d metrics and %d paired gold rows',len(results),len(pairs))


if __name__=='__main__':main()
