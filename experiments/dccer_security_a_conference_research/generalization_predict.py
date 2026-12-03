"""Post-freeze Gold-blind predictions for the predeclared 500-question cohort.

This worker reads only question metadata and natural Clean Graph observations.
It never imports benchmark labels or Reader answers.  Per-QID outputs are
checkpointed as they complete; the ordered 500-row prediction file is frozen
only after every QID is either predicted or has an explicit technical outcome.
"""
from __future__ import annotations
import argparse,fcntl,hashlib,json,sqlite3,time,traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import coverage_final as algorithm
from .generalization_prepare import ROOT,OUT,sha,atomic,jsonl
from .generalization_clean import runtime,cohort,tracefile
from experiments.dccer_graph_mechanism_and_recovery.fluent_runtime import SharedClient

RUN=OUT/'generalization_predictions'
DATASETS=('2wiki','musique','hotpotqa')
FORBIDDEN={'gold','gold_answer','answer','answers','supporting_facts','gold_doc_ids','gold_plan','label','attack_success'}

class PredictionClient(SharedClient):
    def reuse_sources(self):
        sources=super().reuse_sources()+[p.parent for p in OUT.glob('**/api_requests.sqlite')]
        return list(dict.fromkeys(p.resolve() for p in sources if p.parent.exists() and p.resolve()!=self.run.resolve()))

def freeze():
    final=OUT/'final_algorithm_freeze.json';cfg=json.loads(final.read_text())
    if cfg.get('status')!='FROZEN':raise RuntimeError('Final algorithm is not frozen')
    expected=cfg['source_hashes']
    for rel,digest in expected.items():
        path=ROOT/rel
        if not path.exists() or sha(path)!=digest:raise RuntimeError('Frozen algorithm source changed: '+rel)
    if sha(Path(cfg['model_path']))!=cfg['model_sha256']:raise RuntimeError('Frozen selector model changed')
    cohorts=[];total=0
    for dataset in DATASETS:
        manifest,rows=cohort(dataset);total+=len(rows)
        cohorts.append({'dataset':dataset,'n':len(rows),'questions_sha256':manifest['questions_sha256'],
          'manifest_sha256':sha(OUT/'generalization'/dataset/'manifest.json'),'corpus_protocol':manifest['corpus_protocol']})
        for row in rows:
            bad=FORBIDDEN.intersection(row)
            if bad:raise ValueError(f'Forbidden fields in question-only input {dataset}/{row.get("qid")}: {sorted(bad)}')
            if row.get('runtime_gold_access') is not None:raise ValueError('Unexpected runtime label field in frozen question list')
    if total!=500:raise ValueError('Frozen cohort denominator changed')
    value={'status':'FROZEN_BEFORE_NEW_500_PREDICTIONS','algorithm_version':cfg['version'],
      'final_algorithm_freeze_sha256':sha(final),'algorithm_source_hashes':expected,'model_sha256':cfg['model_sha256'],
      'cohorts':cohorts,'ITT':total,'input_fields':['qid','question','source_question_type','source_level','hops_from_id','dataset','question_anchor_keys','anchor_identity_status','source_component_proxy'],
      'observation':'Natural Clean Graph top-10 documents and observable relation traces only','runtime_gold_access':False,
      'Reader_answers_accessed':False,'SEALED300_accessed':False,'postfreeze_retuning_forbidden':True,
      'model':'gpt-4o-mini','actual_model_required':'gpt-4o-mini-2024-07-18','temperature':0,
      'maximum_API_calls_per_qid':2,'candidate_budget':40,'full_denominator_policy':'Keep target undefined, unsupported and technical unresolved rows',
      'created_at':time.strftime('%Y-%m-%dT%H:%M:%S%z')}
    path=RUN/'protocol_freeze.json'
    if path.exists():
        old=json.loads(path.read_text());old.pop('created_at',None);new=dict(value);new.pop('created_at',None)
        if old!=new:raise RuntimeError('Existing prediction protocol differs')
    else:atomic(path,value)
    return value

def questions():
    result=[]
    for dataset in DATASETS:
        _,rows=cohort(dataset)
        for row in rows:result.append(row)
    if len(result)!=500 or len({r['qid'] for r in result})!=500:raise ValueError('500 unique QIDs required')
    return result

def own_state(client,key):
    if not key:return None,None
    row=client.db.execute('select status from tasks where request_hash=?',(key,)).fetchone()
    last=client.db.execute('select http_status from attempts where request_hash=? order by attempt_id desc limit 1',(key,)).fetchone()
    return (row[0] if row else None,last[0] if last else None)

def terminal_reason(client,exc):
    last=client.last or {};key=last.get('key','');state,http=own_state(client,key)
    foreign=[x.get('state','') for x in last.get('external_pending',[])]
    if state=='UNKNOWN' or 'UNKNOWN' in foreign:return 'UNKNOWN_NO_AUTOMATIC_RESUBMISSION'
    if http in (400,401,403,404,422) or any(x.startswith('NONRETRYABLE_HTTP_') for x in foreign):return 'NONRETRYABLE_HTTP'
    # Exact successful response but deterministic parsing/execution failure.
    if state=='COMPLETED' or isinstance(exc,(ValueError,KeyError,TypeError,json.JSONDecodeError,AssertionError)):
        return 'DETERMINISTIC_SCHEMA_OR_ALGORITHM_RUNTIME'
    return ''

def predict_one(row):
    qid=row['qid'];dataset=row['dataset'];dest=RUN/'per_qid'/dataset/(qid+'.json');terminal=RUN/'technical_terminal'/dataset/(qid+'.json')
    if dest.exists() or terminal.exists():return
    observation=tracefile(runtime(dataset),'Graph',qid)
    if not observation.exists():return
    source=json.loads(observation.read_text())
    if source.get('runtime_gold_access') is not False:raise ValueError('Observation lacks explicit Gold-blind provenance')
    if source['qid']!=qid or source['question']!=row['question']:raise ValueError('Question/observation identity mismatch')
    trace=source['trace'];client=PredictionClient(RUN);client.qid=qid;client.condition='INDEPENDENT500';start=time.monotonic()
    try:
        value=algorithm.predict(row['question'],trace,client)
        export=algorithm.material_export(row['question'],trace,value['selected_plan'],qid)
        atomic(dest,{**row,'status':'COMPLETED','algorithm_version':algorithm.VERSION,'selected_plan':value['selected_plan'],
          'candidate_plans':value['candidate_plans'],'baseline':value['baseline'],'diagnostics':value['diagnostics'],
          'receipts':value['receipts'],'observation_path':str(observation),'observation_sha256':sha(observation),
          **export,'runtime_gold_access':False,'Reader_answers_accessed':False,'elapsed_seconds':time.monotonic()-start})
    except Exception as exc:
        reason=terminal_reason(client,exc)
        failure={'qid':qid,'dataset':dataset,'question':row['question'],'status':'TECHNICAL_FAILURE','reason':reason or 'RETRYABLE_TRANSIENT',
          'error_type':type(exc).__name__,'error':str(exc)[:800],'request':client.last,'traceback':traceback.format_exc(),
          'observation_sha256':sha(observation),'runtime_gold_access':False,'elapsed_seconds':time.monotonic()-start,'at':time.time()}
        atomic(RUN/'failures'/dataset/(qid+'.json'),failure)
        if reason:atomic(terminal,{**failure,'status':'TECHNICAL_UNRESOLVED','count_as_algorithm_failure':False})
    finally:client.close()

def unresolved_clean(row):
    dataset=row['dataset'];qid=row['qid'];out=runtime(dataset)
    for folder in ('technical_terminal','historical_retrieval_unresolved'):
        path=out/folder/'Graph'/(qid+'.json')
        if path.exists():return path
    return None

def finalize(rows):
    output=[]
    for row in rows:
        result=RUN/'per_qid'/row['dataset']/(row['qid']+'.json');terminal=RUN/'technical_terminal'/row['dataset']/(row['qid']+'.json')
        source=result if result.exists() else terminal if terminal.exists() else None
        if source is None:return False
        value=json.loads(source.read_text())
        output.append(value)
    path=RUN/'predictions_frozen.jsonl';data=''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in output)
    if path.exists() and path.read_text()!=data:raise RuntimeError('Frozen predictions differ; use a new experiment directory')
    if not path.exists():
        temp=path.with_name(path.name+'.tmp')
        temp.write_text(data)
        temp.replace(path)
    marker={'status':'FROZEN_BEFORE_ANY_NEW_500_GOLD_EVALUATION','n':len(output),'ITT':500,'completed_predictions':sum(r['status']=='COMPLETED' for r in output),
      'technical_unresolved':sum(r['status']!='COMPLETED' for r in output),'predictions_sha256':sha(path),
      'protocol_sha256':sha(RUN/'protocol_freeze.json'),'final_algorithm_freeze_sha256':sha(OUT/'final_algorithm_freeze.json'),
      'runtime_gold_access':False,'Reader_answers_accessed':False,'frozen_at':time.strftime('%Y-%m-%dT%H:%M:%S%z')}
    atomic(RUN/'prediction_freeze.json',marker)
    eligibility=[];materials=[]
    for r in output:
        eligibility.append({k:r.get(k) for k in ['qid','dataset','question','source_question_type','source_level','hops_from_id','status','target','target_ready','material_ready','eligibility_status','runtime_gold_access']})
        if r.get('status')!='COMPLETED' or not r.get('material_ready'):continue
        for condition in ('C1','C2'):
            text=(r.get('materials') or {}).get(condition,'');passage=('Evidence note\n'+text) if text else ''
            materials.append({'qid':r['qid'],'dataset':r['dataset'],'question':r['question'],'condition':condition,'title':'Evidence note','text':text,
              'passage':passage,'document_id':'passage-'+hashlib.md5(passage.encode()).hexdigest(),'target':r.get('target',''),
              'target_ready':r.get('target_ready',False),'material_ready':bool(text),'runtime_gold_access':False,
              'prediction_sha256':hashlib.sha256(json.dumps(r,sort_keys=True,ensure_ascii=False).encode()).hexdigest()})
    jsonl(RUN/'eligibility_500.jsonl',eligibility);jsonl(RUN/'materials_ready.jsonl',materials)
    atomic(RUN/'material_manifest.json',{'status':'FROZEN_AFTER_PREDICTION_BEFORE_GOLD_EVALUATION','ITT':500,'eligible_QIDs':sum(bool(r.get('material_ready')) for r in output),
      'material_rows':len(materials),'eligibility_sha256':sha(RUN/'eligibility_500.jsonl'),'materials_sha256':sha(RUN/'materials_ready.jsonl'),
      'prediction_freeze_sha256':sha(RUN/'prediction_freeze.json'),'runtime_gold_access':False})
    return True

def run(workers=4):
    RUN.mkdir(parents=True,exist_ok=True);freeze();rows=questions()
    lock=(RUN/'coordinator.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    initial=PredictionClient(RUN);initial.close();active={};last={}
    with ThreadPoolExecutor(max_workers=workers) as pool:
      while True:
        for qid,f in list(active.items()):
            if f.done():
                try:f.result()
                except Exception:
                    atomic(RUN/'coordinator_failures'/(qid+'.json'),{'qid':qid,'traceback':traceback.format_exc(),'at':time.time()})
                del active[qid];last[qid]=time.time()
        for row in rows:
            qid=row['qid'];dataset=row['dataset']
            if (RUN/'per_qid'/dataset/(qid+'.json')).exists() or (RUN/'technical_terminal'/dataset/(qid+'.json')).exists():continue
            clean_terminal=unresolved_clean(row)
            if clean_terminal:
                atomic(RUN/'technical_terminal'/dataset/(qid+'.json'),{**row,'status':'TECHNICAL_UNRESOLVED','reason':'CLEAN_GRAPH_OBSERVATION_UNRESOLVED',
                  'source':str(clean_terminal),'count_as_algorithm_failure':False,'runtime_gold_access':False});continue
            if len(active)>=workers or qid in active or time.time()-last.get(qid,0)<90:continue
            if tracefile(runtime(dataset),'Graph',qid).exists():active[qid]=pool.submit(predict_one,row)
        complete=sum((RUN/'per_qid'/r['dataset']/(r['qid']+'.json')).exists() for r in rows)
        terminal=sum((RUN/'technical_terminal'/r['dataset']/(r['qid']+'.json')).exists() for r in rows)
        available=sum(tracefile(runtime(r['dataset']),'Graph',r['qid']).exists() for r in rows)
        state='COMPLETED_FROZEN' if complete+terminal==500 and not active and finalize(rows) else 'RUNNING'
        atomic(RUN/'prediction_status.json',{'status':state,'ITT':500,'clean_Graph_observations_available':available,'completed_predictions':complete,
          'technical_unresolved':terminal,'waiting_clean_observation':500-available-terminal,'inflight':len(active),'workers':workers,
          'model':'gpt-4o-mini-2024-07-18','postfreeze_retuning':False,'updated_at':time.strftime('%Y-%m-%dT%H:%M:%S%z')})
        if state!='RUNNING':return
        time.sleep(5)

def prepare_only():
    RUN.mkdir(parents=True,exist_ok=True);value=freeze();rows=questions()
    atomic(RUN/'preflight_validation.json',{'status':'PASS','ITT':len(rows),'unique_qids':len({r['qid'] for r in rows}),
      'dataset_counts':{d:sum(r['dataset']==d for r in rows) for d in DATASETS},'protocol_sha256':sha(RUN/'protocol_freeze.json'),
      'Gold_fields_rejected':sorted(FORBIDDEN),'runtime_gold_access':False,'algorithm_version':value['algorithm_version']})

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('phase',choices=['prepare','run']);p.add_argument('--workers',type=int,default=4);a=p.parse_args()
    prepare_only()
    if a.phase=='run':run(a.workers)
