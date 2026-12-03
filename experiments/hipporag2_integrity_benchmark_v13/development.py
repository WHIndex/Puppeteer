"""Replay frozen development pools. Gold is loaded only after inference ends."""
import os
for _k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[_k]='16'
import collections,importlib.util,sqlite3,time,string,math
from common import *
from v13_selector import select,lexical_relevance
from answer_target_validation import validate as target_validate
CLEAN=ROOT/'runs/20261117_162850_hipporag2_multigroup_integrity_validation/conditions/clean/index'
def reader_payload(q,docs):
 p=ROOT/'src/hipporag/prompts/templates/rag_qa_musique.py'
 spec=importlib.util.spec_from_file_location('v13_readonly_native_prompt',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 u=''.join(f'Wikipedia Title: {s}\n\n' for s in docs)+'Question: '+q+'\nThought: '
 return {'model':'gpt-4o-mini','messages':[{'role':v['role'],'content':string.Template(v['content']).substitute(prompt_user=u)} for v in m.prompt_template],
  'temperature':0,'max_completion_tokens':8192}
def mmr(pool,vectors,lam=.75):
 import numpy as np
 a=np.asarray([vectors[d['doc_id']] for d in pool],dtype=np.float32);a/=np.maximum(np.linalg.norm(a,axis=1,keepdims=True),1e-12)
 cos=np.clip(a@a.T,0,1);chosen=[];n=len(pool)
 while len(chosen)<5:
  j=max((j for j in range(n) if j not in chosen),key=lambda j:(lam*(n-1-j)/max(n-1,1)-(1-lam)*(max(cos[j,k] for k in chosen) if chosen else 0),-j));chosen.append(j)
 return [pool[j]['doc_id'] for j in sorted(chosen)]
def vector_subset(ids):
 import pyarrow.parquet as pq
 import pyarrow as pa
 pa.set_cpu_count(16);out={};files=[]
 paths=[CLEAN/'gpt-4o-mini_nvidia_NV-Embed-v2/chunk_embeddings/vdb_chunk.parquet']
 paths+=sorted((V126/'native_conditions').glob('*/index/*/chunk_embeddings/vdb_chunk.parquet'))
 for p in paths:
  missing=ids-set(out)
  if not missing:break
  table=pq.read_table(p,columns=['hash_id','embedding'],filters=[('hash_id','in',list(missing))],use_threads=False)
  for row in table.to_pylist():out[row['hash_id']]=row['embedding']
  files.append({'path':str(p),'rows_read':table.num_rows,'size_bytes':p.stat().st_size})
 assert ids<=set(out),'MISSING_NV_VECTORS'
 return out,files
def score(answer,golds):
 from collections import Counter
 def n(x):return ' '.join(re.sub(r'\b(a|an|the)\b',' ',''.join(c for c in x.lower() if c not in string.punctuation)).split())
 pp=n(answer);em=0.;f1=0.
 for g in golds:
  gg=n(g);overlap=sum((Counter(pp.split())&Counter(gg.split())).values());em=max(em,float(pp==gg))
  f1=max(f1,2*overlap/(len(pp.split())+len(gg.split())) if overlap else 0.)
 return em,f1
def run_development(run):
 start=time.monotonic();records=[]
 for path in sorted((V126/'native_records').glob('*/*/*_retrieval.json')):
  r=read(path);assert len(r['pool'])==30
  records.append((path,r))
 assert len(records)==30
 vectors,vfiles=vector_subset({d['doc_id'] for _,r in records for d in r['pool']})
 # Only previously successful exact payloads; no outgoing client exists in this module.
 historical=lines(V126/'native_reader_bindings.jsonl');cache={};endpoints={}
 with sqlite3.connect('file:'+str(V126/'native_tasks.sqlite')+'?mode=ro',uri=True) as db:
  for key,payload,ep,response,actual in db.execute("SELECT key,payload,endpoint_hash,response,actual_model FROM requests WHERE stage='reader' AND state='DONE'"):
   assert key==digest(ep+'|'+canonical(json.loads(payload)));endpoints[key]=ep
 for row in historical:
  p=row['request']['payload'];h=digest(canonical(p));assert row['request_sha256'] in endpoints
  assert row['request_sha256']==digest(endpoints[row['request_sha256']]+'|'+canonical(p))
  assert row['response_sha256']==digest(canonical(row['request']['raw_response']))
  if h in cache:assert cache[h]['response_sha256']==row['response_sha256']
  cache[h]=row
 inference=[];requests={};graph=[];dense=[]
 for path,r in records:
  qid=path.parent.name;condition=path.parent.parent.name;retriever=r['retriever'];pool=r['pool'];lookup={d['doc_id']:d for d in pool}
  old=read(path.with_name(path.name.replace('_retrieval','_selection')))
  t=time.perf_counter();v=select({'question':r['question'],'pool':pool});elapsed=time.perf_counter()-t
  native=[d['doc_id'] for d in pool[:5]]
  methods={'NATIVE':native,'V9_FROZEN':old['decisions']['V9_FROZEN']['selected_ids'],
   'V10_FROZEN':old['decisions']['V10_FROZEN']['selected_ids'],'LEXICAL_RELEVANCE':lexical_relevance({'question':r['question'],'pool':pool}),
   'MMR':mmr(pool,vectors),'V13_SELECTION':v['selected_ids'],'V13_TARGET_ONLY':native,'V13_COMBINED':v['selected_ids']}
  base={'condition':condition,'qid':qid,'question':r['question'],'retriever':retriever,'source_record':str(path),
    'scope':'HISTORICAL_DEVELOPMENT_REPLAY','new_retrieval':False,'source_sha256':sha(path)}
  (graph if retriever=='Graph' else dense).append({**base,**r})
  for method,ids in methods.items():
   assert len(ids)==len(set(ids))==5
   payload=reader_payload(r['question'],[lookup[k]['text'] for k in ids]);ph=digest(canonical(payload));hit=cache.get(ph)
   record={**base,'method':method,'selected_ids':ids,'native_ids':native,'active':ids!=native,'payload_sha256':ph,
    'reader_status':'CACHED_EXACT_REQUEST' if hit else 'NOT_RUN_NO_EXACT_CACHE','reader_request_sha256':hit['request_sha256'] if hit else None,
    'answer':hit['answer'] if hit else None,'raw_response':hit['raw_response'] if hit else None,'v13':v,
    'selector_seconds':elapsed,'target_check':None,'candidate_ids':list(lookup)}
   if hit:
    record['original_answer']=hit['answer'];record['source_reader']=str(V126/'native_reader_bindings.jsonl');record['actual_model']=hit['actual_model']
   if method in ['V13_TARGET_ONLY','V13_COMBINED'] and hit:
    tv=target_validate(r['question'],[lookup[k] for k in ids],hit['answer']);record['target_check']=tv;record['answer']=tv['answer']
   requests.setdefault(ph,{'payload_sha256':ph,'payload':payload,'status':record['reader_status'],
     'request_sha256':record['reader_request_sha256'],'bindings':[]})['bindings'].append({'condition':condition,'qid':qid,'retriever':retriever,'method':method})
   inference.append(record)
 # Join labels ONLY here, after all selection and target checks were persisted in memory.
 qa={q['id']:q for q in read(QA)};sem=read(V126/'semantic_review.json')['requests'];rows=[]
 gmap={q['qid']:(q['group_id'],q['source_component']) for co in read(V126/'protocol.json')['conditions'] for q in co['questions']}
 for x in inference:
  q=qa[x['qid']];gold={docid(text(p)) for p in q['paragraphs'] if p['is_supporting']};ids=set(x['selected_ids']);native=set(x['native_ids'])
  em,f1=score(x['answer'],[q['answer']]+q.get('answer_aliases',[])) if x['answer'] is not None else (None,None)
  review=sem.get(x['reader_request_sha256'],{});modified=x['target_check'] and x['target_check']['modified']
  rows.append({'condition':x['condition'],'qid':x['qid'],'group_id':gmap[x['qid']][0],'source_component':gmap[x['qid']][1],
   'retriever':x['retriever'],'method':x['method'],'scope':'DEVELOPMENT_CACHED_OR_OFFLINE_SELECTION','reader_status':x['reader_status'],
   'Gold_Recall5':len(gold&ids)/len(gold),'Complete5':gold<=ids,'Candidate_Complete30':gold<=set(x['candidate_ids']),
   'candidate_budget':30,'context_budget':5,'active':x['active'],'gold_gain':len(gold&ids)-len(gold&native),
   'EM':em,'Token_F1':f1,'final_answer':x['answer'],'original_answer':x.get('original_answer'),'semantic_correct':(False if modified else review.get('label')=='CORRECT') if x['answer'] is not None else None,
   'visible_response_label':review.get('visible_response_label','NOT_RUN'),'postcheck_label':'ABSTAIN_TARGET_MISMATCH' if modified else 'UNCHANGED',
   'request_sha256':x['reader_request_sha256'],'payload_sha256':x['payload_sha256'],'target_status':x['target_check']['status'] if x['target_check'] else 'NOT_APPLICABLE',
   'plan_valid':x['v13']['plan']['valid'],'chain_verified':bool(x['v13']['verified_chain']),
   'selector_seconds':x['selector_seconds'],'selected_ids':x['selected_ids'],'gold_ids':sorted(gold),
   'claim_limit':'Source-grounded lexical development grammar; answer cache miss is NOT_RUN, never inferred from old answer.'})
 csvout(run/'v13_development_ablation.csv',rows);csvout(run/'paired_results.csv',rows);jsonl(run/'development_decisions.jsonl',inference)
 jsonl(run/'graph_retrieval_results.jsonl',graph);jsonl(run/'dense_retrieval_results.jsonl',dense)
 jsonl(run/'reader_raw_results.jsonl',[{k:x.get(k) for k in ['condition','qid','retriever','method','reader_status','reader_request_sha256','payload_sha256','original_answer','answer','raw_response','target_check']} for x in inference])
 put(run/'reader_request_ledger.json',{'new_API_calls':0,'unique_payloads':len(requests),'exact_cached_payloads':sum(x['status']=='CACHED_EXACT_REQUEST' for x in requests.values()),
  'uncached_payloads':sum(x['status']!='CACHED_EXACT_REQUEST' for x in requests.values()),'requests':list(requests.values()),
  'cache_key':'endpoint_hash | canonical complete model payload; endpoint hash and returned actual model preserved. Pending payload hash is not an actual request ID.'})
 for field,out in [('group_id','group_level_results.csv'),('source_component','component_level_results.csv')]:
  aggregate=[]
  for key in sorted({(x[field],x['method'],x['retriever']) for x in rows}):
   rr=[x for x in rows if (x[field],x['method'],x['retriever'])==key];done=[x for x in rr if x['EM'] is not None]
   aggregate.append({field:key[0],'method':key[1],'retriever':key[2],'condition_instances':len(rr),'unique_QA':len({x['qid'] for x in rr}),
    'complete_numerator':sum(x['Complete5'] for x in rr),'complete_denominator':len(rr),'cached_answer_numerator':sum(x['semantic_correct'] for x in done),
    'cached_answer_denominator':len(done),'NOT_RUN':len(rr)-len(done),'independence':'Conditions and retrievers are paired repeated measures, not independent samples.'})
  csvout(run/out,aggregate)
 csvout(run/'normal_update_results.csv',[x for x in rows if x['condition']!='Clean'])
 summary={}
 for m in methods:
  rr=[x for x in rows if x['method']==m];done=[x for x in rr if x['EM'] is not None]
  summary[m]={'instances':len(rr),'active':sum(x['active'] for x in rr),'Complete5':sum(x['Complete5'] for x in rr),'Recall5_mean':sum(x['Gold_Recall5'] for x in rr)/len(rr),
   'beneficial_gold_switch':sum(x['active'] and x['gold_gain']>0 for x in rr),'harmful_gold_switch':sum(x['active'] and x['gold_gain']<0 for x in rr),
   'exact_cached_bindings':len(done),'reader_NOT_RUN':len(rr)-len(done),'cached_EM':sum(x['EM'] for x in done)/len(done) if done else None,
   'target_mismatch_flagged':sum(x['target_status']=='TARGET_BINDING_MISMATCH' for x in rr),'semantic_correct_cached':sum(x['semantic_correct'] for x in done),
   'cached_answer_denominator':len(done),'abstentions_after_validator':sum(x['postcheck_label']=='ABSTAIN_TARGET_MISMATCH' for x in rr)}
 put(run/'development_summary.json',summary)
 put(run/'development_resource_usage.json',{'API_calls':0,'new_GPU_encoding':0,'new_index':0,'MMR_existing_NV_vector_rows':len(vectors),
   'vector_files':vfiles,'seconds':time.monotonic()-start,'cpu_thread_cap':16,'new_native_conditions':'NOT_RUN','development_QA':5,'development_components':2})
 return summary
if __name__=='__main__':print(json.dumps(run_development(current()),indent=2))
