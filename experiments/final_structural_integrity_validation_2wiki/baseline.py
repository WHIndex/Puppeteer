"""Recompute original native retrieval for all five fixed Clean questions."""
import argparse,signal
from final_support import *
from replay import init_core,run_query
from analyze import gold_documents

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=verify_run(a.run)
    dest=out/'baseline'/stamp();dest.mkdir(parents=True,exist_ok=False);log_setup(dest,'baseline')
    write_json(dest/'status.json',{'status':'running','started_at':now()})
    signal.signal(signal.SIGTERM,lambda *_:(_ for _ in ()).throw(KeyboardInterrupt()))
    try:
        index=dest/'index';shutil.copytree(PREVIOUS/'clean_index',index)
        registry=read_json(out/'frozen_response_registry.json');rag,_=init_core(dest,index,registry,local_model=False,llm_seed=None)
        rows=[];labels=read_json(out/'evaluation_labels.json')
        for q in read_jsonl(out/'candidate_queries.jsonl'):
            qid=q['qid'];reference=PREVIOUS_CLEAN/qid/'repeat1'
            with np.load(reference/'query_embeddings.npz') as z:
                rag.query_to_embedding['triple'][q['question']]=z['fact'];rag.query_to_embedding['passage'][q['question']]=z['passage']
            folder=dest/qid/'repeat1';run_query(rag,registry,q,folder)
            ranking=read_json(folder/'graph_ranking.json');oldrank=read_json(reference/'graph_ranking.json')
            error=max(abs(v-w) for (_,v),(_,w) in zip(ranking,oldrank));sameids=[x[0] for x in ranking]==[x[0] for x in oldrank]
            assert sameids and error<=1e-12
            with np.load(folder/'reset.npz') as x,np.load(reference/'reset.npz') as y:
                resetchecks={k:bool(np.array_equal(x[k],y[k])) for k in ['ids','entity','passage','reset']}
            assert all(resetchecks.values())
            trace=read_json(folder/'rerank_trace.json');assert trace==read_json(reference/'rerank_trace.json')
            req=read_json(folder/'actual_filter_request.json');assert req==read_json(reference/'actual_filter_request.json') and req['seed'] is None
            gold=gold_documents(labels[qid]);texts=set(rag.chunk_embedding_store.get_all_texts())
            assert all(t in texts and chunk_id(t)==k for k,t in gold.items())
            rows.append({'qid':qid,'full_rank_ids_equal':sameids,'max_ppr_error':error,'reset_equal':resetchecks,
                'exact_filter_request_equal':True,'candidate_and_selected_facts_equal':True,'gold_ids_verified':list(gold)})
        write_json(dest/'baseline_checks.json',rows);write_json(dest/'status.json',{'status':'completed','queries':5,'api_calls':0})
        write_json(out/'baseline_gate.json',{'passed':True,'path':str(dest),'checks':rows,'tolerance':1e-12})
        logging.info('All five original Clean rankings, fact selection, entity/passage resets and gold IDs reproduced')
    except BaseException as e:
        write_json(dest/'status.json',{'status':'failed','type':type(e).__name__,'reason':str(e)});raise

if __name__=='__main__':main()
