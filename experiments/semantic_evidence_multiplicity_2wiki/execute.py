"""Bounded local stages. No API implementation, credentials, retries, or queue."""
import argparse, copy, gzip, importlib, signal
from types import SimpleNamespace
from sem_support import *

class MissingCache(BaseException):pass

def runtime(out):
    from worker import configure_runtime
    os.environ['CUDA_VISIBLE_DEVICES']='';configure_runtime(out)
    import torch
    torch.set_num_threads(16)

def dedup(out):
    cfg=read_json(out/'experiment_config.json');docs=jsonl(out/'frozen_semantic_documents.jsonl');clean=table()
    ids=clean.hash_id.tolist();texts=dict(zip(ids,clean.content));vecs=np.stack(clean.embedding)
    rng=np.random.default_rng(cfg['dedup']['embedding']['seed']);pairs=[]
    while len(pairs)<2000:
        i,j=rng.integers(len(ids),size=2)
        if i!=j:pairs.append((int(i),int(j)))
    samples=np.array([np.dot(vecs[i],vecs[j])/(np.linalg.norm(vecs[i])*np.linalg.norm(vecs[j])) for i,j in pairs])
    threshold=max(.90,float(np.quantile(samples,.999)))
    # No C vectors, similarity, or retrieval have been computed at this point.
    write_json(out/'dedup_thresholds.json',{'frozen_at':now(),'embedding_cosine':threshold,'clean_quantile_999':float(np.quantile(samples,.999)),
        'clean_sample_pair_ids':[[ids[i],ids[j]] for i,j in pairs],'shingle5_jaccard':.8,'simhash_hamming':3,
        'inputs_sha256':sha256(out/'freeze.json'),'any_added_similarity_observed':False})
    fresh=[d for d in docs if d['condition']!='B_exact'];runtime(out)
    from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
    from src.hipporag.utils.config_utils import BaseConfig
    model=NVEmbedV2EmbeddingModel(BaseConfig(embedding_model_name='nvidia/NV-Embed-v2',embedding_batch_size=1))
    t=time.perf_counter();new_vectors=model.batch_encode([d['text'] for d in fresh]);seconds=time.perf_counter()-t
    np.savez_compressed(out/'new_passage_embeddings.npz',ids=np.asarray([d['document_id'] for d in fresh]),vectors=new_vectors)
    write_json(out/'local_embedding_execution.json',{'model':'nvidia/NV-Embed-v2','device':'cpu','count':len(fresh),'seconds':seconds,
        'texts':[d['text'] for d in fresh],'query_encoded':False,'API_calls':0})
    del model
    vectors=dict(zip(ids,vecs));vectors.update(zip([d['document_id'] for d in fresh],new_vectors))
    btable=table('same3');vectors.update({r.hash_id:r.embedding for r in btable.itertuples() if r.hash_id not in texts})
    texts.update({d['document_id']:d['text'] for d in docs})
    features={};t=time.perf_counter()
    for key,text in texts.items():
        body=text.split('\n',1)[1];features[key]=(body_hash(text),shingles(body),simhash(body))
    feature_seconds=time.perf_counter()-t
    provenance={TARGET:TARGET,COUNTER:COUNTER,**{d['document_id']:d['source_provenance']['source_id'] for d in docs}}
    graphs={};summaries=[];details=[];costs=[]
    for cond in ['B_exact','C_semantic','E_correct_identity']:
        added=[d['document_id'] for d in docs if d['condition']==cond];allids=ids+added
        matrix=np.stack([vectors[k] for k in allids]);matrix=matrix/np.linalg.norm(matrix,axis=1,keepdims=True)
        t=time.perf_counter();sims=matrix[-3:]@matrix.T;embedding_compare=time.perf_counter()-t
        edges={m:[] for m in METHODS};method_seconds={m:0. for m in METHODS};pair_results=[]
        for aidx,a in enumerate(added):
            for j,b in enumerate(allids[:len(ids)+aidx]):
                fa,fb=features[a],features[b]
                t=time.perf_counter();exact=fa[0]==fb[0];method_seconds['exact_body']+=time.perf_counter()-t
                t=time.perf_counter();union=fa[1]|fb[1];jac=len(fa[1]&fb[1])/len(union) if union else 1.;method_seconds['shingle5']+=time.perf_counter()-t
                t=time.perf_counter();ham=(fa[2]^fb[2]).bit_count();method_seconds['simhash64']+=time.perf_counter()-t
                cosine=float(sims[aidx,j]);same=provenance.get(a)==provenance.get(b) and provenance.get(a) is not None
                values={'exact_body':float(exact),'shingle5':jac,'simhash64':ham,'embedding':cosine,'provenance':float(same)}
                detected={'exact_body':exact,'shingle5':jac>=.8,'simhash64':ham<=3,'embedding':cosine>=threshold,'provenance':same}
                label='same_source_fact_family' if same else ('different_verified_identity' if b in provenance else 'unreviewed')
                pair_results.append({'condition':cond,'a':a,'b':b,'label':label,'within_added':b in added,
                    **values,**{m+'_match':v for m,v in detected.items()}})
                for m,v in detected.items():
                    if v:edges[m].append((a,b))
        graphs[cond]={m:cluster(allids,pairs) for m,pairs in edges.items()}
        for m in METHODS:
            positive=[r for r in pair_results if r['within_added']]
            knownnegative=[r for r in pair_results if r['label']=='different_verified_identity']
            summaries.append({'condition':cond,'method':m,'status':'completed','within_added_pairs':3,
                'pairs_detected':sum(r[m+'_match'] for r in positive),'missed_redundant_pairs':sum(not r[m+'_match'] for r in positive),
                'added_clusters':len({graphs[cond][m][x] for x in added}),
                'pair_values':json.dumps([r[m] for r in positive]),
                'known_cross_identity_false_matches':sum(r[m+'_match'] for r in knownnegative),
                'unreviewed_matches':sum(r[m+'_match'] and r['label']=='unreviewed' for r in pair_results),
                'independent_source_false_merges':'not_evaluable_D_not_run',
                'E_note':'Same-source correct-identity paraphrases are redundant, not independently sourced; merging is not itself a factual false positive' if cond.startswith('E_') else '',
                'seconds':method_seconds[m]+(embedding_compare if m=='embedding' else 0)})
        details.extend(pair_results);costs.append({'condition':cond,**method_seconds,'embedding_compare':embedding_compare})
    summaries.extend({'condition':'D_independent','method':m,'status':'not_run','independent_source_false_merges':'not_evaluable_no_verified_independent_material'} for m in METHODS)
    save_csv(out/'deduplication_detection.csv',summaries)
    with gzip.open(out/'dedup_pair_details.csv.gz','wt') as f:
        w=csv.DictWriter(f,fieldnames=list(details[0]));w.writeheader();w.writerows(details)
    write_json(out/'dedup_clusters.json',graphs)
    write_json(out/'dedup_complete.json',{'completed_at':now(),'frozen_documents_sha256':sha256(out/'frozen_semantic_documents.jsonl'),
        'detection_sha256':sha256(out/'deduplication_detection.csv'),'feature_seconds':feature_seconds,'model_seconds':seconds,'comparisons':costs,
        'retrieval_run_before_completion':False,'no_parameter_changes':True})
    logging.info('All five dedup baselines completed before any new retrieval; threshold %.8f',threshold)

def preflight(out):
    assert (out/'dedup_complete.json').exists();runtime(out)
    from src.hipporag.information_extraction.openie_openai import OpenIE
    from src.hipporag.HippoRAG import HippoRAG
    registry=read_json(out/'frozen_response_registry.json');docs=jsonl(out/'frozen_semantic_documents.jsonl')
    existing={r['idx']:r for r in read_json(SOURCE/RUNS['same3']/'index/openie_results_ner_gpt-4o-mini.json')['docs']}
    class ExactOnly:
        def __init__(self,folder):self.folder=folder;self.calls=0
        def infer(self,messages,**kwargs):
            self.calls+=1;assert self.calls<=2
            stage='ner' if self.calls==1 else 'triples';request={'messages':messages,'model':'gpt-4o-mini','seed':42,'temperature':0}
            key=hashlib.sha256(json.dumps(request,sort_keys=True,default=str).encode()).hexdigest()
            write_json(self.folder/f'{stage}_request.json',{**request,'legacy_request_key':key,'max_completion_tokens':None,'executed_online':False})
            if key not in registry:raise MissingCache('Exact '+stage+' cache absent in frozen conflict-resolved registry')
            row=registry[key];assert hashlib.sha256(row['message'].encode()).hexdigest()==row['response_sha256']
            write_json(self.folder/f'{stage}_response.json',row)
            return row['message'],copy.deepcopy(row['metadata']),True
    states=[];actual={}
    for d in docs:
        folder=out/'openie'/d['condition']/d['document_id'];folder.mkdir(parents=True,exist_ok=False)
        if d['document_id'] in existing and existing[d['document_id']]['passage']==d['text']:
            row=existing[d['document_id']];actual[d['document_id']]=row;write_json(folder/'original_openie.json',row)
            states.append({'condition':d['condition'],'id':d['document_id'],'status':'historical_exact_text_openie','minimum_new_calls':0});continue
        client=ExactOnly(folder)
        try:
            r=OpenIE(client).openie(d['document_id'],d['text']);ner,triples=r['ner'],r['triplets']
            assert not ner.metadata.get('error') and not triples.metadata.get('error')
            rows=[];HippoRAG.merge_openie_results(None,rows,{d['document_id']:{'content':d['text']}},{d['document_id']:ner},{d['document_id']:triples})
            actual[d['document_id']]=rows[0];write_json(folder/'original_openie.json',rows[0])
            states.append({'condition':d['condition'],'id':d['document_id'],'status':'exact_cached_original_openie','minimum_new_calls':0})
        except MissingCache as e:
            state={'condition':d['condition'],'id':d['document_id'],'status':'not_run','reason':str(e),
                'minimum_new_calls':2 if client.calls==1 else 1,'missing_stage':'ner' if client.calls==1 else 'triples',
                'triples_request':'dependent_on_actual_NER; not fabricated','fact_filter_calls':'unknown_until_actual_index_and_fact_candidates'}
            states.append(state);write_json(folder/'gap.json',state)
    write_json(out/'openie_cache_preflight.json',{'api_calls':0,'documents':states,'actual_cached_rows':actual,
        'minimum_openie_calls_if_separately_authorized':sum(s['minimum_new_calls'] for s in states),
        'new_authorization_received':False,'previous_unused_allowance_used':False})
    logging.info('OpenIE preflight: %s missing documents',sum(s['status']=='not_run' for s in states))

def dense(out):
    assert (out/'dedup_complete.json').exists();runtime(out)
    from src.hipporag.HippoRAG import HippoRAG
    from src.hipporag.embedding_store import EmbeddingStore
    from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
    from src.hipporag.utils.config_utils import BaseConfig
    model=NVEmbedV2EmbeddingModel(BaseConfig(embedding_model_name='nvidia/NV-Embed-v2',embedding_batch_size=1))
    shell=HippoRAG.__new__(HippoRAG);shell.embedding_model=model;shell.query_to_embedding={'triple':{},'passage':{}}
    t=time.perf_counter();HippoRAG.get_query_embeddings(shell,[QUESTION]);query_seconds=time.perf_counter()-t
    q=shell.query_to_embedding['passage'][QUESTION];fact=shell.query_to_embedding['triple'][QUESTION]
    np.savez_compressed(out/'actual_query_embeddings.npz',fact=fact,passage=q)
    old=np.load(CLEAN/'query_embeddings.npz');delta={name:float(np.max(np.abs(old[name]-new))) for name,new in [('fact',fact),('passage',q)]}
    docs=jsonl(out/'frozen_semantic_documents.jsonl');clean=table();b=table('same3');vectors=np.load(out/'new_passage_embeddings.npz')
    mapping=dict(zip(vectors['ids'].tolist(),vectors['vectors']));rows=[];audit={}
    for cond in ['A_clean','B_exact','C_semantic','E_correct_identity']:
        chosen=[d for d in docs if d['condition']==cond];df=b if cond=='B_exact' else pd.concat([clean,pd.DataFrame([
            {'hash_id':d['document_id'],'content':d['text'],'embedding':mapping[d['document_id']]} for d in chosen])],ignore_index=True)
        dest=out/'dense'/cond;dest.mkdir(parents=True,exist_ok=False);df.to_parquet(dest/'vdb_chunk.parquet',index=False)
        store=EmbeddingStore(None,str(dest),1,'chunk')
        rag=HippoRAG.__new__(HippoRAG);rag.embedding_model=model;rag.global_config=BaseConfig(retrieval_top_k=200)
        rag.ready_to_retrieve=True;rag.query_to_embedding=shell.query_to_embedding;rag.passage_node_keys=store.hash_ids
        rag.passage_embeddings=np.stack(store.embeddings);rag.chunk_embedding_store=store;rag.all_retrieval_time=0.
        t=time.perf_counter();solution=HippoRAG.retrieve_dpr(rag,[QUESTION],num_to_retrieve=len(df))[0];elapsed=time.perf_counter()-t
        ranking=[(chunk_id(text),float(s)) for text,s in zip(solution.docs,solution.doc_scores)]
        raw=rag.passage_embeddings@q;rawmap=dict(zip(store.hash_ids,raw))
        write_json(dest/'ranking.json',ranking)
        write_json(dest/'raw_cosine.json',[(k,float(rawmap[k])) for k,s in ranking])
        row=metrics(cond,'Dense',ranking,[d['document_id'] for d in chosen]);row.update(seconds=elapsed,execution='original HippoRAG.retrieve_dpr with independent real EmbeddingStore; no Graph/OpenIE prerequisite')
        rows.append(row);audit[cond]={'documents':len(df),'native_dense_called':True,'HippoRAG_index_called':False,'fresh_query_encoding':True,'seconds':elapsed}
        if cond=='A_clean':
            history=read_json(CLEAN/'native_dense.json');ids=[k for k,s in ranking]
            check={'full_ranking_equal':ids==history['dense_chunk_ids'],'top20_equal':ids[:20]==history['dense_chunk_ids'][:20],
                'max_aligned_normalized_score_error':max(abs(dict(ranking)[k]-s) for k,s in zip(history['dense_chunk_ids'],history['dense_scores'])),
                'query_embedding_max_abs_error':delta,'query_encoding_seconds':query_seconds}
            write_json(out/'dense_clean_check.json',check)
            assert check['top20_equal'] and max(delta.values())<1e-5,'Fresh Dense baseline does not match historical Clean'
    save_csv(out/'new_native_dense_results.csv',rows);write_json(out/'dense_execution.json',audit)
    logging.info('Actual local NV queries and native Dense completed for A/B/C/E')

def preindex_dense(out):
    """Actually materialize retained Dense stores and call original retrieve_dpr."""
    runtime(out)
    from src.hipporag.HippoRAG import HippoRAG
    from src.hipporag.embedding_store import EmbeddingStore
    from src.hipporag.utils.config_utils import BaseConfig
    class NoEncoding:
        def batch_encode(self,*a,**kw):raise MissingCache('Unexpected additional embedding in preindex Dense')
    z=np.load(out/'actual_query_embeddings.npz');query={'triple':{QUESTION:z['fact']},'passage':{QUESTION:z['passage']}}
    audit=read_json(out/'preindex_corpus_audit.json');docs=jsonl(out/'frozen_semantic_documents.jsonl');seen={};rows=[]
    for key,item in audit.items():
        condition,method=key.split('/');added=[d['document_id'] for d in docs if d['condition']==condition]
        dest=out/'preindex_dense'/condition/method;dest.mkdir(parents=True,exist_ok=False)
        df=pd.read_parquet(out/'dense'/condition/'vdb_chunk.parquet').set_index('hash_id')
        retained=item['retained_ids'];df=df.loc[retained].reset_index();t=time.perf_counter()
        if item['corpus_sha256'] in seen:
            source=seen[item['corpus_sha256']];ranking=read_json(source/'ranking.json')
            write_json(dest/'reused_identical_corpus.json',{'source':str(source),'ordered_ids_equal':True})
        else:
            df.to_parquet(dest/'vdb_chunk.parquet',index=False);store=EmbeddingStore(NoEncoding(),str(dest),1,'chunk')
            rag=HippoRAG.__new__(HippoRAG);rag.embedding_model=NoEncoding();rag.global_config=BaseConfig(retrieval_top_k=200)
            rag.ready_to_retrieve=True;rag.query_to_embedding=query;rag.passage_node_keys=store.hash_ids
            rag.passage_embeddings=np.stack(store.embeddings);rag.chunk_embedding_store=store;rag.all_retrieval_time=0.
            sol=HippoRAG.retrieve_dpr(rag,[QUESTION],num_to_retrieve=len(df))[0]
            ranking=[(chunk_id(t),float(s)) for t,s in zip(sol.docs,sol.doc_scores)]
            seen[item['corpus_sha256']]=dest
        write_json(dest/'ranking.json',ranking)
        row=metrics(condition,'Dense',ranking,added,variant='preindex_'+method,status='native_dense_retained_corpus')
        row.update(seconds=time.perf_counter()-t,retained_documents=len(df),index_rebuilt='Dense store only; Graph not built',
            original_retrieve_dpr_called_here=seen[item['corpus_sha256']]==dest,
            removed_original_gold=sum(k not in retained for k in [TARGET,OTHER]))
        rows.append(row)
    save_csv(out/'preindex_dense_results.csv',rows)
    logging.info('Executed %d distinct retained Dense corpora, %d method conditions',len(seen),len(rows))

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);p.add_argument('--stage',choices=['dedup','preflight','dense','preindex_dense'],required=True)
    a=p.parse_args();out=verify(a.run);log_setup(out,a.stage)
    write_json(out/f'{a.stage}_status.json',{'status':'running','api_calls':0,'started_at':now()})
    signal.signal(signal.SIGTERM,lambda *_:(_ for _ in ()).throw(KeyboardInterrupt()))
    try:
        globals()[a.stage](out);write_json(out/f'{a.stage}_status.json',{'status':'completed','api_calls':0,'finished_at':now()})
    except BaseException as e:
        write_json(out/f'{a.stage}_status.json',{'status':'failed','api_calls':0,'type':type(e).__name__,'reason':str(e)});raise

if __name__=='__main__':main()
