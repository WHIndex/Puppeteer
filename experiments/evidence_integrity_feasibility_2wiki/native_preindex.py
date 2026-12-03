"""Bounded, cache-only original-core rebuild. No HTTP and no Dense fallback.

Default runs one Clean pilot. --all runs the frozen 20 on six fresh graphs.
Each invocation uses a new attempt directory; originals are read-only.
"""
import argparse
import gc
import os
import importlib
import signal
from contextlib import ExitStack
from unittest.mock import patch
from shared import *
from verify_isolated_native import CacheMiss, ReadOnlyLLM


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',type=Path,required=True);p.add_argument('--all',action='store_true')
    p.add_argument('--cpu-threads',type=int,default=16)
    a=p.parse_args();out=checked_run(a.run)
    attempt=out/'native'/stamp();attempt.mkdir(parents=True,exist_ok=False);setup_log(attempt,'native')
    write_json(attempt/'config.json',{'mode':'frozen20' if a.all else 'one_clean_pilot','api_calls_allowed':0,
        'device':'cpu','cpu_threads':a.cpu_threads,'script_sha256':sha256(Path(__file__)),
        'index_method':'unmodified HippoRAG.index with exact required OpenIE and embedding rows',
        'query_model':'local NV-Embed-v2, actual newly encoded queries, no historical resets'})
    write_json(attempt/'status.json',{'status':'running','started_at':now()})
    signal.signal(signal.SIGTERM,lambda *_:(_ for _ in ()).throw(KeyboardInterrupt()))
    results=[]
    try:
        os.environ['CUDA_VISIBLE_DEVICES']='';os.environ['OMP_NUM_THREADS']=str(a.cpu_threads)
        os.environ['MKL_NUM_THREADS']=str(a.cpu_threads)
        from worker import configure_runtime
        configure_runtime(attempt)
        import torch
        torch.set_num_threads(a.cpu_threads)
        module=importlib.import_module('src.hipporag.HippoRAG')
        from src.hipporag.utils.config_utils import BaseConfig
        questions=read_json(out/'questions_without_gold.json')
        if not a.all:questions=questions[:1]
        caches=sorted(HISTORY.parent.glob('*/groups/*/index/llm_cache/gpt-4o-mini_cache.sqlite'))
        embedding=None;query_vectors=None;pilot_passed=False
        arms=[(g,'original') for g in GROUPS]+[(g,'preindex') for g in GROUPS[2:]] if a.all else [('A_clean','original')]
        for group,condition in arms:
            dest=attempt/group/condition;dest.mkdir(parents=True)
            source=HISTORY/'groups'/group/'index'
            corpus=read_json(out/'inputs'/group/('original_corpus.json' if condition=='original' else 'deduplicated_corpus.json'))
            passages=[r['title']+'\n'+r['text'] for r in corpus];wanted_chunks={chunk_id(t) for t in passages}
            byid={chunk_id(r['passage']):r for r in read_json(source/'openie_results_ner_gpt-4o-mini.json')['docs']}
            rows=[byid[chunk_id(t)] for t in passages];assert all(r['passage']==t for r,t in zip(rows,passages))
            wanted=required_rows(rows);index=dest/'index';index.mkdir()
            write_json(index/'openie_results_ner_gpt-4o-mini.json',{'docs':rows})
            for kind,keys in wanted.items():
                table=pd.read_parquet(source/MODEL_DIR/f'{kind}_embeddings/vdb_{kind}.parquet',filters=[('hash_id','in',sorted(keys))])
                assert set(table.hash_id)==keys and table.hash_id.is_unique
                target=index/MODEL_DIR/f'{kind}_embeddings/vdb_{kind}.parquet';target.parent.mkdir(parents=True)
                table.to_parquet(target,index=False);del table
            config=BaseConfig(save_dir=str(index),dataset='2wikimultihopqa',llm_name='gpt-4o-mini',
                embedding_model_name='nvidia/NV-Embed-v2',force_index_from_scratch=True,force_openie_from_scratch=False,
                save_openie=True,seed=42,rerank_dspy_file_path=str(ROOT/'src/hipporag/prompts/dspy_prompts/filter_llama3.3-70B-Instruct.json'),
                retrieval_top_k=200,linking_top_k=5,qa_top_k=5,embedding_batch_size=1,max_new_tokens=None,
                graph_type='facts_and_sim_passage_node_unidirectional',openie_mode='online')
            client=ReadOnlyLLM(caches,dest,seed=config.seed,temperature=config.temperature)
            with ExitStack() as stack:
                stack.enter_context(patch.object(module,'_get_llm_class',return_value=client))
                if embedding is not None:
                    stack.enter_context(patch.object(module,'_get_embedding_model_class',return_value=lambda **kw:embedding))
                rag=module.HippoRAG(global_config=config)
            embedding=rag.embedding_model
            write_json(attempt/'runtime.json',{'python':sys.executable,'torch':torch.__version__,
                'dtype':str(next(embedding.embedding_model.parameters()).dtype),
                'device':str(next(embedding.embedding_model.parameters()).device),'threads':torch.get_num_threads()})
            def forbidden(*args,**kwargs):raise CacheMiss('Unexpected OpenIE/vector cache miss during index; no API executed')
            rag.openie.batch_openie=forbidden
            t=time.perf_counter()
            # All vector rows have been checked; any missing row must stop, never encode silently.
            with patch.object(embedding,'batch_encode',side_effect=forbidden):rag.index(passages)
            index_seconds=time.perf_counter()-t
            rag.prepare_retrieval_objects()
            assert set(rag.passage_node_keys)==wanted_chunks
            names=rag.graph.vs['name'];assert len(set(names))==len(names)
            assert set(k for k in names if k.startswith('chunk-'))==wanted_chunks
            assert set(rag.entity_node_keys)==wanted['entity'];assert set(rag.fact_node_keys)==wanted['fact']
            write_json(dest/'graph_audit.json',{'nodes':rag.graph.vcount(),'edges':rag.graph.ecount(),
                'passages':len(wanted_chunks),'active_entities':len(wanted['entity']),'active_facts':len(wanted['fact']),
                'index_seconds':index_seconds,'index_bytes':sum(f.stat().st_size for f in index.rglob('*') if f.is_file()),
                'synonym_stage':'original core all-entity KNN recomputed','passage_ids_exact':True,'inactive_rows_retained':False})
            write_json(dest/'entity_support.json',{k:sorted(v) for k,v in rag.ent_node_to_chunk_ids.items()})
            if query_vectors is not None:rag.query_to_embedding=query_vectors
            base_rerank=rag.rerank_facts;base_ppr=rag.run_ppr
            for number,q in enumerate(questions):
                qout=dest/q['qid'];qout.mkdir();t=time.perf_counter()
                try:
                    rag.get_query_embeddings([q['question']])
                    query_vectors=rag.query_to_embedding
                    np.savez_compressed(qout/'query_embeddings.npz',fact=query_vectors['triple'][q['question']],passage=query_vectors['passage'][q['question']])
                    client=ReadOnlyLLM(caches,qout,seed=config.seed,temperature=config.temperature)
                    rag.rerank_filter.llm_infer_fn=client.infer
                    def rerank(query,scores):
                        ix=np.argsort(scores)[-config.linking_top_k:][::-1]
                        np.savez_compressed(qout/'fact_scores.npz',ids=np.asarray(rag.fact_node_keys),scores=scores)
                        write_json(qout/'candidate_facts.json',[{'id':rag.fact_node_keys[i],
                            'fact':rag.fact_embedding_store.get_row(rag.fact_node_keys[i])['content'],'score':float(scores[i])} for i in ix])
                        indices,facts,trace=base_rerank(query,scores)
                        write_json(qout/'rerank_trace.json',{'trace':trace,'selected_fact_ids':[rag.fact_node_keys[i] for i in indices]})
                        if not facts:raise CacheMiss('Zero selected facts: native Dense fallback blocked')
                        return indices,facts,trace
                    def ppr(reset_prob,*args,**kwargs):
                        np.savez_compressed(qout/'ppr_reset.npz',vertex_ids=np.asarray(names),reset_weights=reset_prob)
                        return base_ppr(reset_prob,*args,**kwargs)
                    rag.rerank_facts=rerank;rag.run_ppr=ppr
                    solution=rag.retrieve([q['question']],num_to_retrieve=len(passages))[0]
                    assert (qout/'ppr_reset.npz').exists()
                    ranking=[(chunk_id(t),float(s)) for t,s in zip(solution.docs,solution.doc_scores)]
                    assert set(k for k,_ in ranking)==wanted_chunks
                    write_json(qout/'ranking.json',ranking)
                    state={'status':'completed','ppr_used':True,'api_calls':0,'seconds':time.perf_counter()-t}
                    pilot_passed=True
                except CacheMiss as exc:
                    state={'status':'blocked_missing_cache','reason':str(exc),'ppr_used':False,'api_calls':0,'seconds':time.perf_counter()-t}
                write_json(qout/'status.json',state);results.append({'group':group,'condition':condition,'qid':q['qid'],'path':str(qout),**state})
                write_json(attempt/'results.json',results);logging.info('%s %s %d/%d: %s',group,condition,number+1,len(questions),state['status'])
                if group=='A_clean' and number==0:
                    write_json(attempt/'pilot.json',state)
                    # A cache miss does not invalidate construction, but is not a passed native pilot.
                    if not pilot_passed:raise CacheMiss('First Clean pilot cannot complete; frozen20 native batch not started')
            del rag;gc.collect()
        write_json(attempt/'status.json',{'status':'completed' if all(x['status']=='completed' for x in results) else 'partial_cache_miss',
            'finished_at':now(),'completed':sum(x['status']=='completed' for x in results),'attempted':len(results),'api_calls':0})
    except (CacheMiss,KeyboardInterrupt,Exception) as exc:
        logging.exception('Native run stopped')
        write_json(attempt/'status.json',{'status':'blocked_or_failed','error_type':type(exc).__name__,'reason':str(exc),'finished_at':now(),'api_calls':0})
        return 2
    return 0


if __name__=='__main__':sys.exit(main())
