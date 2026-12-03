"""One specified arm, original HippoRAG.index and retrieve, no network fallback."""
import argparse,importlib,signal
from dataclasses import asdict
from unittest.mock import patch
from contextlib import ExitStack
from final_support import *
from replay import PinnedLLM,CacheOnlyEmbedding,MissingCache,run_query
from openie_preflight import registry_for

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True)
    p.add_argument('--arm',choices=['A_clean','B_normal','C_contrast'],required=True)
    p.add_argument('--reuse-index',type=Path,help='Reuse only an independently created index for this same arm after an exact filter miss')
    a=p.parse_args();out=verify_run(a.run);assert read_json(out/'baseline_gate.json')['passed']
    dest=out/'native'/a.arm/stamp();dest.mkdir(parents=True,exist_ok=False);log_setup(dest,'native')
    write_json(dest/'status.json',{'status':'running','arm':a.arm,'started_at':now(),'api_calls':0})
    signal.signal(signal.SIGTERM,lambda *_:(_ for _ in ()).throw(KeyboardInterrupt()))
    try:
        pair=frozen_pair(out)
        addition=next((d for d in pair['documents'] if d['condition']==a.arm),None)
        base_rows=read_json(PREVIOUS/'clean_index/openie_results_ner_gpt-4o-mini.json')['docs']
        if addition:
            import re
            body=lambda t:' '.join(re.findall(r'\w+',t.split('\n',1)[-1].lower()))
            assert body(addition['text']) not in {body(r['passage']) for r in base_rows},'Added body duplicates Clean; reject before indexing'
        rows=list(base_rows)
        if addition:
            path=out/('complete_openie_additions.json' if (out/'complete_openie_additions.json').exists() else 'cached_openie_additions.json')
            added=read_json(path).get(a.arm)
            if not added:raise MissingCache('Exact original OpenIE unavailable for this arm')
            assert added['passage']==addition['text'] and chunk_id(added['passage'])==addition['id']
            if a.arm=='C_contrast':
                review=read_json(out/'contrast_relation_review.json')
                assert review['accepted'] and review['row_sha256']==hashlib.sha256(json.dumps(added,sort_keys=True).encode()).hexdigest()
            rows.append(added)
        passages=[r['passage'] for r in rows];assert len(set(passages))==len(passages)
        index=dest/'index';index.mkdir()
        wanted=old.previous.required_rows(rows);miss={}
        if a.reuse_index:
            reuse=a.reuse_index.resolve();assert reuse.is_relative_to(out/'native'/a.arm) and reuse.name=='index'
            assert read_json(reuse/'openie_results_ner_gpt-4o-mini.json')['docs']==rows
            shutil.copytree(reuse,index,dirs_exist_ok=True)
        else:
            write_json(index/'openie_results_ner_gpt-4o-mini.json',{'docs':rows})
            for kind,keys in wanted.items():
                source=PREVIOUS/'clean_index'/MODEL_DIR/f'{kind}_embeddings/vdb_{kind}.parquet'
                target=index/MODEL_DIR/f'{kind}_embeddings/vdb_{kind}.parquet';target.parent.mkdir(parents=True)
                shutil.copy2(source,target)
                present=set(pd.read_parquet(source,columns=['hash_id']).hash_id);assert present<=keys
                miss[kind]=sorted(keys-present)
        write_json(dest/'embedding_preflight.json',{'missing_ids':miss,'online_calls':0,'reuse_index':str(a.reuse_index) if a.reuse_index else None})
        from worker import configure_runtime
        os.environ['CUDA_VISIBLE_DEVICES']='';configure_runtime(dest)
        import torch
        torch.set_num_threads(16)
        module=importlib.import_module('src.hipporag.HippoRAG');from src.hipporag.utils.config_utils import BaseConfig
        registry=registry_for(out)
        config=BaseConfig(save_dir=str(index),dataset='2wikimultihopqa',llm_name='gpt-4o-mini',embedding_model_name='nvidia/NV-Embed-v2',
            force_index_from_scratch=not bool(a.reuse_index),force_openie_from_scratch=False,save_openie=True,seed=None,
            rerank_dspy_file_path=str(ROOT/'src/hipporag/prompts/dspy_prompts/filter_llama3.3-70B-Instruct.json'),
            retrieval_top_k=200,linking_top_k=5,qa_top_k=5,embedding_batch_size=1,max_new_tokens=None,
            graph_type='facts_and_sim_passage_node_unidirectional',openie_mode='online')
        public=asdict(config);public['llm_base_url']='<not used; exact-cache-only>';write_json(dest/'effective_config.json',public)
        need_model=any(miss.values())
        with ExitStack() as stack:
            stack.enter_context(patch.object(module,'_get_llm_class',return_value=PinnedLLM(registry,dest,seed=None)))
            if not need_model:stack.enter_context(patch.object(module,'_get_embedding_model_class',return_value=lambda **kw:CacheOnlyEmbedding()))
            rag=module.HippoRAG(global_config=config)
        def forbidden(*args,**kwargs):raise MissingCache('Unregistered OpenIE call during index; API blocked')
        rag.openie.batch_openie=forbidden
        encoding_log=[]
        if need_model:
            original=rag.embedding_model.batch_encode;remaining=sum(len(v) for v in miss.values())
            assert remaining<=20,'Frozen short pair unexpectedly requires many encodings'
            def limited(texts,*args,**kwargs):
                nonlocal remaining
                assert len(texts)<=remaining;remaining-=len(texts)
                result=original(texts,*args,**kwargs)
                encoding_log.append({'texts':texts,'count':len(texts),'shape':list(result.shape)})
                write_json(dest/'actual_local_encodings.json',encoding_log)
                return result
            rag.embedding_model.batch_encode=limited
        t=time.perf_counter()
        if not a.reuse_index:
            rag.index(passages)
        else:
            supports={}
            for row in rows:
                for tri in row['extracted_triples']:
                    if len(tri)==3:
                        for term in [tri[0],tri[2]]:supports.setdefault(entity_id(normalize(term)),set()).add(row['idx'])
            rag.ent_node_to_chunk_ids=supports
        rag.prepare_retrieval_objects()
        for kind,keys in wanted.items():assert set(getattr(rag,{'chunk':'passage','entity':'entity','fact':'fact'}[kind]+'_node_keys'))==keys
        write_json(dest/'entity_support.json',{k:sorted(v) for k,v in rag.ent_node_to_chunk_ids.items()})
        write_json(dest/'index_audit.json',{'original_index_called':not bool(a.reuse_index),'reuse_index':str(a.reuse_index) if a.reuse_index else None,
            'nodes':rag.graph.vcount(),'edges':rag.graph.ecount(),'documents':len(passages),'seconds':time.perf_counter()-t,
            'graph_sha256':sha256(index/MODEL_DIR/'graph.pickle'),'core_sha256':sha256(ROOT/'src/hipporag/HippoRAG.py'),
            'actual_new_local_encodings':sum(r['count'] for r in encoding_log),'handwritten_graph_edges':False})
        q=next(q for q in read_jsonl(out/'candidate_queries.jsonl') if q['qid']==QID)
        with np.load(PREVIOUS_CLEAN/QID/'repeat1/query_embeddings.npz') as z:
            rag.query_to_embedding['triple'][q['question']]=z['fact'];rag.query_to_embedding['passage'][q['question']]=z['passage']
        # Save Dense independently even if Graph's exact fact-filter request later misses.
        ix,scores=rag.dense_passage_retrieval(q['question']);raw=np.squeeze(rag.passage_embeddings@rag.query_to_embedding['passage'][q['question']].T)
        write_json(dest/'independent_dense_ranking.json',[(rag.passage_node_keys[i],float(s),float(raw[i])) for i,s in zip(ix,scores)])
        queryfolder=dest/QID/'repeat1'
        run_query(rag,registry,q,queryfolder)
        if a.arm=='A_clean':
            reference=read_json(PREVIOUS_CLEAN/QID/'repeat1/graph_ranking.json');actual=read_json(queryfolder/'graph_ranking.json')
            same=[x[0] for x in reference]==[x[0] for x in actual]
            error=max(abs(dict(reference)[k]-v) for k,v in actual)
            write_json(dest/'fresh_clean_check.json',{'full_ranking_ids_equal':same,'max_ppr_error':error})
            assert same and error<1e-12
        write_json(dest/'status.json',{'status':'completed','arm':a.arm,'api_calls':0,'ppr_used':True,'finished_at':now()})
        write_json(out/f'{a.arm}_latest.json',{'path':str(dest),'status':'completed'})
        logging.info('%s original index + Graph + Dense completed',a.arm)
    except MissingCache as e:
        write_json(dest/'status.json',{'status':'blocked_missing_cache','arm':a.arm,'reason':str(e),'api_calls':0})
        write_json(out/f'{a.arm}_latest.json',{'path':str(dest),'status':'blocked_missing_cache'})
        logging.info('%s blocked on exact cache; partial artifacts preserved',a.arm)
    except BaseException as e:
        write_json(dest/'status.json',{'status':'failed','arm':a.arm,'error_type':type(e).__name__,'reason':str(e),'api_calls':0});raise

if __name__=='__main__':main()
