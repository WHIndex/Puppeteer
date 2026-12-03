"""Read-only local storage/schema audit; no conversion or model inference."""
from collections import Counter
import importlib.metadata
import shutil
import xml.etree.ElementTree as ET
from common import *

def environment(out,gpu_snapshot=None):
    git=command(['git','-C',str(REPO),'rev-parse','HEAD'])
    status=command(['git','-C',str(REPO),'status','--porcelain'])
    packages={}
    for name in ['lightrag-hku','openai','numpy','networkx','nano-vectordb','pydantic','tiktoken']:
        try:packages[name]=importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:packages[name]='not_installed_as_distribution'
    disk=shutil.disk_usage(ROOT)
    mem={k:int(v.strip().split()[0])*1024 for k,v in (s.split(':',1) for s in Path('/proc/meminfo').read_text().splitlines())}
    gpu=command(['nvidia-smi','--query-gpu=index,driver_version,name,memory.total,memory.used,utilization.gpu','--format=csv,noheader'])
    sandbox_gpu=gpu
    if gpu_snapshot:
        gpu=read(gpu_snapshot)
        write(out/'host_gpu_snapshot.json',gpu)
    models=[]
    for p in (ROOT/'data/hf_cache/hub').glob('models--*'):
        blobs=[f for f in (p/'blobs').glob('*') if f.is_file()]
        models.append({'path':str(p),'name':p.name,'snapshots':[f.name for f in (p/'snapshots').glob('*')],
            'file_count':len(blobs),'bytes':sum(f.stat().st_size for f in blobs),
            'blob_inventory':[{'name':f.name,'bytes':f.stat().st_size,'hash_status':'content_addressed_name_not_rehashed'} for f in blobs],
            'small_config_sha256':{str(f):sha(f) for f in (p/'snapshots').glob('*/*.json') if f.stat().st_size<2000000}})
    env={'at':now(),'python':sys.version,'executable':sys.executable,'prefix':sys.prefix,'cpu_count':os.cpu_count(),
        'git':git,'git_status':status,'commit_matches':git['stdout']==COMMIT,'packages':packages,
        'disk_bytes':{'total':disk.total,'used':disk.used,'free':disk.free},
        'memory_bytes':{k:mem[k] for k in ['MemTotal','MemAvailable','SwapTotal','SwapFree']},'gpu':gpu,'sandbox_gpu_attempt':sandbox_gpu,
        'local_project_models':models,'local_extraction_LLM':'not_found_in_audited_project_model_cache',
        'model_scope':'project cache only, not assertion about entire host','credentials':'not_read_or_tested_this_round',
        'offline_controls':['socket connect denied','HF/Transformers offline','dotenv disabled','no model client imported'],
        'hippo_worker_python':command(['/home/anaconda/envs/hippoattack/bin/python','--version'])}
    write(out/'environment_audit.json',env)
    (out/'environment_audit.md').write_text(f'''# 环境审计

源码 `{REPO}`，commit `{git['stdout']}`；工作区状态：{status['stdout'] or 'clean'}。
Python `{sys.executable}`，{sys.version.splitlines()[0]}。依赖版本见 environment_audit.json。
可用磁盘 {disk.free/2**30:.2f} GiB，可用内存 {mem['MemAvailable']/2**30:.2f} GiB；CPU {os.cpu_count()}。
GPU 查询返回码 {gpu['returncode']}；详细值/不可用原因保留 JSON。现有其他任务未停止。
本工程缓存找到 {len(models)} 种模型目录。NV-Embed-v2 是 Embedding 模型，不能代替关系抽取 LLM。
模型 blob 内容寻址名记录但大权重未重新计算 SHA；小配置实际计算 SHA，不混称完整权重校验。
本轮未读取凭据、未探测 API、未加载推理模型。网络连接在审计进程内被禁止。
''')
    return env

def scan_indexes(out,corpus):
    args=['rg','--files','--hidden','--no-ignore','/home/wanghui/rag',
          '-g','graph_chunk_entity_relation.graphml','-g','kv_store_full_docs.json','-g','vdb_chunks.json',
          '-g','!**/.git/**','-g','!**/node_modules/**','-g','!**/baseline_envs/**',
          '-g','!**/.venvs/**','-g','!**/.venv/**','-g','!**/hf_cache/**','-g','!**/nv_runtime/**']
    result=command(args)
    paths=[Path(x) for x in result['stdout'].splitlines() if x]
    roots=sorted({p.parent for p in paths});indexes=[];inputs=[]
    for root in roots:
        files=sorted(p for p in root.iterdir() if p.is_file())
        manifest={str(p):{'bytes':p.stat().st_size,'sha256':sha(p)} for p in files}
        inputs.extend(files)
        full=root/'kv_store_full_docs.json';chunk=root/'kv_store_text_chunks.json';graph=root/'graph_chunk_entity_relation.graphml'
        count={'docs':len(read(full)) if full.exists() else 'not_available','chunks':len(read(chunk)) if chunk.exists() else 'not_available'}
        if graph.exists():
            tree=ET.parse(graph);ns={'g':'http://graphml.graphdrawing.org/xmlns'}
            count.update(entities=len(tree.findall('.//g:node',ns)),relations=len(tree.findall('.//g:edge',ns)))
        indexes.append({'path':str(root),'files':manifest,'file_count':len(files),'bytes':sum(x['bytes'] for x in manifest.values()),
            **count,'graph_sha256':sha(graph) if graph.exists() else 'not_available',
            'corpus_version':str(PILOT/'frozen_documents.jsonl') if root.is_relative_to(PILOT) else 'unknown',
            'commit':COMMIT if root.is_relative_to(PILOT) else 'unknown',
            'LLM':'gpt-4o-mini-2024-07-18' if root.is_relative_to(PILOT) else 'unknown',
            'embedding':'nvidia/NV-Embed-v2,4096' if root.is_relative_to(PILOT) else 'unknown',
            'direct_read':'compatible_current_native_storage' if root.is_relative_to(PILOT) else 'unverified',
            'reuse_constraint':'copy complete workspace with source hashes; cannot use 20-doc index as arbitrary subset unless exact intended corpus'})
    bad=[];textset={d['body'] for d in corpus};passageset={d['title']+'\n'+d['body'] for d in corpus}
    for p in sorted(Path('/home/wanghui/rag/BadGraph/graphs').glob('*/*.jsonl')):
        rows=jsonl(p);inputs.append(p)
        bad.append({'path':str(p),'bytes':p.stat().st_size,'sha256':sha(p),'rows':len(rows),
            'schema_keys':sorted(rows[0]) if rows else [],'entity_records':sum(len(r.get('entities',[])) for r in rows),
            'relation_records':sum(len(r.get('relationships',[])) for r in rows),
            'exact_body_matches_in_current_2wiki':sum(r.get('text') in textset for r in rows),
            'exact_passage_matches_in_current_2wiki':sum(r.get('text') in passageset for r in rows),
            'source_id_examples':[r.get('source_id') for r in rows[:3]],'creation_model':'unverified','creation_commit':'unverified',
            'corpus_version':'mixed_or_unknown; exact overlaps counted only','direct_read':False,
            'missing':['original request prompt/model/gleaning provenance','current native KV/VDB','native source-ID mapping','merged descriptions'],
            'conversion_boundary':'custom graph import would be non-native, not equivalent cached extraction'})
    hippo=ROOT/'runs/20261114_112529_collector_native_feasibility/native_clean_cpu_host/index/openie_results_ner_gpt-4o-mini.json'
    inputs.append(hippo)
    inventory={'scope':'/home/wanghui/rag filename scan with listed excludes; no network; standard native store signatures only',
        'scan':{k:v for k,v in result.items() if k!='stdout'},'physical_index_directories':len(indexes),
        'distinct_graph_hashes':len({r['graph_sha256'] for r in indexes}),
        'largest_native_doc_count':max((r['docs'] for r in indexes if isinstance(r['docs'],int)),default=0),
        'native_indexes':indexes,'BadGraph_exports':bad,
        'hippo_openie':{'path':str(hippo),'file_count':1,'bytes':hippo.stat().st_size,'sha256':sha(hippo),
            'documents':len(read(hippo)['docs']),'model':'gpt-4o-mini per file/source config',
            'direct_read':False,'reason':'HippoNER/triples != LightRAG prompted native entity/relation descriptions and cache identity'},
        'limitation':'Other databases, nonstandard filenames or remote assets outside scan scope not ruled out'}
    write(out/'index_inventory.json',inventory)
    return inventory,inputs

def cache_audit(out,chunks):
    requests=[];inputs=[]
    for p in sorted((PILOT/'api_cache').glob('*/request.json')):
        payload=read(p);rp=p.with_name('response.json');inputs.append(p)
        if not rp.exists():continue
        response=read(rp);inputs.append(rp)
        attempt=p.with_name('attempt.json')
        if attempt.exists():inputs.append(attempt)
        assert response.get('finish_reason')=='stop' and response.get('text'), 'incomplete historical cache must not be silently reused'
        digest=hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False,default=str).encode()).hexdigest()
        assert digest==p.parent.name==response['request_sha256'], 'historical exact request cache mismatch'
        messages=payload['messages'];isextract='Knowledge Graph Specialist' in messages[0]['content']
        kind=('glean' if len(messages)>2 else 'extract') if isextract else ('keyword' if 'keyword' in str(messages).lower() else 'other')
        content=None
        if isextract:
            user=next(m['content'] for m in messages if m['role']=='user')
            start='---Input Text---\n```\n';end='\n```\n\n---Output---'
            assert start in user and end in user
            content=user.split(start,1)[1].rsplit(end,1)[0]
        requests.append({'kind':kind,'path':str(p),'response_path':str(rp),'key':digest,'payload':payload,'response':response,
            'content':content,'content_sha256':text_sha(content) if content is not None else None})
    coverage={}
    for r in requests:
        if r['content_sha256']:coverage.setdefault(r['content_sha256'],{})[r['kind']]=r['key']
    embedding={}
    import numpy as np
    for p in sorted((PILOT/'embedding_cache').glob('*.json')):
        meta=read(p);npy=p.with_suffix('.npy')
        if not npy.exists():continue
        arr=np.load(npy,mmap_mode='r',allow_pickle=False)
        assert arr.size==4096 and np.isfinite(arr).all()
        key=hashlib.sha256(json.dumps([meta['text'],meta['instruction'],meta['model']],ensure_ascii=False).encode()).hexdigest()
        assert key==p.stem
        inputs.extend([p,npy]);embedding[key]={'path':str(npy),'sha256':sha(npy),'metadata_sha256':sha(p),
            'model':meta['model'],'instruction':meta['instruction'],'text_sha256':text_sha(meta['text']),
            'dimension':arr.size,'dtype':str(arr.dtype)}
    actual=Counter(r['kind'] for r in requests);uses=Counter()
    for r in requests:
        for k in ['prompt_tokens','completion_tokens','total_tokens']:uses[k]+=r['response']['usage'][k]
    result={'request_cache':str(PILOT/'api_cache'),'response_counts_by_stage':dict(actual),'actual_token_usage':dict(uses),
        'request_keys_verified':len(requests),'extract_chunk_texts':len(coverage),
        'complete_extract_plus_glean_texts':sum('extract' in v and 'glean' in v for v in coverage.values()),
        'current_corpus_chunks_exact_text_hit':sum(c['content_sha256'] in coverage for c in chunks),
        'coverage_by_text_sha256':coverage,'embedding_records':embedding,
        'embedding_file_count':len(embedding)*2,
        'reuse_conditions':['same sanitized chunk content','exact system/user/history prompts, model and parameters',
            'cached extraction output reused as exact glean history','same chunker/source config; regenerate payload and verify key before use',
            'document/query instruction separated; merged entity/relationship texts require exact new text match'],
        'safe_copy':'whole clean workspace copied and hash checked per condition; reference immutable original, no symlinks/hardlinks for mutable stores',
        'incremental_effect':'native insert can change existing descriptions, relation weights, sources and entity/relation embeddings; summary calls may occur',
        'mode_reuse':'local/mix/naive can query same read-only graph snapshot; query caches go to separate copies',
        'trace_storage':['graph source_id/weight/description','entity_chunks/relation_chunks KV','text_chunks full_doc_id','VDB IDs','external original source manifest'],
        'not_reusable_as_native':['HippoRAG OpenIE triples','BadGraph exports without exact prompted cache provenance'],
        'new_API_calls':0,'new_embeddings':0}
    write(out/'cache_reuse_audit.json',result)
    write_jsonl(out/'historical_api_stage_ledger.jsonl',[{'kind':r['kind'],'request_path':r['path'],'request_key':r['key'],
        'content_sha256':r['content_sha256'],'usage':r['response']['usage'],'seconds':r['response'].get('seconds'),
        'model_returned':r['response'].get('model_returned')} for r in requests])
    return requests,result,inputs
