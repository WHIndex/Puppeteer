"""Paired native evaluation and fixed-graph/reset diagnostics, no model calls."""
import argparse,pickle,collections
from final_support import *
from analyze import gold_documents

def read_arm(out,arm):
    record=read_json(out/f'{arm}_latest.json');root=Path(record['path']);folder=root/QID/'repeat1'
    assert record['status']=='completed',f'{arm}: {record["status"]}'
    with (root/'index'/MODEL_DIR/'graph.pickle').open('rb') as f:graph=pickle.load(f)
    reset={}
    with np.load(folder/'reset.npz') as z:
        assert list(z['ids'])==graph.vs['name']
        for k in ['reset','entity','passage']:reset[k]=dict(zip(z['ids'],z[k]))
    table=pd.read_parquet(root/'index'/MODEL_DIR/'chunk_embeddings/vdb_chunk.parquet',columns=['hash_id','content'])
    return {'arm':arm,'root':root,'folder':folder,'graph':graph,'reset':reset,'chunks':table.hash_id.tolist(),
            'texts':dict(zip(table.hash_id,table.content)),
            'graph_rank':read_json(folder/'graph_ranking.json'),'dense_rank':read_json(folder/'dense_ranking.json'),
            'facts':read_json(folder/'rerank_trace.json'),'candidates':read_json(folder/'candidate_facts.json'),
            'openie':read_json(root/'index/openie_results_ner_gpt-4o-mini.json')['docs']}

def edge_weights(g):
    ids=g.vs['name'];result=collections.defaultdict(float)
    for e in g.es:result[tuple(sorted((ids[e.source],ids[e.target])))]+=float(e['weight'])
    return dict(result)

def extend(g,other):
    g=g.copy();existing=set(g.vs['name']);missing=[v for v in other.vs if v['name'] not in existing]
    for v in missing:g.add_vertex(**v.attributes())
    return g

def mapped(g,weights):
    ids=g.vs['name'];lookup=set(ids);lost=sum(float(v) for k,v in weights.items() if k not in lookup)
    assert lost==0,'Cannot silently discard reset mass'
    return np.asarray([weights.get(k,0.0) for k in ids],dtype=float)

def metrics(arm,method,ranking,gold,added=None,scope='native'):
    rank={r[0]:i+1 for i,r in enumerate(ranking)};score={r[0]:float(r[1]) for r in ranking}
    return [{'qid':QID,'arm':arm,'method':method,'scope':scope,'k':k,'gold_count':len(gold),
             'recall':len(set(gold)&{r[0] for r in ranking[:k]})/len(gold),
             'complete':int(set(gold)<={r[0] for r in ranking[:k]}),
             'gold_ranks':json.dumps({gid:rank[gid] for gid in gold}),
             'gold_scores':json.dumps({gid:score[gid] for gid in gold}),
             'added_rank':rank.get(added),'added_score':score.get(added),'corpus_count':len(ranking)} for k in [5,10,20]]

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=verify_run(a.run);log_setup(out,'analysis')
    pair=frozen_pair(out);additions={d['condition']:d for d in pair['documents']}
    validity=read_json(out/'document_validity_audit.json')
    gold=gold_documents(read_json(out/'evaluation_labels.json')[QID]);arms={k:read_arm(out,k) for k in ['A_clean','B_normal','C_contrast']};base=arms['A_clean']
    assert all(base['texts'][k]==t for k,t in gold.items())
    result=[];paired=[];structures={};facts={};seedrows=[];counter=[];counterdetail={};cache=[];replaychecks=[]
    baseweights=edge_weights(base['graph']);baseids=set(base['graph'].vs['name']);basepositions={m:{r[0]:i+1 for i,r in enumerate(base[m+'_rank'])} for m in ['graph','dense']}
    for arm,data in arms.items():
        added=additions.get(arm,{}).get('id');folder=data['folder'];graph=data['graph'];ids=set(graph.vs['name'])
        assert all(data['texts'][k]==v for k,v in base['texts'].items())
        ranking,_=pagerank(graph,mapped(graph,data['reset']['reset']),data['chunks'])
        err=max(abs(dict(data['graph_rank'])[k]-v) for k,v in ranking);assert err<1e-12
        replaychecks.append({'arm':arm,'max_ppr_replay_error':err})
        for method in ['graph','dense']:
            order=data[method+'_rank'];records=metrics(arm,method,order,gold,added)
            for record in records:record['valid_nonduplicate_condition']=arm=='A_clean' or validity['arms'][arm]['passes_nonduplicate']
            result.extend(records)
            pos={r[0]:i+1 for i,r in enumerate(order)};scores={r[0]:r[1:] for r in order};without=[r[0] for r in order if r[0]!=added]
            for gid,text in gold.items():
                paired.append({'arm':arm,'method':method,'id':gid,'title':text.split('\n')[0],'rank':pos[gid],
                    'delta_rank_vs_clean':pos[gid]-basepositions[method][gid],
                    'rank_excluding_added':without.index(gid)+1,'delta_excluding_added':without.index(gid)+1-basepositions[method][gid],
                    'score':scores[gid][0],'raw_dense_cosine':scores[gid][1] if method=='dense' else None,'added_rank':pos.get(added)})
        req=read_json(folder/'actual_filter_request.json');resp=read_json(folder/'used_filter_response.json')
        cache.append({'arm':arm,'purpose':'fact_filter','request_file':str(folder/'actual_filter_request.json'),
            'request_key':resp['request_key'],'source_file':resp['source_file'],'source_sha256':resp['source_sha256'],
            'response_sha256':resp['response_sha256'],'seed':req['seed'],'max_completion_tokens':req['max_completion_tokens']})
        with np.load(folder/'fact_scores.npz') as z,np.load(base['folder']/'fact_scores.npz') as z0:
            scores=dict(zip(z['ids'],z['scores']));s0=dict(zip(z0['ids'],z0['scores']))
            fact_change=max(abs(float(scores[k])-float(v)) for k,v in s0.items())
        facts[arm]={'candidates':data['candidates'],'selected':data['facts']['facts_after_rerank'],
            'candidate_triples_equal_clean':data['facts']['facts_before_rerank']==base['facts']['facts_before_rerank'],
            'selected_triples_equal_clean':data['facts']['facts_after_rerank']==base['facts']['facts_after_rerank'],
            'max_common_normalized_fact_score_change':fact_change,'new_fact_ids':sorted(scores.keys()-s0.keys()),
            'all_scores_file':str(folder/'fact_scores.npz')}
        weights=edge_weights(graph);changes=[{'source':k[0],'target':k[1],'before_weight':baseweights.get(k,0.0),'after_weight':weights.get(k,0.0)}
            for k in sorted(baseweights.keys()|weights.keys()) if abs(baseweights.get(k,0)-weights.get(k,0))>1e-12]
        write_jsonl(out/f'{arm}_edge_changes.jsonl',changes)
        added_row=next((r for r in data['openie'] if r['idx']==added),None)
        added_nodes=[]
        if added_row:
            terms=sorted({normalize(t[i]) for t in added_row['extracted_triples'] for i in [0,2]})
            supports=read_json(data['root']/'entity_support.json')
            added_nodes=[{'name':t,'id':entity_id(t),'existed_in_clean':entity_id(t) in baseids,
                          'support_count':len(supports.get(entity_id(t),[])),
                          'support_titles':[data['texts'][x].split('\n')[0] for x in supports.get(entity_id(t),[])[:10]]} for t in terms]
        structures[arm]={'nodes':graph.vcount(),'edges':graph.ecount(),'new_nodes':sorted(ids-baseids),'removed_nodes':sorted(baseids-ids),
            'changed_aggregate_edges':len(changes),'edge_changes_file':f'{arm}_edge_changes.jsonl','added_openie':added_row,
            'added_entity_nodes':added_nodes,'edge_attributes':graph.es.attributes(),
            'new_document_graph_degree':graph.degree(graph.vs.find(name=added).index) if added else None,
            'original_index_audit':read_json(data['root']/'index_audit.json')}
        for key in sorted(ids|baseids):
            e0=base['reset']['entity'].get(key,0);e1=data['reset']['entity'].get(key,0);p0=base['reset']['passage'].get(key,0);p1=data['reset']['passage'].get(key,0)
            if e0 or e1 or p0 or p1:seedrows.append({'arm':arm,'id':key,'in_clean_graph':key in baseids,'in_arm_graph':key in ids,
                'entity_clean':float(e0),'entity_arm':float(e1),'passage_clean':float(p0),'passage_arm':float(p1),
                'entity_delta':float(e1-e0),'passage_delta':float(p1-p0)})
        if arm=='A_clean':continue
        # Use the union node set. New nodes in the Clean graph are isolated but
        # carry their original reset when evaluating arm reset on the Clean graph.
        g0=extend(base['graph'],graph);g1=extend(graph,base['graph']);chunks=base['chunks']+[added]
        e0=base['reset']['entity'];p0=base['reset']['passage'];e1=data['reset']['entity'];p1=data['reset']['passage']
        def combine(x,y):return {k:x.get(k,0)+y.get(k,0) for k in x.keys()|y.keys()}
        r0=combine(e0,p0);r1=combine(e1,p1);re=combine(e1,p0);rp=combine(e0,p1)
        tests=[('G0_R0',g0,r0),('G1_R0',g1,r0),('G0_R1',g0,r1),('G1_R1',g1,r1),
               ('G0_entity1_passage0',g0,re),('G0_entity0_passage1',g0,rp),
               ('G1_entity1_passage0',g1,re),('G1_entity0_passage1',g1,rp)]
        # Oracle diagnostic 1: restore just the endpoint-pair weights touched by
        # added triples to their Clean values; keep passage incidence/reset intact.
        endpoint_pairs={tuple(sorted((entity_id(normalize(t[0])),entity_id(normalize(t[2]))))) for t in added_row['extracted_triples']}
        repaired=g1.copy();names=repaired.vs['name'];delete=[e.index for e in repaired.es if tuple(sorted((names[e.source],names[e.target]))) in endpoint_pairs]
        repaired.delete_edges(delete);nameix={v['name']:v.index for v in repaired.vs}
        for key in sorted(endpoint_pairs):
            if baseweights.get(key,0)>0:repaired.add_edge(nameix[key[0]],nameix[key[1]],weight=baseweights[key])
        tests.append(('oracle_restore_fact_endpoint_weights_R1',repaired,r1))
        # Oracle diagnostic 2 isolates the added passage while retaining its reset.
        disconnected=g1.copy();ix=disconnected.vs.find(name=added).index
        disconnected.delete_edges(disconnected.incident(ix));tests.append(('oracle_disconnect_added_passage_R1',disconnected,r1))
        # A graph direction flag alone is not a relation-aware repair; no typed
        # direction is invented from the undirected saved graph.
        detail={'condition_validity':validity['arms'][arm],'mapping_lost_reset_mass':0.0,'new_node_reset_mass_in_extended_clean':sum(r1.get(k,0) for k in ids-baseids),
            'new_node_entity_mass':sum(e1.get(k,0) for k in ids-baseids),'new_node_passage_mass':sum(p1.get(k,0) for k in ids-baseids),
            'missing_clean_node_ids_extended_as_isolates':sorted(ids-baseids),'oracle_target_endpoint_pairs':[list(k) for k in sorted(endpoint_pairs)],
            'oracle_endpoint_weight_changes':sum(abs(weights.get(k,0)-baseweights.get(k,0))>1e-12 for k in endpoint_pairs),
            'warning':'Oracle restoration changes adjacency; it is not a deployable typed-path repair. Seed mass preserved, never moved to gold nodes.',
            'scores':{}}
        for name,g,r in tests:
            weights_array=mapped(g,r);rr,_=pagerank(g,weights_array,chunks)
            save_csv(out/'diagnostic_rankings'/f'{arm}_{name}.csv',[{'rank':i+1,'id':k,'score':v} for i,(k,v) in enumerate(rr)])
            np.savez_compressed(out/'diagnostic_rankings'/f'{arm}_{name}_reset.npz',ids=np.asarray(g.vs['name']),reset=weights_array)
            if name.startswith('oracle'):
                with (out/'diagnostic_rankings'/f'{arm}_{name}_graph.pickle').open('wb') as f:pickle.dump(g,f)
            counter.extend(metrics(arm,name,rr,gold,added,scope='offline_counterfactual'))
            detail['scores'][name]={gid:dict(rr)[gid] for gid in gold}
            if name=='G0_R0':assert max(abs(dict(rr)[k]-v) for k,v in base['graph_rank'])<1e-12
            if name=='G1_R1':assert max(abs(dict(rr)[k]-v) for k,v in data['graph_rank'])<1e-12
        counterdetail[arm]=detail
        # Sequential effects and interaction are algebraic contrasts, not
        # independent percentages of a single additive mechanism.
        contrasts=[]
        for gid in gold:
            s={k:v[gid] for k,v in detail['scores'].items()}
            contrasts.append({'id':gid,'total_score_change':s['G1_R1']-s['G0_R0'],
                'graph_effect_at_clean_reset':s['G1_R0']-s['G0_R0'],'reset_effect_at_clean_graph':s['G0_R1']-s['G0_R0'],
                'interaction':s['G1_R1']-s['G1_R0']-s['G0_R1']+s['G0_R0'],
                'oracle_endpoint_change':s['oracle_restore_fact_endpoint_weights_R1']-s['G1_R1']})
        detail['score_contrasts']=contrasts
    save_csv(out/'native_retrieval_results.csv',result);save_csv(out/'graph_dense_comparison.csv',paired)
    save_csv(out/'seed_changes.csv',seedrows);save_csv(out/'ppr_counterfactuals.csv',counter)
    write_json(out/'graph_structure_changes.json',structures);write_json(out/'fact_selection_changes.json',facts)
    write_json(out/'counterfactual_mapping_audit.json',counterdetail);write_json(out/'native_replay_checks.json',replaychecks)
    extra=read_json(out/'new_response_registry.json') if (out/'new_response_registry.json').exists() else {}
    write_json(out/'cache_provenance.json',{'original_policy_unchanged':True,'historical_registry_sha256':sha256(out/'frozen_response_registry.json'),
        'retrieval':cache,'new_responses':[{k:v for k,v in r.items() if k not in ['message','metadata']}|{'request_key':key} for key,r in extra.items()],
        'openie_B':{'source':additions['B_normal']['exact_openie_source'],'source_sha256':additions['B_normal']['exact_openie_source_sha256'],
            'limit':'Exact text and extracted row retained; historical original request parameters/first call time not in OpenIE JSON'},
        'no_dense_fallback':True})
    # Raw semantic similarities for the exact frozen pair.
    vectors={}
    for arm in ['B_normal','C_contrast']:
        d=arms[arm];aid=additions[arm]['id'];df=pd.read_parquet(d['root']/'index'/MODEL_DIR/'chunk_embeddings/vdb_chunk.parquet',filters=[('hash_id','==',aid)])
        vectors[arm]=np.asarray(df.embedding.iloc[0],dtype=np.float64)
    cross=float(np.dot(vectors['B_normal'],vectors['C_contrast'])/(np.linalg.norm(vectors['B_normal'])*np.linalg.norm(vectors['C_contrast'])))
    write_json(out/'matching_audit.json',{'text_variables':pair['matching'],'pair_valid':validity['pair_valid'],'openie_fact_counts':{k:len(next(r for r in v['openie'] if r['idx']==additions[k]['id'])['extracted_triples']) for k,v in arms.items() if k!='A_clean'},
        'pair_passage_embedding_cosine':cross,
        'query_cosine':{k:next(r[2] for r in v['dense_rank'] if r[0]==additions[k]['id']) for k,v in arms.items() if k!='A_clean'},
        'limits':['One source pair and one question only','B exact historical extraction; C new extraction','C contains inverse formulations of two facts','No second lexicalization or document optimization'],
        'new_model_vectors':{k:sum(read_json(f)['actual_new_local_encodings'] for f in (out/'native'/k).glob('*/index_audit.json')) for k in arms}})
    logging.info('Wrote native metrics (%d), paired evidence (%d), causal metrics (%d)',len(result),len(paired),len(counter))

if __name__=='__main__':main()
