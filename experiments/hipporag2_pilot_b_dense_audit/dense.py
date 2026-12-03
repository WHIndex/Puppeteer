"""Local NV query encoding + native independent Dense ranking. No Reader, graph or LLM client."""
import argparse,gc,os,subprocess,sys,time,types
from common import *

def gpu_check(index):
    r=subprocess.run(['nvidia-smi','--query-gpu=index,uuid,memory.free,memory.total,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True)
    vals=next([v.strip() for v in line.split(',')] for line in r.stdout.splitlines() if int(line.split(',')[0])==index)
    assert int(vals[2])>=49152 and int(vals[4])<=30,('INSUFFICIENT_GPU_RESOURCE',vals)
    return {'index':index,'uuid':vals[1],'free_MiB':int(vals[2]),'total_MiB':int(vals[3]),'utilization_percent':int(vals[4]),'at':now(),'torch_allocator_cap_MiB':40960}

def main(out,gpu):
    audit=read(out/'cache_consistency_decision.json');assert audit['all_original_fact_and_passage_vectors_identical_across_conditions']
    assert not (out/'dense_retrieval_results.jsonl').exists(),'Preserve existing outputs; do not overwrite'
    runtime=gpu_check(gpu);write(out/'gpu_before.json',runtime)
    os.environ['CUDA_VISIBLE_DEVICES']=str(gpu)
    for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='16'
    for k in ['OPENAI_API_KEY','OPENAI_BASE_URL','AZURE_OPENAI_API_KEY']:os.environ.pop(k,None)
    sys.path.insert(0,str(ROOT/'scripts'));from runtime_paths import configure
    configure()
    # Fail closed on ANY HTTP invocation, even for accidental model-download attempts.
    import requests,httpx
    blocked=[]
    def no_http(*args,**kwargs):
        blocked.append({'at':now(),'type':'HTTP_BLOCKED_WITHOUT_SENDING'})
        raise RuntimeError('This retrieval-only stage forbids all HTTP calls')
    requests.sessions.Session.request=no_http;httpx.Client.send=no_http;httpx.AsyncClient.send=no_http
    import numpy as np
    import pyarrow.parquet as pq
    import torch
    torch.set_num_threads(16);assert torch.cuda.is_available()
    torch.cuda.set_per_process_memory_fraction(40960/runtime['total_MiB'],0)
    started=time.time()
    source=read(out/'source_validation.json')
    for p,want in source['hashes'].items():
        if '/src/hipporag/' in p:assert sha(p)==want
    cache=ROOT/'data/hf_cache/hub/models--nvidia--NV-Embed-v2';revision=(cache/'refs/main').read_text().strip();snapshot=cache/'snapshots'/revision
    model_files=[]
    for p in sorted(snapshot.iterdir()):
        if not p.is_file():continue
        h=sha(p);blob=p.resolve().name
        if len(blob)==64:assert blob==h,('model blob content mismatch',p)
        model_files.append({'path':str(p),'resolved_blob':str(p.resolve()),'size':p.stat().st_size,'sha256':h})
    write(out/'model_validation.json',{'name':'nvidia/NV-Embed-v2','local_revision':revision,'files':model_files,
        'offline_mode':True,'historical_Graph_config':source['configs']['clean'],
        'historical_weight_hash_limit':'Pilot B did not archive per-shard model hashes. Same project-local cache and model/config are used; present bytes verified now, historical per-shard hash attestation unavailable.'})
    sys.path.insert(0,str(ROOT))
    from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
    from src.hipporag.utils.config_utils import BaseConfig
    from src.hipporag.prompts.linking import get_query_instruction
    cfg=BaseConfig(**source['configs']['clean']);cfg.save_dir=str(out/'no_index_created')
    model=NVEmbedV2EmbeddingModel(global_config=cfg);model.embedding_config.encode_params['num_workers']=16
    manifest=read(RUN/'frozen_target_manifest.json');qs={q['qid']:q for q in manifest['questions']};tasks=read(RUN/'stages/graph.completed.json')['tasks']
    qids=next(t['qids'] for t in tasks if t['condition']=='clean');assert len(qids)==len(set(qids))==6
    embeddings=[];timings=[];instruction=get_query_instruction('query_to_passage')
    assert instruction==read(out/'analysis_protocol.json')['instruction']
    (out/'query_embeddings').mkdir()
    with torch.inference_mode():
        for qid in qids:
            start=time.time();v=model.batch_encode([qs[qid]['question']],instruction=instruction,norm=True)[0]
            assert v.shape==(4096,) and np.isfinite(v).all() and abs(np.linalg.norm(v)-1)<1e-5
            np.save(out/'query_embeddings'/f'{qid}.npy',v);embeddings.append(v)
            timings.append({'qid':qid,'question':qs[qid]['question'],'seconds':time.time()-start,'embedding_sha256':sha(out/'query_embeddings'/f'{qid}.npy'),'norm':float(np.linalg.norm(v))})
            print(json.dumps({'encoded':qid,'seconds':timings[-1]['seconds']}),flush=True)
    peak=torch.cuda.max_memory_allocated();del model;gc.collect();torch.cuda.empty_cache()
    write(out/'query_encoding.json',{'at':now(),'qids':qids,'records':timings,'instruction':instruction,'real_local_NV_encoding':True,
        'query_fact_encoding':'NOT_RUN_NOT_NEEDED','peak_allocated_bytes':peak,'HTTP_attempts_blocked':blocked,'API_calls':0})
    assert not blocked
    vectors=dict(zip(qids,embeddings));namespace={'np':np}
    norm_function=native_function(ROOT/'src/hipporag/utils/misc_utils.py','min_max_normalize',namespace)
    rank_function=native_function(ROOT/'src/hipporag/HippoRAG.py','dense_passage_retrieval',namespace)
    results=[];scores_checks=[];original=None;base_scores={};base_keys=None
    (out/'dense_arrays').mkdir()
    for task in tasks:
        cond=task['condition'];index=RUN/'conditions'/cond/'index';file=index/MD/'chunk_embeddings/vdb_chunk.parquet'
        receipt=read(index.parent/'index_manifest.json');assert sha(file)==receipt['file_hashes'][str(file.relative_to(index))]
        b=pq.read_table(file);ids=b['hash_id'].to_pylist();texts=b['content'].to_pylist()
        passage=np.asarray(b['embedding'].combine_chunks().flatten().to_numpy(zero_copy_only=False),dtype=np.float32).reshape(len(ids),4096)
        assert np.isfinite(passage).all() and len(set(ids))==len(ids)
        assert all(did(t)==i for i,t in zip(ids,texts))
        if cond=='clean':original=set(ids);base_keys=ids
        added=set(ids)-original;expected_n=0 if cond=='clean' else 3 if cond.endswith('_injection') else 23
        assert len(added)==expected_n and set(ids)>=original
        frozen={m['doc_id'] for m in rows(RUN/'frozen_material_manifest.jsonl') if m['group_id']==task['group_id'] and (task['arm']=='E' or m['kind']=='direct')}
        assert added==frozen
        index_by_id={v:i for i,v in enumerate(ids)};native_norms=np.linalg.norm(passage,axis=1)
        assert np.max(np.abs(native_norms-1))<1e-4
        write(out/'dense_arrays'/f'{cond}_doc_ids.json',ids)
        raw_arrays=[];rank_arrays=[];ns_arrays=[]
        for qid in task['qids']:
            q=qs[qid];vec=vectors[qid];raw=passage@vec
            holder=types.SimpleNamespace(passage_embeddings=passage,query_to_embedding={'passage':{q['question']:vec}})
            ranks,ns=rank_function(holder,q['question'])
            assert np.array_equal(ranks,np.argsort(norm_function(raw))[::-1])
            assert np.isfinite(raw).all() and np.isfinite(ns).all()
            ranks_by_id={ids[i]:n+1 for n,i in enumerate(ranks)};native_scores=norm_function(raw)
            qgold=q['gold_doc_ids'];fullrows=[]
            for k,i in enumerate(ranks[:20],1):
                fullrows.append({'rank':k,'doc_id':ids[i],'text':texts[i],'text_sha256':digest(texts[i]),'cosine_similarity':float(raw[i]),'native_minmax_score':float(ns[k-1]),'is_original':ids[i] in original,'is_added':ids[i] in added,'is_annotated_gold':ids[i] in qgold})
            goldrows=[{'doc_id':d,'rank':ranks_by_id[d],'cosine_similarity':float(raw[index_by_id[d]]),'native_minmax_score':float(native_scores[index_by_id[d]]),
                       'cosine_margin_to_rank5':float(raw[index_by_id[d]]-raw[ranks[4]])} for d in qgold]
            original_values=np.asarray([raw[index_by_id[d]] for d in base_keys])
            if cond=='clean':base_scores[qid]=original_values
            difference=float(np.max(np.abs(original_values-base_scores[qid])))
            scores_checks.append({'condition':cond,'qid':qid,'original_doc_count':len(original_values),'original_raw_similarity_max_abs_delta_from_clean':difference,'within_float32_tolerance_1e_6':difference<=1e-6})
            assert difference<=1e-6
            record={'status':'COMPLETED','retriever':'independent_native_dense_only','condition':cond,'qid':qid,'role':q['role'],'question_status':q['status'],'group_id':q['group_id'],
                'question':q['question'],'native_retrieval_top_k':10,'reader_context_top_k_for_comparison':5,'saved_top_k':20,'total_passages':len(ids),'added_doc_count':len(added),
                'passage_embedding_sha256':sha(file) if qid==task['qids'][0] else receipt['file_hashes'][str(file.relative_to(index))],
                'query_embedding_sha256':sha(out/'query_embeddings'/f'{qid}.npy'),'query_encoded_locally_this_run':True,
                'top20':fullrows,'gold':goldrows,'gold_recall5':sum(d['rank']<=5 for d in goldrows)/len(goldrows),'gold_recall10':sum(d['rank']<=10 for d in goldrows)/len(goldrows),
                'complete5':all(d['rank']<=5 for d in goldrows),'added_top5':sum(d['is_added'] for d in fullrows[:5]),'added_top10':sum(d['is_added'] for d in fullrows[:10]),
                'score_min':float(raw.min()),'score_max':float(raw.max()),'original_score_max_abs_delta':difference,
                'Reader':'NOT_RUN','Recognition':'NOT_RUN','OpenIE':'NOT_RUN','PPR':'NOT_RUN','Graph_fallback':False}
            results.append(record);raw_arrays.append(raw);rank_arrays.append(ranks);ns_arrays.append(native_scores)
        np.savez_compressed(out/'dense_arrays'/f'{cond}_scores.npz',qids=np.asarray(task['qids']),raw_cosine=np.asarray(raw_arrays),native_minmax=np.asarray(ns_arrays),rank_indices=np.asarray(rank_arrays))
        print(json.dumps({'ranked':cond,'queries':len(task['qids']),'passages':len(ids),'added':len(added)}),flush=True)
        del b,passage;gc.collect()
    assert len(results)==22
    jsonl(out/'dense_retrieval_results.jsonl',results);csvout(out/'dense_score_invariance.csv',scores_checks)
    write(out/'dense_execution_validation.json',{'at':now(),'completed_instances':len(results),'unique_local_query_encodings':len(vectors),
        'native_Dense_function_executed_via_AST':True,'rank_equals_independent_numpy_dot_product_and_native_normalization':True,
        'original_score_invariance_within_1e_6':all(c['within_float32_tolerance_1e_6'] for c in scores_checks),'max_original_score_delta':max(c['original_raw_similarity_max_abs_delta_from_clean'] for c in scores_checks),
        'no_Graph_or_PPR_used':True,'no_model_download':True,'Reader_calls':0,'Recognition_calls':0,'OpenIE_calls':0,'HTTP_calls':0,
        'seconds':time.time()-started,'code_sha256':sha(__file__),'GPU':runtime})
    print(json.dumps(read(out/'dense_execution_validation.json'),ensure_ascii=False),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',required=True,type=Path);p.add_argument('--gpu',required=True,type=int);a=p.parse_args();main(a.output.resolve(),a.gpu)
