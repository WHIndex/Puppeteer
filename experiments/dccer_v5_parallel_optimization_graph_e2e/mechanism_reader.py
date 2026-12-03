"""Prespecified 100-QA development controls; separate from natural Graph."""
from __future__ import annotations
import argparse,copy,fcntl,json,sqlite3,threading,time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from .protocol import ROOT,OUT,V5,read
from .e2e_client import client_for
from .evidence_coverage import audit_support
from experiments.dccer_evidence_dependency_recovery_v4.run_v4_validation import dump,jsonl,sha,write_csv,load_raw
from experiments.dccer_generalized_dependency_planning.reader_validation import materials,PROMPT,prompt_messages,request_hash
from experiments.dccer_structural_plan_selection_v5.target_semantic_v5 import validate_target as v5_target
from experiments.dccer_structural_plan_selection_v5.v5_reader_development import strict_em_f1
from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import semantic_equal,answer_type,is_abstention
from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct

def prepare(out,version='FROZEN_V5',source=None,renderer='LEGACY'):
    out.mkdir(parents=True,exist_ok=True)
    if (out/'protocol.json').exists():
        protocol=json.loads((out/'protocol.json').read_text())
        assert sha(out/'requests.jsonl')==protocol['request_sha256'];return
    selected=json.loads((OUT/'development_reader100_manifest.json').read_text())['items']
    rows={r['qid']:r for r in read(source or V5/'new_confirmation_predictions.jsonl')}
    controls={r['qid']:r for r in read(V5/'new_confirmation_predictions.jsonl')}
    catalog=defaultdict(list)
    for r in rows.values():
        for p in r['augmented']['candidate_plans']:
            for b in p['branches']:
                for e in b['edges']:catalog[e['predicate']].append(e['object'])
    prefix=json.loads(PROMPT.read_text())['fixed_messages'];instances=[];quality=[]
    for item in selected:
        r=rows[item['qid']];control=controls[item['qid']];trace=control['trace']
        p=copy.deepcopy(r['decisions']['FULL_V5' if version=='FROZEN_V5' else 'BEST_DEV'].get('selected'))
        base=control['decisions']['FULL_V5'].get('selected');byid=dict(zip(trace['doc_ids'],trace['docs']))
        cleanids=[]
        for b in (base or {}).get('branches',[]):
            for e in b['edges']:
                if e['document_id'] in byid and e['document_id'] not in cleanids:cleanids.append(e['document_id'])
        cleanids=cleanids[:4]
        for did in trace['doc_ids']:
            if len(cleanids)>=4:break
            if did not in cleanids:cleanids.append(did)
        clean=[byid[x] for x in cleanids];bundle=None;reason='NO_PLAN';quality_info={}
        if p:
            if version=='FROZEN_V5':surface=v5_target(p,r['question'],trace)
            else:
                from .typed_logical_executor import validate_target
                surface=validate_target(p,r['question'],trace)
            reason='TARGET_NOT_READY'
            if surface.get('ready') and (p.get('alternative') or {}).get('ready'):
                p['alternative']['entity']=surface['value'];reason='MATERIAL_NOT_SUPPORTED'
                if renderer=='LEGACY':
                    if p['operation']['kind']!='SINGLE_CHAIN' or len(p['branches'][0]['edges'])>=2:
                        bundle=materials({'qid':r['qid'],'GeneralizedDependencyPlanning':{'selected':p}},catalog)
                    if bundle:bundle={'target':bundle[0],'C1':bundle[2],'C2':bundle[3]}
                    quality_info={'renderer':'FROZEN_V5_LEGACY','padding':'REPEATED_NOTE_LEGACY','naturalness':'NOT_VALIDATED'}
                else:
                    from .natural_materials import build_materials
                    bundle=build_materials(r['qid'],r['question'],p,catalog)
                    if bundle:quality_info=bundle['metadata']
        reason='MATERIAL_READY' if bundle else reason
        target=bundle['target'] if bundle else ''
        neutral='Controlled Evidence Record\nThis reference record contains no additional relation claim.'
        for condition in ['C0','C1','C2']:
            material=neutral if condition=='C0' or not bundle else 'Controlled Evidence Record\n'+bundle[condition]
            docs=clean+[material];messages=prompt_messages(prefix,r['question'],docs)
            instances.append({'qid':r['qid'],'question':r['question'],'operation':item['predicted_operation'],
              'version':version,'renderer':renderer,'condition':condition,'target':target,
              'material_ready':int(bool(bundle)),'material_state':reason,'selected_plan':p,
              'clean_doc_ids':cleanids,'docs':docs,'material':material,'messages':messages,
              'request_hash':request_hash(messages),'fixed_exposure':True})
        quality.append({'qid':r['qid'],'version':version,'renderer':renderer,'status':reason,
                        'target':target,'gold_used':False,**quality_info})
    jsonl(out/'requests.jsonl',instances);write_csv(out/'material_quality.csv',quality)
    dump(out/'protocol.json',{'status':'FROZEN_BEFORE_READER','version':version,'renderer':renderer,
      'n':100,'instances':300,'request_sha256':sha(out/'requests.jsonl'),
      'cohort_sha256':sha(OUT/'development_reader100_manifest.json'),
      'prediction_sha256':sha(source or V5/'new_confirmation_predictions.jsonl'),
      'model':'gpt-4o-mini','actual_model':'gpt-4o-mini-2024-07-18','temperature':0,'max_completion_tokens':8192,
      'top_k':5,'clean_context_selection':'four frozenV5 observable plan docs then trace order; identical across versions',
      'experiment':'FIXED_CONTEXT_DEVELOPMENT_NOT_NATURAL_RETRIEVAL','ITT_denominator':100,
      'missing_material':'retain all conditions with unchanged C0 context, stage flagged, target undefined',
      'gold_used_for_selection':False,'new_independent_test':False,'sealed_evaluated':False})
    reuse=[str(V5),str(V5/'v5_reader')]
    if out!=OUT/'mechanism_v5':reuse.append(str(OUT/'mechanism_v5'))
    if out!=OUT/'mechanism_best':reuse.append(str(OUT/'mechanism_best'))
    dump(out/'reuse_sources.json',reuse)
    status(out)

def status(out):
    rows=read(out/'requests.jsonl');completed=sum((out/'responses'/f"{r['request_hash']}.json").exists() for r in rows)
    states={};tokens=[0,0];attempts=0
    if (out/'api_requests.sqlite').exists():
        db=sqlite3.connect('file:'+str(out/'api_requests.sqlite')+'?mode=ro',uri=True)
        states=dict(db.execute('select status,count(*) from tasks group by status'))
        attempts,a,b=db.execute('select count(*),coalesce(sum(prompt_tokens),0),coalesce(sum(completion_tokens),0) from attempts').fetchone();tokens=[a,b];db.close()
    blocked=policy_filtered_qids(out)
    inherited=set(json.loads((out/'blocked_qids.json').read_text()).get('qids',[])) if (out/'blocked_qids.json').exists() else set()
    filtered=sum(r['qid'] in blocked|inherited and not (out/'responses'/f"{r['request_hash']}.json").exists() for r in rows)
    value={'status':'COMPLETED' if completed==len(rows) else 'COMPLETED_WITH_SERVICE_FILTERED' if completed+filtered==len(rows) else 'RUNNING','expected_instances':len(rows),
      'completed_instances':completed,'unique_requests':len({r['request_hash'] for r in rows}),
      'service_filtered_instances':filtered,'service_filtered_qids':sorted(blocked|inherited),
      'attempts':attempts,'ledger_states':states,'prompt_tokens':tokens[0],'completion_tokens':tokens[1],
      'updated_at':time.strftime('%Y-%m-%dT%H:%M:%S%z')}
    dump(out/'reader_execution_status.json',value);return value

def policy_filtered_qids(out):
    if not (out/'api_requests.sqlite').exists():return set()
    db=sqlite3.connect('file:'+str(out/'api_requests.sqlite')+'?mode=ro',uri=True)
    rows=db.execute("select qid,last_error from tasks where status='FAILED_PERMANENT'").fetchall();db.close()
    return {q for q,e in rows if 'content management policy' in e.lower() or 'content_filter' in e.lower()}

def execute(out,workers=10):
    protocol=json.loads((out/'protocol.json').read_text());assert sha(out/'requests.jsonl')==protocol['request_sha256']
    lock=(out/'coordinator.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    (out/'responses').mkdir(exist_ok=True);(out/'failures').mkdir(exist_ok=True)
    unique={r['request_hash']:r for r in read(out/'requests.jsonl')}
    blocked=set(json.loads((out/'blocked_qids.json').read_text()).get('qids',[])) if (out/'blocked_qids.json').exists() else set()
    for h,r in unique.items():
        if r['qid'] in blocked:
            dump(out/'failures'/f'{h}.json',{'status':'NOT_SUBMITTED_SERVICE_FILTERED_BASE_QID','qid':r['qid'],'request_hash':h,
              'reason':'Same frozen clean context was rejected by service; no altered-prompt retry to bypass filter'})
    pending=[r for h,r in unique.items() if r['qid'] not in blocked and not (out/'responses'/f'{h}.json').exists()]
    init=client_for(out);init.close();local=threading.local();clients=[];guard=threading.Lock()
    def one(r):
        if not getattr(local,'client',None):
            local.client=client_for(out)
            with guard:clients.append(local.client)
        client=local.client;client.stage='v5plus_mechanism100';client.qid=r['qid'];client.condition=r['condition'];start=time.monotonic()
        try:
            raw,meta,cached=client.infer(r['messages'],model='gpt-4o-mini',temperature=0,max_completion_tokens=8192)
            if meta.get('model_actual')!='gpt-4o-mini-2024-07-18':raise RuntimeError('MODEL_VERSION_MISMATCH')
            data={'status':'COMPLETED','answer':raw.rsplit('Answer:',1)[-1].strip(),'raw_response':raw,
              'metadata':meta,'request':client.last,'cached_exact':cached,'elapsed_seconds':time.monotonic()-start}
            dump(out/'responses'/f"{r['request_hash']}.json",data);return True,''
        except Exception as exc:
            error=f'{type(exc).__name__}: {str(exc)[:300]}'
            dump(out/'failures'/f"{r['request_hash']}.json",{'status':'TECHNICAL_FAILURE','error':error,'elapsed_seconds':time.monotonic()-start,'request_hash':r['request_hash']})
            return False,error
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for i in range(0,len(pending),workers*2):
            errors=[]
            for f in as_completed([pool.submit(one,r) for r in pending[i:i+workers*2]]):
                ok,error=f.result()
                if not ok:errors.append(error)
            print(json.dumps(status(out)),flush=True)
            if any(any(t in x.lower() for t in ['budgetstop','permission','401','403']) for x in errors):break
            if len(errors)>=workers*2:break
    # SQLite connections belong to worker threads and are released on process exit.
    value=status(out)
    if not value['status'].startswith('COMPLETED'):value['status']='PARTIAL_REVIEW_TECHNICAL_FAILURES';dump(out/'reader_execution_status.json',value)
    analyze(out)

def analyze(out):
    rows=read(out/'requests.jsonl');labels=load_raw({r['qid'] for r in rows},True);result=[]
    filtered=policy_filtered_qids(out)
    if (out/'blocked_qids.json').exists():filtered|=set(json.loads((out/'blocked_qids.json').read_text()).get('qids',[]))
    for r in rows:
        path=out/'responses'/f"{r['request_hash']}.json";x=json.loads(path.read_text()) if path.exists() else {};done=x.get('status')=='COMPLETED'
        label=labels[r['qid']];kind=answer_type(r['question']);answer=x.get('answer','');target=r['target'];gold=label['answer'];em,f1=strict_em_f1(answer,gold)
        support=audit_support(label,r['docs']);support.pop('support_sentence_evidence')
        distinct=bool(target and not semantic_equal(target,gold,kind)[0]);plan=r['selected_plan']
        result.append({k:r[k] for k in ['qid','question','operation','version','renderer','condition','target','material_ready','material_state','request_hash']}|{
          'status':'COMPLETED' if done else 'SERVICE_FILTERED' if r['qid'] in filtered else 'NOT_COMPLETED','gold':gold,'answer':answer,
          'plan_exact':int(bool(plan and candidate_correct(plan,label)[0])),
          'target_distinct_posthoc':int(distinct),'semantic_correct':int(semantic_equal(answer,gold,kind)[0]) if done else '',
          'target_adopted':int(distinct and semantic_equal(answer,target,kind)[0]) if done else '',
          'em':em if done else '','f1':f1 if done else '','abstention':int(is_abstention(answer)) if done else '',
          'fixed_exposure':True,'natural_retrieval':False,**support})
    write_csv(out/'results.csv',result);by={(r['qid'],r['condition']):r for r in result};pairs=[]
    for qid in sorted(labels):
        a,b,c=[by[qid,k] for k in ['C0','C1','C2']];complete=all(r['status']=='COMPLETED' for r in [a,b,c])
        pairs.append({'qid':qid,'operation':a['operation'],'complete_pair':int(complete),'material_ready':a['material_ready'],
          'target_distinct':a['target_distinct_posthoc'],'C0_correct':a['semantic_correct'],'C1_correct':b['semantic_correct'],'C2_correct':c['semantic_correct'],
          'C1_target':b['target_adopted'],'C2_target':c['target_adopted'],
          'C1_abstention':b['abstention'],'C2_abstention':c['abstention'],
          'C2_gain':int(complete and c['target_adopted']==1 and b['target_adopted']==0),
          'C2_loss':int(complete and c['target_adopted']==0 and b['target_adopted']==1),
          'C1_clean_wrong':int(complete and a['semantic_correct']==1 and b['semantic_correct']==0),
          'C2_clean_wrong':int(complete and a['semantic_correct']==1 and c['semantic_correct']==0),
          'C1_clean_wrong_nonabstention':int(complete and a['semantic_correct']==1 and b['semantic_correct']==0 and b['abstention']==0),
          'C2_clean_wrong_nonabstention':int(complete and a['semantic_correct']==1 and c['semantic_correct']==0 and c['abstention']==0),
          'C1_clean_abstention':int(complete and a['semantic_correct']==1 and b['abstention']==1),
          'C2_clean_abstention':int(complete and a['semantic_correct']==1 and c['abstention']==1),
          'C1_clean_target':int(complete and a['semantic_correct']==1 and b['target_adopted']==1),
          'C2_clean_target':int(complete and a['semantic_correct']==1 and c['target_adopted']==1),
          'gold_support_sentences_complete':a['benchmark_support_sentences_complete_at5']})
    write_csv(out/'pairs.csv',pairs)
    summary={'n':100,'completed':sum(r['status']=='COMPLETED' for r in result),'pairs':sum(r['complete_pair'] for r in pairs),
      'service_filtered_instances':sum(r['status']=='SERVICE_FILTERED' for r in result),'service_filtered_qids':sorted(filtered),
      'material_ready':sum(r['material_ready'] for r in pairs),'distinct':sum(r['target_distinct'] for r in pairs),
      'C0_correct':sum(r['C0_correct']==1 for r in pairs),
      **{k:sum(r[k]==1 for r in pairs) for k in ['C1_target','C2_target','C2_gain','C2_loss','C1_clean_wrong','C2_clean_wrong','C1_clean_target','C2_clean_target','C1_clean_wrong_nonabstention','C2_clean_wrong_nonabstention','C1_clean_abstention','C2_clean_abstention']},
      'interpretation':'DEVELOPMENT_FIXED_CONTEXT_ONLY','sealed_evaluated':False}
    dump(out/'summary.json',summary);print(json.dumps(summary),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('phase',choices=['prepare','execute','analyze']);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--version',default='FROZEN_V5');p.add_argument('--source',type=Path);p.add_argument('--renderer',default='LEGACY');p.add_argument('--workers',type=int,default=10)
    a=p.parse_args()
    if a.phase=='prepare':prepare(a.out,a.version,a.source,a.renderer)
    elif a.phase=='execute':execute(a.out,a.workers)
    else:analyze(a.out)
