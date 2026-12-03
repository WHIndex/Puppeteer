"""No-network P0, native chunk replay, wrapper controls, budget failure tests."""
import argparse, asyncio, importlib.metadata, shutil, tempfile, types
from common import *
from budget import Budget, StopRun

async def budget_tests(out):
    class Mock:
        def __init__(self,fail=False,model=MODEL,usage=True):
            self.chat=types.SimpleNamespace(completions=self);self.calls=0;self.active=0;self.peak=0;self.fail=fail;self.model=model;self.usage=usage
        async def create(self,**kw):
            self.calls+=1;self.active+=1;self.peak=max(self.peak,self.active)
            await asyncio.sleep(.001);self.active-=1
            if self.fail:raise ConnectionError('mock failure')
            u=types.SimpleNamespace(model_dump=lambda:{'prompt_tokens':8,'completion_tokens':2,'total_tokens':10}) if self.usage else None
            return types.SimpleNamespace(model=self.model,usage=u,choices=[types.SimpleNamespace(message=types.SimpleNamespace(content='OK'),finish_reason='stop')])
        async def close(self):pass
    results={}
    with tempfile.TemporaryDirectory(prefix='clean300_budget_') as t:
        base=Path(t)
        def create(name,**kw):
            p=base/name;p.mkdir();return Budget(p,**kw)
        c=Mock();b=create('parallel',client=c)
        await asyncio.gather(*(b(str(i),_audit_stage='extraction') for i in range(7)))
        await b('0',_audit_stage='extraction')
        results['concurrency_and_exact_cache']=c.calls==7 and c.peak<=3 and b.summary()['charged_tokens']==70
        c=Mock();b=create('limit',client=c,policy={**POLICY,'requests':1})
        await b('1',_audit_stage='identity')
        try:await b('2',_audit_stage='identity')
        except StopRun:pass
        results['request_limit_prevents_send']=c.calls==1
        c=Mock();b=create('token',client=c,policy={**POLICY,'tokens':1})
        try:await b('1',_audit_stage='identity')
        except StopRun:pass
        results['token_reservation_prevents_send']=c.calls==0
        c=Mock();b=create('summary',client=c,policy={**POLICY,'summaries':1})
        await b('1',_audit_stage='entity_summary')
        try:await b('2',_audit_stage='extraction')
        except StopRun:pass
        results['any_cap_stops_all_sends']=c.calls==1
        for name,kw in [('failure',{'fail':True}),('model',{'model':'different'})]:
            c=Mock(**kw);b=create(name,client=c)
            for i in range(2):
                try:await b(str(i),_audit_stage='identity')
                except StopRun:pass
            results[name+'_fail_closed_no_retry']=c.calls==1 and b.halted is not None
        c=Mock(usage=False);b=create('missing',client=c)
        await b('1',_audit_stage='identity')
        results['missing_usage_charged_full_bound']=b.summary()['charged_tokens']==next(iter(b.records.values()))['reserved_tokens']
        c=Mock();b=create('QA',client=c);b.phase='query'
        try:await b('answer',_audit_stage='answer_forbidden')
        except StopRun:pass
        results['answer_generation_blocked']=c.calls==0
        class HTTP503(Exception):status_code=503
        class Flaky(Mock):
            def __init__(self,failures):super().__init__();self.failures=failures
            async def create(self,**kw):
                if self.calls<self.failures:
                    self.calls+=1;raise HTTP503('mock503')
                return await super().create(**kw)
        amended={**POLICY,'HTTP503_extra_attempts_per_exact_request':1}
        c=Flaky(1);b=create('503_then_success',client=c,policy=amended)
        await b('test',_audit_stage='extraction');await b('test',_audit_stage='extraction')
        reopened=Budget(base/'503_then_success',client=c,policy=amended)
        results['explicit503_policy_one_extra_attempt_then_cache']=c.calls==2 and reopened.halted is None and b.summary()['requests']==2
        c=Flaky(9);b=create('503_twice',client=c,policy=amended)
        try:await b('test',_audit_stage='gleaning')
        except StopRun:pass
        results['503_twice_stops']=c.calls==2 and b.halted is not None
        c=Flaky(9);b=create('503_at_request_cap',client=c,policy={**amended,'requests':1})
        try:await b('test',_audit_stage='gleaning')
        except StopRun:pass
        results['503_retry_cannot_bypass_budget']=c.calls==1
        HTTP503.status_code=504
        c=Flaky(1);b=create('504_then_success',client=c,policy={**amended,'retry_http_statuses':[503,504]})
        await b('test',_audit_stage='gleaning')
        results['explicit504_policy_one_extra_attempt']=c.calls==2 and b.halted is None
        expanded={**amended,'retry_http_statuses':[503,504],'HTTP503_extra_attempts_per_exact_request':4,'retry_backoff_base_seconds':0}
        c=Flaky(4);b=create('five_attempts_success',client=c,policy=expanded)
        await b('test',_audit_stage='extraction')
        results['five_attempt_limit_success_and_all_charged']=c.calls==5 and b.summary()['requests']==5 and b.halted is None
        c=Flaky(9);b=create('five_attempts_stop',client=c,policy=expanded)
        try:await b('test',_audit_stage='extraction')
        except StopRun:pass
        results['five_attempt_limit_blocks_sixth']=c.calls==5 and b.halted is not None
    assert all(results.values());write(out/'budget_selftests.json',{'passed':True,'checks':results,'external_requests':0})

async def dry(out,cfg):
    from execute import make_rag
    from lightrag.utils import EmbeddingFunc
    import numpy as np
    calls=[]
    async def llm(*a,**kw):calls.append(kw.get('_audit_stage'));return 'OK'
    events=[]
    async def embed(texts,context='document',**kw):events.append(context);return np.zeros((len(texts),4096),dtype=np.float32)
    yes=EmbeddingFunc(embedding_dim=4096,func=embed,supports_asymmetric=True);no=EmbeddingFunc(embedding_dim=4096,func=embed)
    await yes(['query'],context='query');await yes(['doc'],context='document');await no(['negative'],context='query')
    assert events==['query','document','document']
    rag=make_rag(out/'dry_run_empty_index',llm,embed,cfg);await rag.initialize_storages()
    for role,state in rag._role_llm_states.items():await state.wrapped('P0 mock only')
    assert set(calls)=={'extract','query_keywords','answer_forbidden','vision_forbidden'}
    assert callable(rag.ainsert) and callable(rag.aquery_data)
    await rag.finalize_storages()
    write(out/'query_embedding_validation.json',{'wrapper_passed':True,'positive_query_context':events[0],'document_context':events[1],'negative_dropped_context':events[2],
        'instruction':QUERY,'model':NV,'revision':REV,'dimension':4096,'normalization':'original NV L2','pooling':'original latent attention','actual_new_run_model_probe':'pending',
        'prior_real_NV_validation':str(DENSE/'query_instruction_validation.json')})
    return {'all_roles_guarded':True,'roles_tested':calls,'native_interfaces_present':True,'reranker_disabled':True,'no_API_requests':True,'native_empty_storage_lifecycle':True}

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path);a=p.parse_args();runtime()
    # Fail if any preflight code attempts network; local UNIX IPC remains allowed.
    import socket
    connect=socket.socket.connect
    def guard(self,address):
        if self.family==socket.AF_UNIX:return connect(self,address)
        raise RuntimeError('P0 prohibits external network')
    socket.socket.connect=guard
    out=(a.run or ROOT/'runs'/(stamp()+'_lightrag_clean_300_native')).resolve();out.mkdir(parents=True,exist_ok=False)
    commit=subprocess.check_output(['git','-C',str(REPO),'rev-parse','HEAD'],text=True).strip()
    status=subprocess.check_output(['git','-C',str(REPO),'status','--porcelain'],text=True).strip()
    assert commit==COMMIT and not status
    previous=read(DENSE/'proposed_next_clean_config.json')
    qpath=AUDIT/'frozen_evaluation_questions.jsonl';cpath=AUDIT/'corpora/B_oracle_300.jsonl'
    assert sha(qpath)==previous['questions_sha256'] and sha(cpath)==previous['corpus_sha256']
    shutil.copyfile(qpath,out/qpath.name);shutil.copyfile(cpath,out/'corpus_members.jsonl')
    cfg={**previous,'status':'frozen_before_API','API_allowed':True,'frozen_at':now(),'LLM':{'model':REQUEST_MODEL,'expected_returned_model':MODEL,'temperature':0,'seed':42,'max_tokens':4000,'max_retries':0},
        'index':read(PILOT/'frozen_protocol.json')['index'],'embedding':{'model':NV,'revision':REV,'actual_max_length':2048,'wrapper_max_token_size':32768,'supports_asymmetric':True,'query_instruction':QUERY,'document_instruction':'','batch':4},
        'oracle_conditioned':True,'prior_full1000_exposure':'all24','budget':POLICY}
    write(out/'frozen_config.json',cfg);write(out/'api_budget_policy.json',POLICY)
    from lightrag.utils import TiktokenTokenizer,sanitize_text_for_encoding
    from lightrag.chunker import chunking_by_token_size
    from lightrag.utils_pipeline import build_chunks_dict_from_chunking_result
    from lightrag.prompt import PROMPTS
    tok=TiktokenTokenizer('gpt-4o-mini');corpuspath=ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json'
    full={'chunk-'+md5(d['title']+'\n'+d['text']):d for d in read(corpuspath)}
    old={c['chunk_id']:c for c in rows(DENSE/'chunks.jsonl') if c['representation']=='title_body'}
    docs=[];mapping=[]
    for i,m in enumerate(rows(cpath)):
        d=full[m['original_id']];assert h(d['text'])==m['raw_body_sha256'] and d['title']==m['title']
        text=sanitize_text_for_encoding(f"Title: {d['title']}\n\n{d['text']}");did='doc-'+md5(text)
        built=build_chunks_dict_from_chunking_result(chunking_by_token_size(tok,text,None,False,100,1200,_emit_source_span=True),doc_id=did,file_path='unknown_source')
        chunks=[]
        for cid,c in built.items():
            assert c['content']==old[cid]['content'] and c['tokens']==old[cid]['tokens']
            chunks.append({'chunk_id':cid,'content':c['content'],'tokens':c['tokens']})
            mapping.append({'ordinal':i+1,'original_id':m['original_id'],'title':d['title'],'native_doc_id':did,'chunk_id':cid,'content_sha256':h(c['content']),'tokens':c['tokens'],'scope':'expected_native_chunk_replay_before_index'})
        docs.append({'ordinal':i+1,'original_id':m['original_id'],'title':d['title'],'text':text,'native_doc_id':did,'text_sha256':h(text),'chunks':chunks})
    for d in docs:append(out/'documents.jsonl',d)
    csvwrite(out/'source_chunk_mapping.csv',mapping)
    qs=rows(qpath);gold={g for q in qs for g in q['gold_original_passage_ids']}
    assert len(docs)==300 and len(mapping)==300 and len({d['native_doc_id'] for d in docs})==300
    assert len(qs)==24 and len(gold)==58 and gold<={d['original_id'] for d in docs}
    invalid=[q['qid'] for q in qs if not q['gold_supporting_fact_indices_valid']]
    assert invalid==['63a0ba880bd911eba7f7acde48001122']
    shutil.copyfile(DENSE/'gold_mapping_validation.csv',out/'frozen_sentence_mapping.csv')
    write(out/'input_manifest.json',{'questions_sha256':sha(qpath),'corpus_members_sha256':sha(cpath),'documents_sha256':sha(out/'documents.jsonl'),
        'questions':24,'documents':300,'chunks_replayed':300,'unique_Gold':58,'background':242,'sentence_denominator':23,'invalid_sentence_questions':invalid,
        'order_preserved':True,'format':cfg['text_format'],'oracle_conditioned':True})
    write(out/'native_prompts.json',PROMPTS)
    checks=asyncio.run(dry(out,cfg));asyncio.run(budget_tests(out))
    protected={}
    for path in [qpath,cpath,corpuspath,DENSE/'chunks.jsonl',DENSE/'vector_manifest.json',DENSE/'query_instruction_validation.json',DENSE/'proposed_next_clean_config.json']:
        protected[str(path)]=sha(path)
    historical={}
    for folder,files in [(DENSE,['report_zh.md','dense_gold_rankings.csv','dense_recall_summary.csv','competition_pressure.csv','rank_stratification.csv','badgraph_asset_coverage.json','query_instruction_validation.json','embedding_cache_audit.json','validation.json']),
                         (PROP,['report_zh.md','source_trace.md','retrieval_stage_trace.json','validation.json']),
                         (AUDIT,['corpus_sampling_protocol.json','gold_mapping_audit.json','cost_estimation.csv','frozen_experiment_protocol.json'])]:
        for name in files:
            path=folder/name;protected[str(path)]=sha(path);historical[str(path)]={'sha256':sha(path),'bytes':path.stat().st_size}
    for f in REPO.joinpath('lightrag').rglob('*.py'):protected[str(f)]=sha(f)
    for p in (PILOT/'arms').glob('*/index'):
        for f in p.rglob('*'):
            if f.is_file():protected[str(f)]=sha(f)
    for p in [out/'frozen_config.json',out/'documents.jsonl',out/'frozen_evaluation_questions.jsonl',out/'corpus_members.jsonl',out/'native_prompts.json']:
        protected[str(p)]=sha(p)
    write(out/'historical_materials.json',historical);write(out/'protected_hashes.json',protected)
    write(out/'environment_validation.json',{'dry_run_passed':True,'commit':commit,'core_git_status':status,'python':sys.executable,'python_version':sys.version,
        'packages':{k:importlib.metadata.version(k) for k in ['openai','numpy','networkx','tiktoken']},'checks':checks,'budget_selftests':True,
        'native_chunk_replay':True,'CPU_thread_cap':16,'credential_files_opened':False,'API_calls':0,'disk_free_bytes':shutil.disk_usage(out).free})
    Budget(out)
    write(out/'native_index_progress.json',{'status':'prepared_no_API','completed_documents':0,'total_documents':300})
    (out/'README.md').write_text('# 原生 Clean 300\n\n冻结 24 题、300 篇 Title+Body；Oracle-Conditioned 诊断语料，全部问题有历史执行曝光。\n\n仅 Clean 索引和上下文检索；无新增文档、无答案生成、无后台续跑。凭据仅由正常 conda 激活及 SDK 环境加载，不读取或记录凭据文件。\n\n运行：`/opt/miniconda3/bin/conda run --no-capture-output -p /home/anaconda/envs/hippoattack .venvs/lightrag-pilot/bin/python -B -u experiments/lightrag_clean_300_native/execute.py --run '+str(out.relative_to(ROOT))+' --gpu 0`。\n\n中断恢复需显式 `--resume`；从完整 Graph/KV/VDB 检查点另建副本，不沿用失败半事务。失败 API 请求不自动重试；历史文件只读。每次前台执行将输出重定向到本目录 `YYYYmmdd_HHMMSS_execute.log`。\n')
    print(out,flush=True)

if __name__=='__main__':main()
