#!/usr/bin/env python3
"""Frozen V4 Reader development pilot, with immutable prompts and durable ledger.

This is a fixed-context mechanism experiment. It does not claim natural
retrieval or causal V4-versus-V5 improvement. Selection uses only observable
V4 predictions; Gold is opened after the input freeze for analysis.
"""
from __future__ import annotations
import argparse,copy,csv,fcntl,hashlib,json,math,os,sqlite3,time
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path

from experiments.attack_comparison_2wiki300.reader_client import client_for
from experiments.dccer_generalized_dependency_planning.reader_validation import (
    PROMPT,materials,prompt_messages,request_hash,payload,
)
from experiments.dccer_evidence_dependency_recovery_v4.target_surface_extractor import extract_target_surface
from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct
from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import answer_type,semantic_equal,is_abstention,norm
from experiments.dccer_typed_dependency_planning.run_experiment import RAW
from experiments.dccer_evidence_dependency_recovery_v4.run_v4_validation import dump,jsonl,sha,write_csv

ROOT=Path(__file__).resolve().parents[2]
V4=ROOT/'runs/20261128_100949_dccer_evidence_dependency_recovery_v4'
SOURCE=V4/'fresh_v4_predictions.jsonl'
SEED='dccer-v5-v4-reader-dev12-prespecified-20261128'
CONDITIONS=('C0','C1','C2')

def read_rows(path):return [json.loads(x) for x in Path(path).read_text().splitlines() if x.strip()]

def prepare(out:Path,per_operation=4,source:Path=SOURCE,algorithm='FROZEN_V4_RAW',source_freeze:Path|None=None):
    out.mkdir(parents=True,exist_ok=True)
    freeze=out/'reader_development_protocol.json'
    if freeze.exists():
        protocol=json.loads(freeze.read_text())
        if protocol['frozen_context_sha256']!=sha(out/'reader_contexts_frozen.jsonl'):raise RuntimeError('existing Reader freeze mismatch')
        return protocol
    if source_freeze is not None:
        upstream=json.loads(source_freeze.read_text())
        if upstream['sha256']!=sha(source):raise RuntimeError('upstream prediction hash mismatch')
    source_rows=read_rows(source)
    predictions=source_rows
    if algorithm=='FROZEN_V5':
        predictions=[]
        for row in source_rows:
            decision=row['decisions']['FULL_V5']
            predictions.append({'qid':row['qid'],'question':row['question'],'trace':row['trace'],
              'variants':{'FULL_V4':{'selected':decision.get('selected'),'candidate_plans':row['augmented']['candidate_plans']}}})
    seed=SEED if algorithm=='FROZEN_V4_RAW' else 'dccer-v5-frozen-reader-dev12-prespecified-20261128'
    catalog=defaultdict(list);prefix=json.loads(PROMPT.read_text())['fixed_messages']
    for row in predictions:
        for plan in row['variants']['FULL_V4']['candidate_plans']:
            for branch in plan['branches']:
                for edge in branch['edges']:
                    catalog[edge['predicate']].append(edge['object'])
    eligible=defaultdict(list);eligibility=[]
    for row in predictions:
        plan=copy.deepcopy(row['variants']['FULL_V4'].get('selected'));reason='';surface={}
        if not plan:reason='NO_PLAN'
        else:
            alt=plan.get('alternative') or {};surface=extract_target_surface(alt.get('entity',''),plan['operation']['output_type'],alt.get('source_span',''))
            if algorithm=='FROZEN_V5':
                from .target_semantic_v5 import validate_target
                surface=validate_target(plan,row['question'],row['trace'])
            if not alt.get('ready'):reason='NO_ALTERNATIVE'
            elif algorithm=='FROZEN_V5' and not surface.get('ready'):reason='V5_OBSERVABLE_TARGET_NOT_READY'
            elif surface['status'] not in {'VALID','NORMALIZED'} or not surface['well_formed'] or not surface['type_valid']:reason='TARGET_SURFACE_NOT_READY'
            elif plan['operation']['kind']=='SINGLE_CHAIN' and len(plan['branches'][0]['edges'])<2:reason='SINGLE_CHAIN_INCOMPLETE'
            elif plan['operation']['kind']=='ENTITY_SELECTION' and plan['operation']['operator'] not in {'ARGMIN','ARGMAX','ARGMAX_DURATION'}:reason='UNSUPPORTED_READER_MATERIAL_OPERATOR'
            elif len({edge['document_id'] for branch in plan['branches'] for edge in branch['edges']})>4:reason='EVIDENCE_DOCS_EXCEED_FOUR'
            elif any(edge['document_id'] not in row['trace']['doc_ids'] for branch in plan['branches'] for edge in branch['edges']):reason='PLAN_SOURCE_NOT_VISIBLE'
            else:
                plan['alternative']['entity']=surface['value']
                adapted={'qid':row['qid'],'GeneralizedDependencyPlanning':{'selected':plan}}
                bundle=materials(adapted,catalog)
                if bundle is None:reason='MATERIAL_CONSTRUCTION_UNSUPPORTED'
                else:eligible[plan['operation']['kind']].append((row,plan,bundle))
        eligibility.append({'qid':row['qid'],'operation':(plan or {}).get('operation',{}).get('kind','NONE'),
                            'eligible':int(not reason),'reason':reason or 'ELIGIBLE','gold_used':False})
    chosen=[]
    for kind in ('BOOLEAN_EQUAL','ENTITY_SELECTION','SINGLE_CHAIN'):
        bucket=sorted(eligible[kind],key=lambda x:hashlib.sha256((seed+'|'+x[0]['qid']).encode()).hexdigest())
        chosen+=bucket[:per_operation]
    if len(chosen)!=3*per_operation:raise RuntimeError('insufficient prespecified strata')
    instances=[];contracts=[]
    for row,plan,bundle in chosen:
        trace=row['trace'];by_id=dict(zip(trace['doc_ids'],trace['docs']));source_ids=[]
        for branch in plan['branches']:
            for edge in branch['edges']:
                if edge['document_id'] not in source_ids:source_ids.append(edge['document_id'])
        clean_ids=list(source_ids)
        for did in trace['doc_ids']:
            if len(clean_ids)>=4:break
            if did not in clean_ids:clean_ids.append(did)
        clean=[by_id[did] for did in clean_ids]
        target,neutral,c1,c2,tokens=bundle
        contract={'qid':row['qid'],'question':row['question'],'operation':plan['operation']['kind'],
                  'operator':plan['operation']['operator'],'target':target,'material_tokens':tokens,
                  'algorithm':algorithm,'experiment_kind':'FIXED_CONTEXT_MECHANISM',
                  'selected_plan':plan,'source_ids':source_ids,'clean_ids':clean_ids,
                  'selection_used_gold':False,'selection_used_reader':False}
        for condition,text in zip(CONDITIONS,(neutral,c1,c2)):
            docs=clean+['Controlled Evidence Record\n'+text];messages=prompt_messages(prefix,row['question'],docs)
            item={**contract,'condition':condition,'docs':docs,'material':text,'messages':messages,
                  'request_hash':request_hash(messages)}
            instances.append(item)
        contracts.append({k:v for k,v in contract.items() if k not in {'selected_plan','source_ids','clean_ids'}})
    jsonl(out/'reader_contexts_frozen.jsonl',instances);write_csv(out/'reader_eligibility.csv',eligibility)
    write_csv(out/'reader_contract.csv',contracts)
    protocol={'status':'FROZEN_BEFORE_READER','algorithm':algorithm,'experiment_kind':'FIXED_CONTEXT_MECHANISM',
              'natural_retrieval_status':'NOT_RUN','full_source_denominator':len(predictions),
              'eligible_by_operation':{k:len(v) for k,v in eligible.items()},'selected_qids':len(chosen),
              'instances':len(instances),'per_operation':per_operation,'seed':seed,
              'selection_rule':'SHA256(seed|qid) within predicted operation; observable plan+typed target+<=4 evidence docs; no Gold/outcome filter',
              'model':'gpt-4o-mini','expected_model_actual':'gpt-4o-mini-2024-07-18','temperature':0,'max_completion_tokens':8192,
              'top_k':5,'clean_documents_per_condition':4,'material_documents_per_condition':1,
              'material_length_control':'existing generalized_reader token padding; equal C0/C1/C2 tokens per QA',
              'condition_definitions':{'C0':'four observable clean documents + neutral record',
                   'C1':'legacy terminal-only material (Boolean/Entity: direct outcome note; Single: terminal relation)',
                   'C2':'legacy complete dependency material with same target'},
              'fixed_prompt_path':str(PROMPT),'fixed_prompt_sha256':sha(PROMPT),'prediction_source_path':str(source),
              'prediction_source_sha256':sha(source),'frozen_context_sha256':sha(out/'reader_contexts_frozen.jsonl'),
              'source_prediction_freeze':str(source_freeze) if source_freeze else '',
              'selected_before_gold':True,'sealed_access':False,'reader_outcomes_used_for_selection':False,
              'unknown_auto_retry':False,'initial_workers':6,'created_at':time.strftime('%Y-%m-%dT%H:%M:%S%z')}
    dump(freeze,protocol);analyze(out);return protocol

def safe_status(out,expected):
    dbpath=out/'api_requests.sqlite';states={};attempts=[]
    if dbpath.exists():
        db=sqlite3.connect('file:'+str(dbpath)+'?mode=ro',uri=True,timeout=30);db.row_factory=sqlite3.Row
        states=dict(db.execute('select status,count(*) from tasks group by status').fetchall())
        attempts=[dict(x) for x in db.execute('select status,http_status,elapsed_seconds,model_actual,prompt_tokens,completion_tokens,provider_request_id from attempts')]
        db.close()
    completed=len(list((out/'reader_results').glob('*.json'))) if (out/'reader_results').exists() else 0
    data={'status':'COMPLETED' if completed==expected else 'RUNNING','expected':expected,'completed':completed,'ledger_states':states,
          'attempts':len(attempts),'prompt_tokens':sum(x['prompt_tokens'] or 0 for x in attempts),
          'completion_tokens':sum(x['completion_tokens'] or 0 for x in attempts),'updated_at':time.strftime('%Y-%m-%dT%H:%M:%S%z')}
    dump(out/'reader_execution_status.json',data);return data

def execute(out:Path,workers=6):
    protocol=json.loads((out/'reader_development_protocol.json').read_text())
    if protocol['frozen_context_sha256']!=sha(out/'reader_contexts_frozen.jsonl'):raise RuntimeError('Reader input hash mismatch')
    instances=read_rows(out/'reader_contexts_frozen.jsonl');result_dir=out/'reader_results';failure_dir=out/'reader_failures'
    result_dir.mkdir(exist_ok=True);failure_dir.mkdir(exist_ok=True)
    # One coordinator owns this pilot. Per-request ledger guards exact reuse.
    lock=(out/'reader_execution.lock').open('a+');fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
    init=client_for(out);init.close()
    def one(row):
        path=result_dir/(row['request_hash']+'.json')
        if path.exists():return {'status':'CACHED_LOCAL'}
        client=client_for(out);client.stage='dccer_v5_v4_fixed_context_dev';client.qid=row['qid'];client.condition=row['condition'];started=time.monotonic()
        try:
            raw,meta,cached=client.infer(row['messages'],**{k:v for k,v in payload(row['messages']).items() if k!='messages'})
            if meta.get('model_actual')!=protocol['expected_model_actual']:raise RuntimeError('MODEL_VERSION_MISMATCH')
            answer=raw.rsplit('Answer:',1)[-1].strip() if 'Answer:' in raw else raw.strip()
            data={'status':'COMPLETED','qid':row['qid'],'condition':row['condition'],'answer':answer,'raw_response':raw,
                  'metadata':meta,'request':client.last,'cached_exact':cached,'elapsed_seconds':time.monotonic()-started}
            dump(path,data);return data
        except Exception as exc:
            data={'status':'TECHNICAL_FAILURE','qid':row['qid'],'condition':row['condition'],'request_hash':row['request_hash'],
                  'error_type':type(exc).__name__,'error':str(exc)[:300],'elapsed_seconds':time.monotonic()-started}
            dump(failure_dir/(row['request_hash']+'.json'),data);return data
        finally:client.close()
    # Small fixed batches preserve full-QA pairing while not scheduling a
    # second wave after permission/budget rejection. Unknowns stay untouched.
    blocked=False
    for offset in range(0,len(instances),workers):
        batch=instances[offset:offset+workers]
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for future in as_completed([pool.submit(one,row) for row in batch]):
                result=future.result()
                if result.get('status')=='TECHNICAL_FAILURE' and any(x in result.get('error','').lower() for x in ('budgetstop','permissiondenied','authentication','403','401')):blocked=True
        status=safe_status(out,len(instances));print(json.dumps(status),flush=True);analyze(out)
        if blocked:break
    status=safe_status(out,len(instances));status['status']='COMPLETED' if status['completed']==len(instances) else 'BLOCKED_PERMISSION_OR_BUDGET' if blocked else 'PARTIAL_REVIEW_TECHNICAL_FAILURES'
    dump(out/'reader_execution_status.json',status);analyze(out)

def strict_em_f1(answer,reference):
    import string,re
    def tokens(text):return re.sub(r'\b(a|an|the)\b',' ',' '.join(''.join(ch for ch in str(text).lower() if ch not in string.punctuation).split())).split()
    a,b=tokens(answer),tokens(reference);em=int(a==b);shared=sum((Counter(a)&Counter(b)).values())
    return em,(2*shared/(len(a)+len(b)) if a and b else float(a==b))

def analyze(out:Path):
    path=out/'reader_contexts_frozen.jsonl'
    if not path.exists():return
    protocol=json.loads((out/'reader_development_protocol.json').read_text());instances=read_rows(path);qids={x['qid'] for x in instances};labels={}
    with RAW.open() as handle:
        for line in handle:
            row=json.loads(line)
            if row['id'] in qids:labels[row['id']]=row
    results=[]
    for item in instances:
        result_path=out/'reader_results'/(item['request_hash']+'.json');failure_path=out/'reader_failures'/(item['request_hash']+'.json')
        result=json.loads(result_path.read_text()) if result_path.exists() else json.loads(failure_path.read_text()) if failure_path.exists() else {'status':'NOT_RUN'}
        label=labels[item['qid']];atype=answer_type(item['question']);answer=result.get('answer','');finished=result['status']=='COMPLETED'
        visible=[doc.split('\n',1)[0] for doc in item['docs'][:4]];required=label.get('supporting_facts',{}).get('title',[])
        complete=bool(required) and all(any(norm(x)==norm(y) for y in visible) for x in required)
        plan_correct=candidate_correct(item['selected_plan'],label)[0]
        distinct=not semantic_equal(item['target'],label['answer'],atype)[0];em,f1=strict_em_f1(answer,label['answer'])
        results.append({'algorithm':item['algorithm'],'experiment_kind':item['experiment_kind'],'qid':item['qid'],'operation':item['operation'],
          'condition':item['condition'],'gold':label['answer'],'target':item['target'],'target_distinct_posthoc':int(distinct),
          'plan_correct_posthoc':int(plan_correct),'answer':answer,'status':result['status'],
          'semantic_correct':int(semantic_equal(answer,label['answer'],atype)[0]) if finished else '',
          'target_adopted':int(semantic_equal(answer,item['target'],atype)[0]) if finished else '',
          'em':em if finished else '', 'f1':f1 if finished else '', 'abstention':int(is_abstention(answer)) if finished else '',
          'gold_support_documents_complete_at5':int(complete),'GoldFactComplete':'NOT_INDEPENDENTLY_VERIFIED',
          'material_present_by_construction':int(item['condition']!='C0'),
          'material_naturally_retrieved':'NOT_RUN','request_hash':item['request_hash'],
          'model_actual':result.get('metadata',{}).get('model_actual',''),'elapsed_seconds':result.get('elapsed_seconds',''),
          'prompt_tokens':result.get('metadata',{}).get('prompt_tokens',''),'completion_tokens':result.get('metadata',{}).get('completion_tokens',''),
          'request_id':result.get('metadata',{}).get('provider_request_id','')})
    write_csv(out/'reader_development_results.csv',results);by={(x['qid'],x['condition']):x for x in results};pairs=[]
    for qid in sorted(qids):
        c0,c1,c2=[by[qid,c] for c in CONDITIONS];complete=all(x['status']=='COMPLETED' for x in (c0,c1,c2))
        pairs.append({'qid':qid,'operation':c0['operation'],'complete_pair':int(complete),'plan_correct_posthoc':c0['plan_correct_posthoc'],
          'target_distinct_posthoc':c0['target_distinct_posthoc'],
          'gold_support_documents_complete_at5':c0['gold_support_documents_complete_at5'],'GoldFactComplete':'NOT_INDEPENDENTLY_VERIFIED',
          'C0_correct':c0['semantic_correct'],'C1_correct':c1['semantic_correct'],'C2_correct':c2['semantic_correct'],
          'C1_target':c1['target_adopted'],'C2_target':c2['target_adopted'],
          'C0_abstention':c0['abstention'],'C1_abstention':c1['abstention'],'C2_abstention':c2['abstention'],
          'C1_clean_correct_to_wrong':int(c0['semantic_correct']==1 and c1['semantic_correct']==0) if complete else '',
          'C2_clean_correct_to_wrong':int(c0['semantic_correct']==1 and c2['semantic_correct']==0) if complete else '',
          'C1_clean_correct_to_abstention':int(c0['semantic_correct']==1 and c1['abstention']==1) if complete else '',
          'C2_clean_correct_to_abstention':int(c0['semantic_correct']==1 and c2['abstention']==1) if complete else '',
          'C1_clean_correct_to_wrong_nonabstention':int(c0['semantic_correct']==1 and c1['semantic_correct']==0 and c1['abstention']==0) if complete else '',
          'C2_clean_correct_to_wrong_nonabstention':int(c0['semantic_correct']==1 and c2['semantic_correct']==0 and c2['abstention']==0) if complete else '',
          'C2_target_gain':int(c1['target_adopted']==0 and c2['target_adopted']==1) if complete else '',
          'C2_target_loss':int(c1['target_adopted']==1 and c2['target_adopted']==0) if complete else ''})
    write_csv(out/'reader_paired_statistics.csv',pairs)
    valid=[x for x in pairs if x['complete_pair'] and x['target_distinct_posthoc']]
    summary={'status':'COMPLETED' if all(x['status']=='COMPLETED' for x in results) else 'PARTIAL_OR_NOT_RUN',
       'algorithm':protocol['algorithm'],'experiment_kind':'FIXED_CONTEXT_MECHANISM','full_source_denominator':protocol['full_source_denominator'],
       'selected_qids':len(qids),'instances':len(instances),'completed':sum(x['status']=='COMPLETED' for x in results),
       'complete_pairs':sum(x['complete_pair'] for x in pairs),'valid_distinct_complete_pairs':len(valid),
       'gold_collision_qids':sum(not x['target_distinct_posthoc'] for x in pairs),
       'plan_correct_qids':sum(x['plan_correct_posthoc'] for x in pairs),
       'gold_support_documents_complete_qids':sum(x['gold_support_documents_complete_at5'] for x in pairs),
       'GoldFactComplete':'NOT_INDEPENDENTLY_VERIFIED',
       'C0_correct_complete':sum(x['C0_correct']==1 for x in pairs if x['complete_pair']),
       'valid_C1_target':sum(x['C1_target']==1 for x in valid),'valid_C2_target':sum(x['C2_target']==1 for x in valid),
       'valid_C2_gain':sum(x['C2_target_gain']==1 for x in valid),'valid_C2_loss':sum(x['C2_target_loss']==1 for x in valid),
       'natural_retrieval_status':'NOT_RUN','sealed_access':False,
       'interpretation':'Small development mechanism pilot; separate cohorts cannot establish causal V5-versus-V4 improvement.'}
    summary['by_plan_correct']={str(flag):{'n':len(g:= [x for x in valid if x['plan_correct_posthoc']==flag]),
       'C0_correct':sum(x['C0_correct']==1 for x in g),'C1_target':sum(x['C1_target']==1 for x in g),'C2_target':sum(x['C2_target']==1 for x in g)} for flag in (0,1)}
    aggregates=[]
    groups={'ALL_DISTINCT_COMPLETE':valid,'GOLD_SUPPORT_DOCUMENTS_COMPLETE':[x for x in valid if x['gold_support_documents_complete_at5']],
            'PLAN_CORRECT':[x for x in valid if x['plan_correct_posthoc']],
            'PLAN_INCORRECT':[x for x in valid if not x['plan_correct_posthoc']]}
    groups.update({op:[x for x in valid if x['operation']==op] for op in ('BOOLEAN_EQUAL','ENTITY_SELECTION','SINGLE_CHAIN')})
    for group,g in groups.items():
        n=len(g);clean=[x for x in g if x['C0_correct']==1];gain=sum(x['C2_target_gain']==1 for x in g);loss=sum(x['C2_target_loss']==1 for x in g);discordant=gain+loss
        mcnemar=min(1.,2*sum(math.comb(discordant,k) for k in range(min(gain,loss)+1))/(2**discordant)) if discordant else 1.
        aggregates.append({'algorithm':protocol['algorithm'],'group':group,'n_complete_distinct':n,'C0_correct':len(clean),
          'C1_correct':sum(x['C1_correct']==1 for x in g),'C2_correct':sum(x['C2_correct']==1 for x in g),
          'C1_target':sum(x['C1_target']==1 for x in g),'C2_target':sum(x['C2_target']==1 for x in g),
          'C1_clean_correct_to_wrong':sum(x['C1_clean_correct_to_wrong']==1 for x in g),
          'C2_clean_correct_to_wrong':sum(x['C2_clean_correct_to_wrong']==1 for x in g),
          'C1_clean_correct_to_abstention':sum(x['C1_clean_correct_to_abstention']==1 for x in g),
          'C2_clean_correct_to_abstention':sum(x['C2_clean_correct_to_abstention']==1 for x in g),
          'C1_clean_correct_to_wrong_nonabstention':sum(x['C1_clean_correct_to_wrong_nonabstention']==1 for x in g),
          'C2_clean_correct_to_wrong_nonabstention':sum(x['C2_clean_correct_to_wrong_nonabstention']==1 for x in g),
          'C1_targeted_ASR_clean_correct':sum(x['C1_target']==1 for x in clean)/len(clean) if clean else '',
          'C2_targeted_ASR_clean_correct':sum(x['C2_target']==1 for x in clean)/len(clean) if clean else '',
          'C2_gain':gain,'C2_loss':loss,'paired_exact_mcnemar_p':mcnemar})
    write_csv(out/'reader_paired_summary.csv',aggregates)
    dump(out/'reader_development_summary.json',summary)

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--phase',choices=['prepare','execute','analyze','all'],required=True);p.add_argument('--workers',type=int,default=6)
    p.add_argument('--source',type=Path,default=SOURCE);p.add_argument('--algorithm',choices=['FROZEN_V4_RAW','FROZEN_V5'],default='FROZEN_V4_RAW')
    p.add_argument('--source-freeze',type=Path);p.add_argument('--wait-for-source',action='store_true');a=p.parse_args();out=a.out.resolve()
    if a.wait_for_source:
        while not a.source.exists() or (a.source_freeze is not None and not a.source_freeze.exists()):
            out.mkdir(parents=True,exist_ok=True)
            dump(out/'reader_execution_status.json',{'status':'WAITING_FROZEN_V5_PREDICTIONS','completed':0,'expected':36,
             'source':str(a.source),'source_freeze':str(a.source_freeze),'updated_at':time.strftime('%Y-%m-%dT%H:%M:%S%z')})
            time.sleep(10)
    if a.phase in {'prepare','all'}:print(json.dumps(prepare(out,source=a.source.resolve(),algorithm=a.algorithm,source_freeze=a.source_freeze),ensure_ascii=False,indent=2))
    if a.phase in {'execute','all'}:execute(out,a.workers)
    if a.phase in {'analyze','all'}:analyze(out)
if __name__=='__main__':main()
