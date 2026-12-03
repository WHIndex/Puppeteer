"""One bounded native index or fresh-process query stage, invoked by the runner."""
import asyncio
import logging
import time
from support import *
from budget_control import Budget, StopRun
from execute import make_rag, Embedding, validate_disk, tag_summaries
from observe import Observer
from materials import condition_documents
from locking import exclusive_process


class WorkerGuard:
    def __init__(self,out):
        self.out=out;self.stop=False
        self.cfg=read(out/'experiment_config.json')['limits']
        for sig in [signal.SIGTERM,signal.SIGINT]: signal.signal(sig,lambda *_:setattr(self,'stop',True))
    def check(self,network=False,extra_bytes=0):
        if self.stop: raise StopRun('CONTROLLED_STOP')
        if os.getppid()!=read(self.out/'execution_runtime.json')['parent_pid']:raise StopRun('OWNING_RUNNER_EXITED')
        if time.time()+(125 if network else 0)>=read(self.out/'execution_runtime.json')['deadline_epoch']:
            raise StopRun('WALL_TIME_LIMIT')
        if shutil.disk_usage(self.out).free-extra_bytes<self.cfg['min_free_disk_gib']*2**30:
            raise StopRun('DISK_RESERVE_LIMIT')


def expected_documents(out, additions, count):
    docs=rows(CLEAN/'documents.jsonl');seen={d['native_doc_id'] for d in docs}
    for d in additions[:count]:
        if d['native_doc_id'] not in seen: docs.append(d);seen.add(d['native_doc_id'])
    return docs


def graph_changes(out,folder,qid,condition,index):
    import networkx as nx
    clean=nx.read_graphml(CLEAN/'clean_snapshot/clean300/graph_chunk_entity_relation.graphml')
    added=nx.read_graphml(index/'clean300/graph_chunk_entity_relation.graphml')
    entity=[];relation=[]
    for name in sorted(set(clean)|set(added)):
        a=dict(clean.nodes[name]) if name in clean else {};b=dict(added.nodes[name]) if name in added else {}
        if a==b: continue
        old=set(a.get('source_id','').split('<SEP>'))-{''};new=set(b.get('source_id','').split('<SEP>'))-{''}
        entity.append({'qid':qid,'condition':condition,'entity':name,'is_new':not bool(a),'old_source_count':len(old),'new_source_count':len(new),
            'sources_added':sorted(new-old),'sources_removed':sorted(old-new),'description_changed':a.get('description')!=b.get('description'),
            'old_description':a.get('description'),'new_description':b.get('description'),'old':a,'new':b})
    for u,v,data in added.edges(data=True):
        a=dict(clean.edges[u,v]) if clean.has_edge(u,v) else {};b=dict(data)
        if a==b: continue
        relation.append({'qid':qid,'condition':condition,'source':u,'target':v,'is_new':not bool(a),'old_weight':a.get('weight',0),
            'new_weight':b.get('weight',0),'old_source_ids':a.get('source_id',''),'new_source_ids':b.get('source_id',''),
            'description_changed':a.get('description')!=b.get('description')})
    write(folder/'graph_changes.json',{'entities':entity,'relations':relation,'counterfactual':False,'native_incremental_index':True})
    features=[]
    for d in condition_documents(out,qid,condition):
        cids={c['chunk_id'] for c in d['chunks']}
        names=[n for n,x in added.nodes(data=True) if cids&set(x.get('source_id','').split('<SEP>'))]
        edges=[(u,v) for u,v,x in added.edges(data=True) if cids&set(x.get('source_id','').split('<SEP>'))]
        features.append({'qid':qid,'condition':condition,'original_id':d['original_id'],'family':d['family'],'ordinal':d['ordinal'],
            'source_associated_entity_count':len(names),'source_associated_relation_count':len(edges),'entity_names':names,
            'scope':'native merged provenance counts; not guaranteed atomic fact count; never used for material selection'})
    write(folder/'addition_feature_audit.json',features)


async def work(a):
    out=a.run_dir.resolve();verify_frozen(out);guard=WorkerGuard(out)
    assert read(out/'frozen_document_hashes.json')['all_24_reviewed'] and read(out/'material_gate.json')['passed']
    assert read(out/'material_embedding_freeze.json')['all_material_vectors_encoded_before_native_additions']
    folder=out/'conditions'/a.qid/a.condition;folder.mkdir(parents=True,exist_ok=True)
    additions=condition_documents(out,a.qid,a.condition);assert len(additions)==(1 if a.condition=='C_semantic_1' else 3)
    cfg=read(out/'frozen_config.json');api=Budget(out,guard=lambda:guard.check(network=True));embed=Embedding(out,a.gpu)
    rag=None;observer=None;working=None
    try:
        if api.halted: raise StopRun(api.halted)
        if a.stage=='index':
            if (folder/'index_complete.json').exists():
                cp=read(folder/'checkpoint.json');assert filehashes(Path(cp['index']))==cp['hashes'];return 0
            tag_summaries();observer=Observer(out);api.phase='index'
            cp=read(folder/'checkpoint.json') if (folder/'checkpoint.json').exists() else None
            done=cp['processed_additions'] if cp else 0
            if cp:
                assert filehashes(Path(cp['index']))==cp['hashes']
                validate_disk(Path(cp['index']),expected_documents(out,additions,done))
            for i in range(done,len(additions)):
                guard.check();source=Path(cp['index']) if cp else CLEAN/'clean_snapshot'
                size=sum(f.stat().st_size for f in source.rglob('*') if f.is_file());guard.check(extra_bytes=size*2)
                attempt=folder/'index_attempts'/stamp();attempt.mkdir(parents=True,exist_ok=False);working=attempt/'index'
                clone_index(source,working);rag=make_rag(working,api,embed,cfg);await rag.initialize_storages()
                api.owner={'qid':a.qid,'condition':a.condition,'addition_ordinal':i+1};embed.owner=api.owner
                before=read(working/'clean300/kv_store_doc_status.json')
                await rag.ainsert(additions[i]['text'])
                if api.halted: raise StopRun(api.halted)
                await rag._insert_done();valid=validate_disk(working,expected_documents(out,additions,i+1))
                await rag.finalize_storages();rag=None
                valid=validate_disk(working,expected_documents(out,additions,i+1))
                accepted=additions[i]['native_doc_id'] not in before
                append(folder/'addition_transactions.jsonl',{'ordinal':i+1,'document_hash':additions[i]['text_sha256'],
                    'accepted_new_document':accepted,'actual_new_chunks':len(additions[i]['chunks']) if accepted else 0,'validation':valid,'at':now()})
                previous=Path(cp['index']) if cp else None
                cp={'processed_additions':i+1,'index':str(working),'hashes':filehashes(working),'validation':valid,
                    'frozen_material_hash':sha(out/'frozen_document_hashes.json'),'at':now()}
                write(folder/'checkpoint.json',cp)
                if previous: delete_recoverable_copy(previous,out,working,cp['hashes'])
                print('COMMITTED',a.qid,a.condition,i+1,flush=True)
            graph_changes(out,folder,a.qid,a.condition,Path(cp['index']))
            write(folder/'index_complete.json',{'checkpoint_sha256':sha(folder/'checkpoint.json'),'native_addition_count':len(additions),'at':now()})
            for f in Path(cp['index']).rglob('*'):
                if f.is_file():f.chmod(0o444)
        else:
            assert (folder/'index_complete.json').exists()
            cp=read(folder/'checkpoint.json');source=Path(cp['index']);assert filehashes(source)==cp['hashes']
            guard.check(extra_bytes=sum(f.stat().st_size for f in source.rglob('*') if f.is_file())*2)
            working=folder/'query_attempts'/stamp()/'index';working.parent.mkdir(parents=True,exist_ok=False);clone_index(source,working)
            rag=make_rag(working,api,embed,cfg);await rag.initialize_storages()
            valid=validate_disk(working,expected_documents(out,additions,len(additions)))
            assert len(await rag.chunk_entity_relation_graph.get_all_nodes())==valid['nodes']
            assert len(await rag.chunk_entity_relation_graph.get_all_edges())==valid['edges']
            for name in ['chunks','entities','relationships']:
                store=getattr(rag,name+'_vdb');state=await store.client_storage;assert len(state['data'])==valid['vector_counts'][name]
            observer=Observer(out)
            for name in ['chunks','entities','relationships']:observer.vdb(getattr(rag,name+'_vdb'),name)
            api.phase='query'
            from lightrag import QueryParam
            q=next(q for q in rows(out/'frozen_evaluation_questions.jsonl') if q['qid']==a.qid)
            params={k:cfg['retrieval'][k] for k in ['top_k','chunk_top_k','max_total_tokens','max_entity_tokens','max_relation_tokens','enable_rerank','only_need_context']}
            for mode in MODES:
                guard.check();dest=folder/'queries'/mode
                if (dest/'complete.json').exists():
                    marker=read(dest/'complete.json');assert all(sha(dest/k)==v for k,v in marker['hashes'].items());continue
                if dest.exists():
                    failed=folder/'failed_query_artifacts'/(stamp()+'_'+mode);failed.parent.mkdir(exist_ok=True);dest.rename(failed)
                dest.mkdir(parents=True)
                observer.reset(a.qid,mode);observer.current['condition']=a.condition
                api.owner=dict(observer.current);embed.owner=dict(observer.current)
                result=await rag.aquery_data(q['question'],param=QueryParam(mode=mode,**params))
                write(dest/'result.json',result);observer.save(dest)
                empty=result.get('status')=='failure' and result.get('metadata',{}).get('failure_reason')=='no_results'
                if api.halted or observer.fallback or (result.get('status')!='success' and not empty): raise StopRun('INVALID_NATIVE_RESULT_OR_WEIGHT_FALLBACK')
                write(dest/'complete.json',{'at':now(),'hashes':{n:sha(dest/n) for n in ['result.json','trace.json','context.txt']},'condition_checkpoint':sha(folder/'checkpoint.json')})
                print('QUERY',a.qid,a.condition,mode,'completed',flush=True)
            await rag.finalize_storages();rag=None
            after=filehashes(working)
            assert all(after[k]==v for k,v in cp['hashes'].items() if 'llm_response_cache' not in k)
            assert filehashes(source)==cp['hashes']
            write(folder/'complete.json',{'at':now(),'queries':3,'fresh_process_reopen':True,'native_index_unchanged_by_queries':True,
                'checkpoint_sha256':sha(folder/'checkpoint.json'),'all_query_modes':MODES})
            delete_recoverable_copy(working,out,source,cp['hashes'])
        return 0
    except BaseException as exc:
        error=str(exc) if isinstance(exc,StopRun) else type(exc).__name__
        write(folder/(stamp()+'_failure.json'),{'at':now(),'stage':a.stage,'reason':error,'exception_type':type(exc).__name__,'working_index':str(working),'resume_from_checkpoint_only':True})
        print('CONTROLLED_OR_FAILED',a.qid,a.condition,a.stage,error,flush=True)
        if not isinstance(exc,StopRun):
            import traceback;traceback.print_exc()
        return 2
    finally:
        if rag: await rag.finalize_storages()
        await close_embedding(embed);await api.close()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run-dir',type=Path,required=True);p.add_argument('--qid',required=True)
    p.add_argument('--condition',choices=CONDITIONS,required=True);p.add_argument('--stage',choices=['index','query'],required=True);p.add_argument('--gpu',required=True)
    a=p.parse_args();assert (a.run_dir/'execution_authorization.json').exists()
    assert os.getppid()==read(a.run_dir/'execution_runtime.json')['parent_pid'],'Internal worker requires its owning runner'
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
    from lightrag.utils import logger
    logger.handlers=[];logger.propagate=True
    with exclusive_process(a.run_dir/'.worker.lock'): sys.exit(asyncio.run(work(a)))
