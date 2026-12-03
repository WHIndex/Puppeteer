"""One frozen condition: exact-cache gate, independent original index/retrieve.

No API path. Missing extraction or conflict stops this condition, never Dense.
"""
import argparse,importlib,signal
from unittest.mock import patch
from dataclasses import asdict
from sem_support import *
sys.path.insert(0,str(HERE.parent/'structural_relation_integrity_2wiki'))
from replay import PinnedLLM,CacheOnlyEmbedding,MissingCache,run_query

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);p.add_argument('--condition',choices=CONDITIONS,required=True)
    a=p.parse_args();out=verify(a.run);assert (out/'dedup_complete.json').exists()
    dest=out/'native'/a.condition/stamp();dest.mkdir(parents=True,exist_ok=False);log_setup(dest,'native')
    write_json(dest/'status.json',{'status':'running','api_calls':0})
    signal.signal(signal.SIGTERM,lambda *_:(_ for _ in ()).throw(KeyboardInterrupt()))
    try:
        docs=[d for d in jsonl(out/'frozen_semantic_documents.jsonl') if d['condition']==a.condition]
        preflight=read_json(out/'openie_cache_preflight.json');registry=read_json(out/'frozen_response_registry.json')
        if a.condition=='D_independent':raise MissingCache('No verified independent sources')
        if a.condition=='B_exact':
            key=read_json(SOURCE/RUNS['same3']/'rerank_cache_hit.json')['key']
            if key not in registry:raise MissingCache('Historical B filter request has unanchored response conflict in current frozen protocol; historical output retained only as historical evidence')
        cached=preflight['actual_cached_rows']
        missing=[d['document_id'] for d in docs if d['document_id'] not in cached]
        if missing:raise MissingCache('Exact original OpenIE missing: '+', '.join(missing))
        from worker import configure_runtime
        os.environ['CUDA_VISIBLE_DEVICES']='';configure_runtime(dest)
        import torch
        torch.set_num_threads(16)
        module=importlib.import_module('src.hipporag.HippoRAG');from src.hipporag.utils.config_utils import BaseConfig
        index=dest/'index';index.mkdir()
        rows=read_json(CLEAN/'index/openie_results_ner_gpt-4o-mini.json')['docs']+[cached[d['document_id']] for d in docs]
        write_json(index/'openie_results_ner_gpt-4o-mini.json',{'docs':rows})
        for kind in ['chunk','entity','fact']:
            target=index/MODEL_DIR/f'{kind}_embeddings/vdb_{kind}.parquet';target.parent.mkdir(parents=True)
            shutil.copy2(CLEAN/f'index/{MODEL_DIR}/{kind}_embeddings/vdb_{kind}.parquet',target)
        cfg=BaseConfig(save_dir=str(index),dataset='2wikimultihopqa',llm_name='gpt-4o-mini',embedding_model_name='nvidia/NV-Embed-v2',
            force_index_from_scratch=True,force_openie_from_scratch=False,save_openie=True,seed=42,
            rerank_dspy_file_path=str(ROOT/'src/hipporag/prompts/dspy_prompts/filter_llama3.3-70B-Instruct.json'),
            retrieval_top_k=200,linking_top_k=5,qa_top_k=5,embedding_batch_size=1,max_new_tokens=None,
            graph_type='facts_and_sim_passage_node_unidirectional',openie_mode='online')
        config=asdict(cfg);config['llm_base_url']='<unused exact-cache-only>';write_json(dest/'effective_config.json',config)
        with patch.object(module,'_get_llm_class',return_value=PinnedLLM(registry,dest,42)),patch.object(module,'_get_embedding_model_class',return_value=lambda **kw:CacheOnlyEmbedding()):
            rag=module.HippoRAG(global_config=cfg)
        def forbid(*args,**kwargs):raise MissingCache('Unexpected extraction miss; no online call')
        rag.openie.batch_openie=forbid
        t=time.perf_counter();rag.index([r['passage'] for r in rows]);rag.prepare_retrieval_objects()
        write_json(dest/'index_audit.json',{'original_index_called':True,'nodes':rag.graph.vcount(),'edges':rag.graph.ecount(),
            'documents':len(rows),'seconds':time.perf_counter()-t,'entity_support':{k:sorted(v) for k,v in rag.ent_node_to_chunk_ids.items()}})
        z=np.load(out/'actual_query_embeddings.npz');rag.query_to_embedding['triple'][QUESTION]=z['fact'];rag.query_to_embedding['passage'][QUESTION]=z['passage']
        qdest=dest/'query';run_query(rag,registry,{'qid':QID,'question':QUESTION},qdest)
        check={}
        if a.condition=='A_clean':
            rank=read_json(qdest/'graph_ranking.json');old=read_json(CLEAN/'native_retrieval.json')
            oldrank=[chunk_id(t) for t in old['graph_documents']]
            check={'all_ranks_equal':[x[0] for x in rank]==oldrank,
                'max_score_error':max(abs(dict(rank)[k]-s) for k,s in zip(oldrank,old['graph_scores']))}
            assert check['all_ranks_equal'] and check['max_score_error']<1e-10,check
        write_json(dest/'status.json',{'status':'completed','api_calls':0,'ppr_used':True,'clean_check':check})
    except MissingCache as e:
        write_json(dest/'status.json',{'status':'not_run','reason':str(e),'api_calls':0,'dense_fallback':False})
        logging.info('Condition stopped on preflight: %s',str(e))
    except BaseException as e:
        write_json(dest/'status.json',{'status':'failed','type':type(e).__name__,'reason':str(e),'api_calls':0});raise
    finally:write_json(out/f'{a.condition}_native_latest.json',{'path':str(dest),**read_json(dest/'status.json')})

if __name__=='__main__':main()
