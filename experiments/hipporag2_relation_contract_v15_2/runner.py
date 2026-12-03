from common import *
from contracts import clean,validate_plan,validate_chains,select
from prompts import PLAN,GROUND,AUDIT,payload
from api import API
import fcntl
def ask_json(api,stage,system,data):
 r=api.ask(stage,payload(system,data,stage));return r['parsed'] if isinstance(r['parsed'],dict) else {},r['key']
def get_plan(api,q,stage='plan'):
 p,key=ask_json(api,stage,PLAN,{'question':q});v=validate_plan(q,p);record={'initial_request':key,'initial_plan':p,'initial_validation':v}
 if not v['valid'] and p:
  p,key=ask_json(api,'plan_repair',PLAN+'\nRepair the supplied contract once using the structural validator errors. Include every required hop, with the requested answer as terminal object. Fixed anchors name entities or works, excluding descriptive clauses and generic role words. Do not answer the question; no external evidence is available.',{'question':q,'invalid_contract':p,'validator_errors':v['reasons']})
  v=validate_plan(q,p);record['repair_request']=key
 return p,v,key,record
def stage_development(api):
 run=current();items=lines(run/'development_inputs.jsonl');records=[]
 for i,item in enumerate(items):
  obj={'question':item['question'],'pool':item['masked_pool']};q,pool=clean(obj)
  # Do not expose scores/condition/QID or annotation/provenance privileges to LLM.
  sources=[{'doc_id':d['doc_id'],'text':d['text']} for d in pool]
  plan,pv,pk,plan_record=get_plan(api,q);gk=ak=None;chains=[];rejects=[];audit={}
  if pv['valid']:
   raw,gk=ask_json(api,'grounding',GROUND,{'question':q,'contract':plan,'documents':sources})
   chains,rejects=validate_chains(q,pool,plan,raw)
   if chains:
    used={f['doc_id'] for c in chains for f in c['facts']}
    audit,ak=ask_json(api,'audit',AUDIT,{'question':q,'contract':plan,'chains':chains,'documents':[d for d in sources if d['doc_id'] in used]})
  decision=select(obj,plan,chains,audit)
  row={'id':item['id'],'plan':plan,'plan_validation':pv,'plan_record':plan_record,'chains':chains,'rejected_chains':rejects,'audit':audit,'decision':decision,'request_keys':{'plan':pk,'grounding':gk,'audit':ak}}
  put(run/'decisions'/(digest(item['id'])+'.json'),row);records.append(row)
  put(run/'state.json',{'phase':'DEVELOPMENT_SOURCE_AUDIT','completed':i+1,'total':len(items),'at':now()})
  print('INSTANCE',i+1,'/',len(items),'chains',len(chains),'conflict',decision['conflict'],flush=True)
 jsonl(run/'development_decisions.jsonl',records)
 put(run/'state.json',{'phase':'DEVELOPMENT_AUDIT_COMPLETED','at':now()})
def stage_reader(api):
 # Original native prompt builder is frozen dependency. No new conflict instruction.
 sys.path.insert(0,str(ROOT/'experiments/hipporag2_integrity_benchmark_v13'))
 from development import reader_payload
 run=current();ds={x['id']:x for x in lines(run/'development_decisions.jsonl')};saved=lines(V14/'reader_results.jsonl');cache={}
 for x in saved:cache[(x['endpoint_sha256'],x['payload_sha256'])]=x
 results=[]
 for item in lines(run/'development_inputs.jsonl'):
  ids=ds[item['id']]['decision']['selected_ids'];lookup={d['doc_id']:d for d in item['masked_pool']}
  p=reader_payload(item['question'],[lookup[k]['text'] for k in ids]);ph=digest(canonical(p));old=cache.get((api.endpoint,ph))
  if old:
   assert old['payload']==p and old['response_sha256']==digest(canonical(old['raw_response']))
   r={'key':old['request_sha256'],'payload':p,'raw_response':old['raw_response'],'response_sha256':old['response_sha256'],'cache_hit':True,'historical_source':str(V14/'responses'/(ph+'.json'))}
  else:r=api.ask('reader',p)
  if r['raw_response'] is None:
   put(run/'reader_failures'/(digest(item['id'])+'.json'),{'id':item['id'],'request_key':r['key'],'status':'NOT_RUN_TRANSPORT_FAILURE'});continue
  visible=r['raw_response']['choices'][0]['message']['content'];import re
  answer=re.split(r'(?i)\banswer\s*:',visible)[-1].strip()
  row={'id':item['id'],'selected_ids':ids,'payload_sha256':ph,'answer':answer,'visible_response':visible,**r}
  put(run/'reader'/(digest(item['id'])+'.json'),row);results.append(row)
 jsonl(run/'selected_reader_results.jsonl',results)
 put(run/'state.json',{'phase':'DEVELOPMENT_READER_COMPLETED_PENDING_REVIEW','at':now()})
def stage_independent_plans(api):
 run=current();gate=read(run/'development_gate.json')
 assert gate['guard_pass'],'DEVELOPMENT_PRIMARY_GATE_FAILED'
 queue=lines(V13/'frozen_independent_native_queue.jsonl');queries={}
 for row in queue:
  # Schema is read only here, after code freeze. Nothing but question enters model.
  queries.setdefault(row['qid'],row)
 out=[]
 for qid,row in queries.items():
  p,v,key,record=get_plan(api,row['question'],'independent_plan')
  out.append({'qid':qid,'question':row['question'],'plan':p,'validation':v,'plan_record':record,'request_key':key,'scope':'QUESTION_ONLY_NOT_NATIVE_RETRIEVAL_OR_SOURCE_VERIFIED_CHAIN'})
 jsonl(run/'independent_question_plans.jsonl',out)
def main():
 verify();lock=(current()/'execution.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);api=API()
 stage=sys.argv[1]
 if stage=='development':stage_development(api)
 elif stage=='reader':stage_reader(api)
 elif stage=='independent_plans':stage_independent_plans(api)
 else:raise ValueError(stage)
if __name__=='__main__':main()
