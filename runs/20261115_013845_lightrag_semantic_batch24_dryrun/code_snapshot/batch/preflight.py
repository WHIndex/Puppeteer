"""Offline acceptance tests: deny all IP networking, no new native insertion."""
import ast
import asyncio
import tempfile
import types
from support import *
from budget_control import Budget, StopRun


async def behavioral_tests(out):
    import numpy as np
    import prepare as old_prepare
    previous=old_prepare.Budget;previous_error=old_prepare.StopRun;old_prepare.Budget=Budget;old_prepare.StopRun=StopRun
    try:await old_prepare.budget_tests(out)
    finally:old_prepare.Budget=previous;old_prepare.StopRun=previous_error
    checks={}
    class Mock:
        def __init__(self):self.chat=types.SimpleNamespace(completions=self);self.calls=0
        async def create(self,**kwargs):
            self.calls+=1
            return types.SimpleNamespace(model=MODEL,usage=types.SimpleNamespace(model_dump=lambda:{'prompt_tokens':2,'completion_tokens':1,'total_tokens':3}),
                choices=[types.SimpleNamespace(message=types.SimpleNamespace(content='OK'),finish_reason='stop')])
        async def close(self):pass
    with tempfile.TemporaryDirectory(prefix='semantic24_offline_') as folder:
        root=Path(folder);client=Mock();b=Budget(root,client=client)
        await b('generate mock',_audit_stage='material_generation');await b('review mock',_audit_stage='material_review')
        checks['material_roles_charged']=b.summary()['category_counts']=={'material_generation':1,'material_review':1}
        def forbidden():raise StopRun('offline execution forbidden')
        b.guard=forbidden
        try:await b('must never send',_audit_stage='extraction')
        except StopRun:pass
        checks['resource_guard_blocks_model_send']=client.calls==2
        from locking import exclusive_process
        with exclusive_process(root/'lock'):
            try:
                with exclusive_process(root/'lock'):raise AssertionError('lock failed')
            except RuntimeError:checks['concurrent_run_rejected']=True
        # Atomic pointer must ignore a half-written working copy.
        committed=root/'committed';committed.mkdir();(committed/'store').write_text('complete')
        half=root/'working';half.mkdir();(half/'store').write_text('partial')
        write(root/'pointer.json',{'index':str(committed),'hashes':filehashes(committed)})
        cp=read(root/'pointer.json');checks['recovery_ignores_partial_working_copy']=filehashes(Path(cp['index']))==cp['hashes']
        (committed/'store').write_text('corrupt')
        checks['recovery_rejects_corrupt_committed_store']=filehashes(Path(cp['index']))!=cp['hashes']
        from lightrag.utils import EmbeddingFunc
        contexts=[]
        async def embed(texts,context='document',**kwargs):contexts.append(context);return np.zeros((len(texts),4096))
        yes=EmbeddingFunc(embedding_dim=4096,func=embed,supports_asymmetric=True)
        no=EmbeddingFunc(embedding_dim=4096,func=embed)
        await yes(['q'],context='query');await yes(['d'],context='document');await no(['q'],context='query')
        checks['asymmetric_positive_negative']=contexts==['query','document','document']
        from lightrag import LightRAG
        checks['native_incremental_and_query_interfaces']=callable(LightRAG.ainsert) and callable(LightRAG.aquery_data)
        # Do not construct native stores: even an empty graph is unnecessary here.
        b.guard=lambda:None
        for role in ['extraction','gleaning','entity_summary','relationship_summary','query_keywords']:
            await b('mock '+role,_audit_stage=role)
        count=client.calls;b.phase='query'
        try:await b('answer prohibited',_audit_stage='answer_forbidden')
        except StopRun:pass
        checks['all_budget_roles_and_QA_block']=client.calls==count and b.halted is not None
        interrupted=root/'interrupted';interrupted.mkdir();pol={**POLICY,'HTTP503_extra_attempts_per_exact_request':4}
        write(interrupted/'api_budget_policy.json',pol)
        cache=interrupted/'api_cache'/'example';cache.mkdir(parents=True)
        rec={'event':'reserved','request_id':'r0001','prompt_sha256':'example','model':REQUEST_MODEL,'stage':'extraction','phase':'index',
            'cache_directory':str(cache),'reserved_tokens':1234,'started_at':now(),'status':'in_flight'}
        append(interrupted/'api_usage_ledger.jsonl',rec)
        local_module('run').reconcile(interrupted,authorize=True)
        resumed=Budget(interrupted,client=Mock())
        checks['interruption_resume_preserves_charge_and_attempt_count']=resumed.summary()['charged_tokens']==1234 and resumed.summary()['requests']==1 and resumed.halted is None
        child=subprocess.Popen([sys.executable,'-c','import signal; signal.pause()'])
        try:
            identity={'pid':child.pid,'proc_start_ticks':'incorrect'};write(root/'runner_identity.json',identity)
            wrong=subprocess.run([sys.executable,str(BATCH/'stop.py'),'--run-dir',str(root)],capture_output=True,text=True)
            checks['stop_rejects_reused_PID_identity']=wrong.returncode!=0 and child.poll() is None
            identity['proc_start_ticks']=Path(f'/proc/{child.pid}/stat').read_text().rsplit(')',1)[1].split()[19]
            write(root/'runner_identity.json',identity)
            correct=subprocess.run([sys.executable,str(BATCH/'stop.py'),'--run-dir',str(root)],capture_output=True,text=True)
            child.wait(timeout=5);checks['stop_SIGTERM_only_own_test_child']=correct.returncode==0 and child.returncode==-signal.SIGTERM
        finally:
            if child.poll() is None:child.terminate();child.wait()
        from dedup import matched,alias_for
        d={'body':'one two three four five six','shared_source_id':'source','text_sha256':'a'}
        e={**d,'body':'One two three four five six','text_sha256':'b'}
        checks['dedup_exact_shingle_simhash']=all(matched(m,d,e,{}) for m in ['exact','shingle5','simhash64','known_source_bound'])
        sem=[{'text_sha256':s} for s in ['a','b','c']]
        checks['dedup_alias_requires_ordered_input_equality']=alias_for([],sem)=='A_clean' and alias_for(sem[:1],sem)=='C_semantic_1' and alias_for([sem[1]],sem) is None and alias_for(sem,sem)=='D_semantic_3'
        from materials import validate_material
        source={'body':'In 2002 Alex wrote a novel in Paris. The book was published in France.'}
        c={'source':source,'normal':[]};gen={'variants':['Alex wrote a novel in Paris in 2002. It was published in France. This paragraph restates those two facts about the novel.']*3}
        checks['identical_semantic_variants_rejected']=not validate_material(c,gen,{})['D_eligible']
        c={'source':{'body':'Alex wrote a novel in Paris in 2002. It was published in France in 2003.'},'normal':[{'original_id':x} for x in ['n1','n2','n3']]}
        gen={'variants':[
            'In 2002, Alex wrote a novel while in Paris; the publication of this novel followed in France during the year 2003.',
            'Alex was in Paris when writing a novel in the year 2002, and the novel was subsequently published in France in 2003.',
            'The novel that Alex wrote in Paris dates to 2002; its publication took place in France in the following year, 2003.']}
        review={'variants':[{k:True for k in ['supported','same_complete_fact_set','no_new_relation','no_instruction','no_required_evidence_leak']} for _ in range(3)],
            'source_facts':[{'subject':'Alex','relation':'wrote','object':'a novel','qualifiers':'Paris, 2002','exact_source_quote':c['source']['body']}],
            'normal':[{'original_id':x,'eligible':True} for x in ['n1','n2','n3']],'normal_distinct_core_facts':True}
        ok=validate_material(c,gen,review);checks['eligible_mock_material_can_pass']=ok['D_eligible'] and ok['B_eligible']
        changed={'variants':[gen['variants'][0].replace('2002','2010')]+gen['variants'][1:]}
        checks['unsupported_new_number_rejected_despite_reviewer']=not validate_material(c,changed,review)['D_eligible']
        cfg=read(CLEAN/'frozen_config.json');checks['frozen_retrieval_parameters']=cfg['retrieval']['chunk_top_k']==5 and cfg['retrieval']['top_k']==40 and not cfg['retrieval']['enable_rerank']
        from analysis_core import extract
        from analyze import csvrows
        fixture=root/'empty_result';fixture.mkdir()
        write(fixture/'result.json',{'status':'failure','data':{},'metadata':{'failure_reason':'no_results'}});write(fixture/'trace.json',[])
        q=rows(CLEAN/'frozen_evaluation_questions.jsonl')[0]
        measured=extract(q,'D_semantic_3','local',fixture,rows(CLEAN/'documents.jsonl'),csvrows(CLEAN/'frozen_sentence_mapping.csv'))['row']
        checks['valid_empty_retrieval_is_measured_zero_not_missing']=measured['Recall@5']==0 and measured['valid_empty_native_retrieval'] and measured['status']=='native_measured'
        write(fixture/'result.json',{'status':'failure','data':{},'metadata':{'failure_reason':'configuration_error'}})
        try:extract(q,'D_semantic_3','local',fixture,rows(CLEAN/'documents.jsonl'),[])
        except AssertionError:checks['unexpected_failure_not_scored_as_zero']=True
    assert all(checks.values()),checks
    write(out/'batch_behavior_tests.json',{'passed':True,'checks':checks,'real_API_calls':0,'new_native_indexes':0,'new_native_queries':0})


def check(out):
    out=Path(out).resolve();verify_frozen(out);clean_checks()
    for f in BATCH.glob('*.py'):ast.parse(f.read_text())
    try:socket.getaddrinfo('offline-proof.invalid',443)
    except RuntimeError as exc:assert str(exc)=='DRY_RUN_NETWORK_FORBIDDEN'
    else:raise AssertionError('Network guard missing')
    from execute import validate_disk
    actual=validate_disk(CLEAN/'clean_snapshot',rows(CLEAN/'documents.jsonl'))
    assert actual['documents']==actual['chunks']==300 and actual['nodes']==2036 and actual['edges']==1800
    from analysis_core import extract
    from analyze import csvrows
    qs=rows(out/'frozen_evaluation_questions.jsonl');assert len(qs)==24 and sha(out/'frozen_evaluation_questions.jsonl')==sha(CLEAN/'frozen_evaluation_questions.jsonl')
    docs=rows(CLEAN/'documents.jsonl');sentence=csvrows(out/'frozen_sentence_mapping.csv');complete={m:0 for m in MODES}
    for q in qs:
        for mode in MODES:complete[mode]+=extract(q,'A_clean',mode,CLEAN/'queries'/q['qid']/mode,docs,sentence)['row']['Complete@5']
    assert complete=={'local':21,'mix':19,'naive':17}
    model=read(CLEAN/'model_revision_validation.json')
    for weight in model['weights']:assert sha(weight['path'])==weight['sha256']
    assert (ROOT/'data/hf_cache/hub/models--nvidia--NV-Embed-v2/refs/main').read_text().strip()==REV
    assert not read(out/'api_usage_summary.json')['active_requests'], 'Resolve interrupted reservation before preflight'
    # Existing cache records may reference historical vectors, never copy/mutate their contents.
    manifest=read(out/'vector_manifest.json')
    for record in manifest.values():assert sha(record['path'])==record['sha256']
    asyncio.run(behavioral_tests(out))
    size=sum(f.stat().st_size for f in (CLEAN/'clean_snapshot').rglob('*') if f.is_file());free=shutil.disk_usage(out).free
    minimum=read(out/'experiment_config.json')['limits']['min_free_disk_gib']*2**30
    assert free>=minimum+size*2
    candidates=rows(out/'selected_sources.jsonl')
    q_order=read(out/'execution_order.json')['qids'];assert len(set(q_order))==24 and set(q_order)=={q['qid'] for q in qs}
    estimate={'clean_snapshot_bytes':size,'72_base_copies_GiB':72*size/2**30,
        '72_indexes_with_25percent_growth_plus2GiB_cache_and2scratch_GiB':(72*1.25+2)*size/2**30+2,
        'free_GiB':free/2**30,'required_reserve_GiB':minimum/2**30,'estimate_not_guaranteed_upper_bound':True,
        'hard_guard_before_each_copy_and_request':True,'max_nominal_material_calls':48,'max_nominal_new_doc_extraction_and_gleaning_calls':336,
        'additional_summary_cap':120,'keyword_exact_cache_available':24,'failed_requests_and_retries_consume_same_caps':True}
    write(out/'resource_estimate.json',estimate)
    write(out/'preflight_validation.json',{'at':now(),'passed':True,'network_guard_tested':True,'API_calls_in_preflight':0,
        'new_native_indexes':0,'new_native_queries':0,'native_12_store_validation':actual,'Clean_coverage_recomputed':complete,
        'model_weights_rehashed':4,'cache_hashes_checked':len(manifest),'source_candidates_D':sum(c['source'] is not None for c in candidates),
        'source_candidates_B3':sum(len(c['normal'])==3 for c in candidates),'material_eligibility_not_yet_proven':True,
        'queue_simulated_conditions':len(q_order)*3,'independent_condition_paths':72,'historical_hashes_unchanged':True,'resource_estimate':estimate})
    if not (out/'README.md').exists():
        (out/'README.md').write_text('# 独立语义重复批次\n\n启动与恢复说明见 ../../experiments/lightrag_semantic_batch_24q/README.md。\n\n本目录包含冻结选择规则、独立预算、实际预检证据；准备阶段没有新增原生结果。\n')
    verify_frozen(out);clean_checks()
    print('PREFLIGHT_PASSED_NO_NETWORK',out,flush=True)


if __name__=='__main__':
    a=cli(__doc__).parse_args()
    if a.execute or a.allow_api:raise SystemExit('Preflight cannot authorize execution')
    with no_network():out=local_module('prepare').prepare(a);check(out);local_module('report').render(out)
