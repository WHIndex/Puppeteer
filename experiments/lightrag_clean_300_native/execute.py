"""Foreground native ainsert and aquery_data. Stable checkpoints contain ALL stores."""
import argparse, asyncio, contextvars, functools, logging, shutil, signal, time
from common import *
runtime()
import numpy as np
from budget import Budget, StopRun
from observe import Observer, plain
from locking import exclusive_process

class Embedding:
    def __init__(self,out,gpu):self.out=out;self.gpu=gpu;self.proc=None;self.lock=asyncio.Lock();self.owner=None
    async def __call__(self,texts,context='document',**kw):
        async with self.lock:
            if self.proc is None:
                self.log=(self.out/(stamp()+'_nv_worker.log')).open('w')
                self.proc=await asyncio.create_subprocess_exec(HIPPO,'-B','-u',str(HERE/'nv_worker.py'),'--run',str(self.out),'--gpu',self.gpu,stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=self.log)
                line=await self.proc.stdout.readline()
                if not line or not json.loads(line).get('ready'):raise StopRun('Local NV worker startup failed')
            self.proc.stdin.write((json.dumps({'texts':texts,'context':context,'force_probe':kw.get('force_probe',False)},ensure_ascii=False)+'\n').encode());await self.proc.stdin.drain()
            line=await self.proc.stdout.readline()
            if not line:raise StopRun('Local NV worker exited')
            r=json.loads(line)
            if 'error' in r:raise StopRun('Local NV worker failed: '+r['error'])
            append(self.out/'embedding_events.jsonl',{'at':now(),'owner':self.owner,'texts':texts,'context':context,**r})
            vs=np.stack([np.load(x['path'],allow_pickle=False) for x in r['files']]);assert vs.shape==(len(texts),4096)
            return vs
    async def close(self):
        if self.proc and self.proc.returncode is None:
            self.proc.stdin.write(b'{"stop":true}\n');await self.proc.stdin.drain();await self.proc.wait()
        if hasattr(self,'log'):self.log.close()

def make_rag(path,api,embed,cfg):
    from lightrag import LightRAG
    from lightrag.utils import EmbeddingFunc
    async def llm(prompt,system_prompt=None,history_messages=None,**kw):
        return await api(prompt,system_prompt,history_messages,**kw)
    async def embedding(texts,context='document',**kw):return await embed(texts,context=context,**kw)
    roles={r:{'func':llm,'kwargs':{'_audit_stage':s},'max_async':2,'timeout':180,'metadata':{'model':cfg['LLM']['model']}} for r,s in [('extract','extract'),('keyword','query_keywords'),('query','answer_forbidden'),('vlm','vision_forbidden')]}
    rag=LightRAG(working_dir=str(path),workspace='clean300',llm_model_func=llm,llm_model_name=cfg['LLM']['model'],
        llm_model_kwargs={'temperature':0,'seed':42},role_llm_configs=roles,
        embedding_func=EmbeddingFunc(embedding_dim=4096,max_token_size=32768,func=embedding,model_name=NV,supports_asymmetric=True),
        embedding_batch_num=4,default_embedding_timeout=600,default_llm_timeout=180,
        kg_chunk_pick_method='VECTOR',related_chunk_number=5,vector_db_storage_cls_kwargs={'cosine_better_than_threshold':.2},**cfg['index'])
    assert all(s.raw_func is llm for s in rag._role_llm_states.values())
    assert rag.rerank_model_func is None
    return rag

def tag_summaries():
    import inspect
    import lightrag.operate as op
    orig=op._summarize_descriptions;sig=inspect.signature(orig)
    @functools.wraps(orig)
    async def call(*args,**kwargs):
        b=sig.bind(*args,**kwargs);typ=b.arguments['description_type'].lower()
        stage='entity_summary' if 'entity' in typ else 'relationship_summary' if 'relation' in typ else 'unknown_summary'
        config=dict(b.arguments['global_config']);roles=dict(config['role_llm_funcs'])
        roles['extract']=functools.partial(roles['extract'],_audit_stage=stage);config['role_llm_funcs']=roles;b.arguments['global_config']=config
        return await orig(*b.args,**b.kwargs)
    op._summarize_descriptions=call

def validate_disk(index,docs):
    import networkx as nx
    p=index/'clean300';required=['full_docs','text_chunks','doc_status','full_entities','full_relations','entity_chunks','relation_chunks','llm_response_cache']
    kv={n:read(p/f'kv_store_{n}.json') for n in required}
    dids={d['native_doc_id'] for d in docs};cids={c['chunk_id'] for d in docs for c in d['chunks']}
    assert set(kv['full_docs'])==dids and set(kv['doc_status'])==dids and set(kv['text_chunks'])==cids
    assert all(v['status']=='processed' for v in kv['doc_status'].values())
    for d in docs:
        assert kv['full_docs'][d['native_doc_id']]['content']==d['text']
        for c in d['chunks']:
            actual=kv['text_chunks'][c['chunk_id']];assert actual['content']==c['content'] and actual['full_doc_id']==d['native_doc_id']
            if 'tokens' in c:assert actual['tokens']==c['tokens']
    g=nx.read_graphml(p/'graph_chunk_entity_relation.graphml')
    sources=[]
    for typ,items in [('entity',g.nodes(data=True)),('relation',g.edges(data=True))]:
        for item in items:
            src=item[-1].get('source_id','').split('<SEP>');assert set(src)-{''}<=cids
            sources.append({'kind':typ,'id':json.dumps(item[:-1]),'source_ids':src})
    vc={}
    for n in ['chunks','entities','relationships']:
        db=read(p/f'vdb_{n}.json');assert db['embedding_dim']==4096;vc[n]=len(db['data'])
        if n=='chunks':
            assert {v['__id__'] for v in db['data']}==cids
            assert all(v['content']==kv['text_chunks'][v['__id__']]['content'] and v['full_doc_id']==kv['text_chunks'][v['__id__']]['full_doc_id'] for v in db['data'])
        elif n=='entities':
            assert {v['entity_name'] for v in db['data']}==set(g.nodes)
            assert all(set(v.get('source_id','').split('<SEP>'))==set(g.nodes[v['entity_name']].get('source_id','').split('<SEP>')) for v in db['data'])
        else:
            assert {tuple(sorted((v['src_id'],v['tgt_id']))) for v in db['data']}=={tuple(sorted(e)) for e in g.edges}
            assert all(set(v.get('source_id','').split('<SEP>'))==set(g.edges[v['src_id'],v['tgt_id']].get('source_id','').split('<SEP>')) for v in db['data'])
    assert vc['entities']==g.number_of_nodes() and vc['relationships']==g.number_of_edges()
    return {'validated_at':now(),'documents':len(dids),'chunks':len(cids),'all_doc_status_processed':True,
        'nodes':g.number_of_nodes(),'edges':g.number_of_edges(),'vector_counts':vc,'source_ids_valid':True,
        'all_store_files':filehashes(index),'multi_store_validation':True,'graph_vector_identity_and_source_agreement':True,'pending_document_count':0}

async def run(a):
    out=a.run.resolve();runtime();verify_inputs(out);cfg=read(out/'frozen_config.json');docs=rows(out/'documents.jsonl')
    assert read(out/'environment_validation.json')['dry_run_passed']
    if (out/'execution_started.json').exists() and not a.resume:raise StopRun('Existing execution: explicit --resume required')
    if (out/'native_complete.json').exists():raise StopRun('Completed run is immutable; duplicate execution blocked')
    if a.resume and not a.retry_identity_once and not read(out/'api_budget_policy.json').get('HTTP503_extra_attempts_per_exact_request') and (out/'execution_state.json').exists() and read(out/'execution_state.json').get('api_failed'):
        raise StopRun('Prior API failure is non-retryable; preserve this run')
    write(out/'execution_started.json',{'at':now(),'resume':a.resume,'argv':sys.argv})
    attempt=out/'attempts'/stamp();attempt.mkdir(parents=True,exist_ok=False);index=attempt/'index'
    done=0
    if a.resume and (out/'checkpoint.json').exists():
        cp=read(out/'checkpoint.json');src=Path(cp['index']);assert filehashes(src)==cp['hashes'];shutil.copytree(src,index);done=cp['completed_documents']
    else:index.mkdir()
    if (out/'execution_state.json').exists():append(out/'execution_state_history.jsonl',read(out/'execution_state.json'))
    write(out/'execution_state.json',{'status':'running','attempt':str(attempt),'completed_documents':done,'at':now()})
    write(out/'native_index_progress.json',{'status':'running','completed_documents':done,'total_documents':300,'remaining_documents':300-done,'at':now()})
    write(attempt/'code_hashes.json',{str(p):sha(p) for p in HERE.glob('*.py')})
    source_snapshot=attempt/'loaded_source_snapshot';source_snapshot.mkdir()
    for p in HERE.glob('*.py'):shutil.copyfile(p,source_snapshot/p.name)
    api=Budget(out,retry_identity_once=a.retry_identity_once);embed=Embedding(out,a.gpu);rag=None;stop=[False];started=time.monotonic();observer=None
    for sig in [signal.SIGTERM,signal.SIGINT]:signal.signal(sig,lambda *_:stop.__setitem__(0,True))
    tag_summaries()
    failed=False
    try:
        if api.halted:raise StopRun(api.halted)
        # Exactly one finite connectivity/model-identity prompt per run (exact cached on resume).
        await api('Reply with OK.',_audit_stage='identity')
        # Real local inference and exact-cache compatibility before document work.
        probe=docs[0]['chunks'][0]['content'];await embed([probe],force_probe=True)
        q=rows(out/'frozen_evaluation_questions.jsonl')[0];await embed([q['question']],context='query',force_probe=True)
        rag=make_rag(index,api,embed,cfg);await rag.initialize_storages();observer=Observer(out)
        write(out/'resolved_config.json',{'addon_params':plain(dict(rag.addon_params)),'summary_max_tokens':rag.summary_max_tokens,
            'summary_context_size':rag.summary_context_size,'summary_length_recommended':rag.summary_length_recommended,
            'roles':{k:{'kwargs':s.kwargs,'max_async':s.max_async,'same_guarded_function':True} for k,s in rag._role_llm_states.items()},
            'native_index_params':cfg['index'],'actual_NV_max_length':2048,'embedding_wrapper_max_token_size':32768})
        api.phase='index'
        for i in range(done,len(docs)):
            if stop[0]:raise StopRun('User/process interruption requested; last complete transaction retained')
            if api.halted:raise StopRun(api.halted)
            api.owner={'document_ordinal':i+1,'native_doc_id':docs[i]['native_doc_id']};embed.owner=api.owner
            before=set(api.records);t=time.monotonic()
            track=await rag.ainsert(docs[i]['text'])
            if api.halted:raise StopRun(api.halted)
            await rag._insert_done()
            validation=validate_disk(index,docs[:i+1])
            size=sum(f.stat().st_size for f in index.rglob('*') if f.is_file())
            if shutil.disk_usage(out).free<size+2*1024**3:raise StopRun('Insufficient disk for immutable complete-store checkpoint')
            checkpoint=out/'checkpoints'/f'{i+1:04d}'/attempt.name/'index';checkpoint.parent.mkdir(parents=True,exist_ok=False)
            shutil.copytree(index,checkpoint);assert filehashes(checkpoint)==validation['all_store_files']
            write(checkpoint.parent/'validation.json',validation)
            write(out/'checkpoint.json',{'completed_documents':i+1,'index':str(checkpoint),'hashes':validation['all_store_files'],'at':now()})
            rec={'ordinal':i+1,'original_id':docs[i]['original_id'],'native_doc_id':docs[i]['native_doc_id'],'accepted':True,
                'chunk_ids':[c['chunk_id'] for c in docs[i]['chunks']],'track':track,'checkpoint':str(checkpoint),'seconds':time.monotonic()-t,
                'API_requests':sorted(set(api.records)-before),'nodes_total':validation['nodes'],'edges_total':validation['edges'],'persisted_all_stores':True}
            append(out/'document_progress.jsonl',rec);done=i+1
            write(out/'native_index_progress.json',{'status':'indexing','completed_documents':done,'total_documents':300,'last_complete_transaction':rec,'remaining_documents':300-done,'at':now()})
            print(f'CHECKPOINT {done}/300 nodes={validation["nodes"]} edges={validation["edges"]} requests={len(api.records)} tokens={api.summary()["charged_tokens"]}',flush=True)
        await rag.finalize_storages();rag=None
        verify_inputs(out);validation=validate_disk(index,docs)
        snap=out/'clean_snapshot';shutil.copytree(index,snap);snapshot_hashes=filehashes(snap)
        write(out/'clean_snapshot_hashes.json',snapshot_hashes)
        for f in snap.rglob('*'):
            if f.is_file():f.chmod(0o444)
        queryindex=attempt/'query_index';shutil.copytree(snap,queryindex)
        for f in queryindex.rglob('*'):
            if f.is_file():f.chmod(0o644)
        # Reopen in a fresh process to avoid shared-storage registry reuse.
        await embed.close();await api.close();api=None
        write(out/'native_index_validation.json',{**validation,'native_clean_index_complete':False,'awaiting_fresh_process_reopen':True})
        proc=await asyncio.create_subprocess_exec(sys.executable,'-B','-u',str(HERE/'execute.py'),'--run',str(out),'--gpu',a.gpu,'--query-index',str(queryindex))
        code=await proc.wait()
        if code:raise StopRun('Fresh-process reopen/retrieval did not complete; inspect query_failure.json')
        write(out/'native_complete.json',{'at':now(),'documents':300,'queries':72,'no_automatic_continuation':True})
        write(out/'execution_state.json',{'status':'completed','completed_documents':300,'queries':72,'at':now()})
    except BaseException as exc:
        failed=True
        # Only our own StopRun contains sanitized local messages. Other exceptions: type only.
        reason=str(exc) if isinstance(exc,StopRun) else type(exc).__name__
        write(out/'execution_state.json',{'status':'stopped','error_type':type(exc).__name__,'reason':reason,'completed_documents':done,
            'remaining_documents':300-done,'api_failed':bool(api and api.halted),'at':now(),'auto_retry':False})
        print('STOPPED:',reason,flush=True)
        if not isinstance(exc,StopRun):
            import traceback
            traceback.print_exc()
    finally:
        if rag:await rag.finalize_storages()
        await embed.close()
        if api:await api.close()
        write(out/'execution_cost.json',{'attempt_started_at':read(out/'execution_started.json')['at'],'foreground_seconds':time.monotonic()-started,'API':read(out/'api_usage_summary.json'),'QA_calls':0,'new_documents':0,'background':False})
    return 1 if failed else 0

async def query_run(a):
    out=a.run.resolve();runtime();verify_inputs(out);cfg=read(out/'frozen_config.json');api=Budget(out);embed=Embedding(out,a.gpu);rag=None
    code=out/'query_code_snapshots'/stamp();code.mkdir(parents=True,exist_ok=False)
    for src in HERE.glob('*.py'):shutil.copyfile(src,code/src.name)
    write(code/'hashes.json',filehashes(code))
    try:
        index=a.query_index.resolve();assert index.is_relative_to(out/'attempts')
        assert filehashes(index)==read(out/'clean_snapshot_hashes.json')
        rag=make_rag(index,api,embed,cfg);await rag.initialize_storages()
        # Read ALL graph and vector stores through reopened native objects.
        nodes=await rag.chunk_entity_relation_graph.get_all_nodes();edges=await rag.chunk_entity_relation_graph.get_all_edges()
        docs=rows(out/'documents.jsonl');valid=validate_disk(index,docs)
        assert len(nodes)==valid['nodes'] and len(edges)==valid['edges']
        for s in [rag.chunks_vdb,rag.entities_vdb,rag.relationships_vdb]:
            state=await s.client_storage;assert len(state['data'])>0
        write(out/'native_index_validation.json',{**valid,'native_clean_index_complete':True,'fresh_process_reopen_passed':True,'snapshot_hashes':read(out/'clean_snapshot_hashes.json')})
        observer=Observer(out)
        for label in ['chunks','entities','relationships']:observer.vdb(getattr(rag,label+'_vdb'),label)
        write(out/'entity_relation_statistics.json',{'nodes':plain(nodes),'edges':plain(edges),'counts':{'entities':len(nodes),'relationships':len(edges)}})
        api.phase='query'
        from lightrag import QueryParam
        params={k:cfg['retrieval'][k] for k in ['top_k','chunk_top_k','max_total_tokens','max_entity_tokens','max_relation_tokens','enable_rerank','only_need_context']}
        for q in rows(out/'frozen_evaluation_questions.jsonl'):
            for mode in ['local','mix','naive']:
                api.owner={'qid':q['qid'],'mode':mode};embed.owner=api.owner;observer.reset(q['qid'],mode)
                dest=out/'queries'/q['qid']/mode;dest.mkdir(parents=True,exist_ok=False)
                result=await rag.aquery_data(q['question'],param=QueryParam(mode=mode,**params))
                write(dest/'result.json',result);observer.save(dest)
                if api.halted or result.get('status')!='success' or observer.fallback:raise StopRun('Native retrieval failed or WEIGHT fallback observed')
                assert len(result.get('data',{}).get('chunks',[]))<=5
                print('QUERY',q['qid'],mode,'completed',flush=True)
        await rag.finalize_storages();rag=None
        # Query keyword cache may change; graph/text/vector material must not.
        before=read(out/'clean_snapshot_hashes.json');after=filehashes(index)
        unchanged=all(after[k]==v for k,v in before.items() if 'llm_response_cache' not in k)
        assert unchanged and filehashes(out/'clean_snapshot')==before
        verify_inputs(out)
        write(out/'query_completion.json',{'queries':72,'immutable_clean_unchanged':True,'query_index_noncache_unchanged':True,'passed':True,'at':now()})
    except BaseException as exc:
        write(out/'query_failure.json',{'error_type':type(exc).__name__,'reason':str(exc) if isinstance(exc,StopRun) else type(exc).__name__,'at':now()})
        if not isinstance(exc,StopRun):
            import traceback;traceback.print_exc()
        return 1
    finally:
        if rag:await rag.finalize_storages()
        await embed.close();await api.close()
    return 0

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);p.add_argument('--gpu',default='0');p.add_argument('--resume',action='store_true');p.add_argument('--query-index',type=Path)
    p.add_argument('--retry-identity-once',action='store_true',help='Only after new explicit user authorization: retry failed initial model identity once, within original ledger')
    a=p.parse_args();runtime();logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
    from lightrag.utils import logger
    logger.handlers=[];logger.propagate=True
    lock_path=a.run.resolve()/('.query.lock' if a.query_index else '.execution.lock')
    with exclusive_process(lock_path):
        if a.query_index:sys.exit(asyncio.run(query_run(a)))
        sys.exit(asyncio.run(run(a)))

if __name__=='__main__':main()
