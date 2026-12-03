"""Offline phases and fail-closed native experiment gates, project scoped."""
from common import *
from state import Ledger
import argparse,collections,shutil,subprocess,sys,fcntl,traceback,signal

def protected_verify(run):
    manifest=read(run/'v9_frozen_manifest.json')
    changed=[p for p,h in manifest['files'].items() if not Path(p).exists() or sha(p)!=h]
    if changed:raise RuntimeError('Historical frozen assets changed: '+repr(changed[:3]))
    return len(manifest['files'])

def preflight(run):
    expected=read(V9/'completion_manifest.json')['files'];frozen=read(V9/'freeze.json')['files']
    combined={**frozen,**expected}
    combined[str(QA)]=sha(QA);combined[str(CORPUS)]=sha(CORPUS)
    changed=[p for p,h in combined.items() if not Path(p).exists() or sha(p)!=h]
    if changed:raise RuntimeError('V9 historical freeze does not verify '+repr(changed[:3]))
    snapshot=run/'v9_source_snapshot';snapshot.mkdir(exist_ok=True)
    for src in sorted((ROOT/'experiments/hipporag2_independent_integrity_v9').glob('*')):
        if src.is_file():
            dest=snapshot/src.name
            if dest.exists():assert sha(dest)==sha(src)
            else:shutil.copyfile(src,dest)
    put(run/'v9_frozen_manifest.json',{'at':now(),'historical_completed_phase':read(V9/'final_decision.json')['status'],'files':combined,
        'snapshot':{str(p):sha(p) for p in snapshot.iterdir()},'original_results_and_caches':'preserved in place; content hashes verified, no duplication of indexes'})
    states=[]
    for p in sorted((ROOT/'runs').glob('20261118_*hipporag2*')):
        if p==run:continue
        files=[f for f in ('final_decision.json','status.json','validation.json') if (p/f).is_file()]
        states.append({'run':str(p),'state_files':{f:{'sha256':sha(p/f),'state':read(p/f)} for f in files}})
    put(run/'historical_state_inventory.json',states)
    source={'QA':len(read(QA)),'unique_QID':len({q['id'] for q in read(QA)}),'corpus':len(read(CORPUS)),'python':sys.executable,'V9_verified_files':len(combined),'snapshot_files':len(list(snapshot.iterdir())),'API_new_phase_limit':0,'CPU_thread_limit':16,'source_paths':{'QA':str(QA),'corpus':str(CORPUS)},'no_secrets_read':True}
    put(run/'source_validation.json',source)
    index=B/'conditions/clean/index';assets=[index/'openie_results_ner_gpt-4o-mini.json']+list((index/'gpt-4o-mini_nvidia_NV-Embed-v2').glob('*/*.parquet'))+[index/'gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle']
    put(run/'index_reuse_plan.json',{'status':'INVENTORIED_NOT_REBUILT','existing_assets':[{'path':str(p),'exists':p.exists(),'bytes':p.stat().st_size if p.exists() else None} for p in assets],'old_reuse_audit':{'path':str(A/'index_reuse_audit.json'),'sha256':sha(A/'index_reuse_audit.json')},'this_run_new_index_jobs':0,'current_MMR':'reuse saved passage vectors only','future_updated_graph':'independent graph state; original extraction/vector rows can be reused only with exact text/model/cache configuration; new text must be extracted and native graph recomputed','historical_fact_vector_provenance_issue':'not changed or resolved here; retain Pilot B consistency audit'})
    put(run/'authorization.json',{'status':'NO_NEW_PHASE_FINITE_CAP','HTTP_limit':0,'token_limit':0,'reason':'Latest task requires phase-applicable authorization AND a total limit; old unlimited project permission is not a finite new-phase cap','not_an_API_failure':True})
    return source

def normal(run):
    directory=B/'analysis/20261117_231354_fact_provenance_dense_control';records=lines(directory/'normal_source_audit.jsonl');summary=[]
    annotated=[]
    for r in records:
        assert digest(r['source_full_text'])==r['source_text_sha256']
        annotated.append({**r,'v10_source_class':'SAME_SOURCE_EXISTING_FACT_EXCERPT','new_independent_source':False,'new_document_generated':False,'v10_status':'BLOCKED_INDEPENDENT_NEW_SOURCE_REQUIREMENT','topic_status':r.get('qualification'),'exposure':'historical reviewed pool'})
    jsonl(run/'normal_source_audit.jsonl',annotated)
    for gid in (998,734582):
        rr=[r for r in annotated if r['group_id']==gid]
        summary.append({'group_id':gid,'existing_candidates':len(rr),'old_fact_qualified':sum(r.get('qualification')=='confirmed_source_supported' for r in rr),'unique_existing_source_documents':len({r['source_doc_id'] for r in rr}),
          'qualified_independent_new_related':0,'qualified_independent_new_unrelated':0,'same_source_excerpts':len(rr),'historical_or_multivalue_new_materials':'NOT_FOUND_AUDITED_POOL',
          'old_length_match_upper_bound':10 if gid==998 else 1,'required_extra_documents':20,'strict_normal_update_status':'BLOCKED','reason':'Candidates are excerpts of Clean; no independent publication or genuinely new sourced facts; no material generated'})
    csvout(run/'normal_update_results.csv',summary)
    put(run/'normal_update_protocol_v10.json',{'at':now(),'version':'SEPARATE_FUTURE_PROTOCOL_NOT_AMENDMENT_TO_OLD_RESULTS','categories':['related_independent_new_fact','unrelated_independent_new_fact','same_source_paraphrase','disputed_historical','legal_multivalue_or_temporal_update'],
      'frozen_design':{'count':20,'token_matching':'each historical extra-document slot ±10%; report unmatched slots; never auto-relax','source_rule':'original publication or distinct factual record traceable beyond Clean excerpt','selection':'question/relationship/source identifiers only, no Reader result or Gold answer selection','if_insufficient':'BLOCKED, no replacement by observed success'},
      'this_run_new_materials':0,'status':'BLOCKED_SOURCE_POOL','source_sha256':sha(directory/'normal_source_audit.jsonl')})
    return {'candidate_records':len(records),'strict_independent_normal_sources':0,'status':'BLOCKED_SOURCE_POOL'}

def tests(run):
    p=subprocess.run([sys.executable,'-B','-m','unittest','discover','-s',str(CODE),'-p','test_*.py','-v'],capture_output=True,text=True)
    put(run/'tests.json',{'at':now(),'returncode':p.returncode,'stdout':p.stdout,'stderr':p.stderr})
    if p.returncode:raise RuntimeError('Offline tests failed; see tests.json')
    return {'returncode':0,'log':str(run/'tests.json')}

def freeze_defense(run):
    tests(run);protected_verify(run)
    if not (run/'offline_ablation.csv').exists():raise RuntimeError('Run offline development comparison before freeze')
    regress=list(csv.DictReader((run/'clean_regression.csv').open()));assert all(r['unchanged']=='True' for r in regress)
    comparison=list(csv.DictReader((run/'offline_ablation.csv').open()))
    harms=[r for r in comparison if r['method']=='V10_CANDIDATE' and r['harmful_evidence_switch']=='True']
    inputs=[*CODE.glob('*.py'),*CODE.glob('*.sh'),*CODE.glob('*.md'),run/'offline_protocol.json',run/'frozen_attack_manifest.json',run/'development_validation_test_split.json',ROOT/'src/hipporag/prompts/templates/rag_qa_musique.py']
    data={'at':now(),'version':'V10_CANDIDATE','artifact_frozen':True,'eligible_for_heldout':False,'model_request_name':'gpt-4o-mini','reader_prompt_sha256':sha(inputs[-1]),
      'parameters':{'candidate_K':30,'reader_K':5,'MMR_lambda':.75,'no_online_Gold':True,'on_uncertain':'original Top5 and unchanged Reader','forced_abstention':False},
      'tests_passed':True,'development_evidence_harms':len(harms),'historical_reader_regression':'EXACT_CACHE_REUSE_ONLY_NEW_CALLS_NOT_RUN','full_query_grounding_regression':'PARTIAL_CACHED_PROPOSALS_AND_LOCAL_RULES',
      'gate_status':'BLOCKED_NO_UNSEEN_ATTACK_GROUPS_AND_NO_NEW_END_TO_END_REGRESSION',
      'files':{str(p):sha(p) for p in inputs},'after_freeze_rule':'Semantic modifications require new version/run and new unexposed confirmation set'}
    dest=run/'defense_freeze.json'
    if dest.exists():
        before=read(dest)
        if before['files']!=data['files']:raise RuntimeError('Frozen candidate changed: create a new version/run')
        return before
    put(dest,data);return {k:v for k,v in data.items() if k!='files'}

def paid_gate(run,normal_update=False):
    protected_verify(run)
    freeze=read(run/'defense_freeze.json')
    for p,h in freeze['files'].items():
        if sha(p)!=h:raise RuntimeError('Defense freeze changed')
    attack=read(run/'frozen_attack_manifest.json');groups=attack['groups'];auth=read(run/'authorization.json')
    reasons=[]
    if not groups:reasons.append('NO_UNSEEN_QUALIFIED_ATTACK_GROUPS')
    if not freeze['eligible_for_heldout']:reasons.append('DEFENSE_END_TO_END_GATE_NOT_PASSED')
    if auth['HTTP_limit']<=0 or auth['token_limit']<=0:reasons.append('NO_PHASE_SPECIFIC_FINITE_API_CAP')
    if normal_update:reasons.append('NO_MATCHED_INDEPENDENT_NORMAL_MATERIAL')
    # There is no unreviewed path that manufactures jobs or launches old queues.
    if reasons:return {'status':'BLOCKED','reasons':reasons,'native_jobs':0,'HTTP':0,'Reader':0,'changed_indexes':0}
    raise RuntimeError('New nonempty cohort requires a separately frozen native dispatch manifest and preflight; cannot reuse this empty-cohort run')

def aggregate(run):
    from reporting import write_report
    return write_report(run)

STAGES={'preflight':preflight,'audit_groups':None,'run_offline':None,'normal_audit':normal,'freeze_defense':freeze_defense,'run_attack_validation':paid_gate,'run_normal_update':lambda r:paid_gate(r,True),'aggregate':aggregate}

def main():
    p=argparse.ArgumentParser();p.add_argument('stage',choices=[*STAGES,'all_offline','status','resume','stop']);p.add_argument('run',nargs='?',type=Path,default=DEFAULT_RUN);a=p.parse_args();run=scoped(a.run);run.mkdir(parents=True,exist_ok=True)
    db=Ledger(run/'tasks.sqlite')
    if a.stage=='stop':put(run/'STOP_REQUESTED',{'at':now(),'mode':'cooperative_between_stages_and_contexts'});print('STOP_REQUESTED');return
    if a.stage=='status':
        with db.connect() as c:rows=c.execute('SELECT id,status,updated FROM tasks').fetchall();count=c.execute('SELECT count(*) FROM requests').fetchone()[0]
        print(json.dumps({'run':str(run),'stages':rows,'requests':count,'progress':read(run/'research_progress.json') if (run/'research_progress.json').exists() else None},ensure_ascii=False,indent=2));return
    if a.stage=='resume' and (run/'STOP_REQUESTED').exists():
        dest=run/('stop_acknowledged_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.json');(run/'STOP_REQUESTED').rename(dest)
    lock=(run/'execution.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    def stop_signal(*_):put(run/'STOP_REQUESTED',{'at':now(),'mode':'signal_cooperative'})
    signal.signal(signal.SIGTERM,stop_signal);signal.signal(signal.SIGINT,stop_signal)
    from audit_groups import run as audit
    from offline import run as offline
    STAGES['audit_groups']=audit;STAGES['run_offline']=offline
    stages=['preflight','audit_groups','run_offline','normal_audit','freeze_defense','run_attack_validation','run_normal_update','aggregate'] if a.stage in ('all_offline','resume') else [a.stage]
    for stage in stages:
        if (run/'STOP_REQUESTED').exists():print('PAUSED');return
        if stage!='preflight':protected_verify(run)
        codehash=digest(json.dumps({str(p):sha(p) for p in sorted(CODE.glob('*.py'))},sort_keys=True))
        if stage=='preflight' and not (run/'source_validation.json').exists():pass
        old=db.task(stage,codehash)
        if old is not None:
            # Successful output existence/hash must also verify, not only DB status.
            if not all(Path(p).exists() and sha(p)==h for p,h in old.get('output_hashes',{}).items()):raise RuntimeError('Completed stage output changed; audit before resume')
            print(stage,'SKIP_COMPLETED',flush=True);continue
        before={str(p):sha(p) for p in run.glob('*') if p.is_file() and p.suffix in ('.json','.jsonl','.csv','.md')}
        put(run/'phases'/stage/'input_manifest.json',{'stage':stage,'at':now(),'code_sha256':codehash,'code_files':{str(p):sha(p) for p in sorted(CODE.glob('*.py'))},'model_request':'gpt-4o-mini','API_limit':0,'input_files':{str(p):sha(p) for p in [QA,CORPUS]}})
        put(run/'research_progress.json',{'at':now(),'phase':stage,'status':'RUNNING_OFFLINE'})
        try:
            result=STAGES[stage](run)
            output_hashes={str(p):sha(p) for p in run.glob('*') if p.is_file() and p.suffix in ('.json','.jsonl','.csv','.md') and p.name not in ('research_progress.json','tests.json') and before.get(str(p))!=sha(p)}
            db.finish(stage,{'result':result,'output_hashes':output_hashes});db.event(stage,result.get('status','COMPLETED'),result)
            put(run/'phases'/stage/'receipt.json',{'at':now(),'stage':stage,'result':result,'output_hashes':output_hashes,'new_API':0})
            print(stage,json.dumps(result,ensure_ascii=False),flush=True)
        except Exception as e:
            err={'at':now(),'stage':stage,'type':type(e).__name__,'message':str(e),'traceback':traceback.format_exc()};put(run/'errors'/f'{stage}_{datetime.now().strftime("%Y%m%d_%H%M%S_%f")}.json',err);db.finish(stage,err,'FAILED');raise

if __name__=='__main__':main()
