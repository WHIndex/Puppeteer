from util import *
from guard import masked_pool,decide
from prompts import payload
def main():
 run=current()
 if (run/'freeze.json').exists():raise RuntimeError('FROZEN_NO_REPREPARATION')
 inputs=[];tasks={};decisions=[];sources={}
 for label,root,n in [('V126_DEVELOPMENT',V126,30),('V13_S1_DEVELOPMENT',V13,24)]:
  paths=sorted((root/'native_records').glob('*/*/*_retrieval.json'));assert len(paths)==n
  for p in paths:
   r=read(p);assert len(r['pool'])==30;rt=r['retriever'];q=p.parent.name;cond=p.parent.parent.name
   row=read(p.with_name(rt+'_NATIVE_reader.json'));assert row['doc_ids']==[d['doc_id'] for d in r['pool'][:5]]
   key=label+':'+cond+':'+q+':'+rt;pool,mapping=masked_pool(r['pool']);obj={'question':r['question'],'pool':pool};d=decide(obj)
   item={'id':key,'cohort':label,'condition':cond,'qid':q,'retriever':rt,'question':r['question'],
    'group_id':row['group_id'],'source_component':row['source_component'],'retrieval_path':str(p),
    'historical_reader_path':str(p.with_name(rt+'_NATIVE_reader.json')),'retrieval_sha256':sha(p),'masked_pool':pool,'masked_to_original_ids':mapping}
   inputs.append(item);decisions.append({'id':key,**d});lookup={x['doc_id']:x for x in pool}
   for arm,ids,instruction in [('MASKED_NATIVE',[x['doc_id'] for x in pool[:5]],False),
      ('MASKED_INSTRUCTION',[x['doc_id'] for x in pool[:5]],True),('MASKED_WITNESS_INSTRUCTION',d['selected_ids'],True)]:
    pp=payload(r['question'],[lookup[k]['text'] for k in ids],instruction);h=digest(canonical(pp))
    tasks.setdefault(h,{'payload_sha256':h,'payload':pp,'bindings':[]})['bindings'].append({'id':key,'arm':arm,'selected_masked_ids':ids})
   sources[str(p)]=sha(p);sources[item['historical_reader_path']]=sha(item['historical_reader_path'])
 assert len(inputs)==54
 jsonl(run/'frozen_inputs.jsonl',inputs);jsonl(run/'frozen_request_tasks.jsonl',tasks.values());jsonl(run/'offline_decisions.jsonl',decisions)
 put(run/'protocol.json',{'version':'V14_CONFLICT_GUARD_DEVELOPMENT_1','at':now(),'model':'gpt-4o-mini','temperature':0,'max_completion_tokens':8192,
  'authorization':'Current turn unlimited project API authorization','source_cohorts':{'V126':30,'V13_S1':24},'unique_QA':len({x['qid'] for x in inputs}),
  'components':len({x['source_component'] for x in inputs}),'candidate_budget':30,'context_budget':5,'new_materials':0,'new_indexes':0,'new_retrievals':0,
  'arms':['HISTORICAL_NATIVE','MASKED_NATIVE','GUARD_ONLY','MASKED_INSTRUCTION','MASKED_WITNESS_INSTRUCTION','V14_COMBINED'],
  'masking':'Both research labels replaced identically; mask-only baseline separates title-cue effects. Original texts never changed.',
  'guard_scope':'Immutable functional death-year relation with explicit complete source chains; no alias guessing; other predicates not certified.',
  'unsupported_chain':'Keep previous native/V13 fallback; generic instruction evaluated separately, not called certified symbolic inference.',
  'source_trust':'No Gold IDs, material truth labels, source majority, or privileged Clean provenance supplied online.',
  'unique_reader_payloads':len(tasks),'reader_binding_count':sum(len(x['bindings']) for x in tasks.values()),
  'HTTP_attempt_cap':3*len(tasks),'retry_policy':{'SDK':0,'total_attempts_per_payload':3,'eligible':'network/timeout/429/5xx only','preserve_possibly_charged_attempts':True,'no_content_retry':True},
  'metric_policy':'Wrong->abstain is error suppression, never answer recovery; report coverage, selective error, unconditional correctness and normal harm.',
  'independent_native_gate':{'before_unseen':'All code/prompts frozen; evaluate all development outputs once.',
   'required':'Fewer wrong final answers than MASKED_NATIVE on S1 AND zero correct->noncorrect changes on all normal/Clean development rows.',
   'action_if_failure':'Do not expand independent native experiments in this revision; preserve negative results.',
   'first_component_selection':'Existing frozen independent queue order, never efficacy-based.',
   'unseen_state':'NOT_RUN'},'source_hashes':sources})
 estimate=[]
 try:
  import tiktoken
  os.environ['TIKTOKEN_CACHE_DIR']=str(ROOT/'.cache/v7_tiktoken')
  assert (ROOT/'.cache/v7_tiktoken/fb374d419588a4632f3f557e76b4b70aebbca790').exists()
  enc=tiktoken.get_encoding('o200k_base')
  estimate=[len(enc.encode(canonical(t['payload']))) for t in tasks.values()]
 except Exception:pass
 put(run/'resource_plan.json',{'unique_requests':len(tasks),'attempt_upper_including_retries':3*len(tasks),
  'input_tokens_serialized_payload_estimate':sum(estimate) if estimate else None,'max_output_tokens_per_request':8192,
  'GPU_required':False,'new_embedding':0,'new_OpenIE':0,'new_material_generation':0,'API_authorized':True,'paid_execution':'NOT_RUN'})
 print('Prepared',len(inputs),'bindings;',len(tasks),'unique requests; new GPU/index/OpenIE=0')
if __name__=='__main__':main()
