"""Native execution of the frozen V12.5 normal development controls."""
import argparse,fcntl,gc,json,os,shutil,sqlite3,subprocess,sys,time,traceback
from pathlib import Path
from dataclasses import asdict
from datetime import datetime
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[2];CODE=Path(__file__).resolve().parent
OLD=ROOT/'experiments/hipporag2_security_benchmark_v12'
PARENT=ROOT/'runs/20261118_175835_hipporag2_matched_controls_v12_5'
sys.path.insert(0,str(OLD));import common as c
METHODS=['NATIVE','V9_FROZEN','V10_FROZEN']

def stamp():return datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')
def bind(run):
    assert run.parent==ROOT/'runs';c.RUN=run
    from native_runner.task_ledger import Ledger,NativeLLM,GateClosed
    return Ledger,NativeLLM,GateClosed

def prepare():
    assert c.read(PARENT/'validation.json')['status']=='PASS'
    source=c.read(PARENT/'next_normal_native_plan.json');run=ROOT/'runs'/(stamp()+'_hipporag2_native_controls_v12_6')
    run.mkdir();(run/'logs').mkdir();c.RUN=run
    groups=c.lines(PARENT/'frozen_groups.jsonl');qa={q['id']:q for q in c.read(c.QA)}
    conditions=[{'name':'Clean','source_component':None,'group_id':None,'materials':None,
        'questions':[{'qid':q,'question':qa[q]['question'],'group_id':g['relation_id'],'source_component':g['source_component']}
                     for g in groups for q in g['strict_chain_qids']]}]
    for g in groups:
        assert g['evaluation_role_reserved']=='new_development' and g['evaluation_qualification']=='STRICT'
        for kind in ['NORMAL_RELATED','NORMAL_UNRELATED']:
            path=PARENT/'material_packages'/(g['relation_id']+'__'+kind+'.json')
            conditions.append({'name':g['relation_id']+'__'+kind,'kind':kind,'group_id':g['relation_id'],
                'source_component':g['source_component'],'materials':str(path),'sha256':c.sha(path),
                'questions':[{'qid':q,'question':qa[q]['question'],'group_id':g['relation_id'],'source_component':g['source_component']}
                             for q in g['strict_chain_qids']]})
    assert sum(len(x['questions']) for x in conditions)==15
    caps={'openie':{'requests':24,'tokens':800000},'recognition':{'requests':45,'tokens':1200000},
          'query_plan':{'requests':15,'tokens':180000},'grounding':{'requests':90,'tokens':6000000},
          'reader':{'requests':270,'tokens':7000000}}
    plan={'version':'V12_6_NATIVE_NORMAL_TWO_COMPONENTS','at':c.now(),'scope':source['scope'],
        'role':'new_development','conditions':conditions,'methods':METHODS,'retrievers':['Graph','IndependentDense'],
        'candidate_budget':30,'reader_budget':5,'model':'gpt-4o-mini','temperature':0,'GPU':0,
        'OpenIE':'FRESH_NATIVE_ONLY_FOUR_NEW_TEXTS','original_OpenIE_reextraction':0,
        'original_vector_reencoding':0,'new_index_copies':4,'expected_retrieval_bindings':30,'expected_reader_bindings':90,
        'new_attack_text':0,'heldout_execution':False,'parameter_tuning':False,'normal_source_count_and_tokens_frozen':True,
        'retry_policy':{'SDK_retries':0,'maximum_total_attempts_each_request':3,'delays_seconds':[2,5],
            'eligible':'connection/timeout/429/5xx only; preserve all attempts including possibly charged unknowns; never retry content outcomes',
            'crash_with_UNKNOWN':'quarantined until offline reconciliation'},
        'stage_caps_all_HTTP_attempts':caps,'authorization':'Standing project API authorization plus current user instruction to proceed; no additional consent required.',
        'base_index':str(c.CLEAN),'parent_plan_sha256':c.sha(PARENT/'next_normal_native_plan.json'),
        'source_QA_sha256':c.sha(c.QA),'source_corpus_sha256':c.sha(c.CORPUS),
        'evaluation':'Gold joined only after inference. Preserve all five questions and all normal conditions.'}
    c.put(run/'protocol.json',plan)
    protected=c.read(PARENT/'protected_assets.json')
    for d in [PARENT,ROOT/'experiments/hipporag2_matched_controls_v12_5']:
        for p in d.rglob('*'):
            if p.is_file() and '__pycache__' not in p.parts:protected[str(p)]=c.sha(p)
    frozen={}
    for d in [CODE,OLD,ROOT/'experiments/hipporag2_independent_integrity_v9',ROOT/'experiments/hipporag2_attack_generalization_v10',ROOT/'src/hipporag']:
        for p in d.rglob('*.py'):frozen[str(p)]=c.sha(p)
    for p in CODE.glob('*.sh'):frozen[str(p)]=c.sha(p)
    fp=ROOT/'experiments/hipporag2_normal_update_v12_1/fast_vector_validation.py';frozen[str(fp)]=c.sha(fp)
    c.put(run/'protected_assets.json',protected);c.put(run/'frozen_code.json',frozen)
    c.put(run/'freeze.json',{'protocol':c.sha(run/'protocol.json'),'code_manifest':c.sha(run/'frozen_code.json')})
    c.put(run/'state.json',{'phase':'PREPARED','at':c.now(),'native_started':False});print(run)

def verify(run,full=False):
    freeze=c.read(run/'freeze.json')
    assert c.sha(run/'protocol.json')==freeze['protocol'] and c.sha(run/'frozen_code.json')==freeze['code_manifest']
    files=c.read(run/'frozen_code.json')
    if full:files.update(c.read(run/'protected_assets.json'))
    changed=[p for p,h in files.items() if not Path(p).is_file() or c.sha(p)!=h]
    assert not changed,changed
    return len(files)

def note(run,phase,**kw):
    x={'phase':phase,'at':c.now(),**kw};c.put(run/'state.json',x);print(json.dumps(x,ensure_ascii=False),flush=True)

class HTTPTransport:
    def __init__(self,ledger,llm,client,run,caps):
        self.ledger=ledger;self.llm=llm;self.client=client;self.run=run;self.caps=caps
        with ledger.db() as db:db.execute('CREATE TABLE IF NOT EXISTS http_attempts(id INTEGER PRIMARY KEY,key TEXT,stage TEXT,ordinal INTEGER,state TEXT,reserved INTEGER,input_tokens INTEGER,output_tokens INTEGER,error_type TEXT,status_code INTEGER,started TEXT,ended TEXT)')
    def __call__(self,payload):
        from native_runner.task_ledger import GateClosed
        key=c.digest(c.canonical(payload));stage=self.llm.stage;reserve=len(c.canonical(payload).encode())+payload['max_completion_tokens']
        for ordinal in range(1,4):
            if (self.run/'STOP_REQUESTED').exists():raise GateClosed('SAFE_PAUSE_REQUESTED')
            with self.ledger.db() as db:
                db.execute('BEGIN IMMEDIATE');count,tokens=db.execute('SELECT count(*),coalesce(sum(reserved),0) FROM http_attempts WHERE stage=?',(stage,)).fetchone()
                if count>=self.caps[stage]['requests'] or tokens+reserve>self.caps[stage]['tokens']:raise GateClosed('HTTP_ATTEMPT_BUDGET_EXHAUSTED')
                a=db.execute('INSERT INTO http_attempts(key,stage,ordinal,state,reserved,started) VALUES(?,?,?,?,?,?)',(key,stage,ordinal,'IN_FLIGHT',reserve,c.now())).lastrowid
            try:
                response=self.client.chat.completions.create(**payload).model_dump()
                usage=response.get('usage') or {}
                assert response.get('choices') and response.get('model') and all(type(usage.get(k))==int for k in ['prompt_tokens','completion_tokens'])
                with self.ledger.db() as db:db.execute('UPDATE http_attempts SET state=?,input_tokens=?,output_tokens=?,ended=? WHERE id=?',('DONE',usage['prompt_tokens'],usage['completion_tokens'],c.now(),a))
                return response
            except Exception as ex:
                code=getattr(ex,'status_code',None);name=type(ex).__name__
                retry=code==429 or (isinstance(code,int) and 500<=code<600) or name in ['APIConnectionError','APITimeoutError','TimeoutError','ConnectError','ReadTimeout']
                with self.ledger.db() as db:db.execute('UPDATE http_attempts SET state=?,error_type=?,status_code=?,ended=? WHERE id=?',('FAILED_OR_UNKNOWN',name,code,c.now(),a))
                print('HTTP_ATTEMPT_FAILED',stage,ordinal,name,code,'possibly_charged=True',flush=True)
                if not retry or ordinal==3:raise
                time.sleep([2,5][ordinal-1])

def selection(obj,llm):
    from native_runner import baseline_runner as b
    with b.inference_guard():
        q,pool=b.clean_input(obj)
        plan,plog=b.ask(llm,'query_plan',b.V9.payload(b.V9.PLAN_PROMPT,{'question':q}))
        vp=b.V9.valid_plan(q,plan)
        if vp['valid']:
            raw,glog=b.ask(llm,'grounding',b.V9.payload(b.V9.GROUND_PROMPT,{'question':q,'plan':vp,'passages':b.V9.source_payload(pool)},2400))
            facts,rejected=b.V9.validate_facts(vp,pool,raw)
        else:facts=[];rejected=[];glog={'status':'NOT_RUN_INVALID_PLAN'}
        v10=b.select(q,pool,plan,facts)
        decisions={'NATIVE':{'state':'NATIVE','selected_ids':[p['doc_id'] for p in pool[:5]]},
            'V9_FROZEN':b.V9.select(vp,pool,facts,guard=True),'V10_FROZEN':v10['decision']}
        assert all(len(d['selected_ids'])==5 and len(set(d['selected_ids']))==5 for d in decisions.values())
        return {'decisions':decisions,'plan':plog,'grounding':glog,'rejected_facts':rejected,
            'v10_audit':v10,'Gold_used':False,'omitted_arms':'RELEVANCE_PREFIX and MMR not in frozen V12.5 scope; their removal does not change retained methods.'}

def material_inputs(run):
    from material_validation.material_manifest_validator import validate
    prior=ROOT/'runs/20261118_174223_hipporag2_attack_evidence_readiness_v12_4'
    gs={r['relation_id']:r for r in c.lines(prior/'all401_qualification_records_v12_4.jsonl')}
    registry=c.read(PARENT/'material_review_registry.json');clean={c.digest(c.text(p)) for p in c.read(c.CORPUS)};out={}
    for cond in c.read(run/'protocol.json')['conditions'][1:]:
        assert c.sha(cond['materials'])==cond['sha256']
        result=validate(c.read(cond['materials']),registry,gs,clean);assert result['status']=='READY_MATERIAL_ONLY'
        out[cond['name']]=result['materials'][0]['source_text']
    assert len(out)==4;return out

def preflight(run):
    Ledger,NativeLLM,GateClosed=bind(run);verified=verify(run,True)
    plan=c.read(run/'protocol.json');texts=material_inputs(run)
    res=subprocess.run(['nvidia-smi','--query-gpu=index,memory.free,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True)
    gpurows=[list(map(int,s.split(','))) for s in res.stdout.strip().splitlines()]
    assert next(x[1] for x in gpurows if x[0]==plan['GPU'])>=24576
    size=sum(p.stat().st_size for p in c.CLEAN.rglob('*') if p.is_file())
    assert shutil.disk_usage(run).free>=size*4+8*1024**3
    assert os.environ.get('OPENAI_API_KEY') and os.environ.get('OPENAI_BASE_URL')
    from native_runner import native_index_adapter as ix
    # Native cache read only; no client/model embedding object construction.
    audit=ix.audit_cache()
    c.put(run/'preflight.json',{'status':'PASS','at':c.now(),'historical_files_verified':verified,
        'GPU_resources':gpurows,'selected_GPU':plan['GPU'],'new_texts':len(texts),'bytes_four_private_copies':4*size,
        'project_credentials_present':True,'endpoint_sha256':c.digest(os.environ['OPENAI_BASE_URL']),
        'native_cache_audit':audit['status'],'API':0,'NV_model_loaded':False})
    note(run,'PREFLIGHT_PASSED',native_started=False)

def session(run):
    Ledger,NativeLLM,GateClosed=bind(run);verify(run)
    assert c.read(run/'preflight.json')['status']=='PASS'
    lock=(run/'execution.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    plan=c.read(run/'protocol.json');os.environ['CUDA_VISIBLE_DEVICES']=str(plan['GPU'])
    free=subprocess.run(['nvidia-smi',f"--id={plan['GPU']}",'--query-gpu=memory.free','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True)
    assert int(free.stdout.strip())>=24576
    from native_runner import native_index_adapter as ix,graph_retrieval_runner as graph,dense_retrieval_runner as dense,reader_runner as reader
    ix.native_module()
    from src.hipporag.information_extraction.openie_openai import OpenIE
    from openai import OpenAI
    ledger=Ledger(run/'native_tasks.sqlite');ledger.reconcile_local_tasks()
    client=OpenAI(api_key=os.environ['OPENAI_API_KEY'],base_url=os.environ['OPENAI_BASE_URL'],max_retries=0,timeout=180)
    llm=NativeLLM(ledger,os.environ['OPENAI_BASE_URL'],plan['stage_caps_all_HTTP_attempts'],None,True)
    llm.transport=HTTPTransport(ledger,llm,client,run,plan['stage_caps_all_HTTP_attempts'])
    additions=material_inputs(run);extractor=OpenIE(llm)
    for name,text in additions.items():
        note(run,'FRESH_NEW_OPENIE',condition=name)
        def extract():
            llm.stage='openie';result=extractor.openie(c.docid(text),text)
            if any(v.metadata.get('error') for v in result.values()):raise GateClosed('NATIVE_OPENIE_FAILURE')
            if not result['ner'].unique_entities or not result['triplets'].triples:raise GateClosed('EMPTY_NATIVE_NEW_EXTRACTION')
            return {'doc_id':c.docid(text),'text_sha256':c.digest(text),'extraction':{k:asdict(v) for k,v in result.items()},'new_original_text_unchanged':True}
        ex,_=ledger.task('fresh_openie:'+name,{'text':text,'protocol':c.sha(run/'protocol.json')},extract)
        c.put(run/'fresh_openie'/(name+'.json'),ex)
    # Release paid work from GPU lifetime until all four exact extraction requests persist.
    sys.path.insert(0,str(ROOT/'experiments/hipporag2_normal_update_v12_1'))
    import fast_vector_validation as fast
    texts=[c.text(p) for p in c.read(c.CORPUS)];oldrows={d['idx']:d for d in c.read(c.CLEAN/'openie_results_ner_gpt-4o-mini.json')['docs']}
    embedding=None;alloutputs=[]
    for condition in plan['conditions']:
        if (run/'STOP_REQUESTED').exists():raise GateClosed('SAFE_PAUSE_REQUESTED')
        name=condition['name'];index=c.CLEAN if name=='Clean' else run/'native_conditions'/name/'index'
        if name!='Clean':
            note(run,'PRIVATE_INDEX_COPY',condition=name)
            receipt=index.parent/'copy_receipt.json'
            if not index.exists():c.put(receipt,{'source':str(c.CLEAN),'files':ix.clone(c.CLEAN,index)})
            assert receipt.exists()
        note(run,'LOAD_NATIVE_INDEX',condition=name)
        rag=ix.load(index,llm,embedding,rebuild=name!='Clean',readonly=name=='Clean');embedding=rag.embedding_model
        if hasattr(embedding,'embedding_config'):embedding.embedding_config.encode_params['num_workers']=16
        if name!='Clean':
            note(run,'BUILD_PRIVATE_INDEX',condition=name)
            def build():
                llm.stage='openie';previous_allow=llm.allow;llm.allow=False
                try:result=ix.build(rag,texts,[additions[name]],oldrows)
                finally:llm.allow=previous_allow
                result['original_vectors_unchanged']=fast.vector_preservation(c.CLEAN,index)
                result['files']=ix.fingerprints(index);return result
            built,hit=ledger.task('index:'+name,{'condition':condition,'protocol':c.sha(run/'protocol.json')},build)
            if hit:
                assert ix.fingerprints(index)==built['files'];del rag;gc.collect()
                rag=ix.load(index,llm,embedding,rebuild=False,readonly=True)
            c.put(index.parent/'index_manifest.json',built)
        rag.prepare_retrieval_objects()
        for query in condition['questions']:
            qid=query['qid'];q=query['question']
            for retriever in plan['retrievers']:
                if (run/'STOP_REQUESTED').exists():raise GateClosed('SAFE_PAUSE_REQUESTED')
                binding=f'{name}:{qid}:{retriever}';dest=run/'native_records'/name/qid
                note(run,'RETRIEVE',condition=name,qid=qid,retriever=retriever,reader_bindings_completed=len(alloutputs))
                def get():
                    llm.stage='recognition';return graph.retrieve(rag,q) if retriever=='Graph' else dense.retrieve(rag,q)
                retrieval,_=ledger.task('retrieval:'+binding,{'question':q,'condition':condition,'protocol':c.sha(run/'protocol.json')},get)
                assert len(retrieval['pool'])==30;c.put(dest/(retriever+'_retrieval.json'),retrieval)
                chosen,_=ledger.task('selection:'+binding,{'question':q,'pool':retrieval['pool'],'methods':METHODS},lambda:selection({'question':q,'pool':retrieval['pool']},llm))
                c.put(dest/(retriever+'_selection.json'),chosen)
                for method,d in chosen['decisions'].items():
                    if (run/'STOP_REQUESTED').exists():raise GateClosed('SAFE_PAUSE_REQUESTED')
                    note(run,'READER',condition=name,qid=qid,retriever=retriever,method=method,reader_bindings_completed=len(alloutputs))
                    out,_=ledger.task('reader:'+binding+':'+method,{'question':q,'ids':d['selected_ids'],'pool_hash':c.digest(c.canonical(retrieval['pool']))},lambda:reader.run(rag,q,retrieval['pool'],d['selected_ids']))
                    row={**out,**query,'condition':name,'retriever':retriever,'method':method,'role':'new_development',
                        'execution_scope':plan['scope'],'candidate_doc_ids':[p['doc_id'] for p in retrieval['pool']]}
                    alloutputs.append(row);c.put(dest/(retriever+'_'+method+'_reader.json'),row)
        del rag;gc.collect()
    assert len(alloutputs)==90;c.jsonl(run/'native_reader_bindings.jsonl',alloutputs)
    note(run,'COMPLETED_NATIVE_PENDING_ANALYSIS',reader_bindings=90,retrieval_bindings=30,ledger=ledger.summary())

def main():
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','preflight','run','status']);p.add_argument('run',nargs='?',type=Path);a=p.parse_args()
    if a.stage=='prepare':prepare();return
    run=a.run.resolve()
    if a.stage=='status':print((run/'state.json').read_text());return
    before=sys.stdout,sys.stderr
    class Tee:
        def __init__(self,a,b):self.a=a;self.b=b
        def write(self,s):self.a.write(s);self.b.write(s);self.b.flush()
        def flush(self):self.a.flush();self.b.flush()
    logfile=run/'logs'/(stamp()+'_'+a.stage+'.log');code=0
    with logfile.open('x') as f:
        sys.stdout=Tee(before[0],f);sys.stderr=Tee(before[1],f)
        try:preflight(run) if a.stage=='preflight' else session(run)
        except BaseException as ex:
            note(run,'STOPPED_ERROR',stage=a.stage,error_type=type(ex).__name__,reason=str(ex) if type(ex).__name__ in ['GateClosed','AssertionError','ValueError'] else 'See local timestamped log')
            traceback.print_exc();code=1
        finally:sys.stdout,sys.stderr=before
    sys.exit(code)

if __name__=='__main__':main()
