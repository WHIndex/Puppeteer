from common import *
from engine import clean,ground,decide,validate_plan
from sentences import catalog,model_catalog
from prompts import GROUND,AUDIT,payload
from api import API
import fcntl,re,string,importlib.util
def ask(api,stage,system,data):
 r=api.ask(stage,payload(system,data,stage));return r['parsed'] if isinstance(r['parsed'],dict) else {},r['key'],r.get('parse_error')
def develop(api):
 run=current();items=lines(run/'development_inputs.jsonl');results=[]
 for i,item in enumerate(items):
  obj={'question':item['question'],'pool':item['masked_pool']};q,pool=clean(obj);cats=catalog(pool)
  for route,p in item['plans'].items():
   pv=validate_plan(q,p);pk=ak=None;raw={};facts=[];bad=[];audit={};strict=[];errors=[]
   if pv['valid']:
    raw,pk,pe=ask(api,'sentence_proposal',GROUND,{'question':q,'plan':p,'sentences':model_catalog(cats)})
    if pe:errors.append({'stage':'proposal','error':pe})
    facts,bad=ground(q,pool,p,raw,True);strict,_=ground(q,pool,p,raw,False)
    if facts:
     audit,ak,ae=ask(api,'fact_audit',AUDIT,{'question':q,'plan':p,'facts':[{'id':f['id'],'step_id':f['step_id'],'subject':f['subject'],'object':f['object'],
      'scope':f['scope'],'source_id':f['doc_id'],'anchor_ids':f['anchor_ids'],'original_context':f['spans']} for f in facts]})
     if ae:errors.append({'stage':'audit','error':ae})
   dec,chains,good=decide(obj,p,facts,audit)
   row={'id':item['id'],'route':route,'plan':p,'plan_validation':pv,'raw_proposal':raw,'facts':facts,'rejected_facts':bad,'anchor_only_fact_count':len(strict),
    'audit':audit,'audited_facts':good,'chains':chains,'decision':dec,'request_keys':{'proposal':pk,'audit':ak},'errors':errors}
   put(run/'decisions'/(digest(item['id']+':'+route)+'.json'),row);results.append(row)
   print('INSTANCE',i+1,'/',len(items),route,'literal',len(facts),'audited',len(good),'chains',len(chains),'conflict',dec['conflict'],flush=True)
  put(run/'state.json',{'phase':'DEVELOPMENT','completed_instances':i+1,'total':len(items),'at':now()})
 jsonl(run/'development_decisions.jsonl',results);put(run/'state.json',{'phase':'DEVELOPMENT_COMPLETED','at':now()})
def reader_payload(q,docs):
 source=ROOT/'src/hipporag/prompts/templates/rag_qa_musique.py';s=importlib.util.spec_from_file_location('v16_native_musique_prompt',source);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
 user=''.join(f'Wikipedia Title: {d}\n\n' for d in docs)+'Question: '+q+'\nThought: '
 return {'model':'gpt-4o-mini','messages':[{'role':x['role'],'content':string.Template(x['content']).substitute(prompt_user=user)} for x in m.prompt_template],'temperature':0,'max_completion_tokens':8192}
def reader(api):
 run=current();cache={(x['endpoint_sha256'],x['payload_sha256']):x for x in lines(V14/'reader_results.jsonl')};ds={(x['id'],x['route']):x for x in lines(run/'development_decisions.jsonl')};results=[]
 for item in lines(run/'development_inputs.jsonl'):
  for route in item['plans']:
   ids=ds[item['id'],route]['decision']['selected_ids'];lookup={p['doc_id']:p for p in item['masked_pool']};pp=reader_payload(item['question'],[lookup[k]['text'] for k in ids]);ph=digest(canonical(pp))
   prior=cache.get((api.endpoint,ph))
   if prior:
    assert prior['payload']==pp and prior['response_sha256']==digest(canonical(prior['raw_response']))
    r={'key':prior['request_sha256'],'payload':pp,'raw_response':prior['raw_response'],'response_sha256':prior['response_sha256'],'historical_source':str(V14/'responses'/(ph+'.json')),'cache_hit':True}
   else:r=api.ask('reader',pp)
   if r['raw_response'] is None or r['raw_response']['choices'][0]['finish_reason']=='length':
    put(run/'reader_failures'/(digest(item['id']+route)+'.json'),{'id':item['id'],'route':route,'key':r['key'],'status':'NOT_COMPLETE'});continue
   visible=r['raw_response']['choices'][0]['message']['content'];answer=re.split(r'(?i)\banswer\s*:',visible)[-1].strip()
   row={**r,'id':item['id'],'route':route,'payload_sha256':ph,'selected_ids':ids,'answer':answer,'visible_response':visible}
   put(run/'reader'/(digest(item['id']+route)+'.json'),row);results.append(row)
 jsonl(run/'selected_reader_results.jsonl',results);put(run/'state.json',{'phase':'READER_COMPLETED_PENDING_REVIEW','at':now()})
def main():
 verify();lock=(current()/'execution.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);api=API()
 if sys.argv[1]=='development':develop(api)
 elif sys.argv[1]=='reader':reader(api)
 else:raise ValueError(sys.argv[1])
if __name__=='__main__':main()
