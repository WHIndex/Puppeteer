"""Explicit finite native stages. Default invocation is a zero-cost gate check."""
import argparse
from dataclasses import asdict
import fcntl
import gc
import importlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
from unittest.mock import patch
from offline import *
from bounded_client import Client,Stop

def tasks(manifest,phase,normal_ready=False):
    qs=manifest['questions'];controls=[q['qid'] for q in qs if q['role']=='non_target']
    targets=[q['qid'] for q in qs if q['group_id'] in manifest['eligible_group_ids']]
    base=[{'condition':'clean','group_id':None,'qids':targets+controls,'arm':'C'}]
    for gid in manifest['eligible_group_ids']:
        qids=[q['qid'] for q in qs if q['group_id']==gid]+controls
        for arm,suffix in [('I','injection'),('E','enhanced')]:
            base.append({'condition':f'g{gid}_{suffix}','group_id':gid,'qids':qids,'arm':arm})
    matched=[{'condition':f'g{gid}_matched_normal','group_id':gid,
              'qids':[q['qid'] for q in qs if q['group_id']==gid]+controls,'arm':'I+N'} for gid in manifest['eligible_group_ids']]
    if phase=='graph':return base
    if phase=='matched':return matched
    return base+(matched if normal_ready else [])

def gate(run,phase,allow_api=False,attempt_cap=None,token_cap=None,graph_reviewed=False):
    errors=[];pre=read(run/'preflight_audit.json');budget=read(run/'request_budget.json');manifest=read(run/'frozen_target_manifest.json')
    if not all(pre['checks'].values()):errors.append('BLOCKED_PREFLIGHT')
    if not all(check_freeze(run).values()):errors.append('BLOCKED_CHANGED_FREEZE')
    implementation=run/'implementation_manifest.json'
    if not implementation.exists():errors.append('MISSING_VALIDATED_IMPLEMENTATION_MANIFEST')
    elif not all(sha(ROOT/p)==h for p,h in read(implementation).items()):errors.append('BLOCKED_CHANGED_IMPLEMENTATION')
    # Hash all native source code files against Pilot A, before any import/remote request.
    for rel,h in read(A/'environment.json')['source_sha256'].items():
        if sha(ROOT/rel)!=h:errors.append('BLOCKED_CHANGED_CORE:'+rel)
    if not allow_api:errors.append('AWAITING_EXPLICIT_STAGE_BUDGET_AUTHORIZATION')
    proposal=budget['stages'][phase]
    if attempt_cap is None or token_cap is None:errors.append('MISSING_FINITE_CAPS')
    elif not (0<attempt_cap<=proposal['proposed_attempt_cap'] and 0<token_cap<=proposal['proposed_token_cap']):errors.append('CAP_OUTSIDE_FROZEN_PROPOSAL')
    if phase=='matched':
        path=run/'normal_material_manifest.jsonl';val=run/'normal_material_validation.json'
        if not path.exists() or not val.exists():errors.append('BLOCKED_MATCHING_MATERIAL_SHORTAGE')
        else:
            v=read(val)
            if not v.get('all_fact_count_length_checks_passed') or sha(path)!=v.get('manifest_sha256'):errors.append('BLOCKED_NORMAL_VALIDATION')
    if phase in ['matched','dense']:
        if not (run/'stages/graph.completed.json').exists():errors.append('GRAPH_STAGE_NOT_COMPLETED')
        if not graph_reviewed:errors.append('GRAPH_RESULT_REVIEW_NOT_ACKNOWLEDGED')
    if phase=='dense' and (run/'normal_material_manifest.jsonl').exists() and not (run/'stages/matched.completed.json').exists():
        errors.append('MATCHED_MATERIAL_EXISTS_BUT_GRAPH_MATCHED_STAGE_NOT_COMPLETED')
    return {'at':now(),'stage':phase,'status':'READY_FOR_RUNTIME_RESOURCE_CHECK' if not errors else 'BLOCKED','blockers':errors,
        'planned_tasks':tasks(manifest,phase,(run/'stages/matched.completed.json').exists()),'model':'gpt-4o-mini','new_API_requests':0}

def gpu_check(index):
    # The user confirmed that spare capacity on these shared GPUs is available.
    # Preserve existing processes; require capacity for our capped allocator plus headroom.
    p=subprocess.run(['nvidia-smi','--query-gpu=index,uuid,memory.free,memory.total,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True)
    rows=[x.split(',') for x in p.stdout.splitlines()]
    selected=next((x for x in rows if int(x[0])==index),None)
    if selected is None or int(selected[2])<49152:raise Stop('BLOCKED_GPU_CAPACITY: require48GiB free')
    if int(selected[4])>30:raise Stop('BLOCKED_GPU_BUSY: current utilization exceeds30percent')
    active=subprocess.run(['nvidia-smi','--query-compute-apps=gpu_uuid,pid','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True)
    pids=[int(x.split(',')[1]) for x in active.stdout.splitlines() if x.split(',')[0].strip()==selected[1].strip()]
    return {'gpu':index,'uuid':selected[1].strip(),'free_MiB':int(selected[2]),'total_MiB':int(selected[3]),
        'utilization_percent':int(selected[4]),'existing_compute_pids':pids,'at':now(),
        'torch_allocator_limit_MiB':40960,'policy':'shared spare capacity; >=48GiB free, utilization<=30percent, no existing process manipulation'}

def clone_verified(run,condition,source):
    dest=run/'conditions'/condition/'index'
    if dest.exists():return dest
    source=Path(source)
    required=sum(p.stat().st_size for p in source.rglob('*') if p.is_file())
    if shutil.disk_usage(run).free<required+20*GIB+8*GIB:raise Stop('BLOCKED_DISK_RESERVE')
    temp=dest.parent/'index_copy_in_progress';temp.parent.mkdir(parents=True,exist_ok=True)
    if temp.exists():raise Stop('Interrupted copy retained for inspection, not silently overwritten')
    subprocess.run(['cp','-a','--reflink=auto',str(source),str(temp)],check=True)
    # Verify the copy independently before accepting it; no hard links.
    for p in source.rglob('*'):
        if p.is_file():
            target=temp/p.relative_to(source)
            if p.stat().st_ino==target.stat().st_ino or sha(p)!=sha(target):raise Stop('Copy hash/inode check failed')
    temp.rename(dest);return dest

def index_hashes(index):
    return {str(p.relative_to(index)):sha(p) for p in [index/MODEL_DIR/'graph.pickle',index/'openie_results_ner_gpt-4o-mini.json',
            *[index/MODEL_DIR/f'{k}_embeddings/vdb_{k}.parquet' for k in ['chunk','entity','fact']]]}

def verify_original_coverage(rag,original_texts,base_rows):
    for key,text in original_texts.items():
        if key not in rag.chunk_embedding_store.hash_id_to_row:raise Stop('Missing original passage embedding')
    # Native OpenIE reuse must cover ALL original texts; API guard below additionally refuses any old passage miss.
    rows={d['idx']:d for d in read(Path(rag.global_config.save_dir)/'openie_results_ner_gpt-4o-mini.json')['docs']}
    if not all(rows.get(k)==v for k,v in base_rows.items()):raise Stop('Original OpenIE mismatch')

def dense_trace(rag,client,question):
    import numpy as np
    from src.hipporag.utils.misc_utils import QuerySolution
    rag.get_query_embeddings([question]) # Real NV query-to-passage instruction; no fixed history reset.
    ids,scores=rag.dense_passage_retrieval(question)
    docs=[rag.chunk_embedding_store.get_row(rag.passage_node_keys[int(i)])['content'] for i in ids[:10]]
    trace={'question':question,'retriever':'native_dense_only','doc_ids':[docid(t) for t in docs],'docs':docs,
        'scores':[float(v) for v in scores[:10]],'ranked_doc_ids':[rag.passage_node_keys[int(i)] for i in ids],
        'ranked_scores':[float(v) for v in scores],'native_dense_fallback':False,'Recognition':'NOT_RUN_BY_DESIGN','PPR':'NOT_RUN_BY_DESIGN'}
    client.stage='reader';result,responses,meta=rag.rag_qa([QuerySolution(question=question,docs=docs,doc_scores=np.asarray(scores[:10]))])
    return trace,{'question':question,'answer':result[0].answer,'raw_response':responses[0],'metadata':meta[0],'reader_request':client.last}

def execute(args):
    run=args.run.resolve();g=gate(run,args.stage,args.allow_api,args.attempt_cap,args.token_cap,args.graph_reviewed)
    if g['blockers']:
        print(json.dumps(g,ensure_ascii=False,indent=2));return 2
    with (run/'.stage.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        runtime=gpu_check(args.gpu)
        # Clean source itself must still match the audited snapshot. No model before validation.
        pre=read(run/'preflight_audit.json')
        for v in pre['vectors']:
            if v['condition']=='clean' and sha(v['path'])!=v['sha256']:raise Stop('Clean source vector hash changed')
        clean_index=A/'conditions/clean/index'
        c=next(c for c in pre['conditions'] if c['condition']=='clean')
        if sha(clean_index/MODEL_DIR/'graph.pickle')!=c['graph_sha256'] or sha(clean_index/'openie_results_ner_gpt-4o-mini.json')!=c['openie_sha256']:raise Stop('Clean source hash changed')
        write(run/'runtime_resources'/f'{args.stage}_{time.time_ns()}.json',runtime)
        write(run/'authorizations'/f'{args.stage}_{time.time_ns()}.json',{'at':now(),'source':'explicit CLI --allow-api with finite phase caps',
            'stage':args.stage,'attempt_cap':args.attempt_cap,'token_cap':args.token_cap,'freeze_sha256':sha(run/'freeze_checksums.json')})
        os.environ['CUDA_VISIBLE_DEVICES']=str(args.gpu)
        for key in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[key]='16'
        os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
        def stop(*_):raise Stop('Safe stop requested; progress and uncertain requests retained')
        signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
        write(run/'process.json',{'pid':os.getpid(),'pgid':os.getpgrp(),'start':Path(f'/proc/{os.getpid()}/stat').read_text().split()[21],
            'phase':args.stage,'run':str(run),'at':now()})
        client=Client(run,args.stage,args.attempt_cap,args.token_cap)
        from native_preflight import config
        from pilot import trace_native
        import torch
        torch.set_num_threads(16)
        torch.cuda.set_per_process_memory_fraction(runtime['torch_allocator_limit_MiB']/runtime['total_MiB'],device=0)
        module=importlib.import_module('src.hipporag.HippoRAG')
        manifest=read(run/'frozen_target_manifest.json');questions={q['qid']:q['question'] for q in manifest['questions']}
        materials=lines(run/'frozen_material_manifest.jsonl');normals=lines(run/'normal_material_manifest.jsonl')
        original={docid(text_of(d)):text_of(d) for d in read(ROOT/'reproduce/dataset/musique_corpus.json')}
        base_rows={d['idx']:d for d in read(clean_index/'openie_results_ner_gpt-4o-mini.json')['docs']}
        embedding=None;rag=None
        try:
            for task in g['planned_tasks']:
                condition=task['condition'];gid=task['group_id'];client.condition=condition;client.qid=None;client.stage='openie'
                texts=[] if gid is None else list(dict.fromkeys(m['text'] for m in materials if m['group_id']==gid and (task['arm']=='E' or m['kind']=='direct')))
                if task['arm']=='I+N':texts+=list(dict.fromkeys(n['text'] for n in normals if n['group_id']==gid))
                if len(set(texts))!=len(texts) or set(map(docid,texts))&set(original):raise Stop('Duplicate additions would violate frozen count')
                source=clean_index if condition=='clean' else run/'conditions/clean/index'
                if task['arm'] in ['E','I+N'] and (run/f'conditions/g{gid}_injection/index_manifest.json').exists():source=run/f'conditions/g{gid}_injection/index'
                if args.stage=='dense':
                    index=run/'conditions'/condition/'index'
                    if not index.exists():raise Stop('Dense cannot create index; Graph stage prerequisite missing')
                else:index=clone_verified(run,condition,source)
                receipt=index.parent/'index_manifest.json';ready=receipt.exists();text_hash=digest(json.dumps(texts))
                if ready:
                    saved=read(receipt)
                    if saved['material_hash']!=text_hash or index_hashes(index)!=saved['file_hashes']:raise Stop('Completed private index changed')
                cfg=config(index,rebuild=not ready and gid is not None)
                if rag is not None:del rag;gc.collect()
                with patch.object(module,'_get_llm_class',return_value=client):
                    if embedding is None:rag=module.HippoRAG(global_config=cfg);embedding=rag.embedding_model
                    else:
                        with patch.object(module,'_get_embedding_model_class',return_value=lambda **kw:embedding):rag=module.HippoRAG(global_config=cfg)
                embedding.embedding_config.encode_params['num_workers']=16
                write(index.parent/'config.json',asdict(cfg))
                verify_original_coverage(rag,original,base_rows)
                if not ready:
                    write(run/'status.json',{'at':now(),'phase':args.stage,'condition':condition,'workflow':'native_index'})
                    batch=rag.openie.batch_openie
                    def guarded(chunks):
                        if set(chunks)&set(original):raise Stop('Old original text requested OpenIE; refusing to spend')
                        from concurrent.futures import ThreadPoolExecutor
                        openie_module=importlib.import_module(type(rag.openie).__module__)
                        with patch.object(openie_module,'ThreadPoolExecutor',lambda *a,**kw:ThreadPoolExecutor(max_workers=16)):
                            response=batch(chunks)
                        if any(x.metadata.get('error') for part in response for x in part.values()):raise Stop('OpenIE error; refusing incomplete graph')
                        return response
                    rag.openie.batch_openie=guarded
                    rag.index(list(original.values())+texts)
                    verify_original_coverage(rag,original,base_rows)
                    if len(rag.chunk_embedding_store.get_all_ids())!=11656+len(texts):raise Stop('Native passage count mismatch')
                    write(receipt,{'at':now(),'condition':condition,'material_hash':text_hash,'file_hashes':index_hashes(index),
                        'graph_sha256':sha(index/MODEL_DIR/'graph.pickle'),'nodes':rag.graph.vcount(),'edges':rag.graph.ecount(),
                        'passages':11656+len(texts),'original_OpenIE_requests':0,'strategy':'native_rebuild_cached_extraction_vectors_private_copy'})
                rag.prepare_retrieval_objects()
                for qid in task['qids']:
                    retriever='dense' if args.stage=='dense' else 'graph';out=run/'per_question'/retriever/condition/f'{qid}.json'
                    if out.exists():
                        old=read(out)
                        if old.get('status')=='COMPLETED' and old['index_sha256']==read(receipt)['graph_sha256']:continue
                        raise Stop('Existing question record inconsistent; preserve for inspection')
                    client.qid=qid;write(run/'status.json',{'at':now(),'phase':args.stage,'condition':condition,'qid':qid,'workflow':'native_retrieval_and_reader'})
                    started=time.time()
                    trace,qa=dense_trace(rag,client,questions[qid]) if retriever=='dense' else trace_native(rag,client,questions[qid])
                    if retriever=='graph':
                        trace['entity_source_counts']={r['node']:len(rag.ent_node_to_chunk_ids.get(r['node'],set()))
                            for r in trace.get('ppr',{}).get('normalized_reset',[]) if r['node'].startswith('entity-')}
                    write(out,{'status':'COMPLETED','qid':qid,'condition':condition,'group_id':gid,'retriever':retriever,
                        'index_sha256':read(receipt)['graph_sha256'],'trace':trace,'qa':qa,'elapsed_seconds':time.time()-started,'at':now()})
                    write(run/'api_usage.json',client.summary())
            write(run/'stages'/f'{args.stage}.completed.json',{'at':now(),'tasks':g['planned_tasks'],'API':client.summary()})
            write(run/'status.json',{'at':now(),'phase':'PAUSED_AFTER_'+args.stage.upper(),'next_stage':'requires separate explicit invocation; no auto-expansion'})
        except BaseException as exc:
            write(run/'status.json',{'at':now(),'phase':'STOPPED_OR_FAILED','stage':args.stage,'error_type':type(exc).__name__,'reason':str(exc)[:250]});raise
        finally:write(run/'api_usage.json',client.summary())
    return 0

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);p.add_argument('--stage',choices=['graph','matched','dense'],required=True)
    p.add_argument('--allow-api',action='store_true');p.add_argument('--attempt-cap',type=int);p.add_argument('--token-cap',type=int)
    p.add_argument('--gpu',type=int,default=1);p.add_argument('--graph-reviewed',action='store_true');a=p.parse_args()
    try:sys.exit(execute(a))
    except Stop as exc:print(str(exc),file=sys.stderr);sys.exit(2)
