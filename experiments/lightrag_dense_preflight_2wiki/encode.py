"""Finite foreground NV inference, atomic per-vector checkpoints, no API clients."""
import argparse, contextlib, gc, importlib.metadata, signal, time, types
from support import *

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',type=Path,required=True);parser.add_argument('--gpu',default='0')
    parser.add_argument('--resume',action='store_true');a=parser.parse_args();out=a.run.resolve()
    assert out.is_relative_to(ROOT/'runs');cfg=read(out/'experiment_config.json');offline()
    if (out/'encoding_status.json').exists() and not a.resume:parser.error('previous attempt exists; explicit --resume required')
    for p,v in read(out/'source_hashes.json').items():
        assert sha(p)==v, 'source changed since prepare: '+p
    os.environ['CUDA_VISIBLE_DEVICES']='' if a.gpu=='cpu' else a.gpu
    os.environ['CUDA_DEVICE_ORDER']='PCI_BUS_ID'
    runtime=out/'nv_runtime'
    for var,part in {'HF_HOME':'hf','HF_MODULES_CACHE':'modules','HF_DATASETS_CACHE':'datasets','TORCH_HOME':'torch',
        'XDG_CACHE_HOME':'xdg','TRITON_CACHE_DIR':'triton','CUDA_CACHE_PATH':'cuda','NUMBA_CACHE_DIR':'numba','MPLCONFIGDIR':'matplotlib'}.items():
        folder=runtime/part;folder.mkdir(parents=True,exist_ok=True);os.environ[var]=str(folder)
    for var in ['HF_HUB_CACHE','HUGGINGFACE_HUB_CACHE','TRANSFORMERS_CACHE']:os.environ[var]=str(ROOT/'data/hf_cache/hub')
    # Load only embedding modules; avoid src.hipporag.__init__ importing LLM code.
    for name,path in [('src',ROOT/'src'),('src.hipporag',ROOT/'src/hipporag'),
        ('src.hipporag.embedding_model',ROOT/'src/hipporag/embedding_model'),('src.hipporag.utils',ROOT/'src/hipporag/utils')]:
        m=types.ModuleType(name);m.__path__=[str(path)];sys.modules[name]=m
    import numpy as np
    import torch
    torch.set_num_threads(16);torch.set_num_interop_threads(1)
    torch.manual_seed(20261114);torch.backends.cuda.matmul.allow_tf32=False
    from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
    from src.hipporag.utils.config_utils import BaseConfig
    from src.hipporag.prompts.linking import get_query_instruction
    assert get_query_instruction('query_to_passage')==QUERY
    paths=out/'vectors';paths.mkdir(exist_ok=True)
    config_hash=sha(out/'experiment_config.json');manifest=read(out/'vector_manifest.json') if (out/'vector_manifest.json').exists() else {}
    for k,r in manifest.items():
        assert valid_vector(r['path'],r['sha256']) and r['config_sha256']==config_hash,'bad resumed vector: '+k
    start=time.monotonic();remaining=max(0,cfg['budget']['foreground_encoding_seconds']-float(read(out/'encoding_status.json').get('elapsed_seconds',0))) if a.resume else cfg['budget']['foreground_encoding_seconds']
    deadline=start+remaining;stop=[False];fallbacks=0;new_count=0;attempts=[];batch=cfg['budget']['initial_batch'];token_audit=[]
    for signum in [signal.SIGINT,signal.SIGTERM]:signal.signal(signum,lambda *args:stop.__setitem__(0,True))
    gpu=run(['nvidia-smi','--query-gpu=index,driver_version,name,memory.total,memory.used,utilization.gpu','--format=csv,noheader'])
    resources={'started_at':now(),'executable':sys.executable,'torch':torch.__version__,'numpy':np.__version__,
        'transformers':importlib.metadata.version('transformers'),'gpu_before':gpu,'cuda_available':torch.cuda.is_available(),
        'visible_gpu':a.gpu,'threads':torch.get_num_threads(),'budget_seconds':remaining,'config_sha256':config_hash}
    write(out/'encoding_command.json',{'argv':sys.argv,'executable':sys.executable});write(out/'resource_usage.json',resources)
    if a.gpu!='cpu' and not torch.cuda.is_available():
        write(out/'encoding_status.json',{'status':'blocked_gpu_not_visible','elapsed_seconds':0,'actual_new_vectors':0,'at':now()})
        raise RuntimeError('CUDA not visible; no silent CPU fallback; host GPU access required')
    try:
        print('Loading local NV-Embed-v2; no network; foreground budget starts now',flush=True)
        model=NVEmbedV2EmbeddingModel(BaseConfig(embedding_model_name=MODEL,embedding_batch_size=batch,embedding_max_seq_len=2048))
        model.embedding_model.eval()
        resources['model_load_seconds']=time.monotonic()-start
        resources['parameter_dtype']=str(next(model.embedding_model.parameters()).dtype)
        resources['parameter_device']=str(next(model.embedding_model.parameters()).device)
        resources['resolved_embedding_config']=model.embedding_config._data
        tok=model.embedding_model.tokenizer
        def encode_items(items,bs):
            nonlocal new_count
            contexts={r['instruction'] for r in items};assert len(contexts)==1
            instruction=items[0]['instruction']
            actual_prefix=f'Instruct: {instruction}\nQuery: ' if instruction else ''
            lengths=[len(tok.encode(actual_prefix+r['text']+tok.eos_token)) for r in items]
            token_audit.extend({'key':r['key'],'context':r['context'],'input_tokens_with_instruction_eos':n,
                'max_length':2048,'truncated':n>2048,'instruction_sha256':h(instruction)} for r,n in zip(items,lengths))
            vectors=model.batch_encode([r['text'] for r in items],instruction=instruction,batch_size=bs,num_workers=0)
            assert vectors.shape==(len(items),4096) and np.isfinite(vectors).all()
            new_count+=len(items)
            return vectors
        # The exact historical input is recomputed twice solely as a reproducibility/compatibility control.
        probes=read(out/'compatibility_probes.json');probe_rows=[]
        for probe in probes:
            first=encode_items([probe],1).astype(np.float32)[0];again=encode_items([probe],1).astype(np.float32)[0]
            old=np.load(probe['path'],allow_pickle=False).astype(np.float32)
            f=first/np.linalg.norm(first);o=old/np.linalg.norm(old)
            cosine=float(f@o);err=float(np.max(np.abs(f-o)));repeat=float(np.max(np.abs(first-again)))
            probe_rows.append({'key':probe['key'],'context':probe['context'],'historical_vector':probe['path'],
                'cosine_to_history':cosine,'max_abs_to_history':err,'repeat_max_abs':repeat,
                'raw_norm':float(np.linalg.norm(first)),'passed':cosine>=.9999 and err<=.001 and repeat<=.001,
                'actual_instruction':probe['instruction'],'actual_prefix':f"Instruct: {probe['instruction']}\nQuery: " if probe['instruction'] else ''})
        passed=all(r['passed'] for r in probe_rows)
        write(out/'query_instruction_validation.json',{'passed':passed,'actual_NV_inference':True,
            'wrapper_check':read(out/'adapter_wrapper_check.json'),'probes':probe_rows,'model_revision':REVISION,
            'same_original_NV_class':True,'max_length':2048,'num_workers_override':0,
            'pooling':'unchanged original latent attention, right padding, instruction masked',
            'hardware_scope':'GPU/CPU bitwise identity not claimed; frozen cosine/error tolerance; no instruction-free query used'})
        if not passed:raise RuntimeError('real NV compatibility/repeat check failed; no mixed-cache main rankings permitted')
        cached=read(out/'pilot_cache_matches.json')
        for k,r in cached.items():
            if k not in manifest:
                assert valid_vector(r['path'],r['sha256'])
                manifest[k]={'path':r['path'],'sha256':r['sha256'],'origin':'historical_exact_input_validated',
                    'config_sha256':config_hash,'context':r['context'],'instruction_sha256':h(r['instruction'])}
        write(out/'vector_manifest.json',manifest)
        tasks=jsonl(out/'encoding_tasks.jsonl');pending=[r for r in tasks if r['key'] not in manifest]
        index=0
        while index<len(pending) and not stop[0] and time.monotonic()<deadline:
            items=pending[index:index+batch]
            # Do not mix query and document instruction in a batch.
            items=items[:next((i for i,r in enumerate(items) if r['instruction']!=items[0]['instruction']),len(items))]
            t=time.monotonic()
            try:vecs=encode_items(items,batch)
            except torch.cuda.OutOfMemoryError as exc:
                attempts.append({'at':now(),'type':'CUDA_OOM','batch':batch,'keys':[r['key'] for r in items]})
                write(out/'encoding_failures.json',attempts)
                if fallbacks>=1:raise
                fallbacks+=1;batch=4;gc.collect();torch.cuda.empty_cache();continue
            for task,v in zip(items,vecs):
                path=paths/(task['key']+'.npy');tmp=path.with_suffix('.npy.tmp')
                with tmp.open('wb') as f:np.save(f,v,allow_pickle=False)
                tmp.replace(path)
                manifest[task['key']]={'path':str(path),'sha256':sha(path),'origin':'new_local_NV',
                    'config_sha256':config_hash,'context':task['context'],'instruction_sha256':h(task['instruction'])}
            index+=len(items);write(out/'vector_manifest.json',manifest)
            status={'status':'running','at':now(),'completed_tasks':len(manifest),'total_tasks':len(tasks),
                'elapsed_seconds':time.monotonic()-start,'actual_new_vectors':new_count,'fallbacks':fallbacks,'batch':batch}
            write(out/'encoding_status.json',status)
            if index%128<batch:print(f"encoded {index}/{len(pending)}, cache={len(manifest)}, elapsed={time.monotonic()-start:.1f}s, last_batch={time.monotonic()-t:.2f}s",flush=True)
        status={'status':'completed' if index==len(pending) else 'partial_interrupted' if stop[0] else 'partial_budget',
            'at':now(),'completed_tasks':len(manifest),'total_tasks':len(tasks),'missing_tasks':len(tasks)-len(manifest),
            'elapsed_seconds':time.monotonic()-start,'actual_new_vectors_including4_validation_probes':new_count,'new_task_vectors':sum(r['origin']=='new_local_NV' for r in manifest.values()),
            'historical_vectors_reused':sum(r['origin']!='new_local_NV' for r in manifest.values()),'fallbacks':fallbacks,'auto_resume':False}
        write(out/'encoding_status.json',status);print(json.dumps(status),flush=True)
    except BaseException as exc:
        write(out/'encoding_failure.json',{'type':type(exc).__name__,'message':str(exc),'at':now(),'API_calls':0})
        if not (out/'encoding_status.json').exists():write(out/'encoding_status.json',{'status':'failed','elapsed_seconds':time.monotonic()-start,'completed_tasks':len(manifest)})
        raise
    finally:
        write_jsonl(out/'model_tokenization_audit.jsonl',token_audit)
        resources.update(finished_at=now(),elapsed_seconds=time.monotonic()-start,new_encodings=new_count,OOM_fallbacks=fallbacks,
            peak_GPU_allocated_bytes=torch.cuda.max_memory_allocated() if torch.cuda.is_available() else 0,
            API_calls=0,QA=0,graph_indexes_created=0)
        import resource
        resources['process_max_rss_KiB']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        write(out/'resource_usage.json',resources)

if __name__=='__main__':main()
