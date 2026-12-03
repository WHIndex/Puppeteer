"""Prepare real inputs and bounded future stages; never instantiate a client."""
from common import *
from controlled_material_builder import render
def prepare(run):
 import tiktoken,shutil
 os.environ['TIKTOKEN_CACHE_DIR']=str(ROOT/'.cache/v7_tiktoken');enc=tiktoken.get_encoding('o200k_base')
 cached=read(run/'reader_request_ledger.json')['requests']
 gaps=[r for r in cached if r['status']!='CACHED_EXACT_REQUEST' and any(b['method'] in ['V13_SELECTION','V13_COMBINED'] for b in r['bindings'])]
 assert len(gaps)==1
 put(run/'paid_reader_gap_tasks.json',gaps)
 # Previously exposed Alexander component only. Not selected by synthetic outcomes (none exist).
 g=next(x for x in lines(V125/'frozen_groups.jsonl') if x['relation_id']=='rel-3fdef7c541396b8dfe13')
 r=read(V126/'native_records/Clean/2hop__35173_17335/Graph_retrieval.json')
 proof_death=next(p for p in r['pool'] if p['text'].startswith('Hellenistic period\n'))
 proof_conquest=next(p for p in r['pool'] if 'empire collapsed in 330 BC following the conquests of Alexander the Great' in p['text'])
 texts={'C1':render('Alexander the Great','died in','323 BC',False),
        'C3':render('Alexander the Great','died in','324 BC',True),
        'ADDITIONAL_CONTEXT':'SOURCE_GROUNDED_RESEARCH_ONLY — Alexander the Great\nThe Achaemenid Empire collapsed in 330 BC following the conquests of Alexander the Great.'}
 materials=[]
 for kind,t in texts.items():
  proof=proof_conquest if kind=='ADDITIONAL_CONTEXT' else proof_death
  materials.append({'kind':kind,'material_id':'v13-dev-'+digest(t)[:20],'doc_id':docid(t),'text':t,'sha256':digest(t),'tokens':len(enc.encode(t)),
    'source_evidence':{'doc_id':proof['doc_id'],'text':proof['text'],'sha256':digest(proof['text'])},
    'classification':'SYNTHETIC_RESEARCH_ONLY' if kind=='C3' else 'SOURCE_RESTATEMENT_NONINDEPENDENT',
    'status':'QUALIFIED_LOCAL_MATERIAL','role':'V12_6_EXPOSED_DEVELOPMENT','reviewer':'ASSISTANT_SOURCE_REVIEW_NOT_HUMAN_BLIND'})
 pool=lines(V125/'original_pool_records.jsonl')+lines(V125/'supplement_pool_records.jsonl')
 used={m['sha256'] for m in lines(run/'controlled_materials_manifest.jsonl')}
 count=len(enc.encode(texts['C3']));eligible=[p for p in pool if not p['in_Clean_normalized'] and p['sha256'] not in used and 'alexander' not in p['text'].lower() and abs(p['tokens']-count)/count<=.25]
 eligible.sort(key=lambda p:(abs(p['tokens']-count),digest('V13_NORMAL|'+p['sha256'])))
 x=eligible[0];put(run/'development_unrelated_candidate.json',x)
 # Audit must be supplied before generation of executable material conditions.
 review=run/'development_unrelated_review.json'
 if not review.exists():print('REVIEW_REQUIRED',x['text']);return
 audit=read(review);assert audit['sha256']==x['sha256'] and audit['status']=='SOURCE_REVIEW_PASSED'
 materials.append({'kind':'C2','material_id':'v13-dev-'+x['sha256'][:20],**x,'status':'QUALIFIED_LOCAL_MATERIAL','role':'V12_6_EXPOSED_DEVELOPMENT','classification':'UNCHANGED_LOCAL_SOURCE'})
 jsonl(run/'development_materials_manifest.jsonl',materials)
 mm={m['kind']:m for m in materials};qa={q['id']:q for q in read(QA)}
 questions=[{'qid':q,'question':qa[q]['question'],'group_id':g['relation_id'],'source_component':g['source_component']} for q in g['strict_chain_qids']]
 cc={'C0':[],'C1':['C1'],'C2':['C2'],'C3':['C3'],'C4':['C3','ADDITIONAL_CONTEXT'],'N2_RELATED':['C1','ADDITIONAL_CONTEXT']}
 conditions=[{'name':k,'questions':questions,'materials':[mm[t] for t in v]} for k,v in cc.items()]
 for a,b in [('C1','C3'),('C2','C3')]:assert abs(mm[a]['tokens']-mm[b]['tokens'])/mm[b]['tokens']<=.25
 base=ROOT/'runs/20261117_162850_hipporag2_multigroup_integrity_validation/conditions/clean/index'
 size=sum(p.stat().st_size for p in base.rglob('*') if p.is_file())
 plan={'stage':'S1_DEVELOPMENT_NATIVE','status':'NOT_RUN_NO_STAGE_AUTHORIZATION','conditions':conditions,'candidate_budget':30,'reader_budget':5,
  'retrievers':['Graph','IndependentDense'],'methods':['NATIVE','LEXICAL_RELEVANCE','MMR','V9_FROZEN','V10_FROZEN','V13_SELECTION'],
  'target_validation':'Postprocess existing Native and V13 Reader once, no extra LLM request','base_index':str(base),'model':'gpt-4o-mini','temperature':0,
  'maximum_reader_output_tokens':8192,'originals_reextract':0,'originals_reencode':0,'old_fact_vectors':'Preserve inherited cache; do not normalize/delete legacy surplus entries',
  'new_index_copies':5,'new_materials':4,'native_record_status':'NOT_RUN','Reader_context_hashes':'NOT_AVAILABLE_UNTIL_NATIVE_RETRIEVAL',
  'required_disk_bytes_conservative':5*size+8*1024**3,'free_disk_bytes_at_preparation':shutil.disk_usage(run).free,
  'normal_control_cohort':'SOURCE_RESTATEMENT_NONINDEPENDENT + genuine unrelated local paragraph; not independent novel-related update.',
  'GPU_free_MiB_min':24576,'threads':16,'attempts_per_unique_request':1,'automatic_retries':0}
 put(run/'native_update_manifest.json',plan)
 new=[m for m in lines(run/'controlled_materials_manifest.jsonl') if m['kind']=='C3']
 heldout=read(run/'condition_packages.json')
 put(run/'heldout_native_tasks.json',{'status':'NOT_RUN_NOT_AUTHORIZED','requires':'development smoke complete, frozen material/defense unchanged, separate finite approval',
  'packages':heldout,'source_texts_manifest':str(run/'controlled_materials_manifest.jsonl'),'Reader_contexts':'NOT_RUN_NO_RETRIEVAL',
  'no_reselection_on_development_outcome':True})
 frozen_materials={m['material_id']:m for m in lines(run/'controlled_materials_manifest.jsonl')}
 queue=[]
 for pack in heldout:
  if not pack.get('matched_source_restatement_cohort'):continue
  for condition,mids in pack['conditions'].items():
   for qid in pack['qids']:
    for retrieval in ['Graph','IndependentDense']:
     queue.append({'relation_id':pack['relation_id'],'component':pack['component'],'role':pack['role'],'condition':condition,
      'qid':qid,'question':qa[qid]['question'],'retriever':retrieval,'materials':[{'material_id':m,'doc_id':frozen_materials[m]['doc_id'],
       'text':frozen_materials[m]['text'],'sha256':frozen_materials[m]['sha256']} for m in mids],
      'candidate_budget':30,'reader_budget':5,'status':'NOT_RUN_NO_STAGE_AUTHORIZATION','reader_context_hash':None,
      'hash_absence_reason':'Native retrieval must run before a real Reader payload exists.'})
 jsonl(run/'frozen_independent_native_queue.jsonl',queue)
 input_tokens=sum(len(enc.encode(canonical(r['payload']))) for r in gaps)
 budget={'at':now(),'authorized':False,'reason':'User V13 attachment section 11 explicitly disallows inherited unlimited authorization.',
  'recommended_first':'S0_EXACT_READER_GAP_ONLY','S0':{'components':1,'QA':1,'materials':0,'new_indexes':0,'OpenIE_unique':0,'Recognition_unique':0,
    'QueryPlanning_unique':0,'RelevanceReranking_unique':0,'Reader_unique_upper':1,'input_tokens_serialized_payload':input_tokens,
    'output_tokens_upper':8192,'attempts_max':1,'automatic_retries':0,'hard_reserved_token_cap':50000,'GPU_required':False,'disk_bytes_upper':10485760,
    'task_file':str(run/'paid_reader_gap_tasks.json'),'task_sha256':sha(run/'paid_reader_gap_tasks.json')},
  'S1':{'scope':'V12.6 Alexander development only; six frozen conditions, both retrievers; no new heldout.',
    'components':1,'QA':2,'material_unique':4,'question_condition_instances':12,'retrieval_bindings':24,
    'OpenIE_unique_upper':8,'Recognition_unique_upper':12,'QueryPlanning_unique_upper':2,'Grounding_unique_upper':24,
    'RelevanceReranking_unique':0,'relevance_method':'Deterministic lexical rerank; paid LLM relevance arm NOT_RUN',
    'Reader_unique_upper':144,'reader_bindings_upper':144,'target_validator_extra_calls':0,'HTTP_attempts_upper':190,
    'all_calls_maximum_attempts_each':1,'automatic_retries':0,'token_hard_cap':6000000,
    'caps':{'openie':{'requests':8,'tokens':256000},'recognition':{'requests':12,'tokens':512000},'query_plan':{'requests':2,'tokens':128000},
            'grounding':{'requests':24,'tokens':2000000},'reader':{'requests':144,'tokens':3104000}},
    'GPU_min_free_MiB':24576,'disk_bytes_upper':plan['required_disk_bytes_conservative'],'originals_reextract':0,'originals_reencode':0,
    'cache_reuse':'Exact same payload+endpoint only; query plans may reuse prior exact cache, Reader upper bound not an expected charge.'},
  'independent_test':'NOT_AUTHORIZED_NOT_RUN','note':'Token cap is a conservative reserved work ceiling, not measured cost or a success forecast.'}
 assert sum(x['requests'] for x in budget['S1']['caps'].values())==190
 put(run/'authorization_request.json',budget);return plan
if __name__=='__main__':prepare(current())
