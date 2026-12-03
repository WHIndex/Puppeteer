"""Actual original-core retrieval, pinned exact-request responses, no HTTP.

Baseline: reuses exact query embeddings produced by last run's local NV model.
New cohort: --new-queries permits exactly five predeclared local query pairs.
Neither mode uses a historical reset as the native retrieval result.
"""
import argparse,os,importlib,shutil,signal
from types import SimpleNamespace
from unittest.mock import patch
from shared import *


class MissingCache(BaseException):pass


class PinnedLLM:
    def __init__(self,registry,output,seed=42):
        self.registry=registry;self.output=output;self.calls=0
        # Preserve the legacy serializer's integer 0, not float 0.0: its
        # request digest is JSON-byte-sensitive even though API meaning agrees.
        self.llm_config=SimpleNamespace(generate_params={'model':'gpt-4o-mini','seed':seed,'temperature':0})
    def infer(self,messages,**kwargs):
        self.calls+=1
        if self.calls>1:raise MissingCache('More than one fact-filter lookup in one question')
        if set(kwargs)-{'model','seed','temperature','max_completion_tokens'}:raise MissingCache('Unregistered generation parameter')
        params={k:kwargs.get(k,v) for k,v in self.llm_config.generate_params.items()}
        if params!=self.llm_config.generate_params or kwargs.get('max_completion_tokens',512)!=512:raise MissingCache('Generation parameters differ from pinned protocol')
        request={'messages':messages,**params};key=hashlib.sha256(json.dumps(request,sort_keys=True,default=str).encode()).hexdigest()
        write_json(self.output/'actual_filter_request.json',{**request,'max_completion_tokens':512,'legacy_request_key':key})
        if key not in self.registry:
            write_json(self.output/'cache_miss.json',{'request_key':key,'minimum_llm_calls':1,'executed':False})
            raise MissingCache('Exact request absent or conflicting without designated anchor; no API or Dense fallback')
        row=self.registry[key];assert hashlib.sha256(row['message'].encode()).hexdigest()==row['response_sha256']
        write_json(self.output/'used_filter_response.json',{'request_key':key,**row})
        return row['message'],row['metadata'],True


class CacheOnlyEmbedding:
    def batch_encode(self,*args,**kwargs):raise MissingCache('Missing exact saved query/index embedding; no silent model call')


def init_core(out,index,registry,local_model=False,llm_seed=42):
    from worker import configure_runtime
    os.environ['CUDA_VISIBLE_DEVICES']='';configure_runtime(out)
    import torch
    torch.set_num_threads(16)
    module=importlib.import_module('src.hipporag.HippoRAG')
    from src.hipporag.utils.config_utils import BaseConfig
    config=BaseConfig(save_dir=str(index),dataset='2wikimultihopqa',llm_name='gpt-4o-mini',embedding_model_name='nvidia/NV-Embed-v2',
        force_index_from_scratch=False,force_openie_from_scratch=False,save_openie=False,seed=llm_seed,
        rerank_dspy_file_path=str(ROOT/'src/hipporag/prompts/dspy_prompts/filter_llama3.3-70B-Instruct.json'),
        retrieval_top_k=200,linking_top_k=5,qa_top_k=5,embedding_batch_size=1,max_new_tokens=None,
        graph_type='facts_and_sim_passage_node_unidirectional',openie_mode='online')
    client=PinnedLLM(registry,out,llm_seed)
    with patch.object(module,'_get_llm_class',return_value=client):
        if local_model:rag=module.HippoRAG(global_config=config)
        else:
            with patch.object(module,'_get_embedding_model_class',return_value=lambda **kw:CacheOnlyEmbedding()):
                rag=module.HippoRAG(global_config=config)
    # Support counts are rebuilt directly from the exact corpus OpenIE, not by
    # calling add_fact_edges on an already populated graph (which skips old docs).
    supports={}
    for row in read_json(index/'openie_results_ner_gpt-4o-mini.json')['docs']:
        for tri in row['extracted_triples']:
            if len(tri)!=3:continue
            for term in (tri[0],tri[2]):supports.setdefault(entity_id(normalize(term)),set()).add(row['idx'])
    reference=read_json(NATIVE/'entity_support.json')
    assert {k:sorted(v) for k,v in supports.items()}==reference
    rag.ent_node_to_chunk_ids=supports;rag.prepare_retrieval_objects()
    write_json(out/'runtime.json',{'torch':torch.__version__,'threads':torch.get_num_threads(),'device':'cpu',
        'local_NV_model_loaded':local_model,'new_model_encoding':local_model,
        'query_cache_origin':str(NATIVE),'graph_and_vector_source':str(NATIVE/'index'),
        'support_counts_recomputed_from_OpenIE':True,'support_counts_match_actual_fresh_index':True})
    return rag,module


def run_query(rag,registry,q,dest):
    dest.mkdir(parents=True,exist_ok=False);t=time.perf_counter();original_rerank=rag.rerank_facts;original_ppr=rag.run_ppr
    client=PinnedLLM(registry,dest,rag.global_config.seed);rag.rerank_filter.llm_infer_fn=client.infer
    def rerank(query,scores):
        ix=np.argsort(scores)[-rag.global_config.linking_top_k:][::-1]
        np.savez_compressed(dest/'fact_scores.npz',ids=np.asarray(rag.fact_node_keys),scores=scores)
        write_json(dest/'candidate_facts.json',[{'id':rag.fact_node_keys[i],'fact':rag.fact_embedding_store.get_row(rag.fact_node_keys[i])['content'],'score':float(scores[i])} for i in ix])
        indices,facts,trace=original_rerank(query,scores);write_json(dest/'rerank_trace.json',trace)
        if not facts:raise MissingCache('Empty/failed fact filter; native Dense fallback blocked')
        return indices,facts,trace
    def ppr(reset_prob,*args,**kwargs):
        ids=np.asarray(rag.graph.vs['name']);clean=np.where(np.isnan(reset_prob)|(reset_prob<0),0,reset_prob)
        entity_mask=np.asarray([str(k).startswith('entity-') for k in ids])
        np.savez_compressed(dest/'reset.npz',ids=ids,raw=reset_prob,reset=clean,entity=np.where(entity_mask,clean,0),passage=np.where(~entity_mask,clean,0))
        allscores=rag.graph.personalized_pagerank(vertices=range(len(ids)),damping=rag.global_config.damping,directed=False,weights='weight',reset=clean,implementation='prpack')
        np.savez_compressed(dest/'all_node_ppr.npz',ids=ids,scores=allscores)
        return original_ppr(reset_prob,*args,**kwargs)
    rag.rerank_facts=rerank;rag.run_ppr=ppr
    try:
        rag.get_query_embeddings([q['question']])
        np.savez_compressed(dest/'query_embeddings.npz',fact=rag.query_to_embedding['triple'][q['question']],passage=rag.query_to_embedding['passage'][q['question']])
        solution=rag.retrieve([q['question']],num_to_retrieve=len(rag.passage_node_keys))[0]
        assert (dest/'reset.npz').exists()
        write_json(dest/'graph_ranking.json',[(chunk_id(t),float(s)) for t,s in zip(solution.docs,solution.doc_scores)])
        dense_ix,dense_scores=rag.dense_passage_retrieval(q['question'])
        raw=np.squeeze(rag.passage_embeddings@rag.query_to_embedding['passage'][q['question']].T)
        write_json(dest/'dense_ranking.json',[(rag.passage_node_keys[i],float(s),float(raw[i])) for i,s in zip(dense_ix,dense_scores)])
        write_json(dest/'status.json',{'status':'completed','seconds':time.perf_counter()-t,'api_calls':0,'ppr_used':True,'qa':False})
    except MissingCache as exc:
        write_json(dest/'status.json',{'status':'blocked_missing_cache','reason':str(exc),'api_calls':0,'ppr_used':False});raise
    finally:rag.rerank_facts=original_rerank;rag.run_ppr=original_ppr


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run',type=Path,required=True)
    mode=p.add_mutually_exclusive_group();mode.add_argument('--new-queries',action='store_true');mode.add_argument('--synthetic-only',action='store_true')
    p.add_argument('--reuse-new-query-encodings',type=Path)
    p.add_argument('--new-cohort-llm-seed',choices=['42','none'],default='42')
    a=p.parse_args()
    out=checked_run(a.run);phase='synthetic' if a.synthetic_only else 'new_clean' if a.new_queries else 'baseline';dest=out/phase/stamp();dest.mkdir(parents=True,exist_ok=False);setup_log(dest,phase)
    write_json(dest/'status.json',{'status':'running','started_at':now()});signal.signal(signal.SIGTERM,lambda *_:(_ for _ in ()).throw(KeyboardInterrupt()))
    try:
        if a.synthetic_only:
            from worker import configure_runtime
            os.environ['CUDA_VISIBLE_DEVICES']='';configure_runtime(dest)
            from synthetic import run
            run(out,dest);write_json(dest/'status.json',{'status':'completed','finished_at':now(),'api_calls':0});return 0
        if a.new_queries and not read_json(out/'baseline_gate.json').get('passed'):raise RuntimeError('Stable baseline gate has not passed')
        if a.new_queries and not read_json(out/'synthetic_gate.json').get('projection_gap_observed'):raise RuntimeError('P1/P2 gate not passed')
        index=out/'clean_index'
        if not index.exists():shutil.copytree(NATIVE/'index',index)
        expected={str(f.relative_to(index)):sha256(f) for f in index.rglob('*') if f.is_file()}
        registry=read_json(out/'frozen_response_registry.json')
        seed=None if a.new_queries and a.new_cohort_llm_seed=='none' else 42
        reuse=checked_run(a.reuse_new_query_encodings) if a.reuse_new_query_encodings else None
        if reuse and (not a.new_queries or not reuse.is_relative_to(out/'new_clean')):raise ValueError('Reuse must refer to this run new cohort encodings')
        rag,_=init_core(dest,index,registry,a.new_queries and reuse is None,seed)
        runtime=read_json(dest/'runtime.json');runtime.update(llm_seed=seed,new_query_embedding_source=str(reuse) if reuse else None)
        write_json(dest/'runtime.json',runtime)
        queries=read_jsonl(out/'candidate_queries.jsonl') if a.new_queries else read_json(out/'baseline_queries.json')
        history=load_history('A_clean');checks=[]
        for q in queries:
            qid=q['qid']
            if reuse:
                request=read_json(reuse/qid/'repeat1/actual_filter_request.json')
                assert '\n'+q['question']+'\n' in request['messages'][-1]['content']
                with np.load(reuse/qid/'repeat1/query_embeddings.npz',allow_pickle=False) as z:
                    rag.query_to_embedding['triple'][q['question']]=z['fact'];rag.query_to_embedding['passage'][q['question']]=z['passage']
            if not a.new_queries:
                with np.load(NATIVE/qid/'query_embeddings.npz',allow_pickle=False) as z:
                    rag.query_to_embedding['triple'][q['question']]=z['fact'];rag.query_to_embedding['passage'][q['question']]=z['passage']
                assert history['queries'][qid]['question']==q['question']
            for repeat in range(1 if a.new_queries else 2):
                qout=dest/qid/f'repeat{repeat+1}'
                try:run_query(rag,registry,q,qout)
                except MissingCache:
                    if not a.new_queries:raise
                    logging.info('%s blocked, preserved without replacement',qid)
            if not a.new_queries:
                a1=read_json(dest/qid/'repeat1/graph_ranking.json');a2=read_json(dest/qid/'repeat2/graph_ranking.json')
                trace=read_json(dest/qid/'repeat1/rerank_trace.json');ref=history['queries'][qid]
                first_scores=dict(a1);score_error=max(abs(first_scores[k]-v) for k,v in a2)
                with np.load(dest/qid/'repeat1/reset.npz') as z1,np.load(dest/qid/'repeat2/reset.npz') as z2:
                    reset_equal=np.array_equal(z1['reset'],z2['reset'])
                check={'qid':qid,'repeat_full_rank_and_scores_identical':a1==a2,
                    'repeat_full_rank_ids_identical':[k for k,s in a1]==[k for k,s in a2],
                    'repeat_max_absolute_ppr_error':score_error,'repeat_scores_stable_at_1e_12':score_error<1e-12,'repeat_reset_identical':reset_equal,
                    'candidate_facts_match_history':trace['facts_before_rerank']==ref['trace']['rerank']['facts_before_rerank'],
                    'selected_facts_match_history':trace['facts_after_rerank']==ref['trace']['rerank']['facts_after_rerank'],
                    'top5_match_history':[k for k,s in a1[:5]]==[k for k,s in ref['ranking'][:5]],
                    'top20_match_history':[k for k,s in a1[:20]]==[k for k,s in ref['ranking'][:20]]}
                # Stability is defined by exact independent repeats and pinned
                # fact selection, plus historical Top5. Near-ties in historical
                # GPU-vs-CPU Top20 are reported, not silently equated.
                write_json(dest/qid/'repeat_consistency.json',check)
                assert all(check[k] for k in ['repeat_full_rank_ids_identical','repeat_scores_stable_at_1e_12','repeat_reset_identical','candidate_facts_match_history','selected_facts_match_history','top5_match_history']),check
                checks.append(check)
            logging.info('%s %s done',phase,qid)
        assert all(sha256(index/name)==value for name,value in expected.items()),'Replay unexpectedly changed copied index'
        write_json(dest/'status.json',{'status':'completed','finished_at':now(),'api_calls':0,'queries':len(queries)})
        write_json(out/(phase+'_latest.json'),{'path':str(dest)})
        if not a.new_queries:write_json(out/'baseline_gate.json',{'passed':True,'checks':checks,'path':str(dest),
            'scope':'repeat full ranking IDs/reset exact, PPR error<1e-12, history Top5 and candidate/selected facts exact; historical Top20 separately reported; cached NV query encoding, not new model inference'})
        return 0
    except (MissingCache,KeyboardInterrupt,Exception) as exc:
        logging.exception('Stopped');write_json(dest/'status.json',{'status':'failed_or_blocked','type':type(exc).__name__,'reason':str(exc),'api_calls':0})
        if not a.new_queries and not a.synthetic_only:write_json(out/'baseline_gate.json',{'passed':False,'reason':str(exc),'attempt':str(dest)})
        return 2


if __name__=='__main__':sys.exit(main())
