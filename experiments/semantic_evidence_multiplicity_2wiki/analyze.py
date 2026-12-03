"""Historical replay and controlled diagnostics; never substitute these for C native."""
import argparse,sqlite3
from itertools import combinations
from sem_support import *
from offline_diagnose import align_reset,normalize,entity_id

def historical(out):
    dest=out/'historical';dest.mkdir(exist_ok=False);reg=read_json(out/'frozen_response_registry.json')
    arms={};audit={};rows=[];openie={};structure={}
    for label,name in RUNS.items():
        arm=load_arm(SOURCE/name);folder=dest/label;folder.mkdir()
        checks=legacy.validate_replay({label:arm},folder)[label];audit[label]=checks
        ranking=arm['native_ranking'];dense=list(zip(arm['native']['dense_chunk_ids'],arm['native']['dense_scores']))
        write_json(folder/'graph_ranking.json',ranking);write_json(folder/'dense_ranking.json',dense)
        np.savez_compressed(folder/'all_node_ppr.npz',ids=np.asarray(arm['ids']),scores=arm['native_scores'],reset=arm['reset'])
        hit=read_json(arm['directory']/'rerank_cache_hit.json')
        with sqlite3.connect('file:'+hit['source']+'?mode=ro',uri=True) as db:
            response=db.execute('select message, metadata from cache where key=?',(hit['key'],)).fetchone()
        response_hash=hashlib.sha256(response[0].encode()).hexdigest()
        audit[label].update(filter_key=hit['key'],current_registry_eligible=hit['key'] in reg,
            historical_response_sha256=response_hash,
            matches_pinned_response=hit['key'] in reg and response_hash==reg[hit['key']]['response_sha256'])
        write_json(folder/'historical_filter_response.json',{'message':response[0],'metadata':json.loads(response[1]),**hit,'sha256':response_hash})
        for file in ['candidate_facts.json','rerank_trace.json','query_embeddings.npz','fact_scores.npz']:
            shutil.copy2(arm['directory']/file,folder/file)
        added=set(arm['chunks'])-set(table().hash_id)
        for backend,rank in [('Graph',ranking),('Dense',dense)]:
            r=metrics(label,backend,rank,added,status='historical_native_replayed');r['current_filter_eligible']=audit[label]['current_registry_eligible'];rows.append(r)
        relevant=[];support={};allrows=read_json(arm['directory']/'index/openie_results_ner_gpt-4o-mini.json')['docs']
        for row in allrows:
            for tri in row['extracted_triples']:
                if len(tri)==3:
                    for term in [tri[0],tri[2]]:support.setdefault(entity_id(normalize(term)),set()).add(row['idx'])
            if row['idx'] in added|{TARGET,COUNTER,OTHER}:relevant.append(row)
        triples={r['idx']:{tuple(normalize(t) for t in tri) for tri in r['extracted_triples'] if len(tri)==3} for r in relevant}
        entities={k:{x[i] for x in ts for i in (0,2)} for k,ts in triples.items()}
        pairs={k:{(x[0],x[2]) for x in ts} for k,ts in triples.items()}
        overlaps=[]
        for a,b in combinations(sorted(added),2):
            overlaps.append({'a':a,'b':b,'shared_entities':sorted(entities[a]&entities[b]),'shared_triples':sorted(triples[a]&triples[b]),
                'shared_endpoints':sorted(pairs[a]&pairs[b]),'triple_jaccard':len(triples[a]&triples[b])/len(triples[a]|triples[b])})
        openie[label]={'actual_original_rows':relevant,'added_pair_overlaps':overlaps,
            'endpoint_entity_support':{entity_id(e):sorted(support.get(entity_id(e),set())) for k in added for e in entities[k]},
            'semantics_vs_extraction':'Compare actual triples to frozen manual facts; not a semantic equivalence oracle'}
        graph=arm['graph'];kinds=Counter();links=[]
        for edge in graph.es:
            a,b=arm['ids'][edge.source],arm['ids'][edge.target]
            kinds['-'.join(sorted([a.split('-')[0],b.split('-')[0]]))]+=1
            if a in added or b in added:links.append({'source':a,'target':b,'weight':float(edge['weight'])})
        seed={k:float(arm['reset'][i]) for i,k in enumerate(arm['ids']) if k.startswith('entity-') and arm['reset'][i]>0}
        structure[label]={'nodes':graph.vcount(),'edges':graph.ecount(),'edge_types_counting_parallel_edges':dict(kinds),
            'added_document_edges':links,'entity_seeds':seed,
            'focus_passage_resets':{k:float(arm['reset'][arm['lookup'][k]]) for k in added|{TARGET,OTHER,COUNTER}},
            'dangling_nodes':sum(s==0 for s in graph.strength(weights='weight'))}
        if label in ['clean','same3','same1']:arms[label]=arm
    save_csv(out/'historical_seven_conditions.csv',rows);write_json(out/'historical_cache_and_replay_audit.json',audit)
    write_json(out/'openie_comparison.json',{'historical':openie,'C_semantic':{'status':'not_run','reason':'No exact original OpenIE for three frozen paraphrases'},
        'E_correct_identity':{'status':'not_run','reason':'No exact original OpenIE; historical correct3 has different texts, not E'},
        'new_material_cache_preflight':'openie_cache_preflight.json'})
    write_json(out/'graph_structure_comparison.json',{'historical':structure,'C_semantic':{'status':'not_run','nodes':None,'edges':None},
        'E_correct_identity':{'status':'not_run','nodes':None,'edges':None}})
    return arms

def causal(out,arms,docs):
    clean,arm=arms['clean'],arms['same3'];r=arm['reset'];ids=arm['ids'];lookup=arm['lookup'];graph=arm['graph']
    added=[d['document_id'] for d in docs if d['condition']=='B_exact'];chunks=arm['chunks'];entity=np.array([k.startswith('entity-') for k in ids])
    masks={'entity':entity,'same_source_original':np.array([k==COUNTER for k in ids])}
    for k in added:masks[k]=np.array([j==k for j in ids])
    masks['other_passages_unknown_provenance']=~np.logical_or.reduce(list(masks.values()))
    assert np.all(sum(m.astype(int) for m in masks.values())==1)
    parts={}
    for name,m in masks.items():
        mass=float(r[m].sum())
        if mass>0:_,x=pagerank(graph,np.where(m,r,0),chunks);parts[name]=(mass,x)
    dangling=np.asarray(graph.strength(weights='weight'))==0
    full,contrib,weights,rates,z=corrected_mixture(parts,dangling)
    err=float(np.max(np.abs(full-arm['native_scores'])));assert err<1e-10
    outputs=[]
    for k in added+[TARGET,OTHER,COUNTER]:
        i=lookup[k];total=float(full[i]);own=float(contrib.get(k,np.zeros(len(ids)))[i])
        outputs.append({'condition':'B_exact','status':'historical_fixed_state_exact_decomposition','document_id':k,'total_ppr':total,
            'own_added_passage_contribution':own,'entity_contribution':float(contrib['entity'][i]),
            'sibling_added_contribution':float(sum(contrib[j][i] for j in added if j!=k)),
            'same_source_original_contribution':float(contrib['same_source_original'][i]),
            'other_passage_contribution_unknown_sources':float(contrib['other_passages_unknown_provenance'][i]),
            'other_verified_sources_contribution':'not_evaluable_provenance_incomplete',
            'entity_fraction':float(contrib['entity'][i]/total),'siblings_fraction':float(sum(contrib[j][i] for j in added if j!=k)/total),
            'zero_hop_self':float(r[i]/z),'max_reconstruction_error':err})
    outputs.append({'condition':'C_semantic','status':'not_run_missing_native_graph_and_reset'})
    save_csv(out/'ppr_contributions.csv',outputs)
    write_json(out/'ppr_decomposition_check.json',{'max_error':err,'weights':weights,'rates':rates,'normalizer':z,
        'dangling_count':int(dangling.sum()),'parallel_edges_preserved':True,'formula':'x=sum(m_j*x_j/a_j)/sum(m_j/a_j), a_j=(1-d)+d*sum_dangling(x_j)'})
    rows=[];counterdir=out/'counterfactuals';counterdir.mkdir(exist_ok=False);mapping=[]
    def run(name,g,reset,chunkids,condition='B_exact',d=.5):
        rank,scores=pagerank(g,reset,chunkids,d);row=metrics(condition,'Graph',rank,added,variant=name,status='historical_fixed_state_diagnostic')
        names=g.vs['name'];e=np.array([k.startswith('entity-') for k in names]);row.update(entity_reset_mass=float(reset[e].sum()),passage_reset_mass=float(reset[~e].sum()),
            nodes=g.vcount(),edges=g.ecount(),ppr_sum=float(scores.sum()),damping=d)
        rows.append(row);write_json(counterdir/f'{name}_ranking.json',rank)
        np.savez_compressed(counterdir/f'{name}_nodes.npz',ids=np.asarray(names),reset=reset,ppr=scores)
        return rank
    run('native_replay',graph,r,chunks)
    run('entity_only',graph,np.where(entity,r,0),chunks)
    run('passage_only',graph,np.where(entity,0,r),chunks)
    run('no_propagation',graph,r,chunks,d=0.)
    modified=r.copy();modified[[lookup[k] for k in added]]=0
    run('zero_added_passage_seeds',graph,modified,chunks)
    modified=normalize_sources(r,[{'eligible':True,'members':added}],lookup)
    run('historical_source_normalization_added_only',graph,modified,chunks)
    onto,drop=align_reset(clean['ids'],clean['reset'],ids);assert drop==0
    run('G1_clean_reset_zero_new_nodes',graph,onto,chunks)
    mapping.append({'variant':'G1_clean_reset_zero_new_nodes','lost_mass':drop,'new_node_mass':float(sum(onto[i] for i,k in enumerate(ids) if k not in clean['lookup'])),
        'source_mass':float(clean['reset'].sum()),'target_mass':float(onto.sum())})
    padded=clean['graph'].copy();newids=[k for k in ids if k not in clean['lookup']];padded.add_vertices(newids)
    aligned,drop=align_reset(ids,r,padded.vs['name']);assert drop==0
    run('G0_plus_isolated_new_nodes_injected_reset',padded,aligned,chunks)
    mapping.append({'variant':'G0_plus_isolated_new_nodes_injected_reset','lost_mass':drop,'source_mass':float(r.sum()),'target_mass':float(aligned.sum()),
        'new_nodes':newids,'new_mass_preserved':float(sum(r[lookup[k]] for k in newids)),
        'limitation':'new nodes deliberately isolated; changed dangling behavior is part of this intervention, not a native corpus rebuild'})
    for cond in ['C_semantic','E_correct_identity']:
        rows.append({'condition':cond,'backend':'Graph','variant':'all_causal_controls','status':'not_run_missing_native_graph_and_reset'})
    save_csv(out/'ppr_counterfactuals.csv',rows);write_json(out/'reset_mapping_audit.json',mapping)

def baselines(out,arms,docs):
    clusters=read_json(out/'dedup_clusters.json');rows=[];native=[];gold=[];preindex={}
    latest=read_json(out/'A_clean_native_latest.json');actual=Path(latest['path'])
    for cond in ['A_clean','B_exact','C_semantic','E_correct_identity']:
        added=[d['document_id'] for d in docs if d['condition']==cond]
        dense=read_json(out/'dense'/cond/'ranking.json')
        graph=(read_json(actual/'query/graph_ranking.json') if cond=='A_clean' and latest['status']=='completed' else
            arms['same3']['native_ranking'] if cond=='B_exact' else None)
        for backend,ranking in [('Dense',dense),('Graph',graph)]:
            if ranking is None:
                native.append({'condition':cond,'backend':backend,'variant':'original','status':'not_run_missing_native_OpenIE','reason':'openie_cache_preflight.json'});continue
            status='historical_native_with_cache_conflict' if cond=='B_exact' and backend=='Graph' else 'new_native'
            row=metrics(cond,backend,ranking,added,status=status);native.append(row);rows.append(row)
            for k in [TARGET,OTHER]+added:
                ranks={v:i+1 for i,(v,s) in enumerate(ranking)}
                gold.append({'condition':cond,'backend':backend,'document_id':k,'rank':ranks.get(k),'score':dict(ranking).get(k),'status':status})
            if cond=='A_clean':continue
            for method in METHODS:
                filtered=dedup_rank(ranking,clusters[cond][method])
                r=metrics(cond,backend,filtered,added,variant='postrank_'+method,status='offline_output_filter_'+status)
                r.update(ppr_recomputed=False,index_rebuilt=False,removed_original_gold=sum(k not in dict(filtered) for k in [TARGET,OTHER]),
                    unknown_independent_evidence_removed='not_evaluable',removed_count=len(ranking)-len(filtered))
                rows.append(r)
        # Index-first retained corpus, never use postrank scores as native Graph.
        ordered=table().hash_id.tolist()+added
        for method in METHODS:
            if cond=='A_clean':continue
            retained=[k for k,s in dedup_rank([(k,0.) for k in ordered],clusters[cond][method])]
            if cond=='B_exact' and retained==arms['same1']['chunks']:
                rank=arms['same1']['native_ranking'];r=metrics(cond,'Graph',rank,added,variant='preindex_'+method,status='historical_native_same_corpus_cache_conflict')
                r.update(index_rebuilt='historically',ppr_recomputed='historically',ordered_corpus_equal=True,removed_count=len(ordered)-len(retained));rows.append(r)
            else:
                rows.append({'condition':cond,'backend':'Graph','variant':'preindex_'+method,'status':'not_run',
                    'reason':'No actual rebuilt Graph for this retained corpus under frozen cache protocol; never use output filtering as proxy',
                    'retained_documents':len(retained),'removed_count':len(ordered)-len(retained),
                    'removed_original_gold':sum(k not in retained for k in [TARGET,OTHER])})
            preindex[cond+'/'+method]={'retained_ids':retained,'corpus_sha256':hashlib.sha256(json.dumps(retained).encode()).hexdigest(),
                'historical_same1_order_equal':cond=='B_exact' and retained==arms['same1']['chunks']}
    for backend in ['Dense','Graph']:native.append({'condition':'D_independent','backend':backend,'status':'not_run_no_independent_material'})
    cf=pd.read_csv(out/'ppr_counterfactuals.csv')
    rows+=cf[cf.variant=='historical_source_normalization_added_only'].fillna('').to_dict('records')
    save_csv(out/'native_graph_dense_results.csv',native);save_csv(out/'gold_rank_changes.csv',gold)
    save_csv(out/'deduplication_baselines.csv',rows);write_json(out/'preindex_corpus_audit.json',preindex)
    paired=[]
    for cond in ['A_clean','B_exact','C_semantic','E_correct_identity']:
        dr=next(r for r in native if r['condition']==cond and r['backend']=='Dense');gr=next(r for r in native if r['condition']==cond and r['backend']=='Graph')
        paired.append({'condition':cond,'dense_rank':dr.get('target_rank'),'graph_rank':gr.get('target_rank'),
            'graph_minus_dense':gr['target_rank']-dr['target_rank'] if gr.get('target_rank') else None,
            'graph_status':gr['status'],'qid':QID,'same_corpus':True,'note':'B historical Graph versus fresh-query Dense; exact fresh-clean and numeric audits required'})
    save_csv(out/'paired_comparison.csv',paired)

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=verify(a.run);log_setup(out,'analyze')
    docs=jsonl(out/'frozen_semantic_documents.jsonl');arms=historical(out);causal(out,arms,docs);baselines(out,arms,docs)
    write_json(out/'analysis_status.json',{'status':'completed','api_calls':0,'C_native_graph_inferred_from_B':False})
    logging.info('Historical replay, exact contributions, counterfactuals, and new Dense analysis complete')

if __name__=='__main__':main()
