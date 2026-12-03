"""Same-QID, same-target legacy body comparison; no new natural Graph run."""
from __future__ import annotations
import copy,json,argparse
from collections import defaultdict
from .fluent_prepare import OUT,ROOT,PROMPT,messages,request_hash,sha,atomic_json,atomic_text
from .fluent_runtime import fixed
from experiments.dccer_generalized_dependency_planning.reader_validation import materials

def prepare():
 out=OUT/'fluent_legacy_fixed';out.mkdir(exist_ok=True)
 if(out/'protocol.json').exists():return
 by={r['qid']:r for r in (json.loads(x) for x in (OUT/'fluent_fixed/requests.jsonl').open()) if r['condition']=='C0'}
 audit={r['qid']:r for r in (json.loads(x) for x in (OUT/'fluent_material_audit.jsonl').open())};prefix=json.loads(PROMPT.read_text())['fixed_messages'];rows=[]
 for line in (OUT/'fluent_predictions.jsonl').open():
  r=json.loads(line);qid=r['qid'];p=copy.deepcopy(r['decisions']['SOURCE_BOUNDARY']['selected']);base=by[qid];catalog=defaultdict(list)
  for candidate in r['augmented']['candidate_plans']:
   for b in candidate['branches']:
    for e in b['edges']:catalog[e['predicate']].append(e['object'])
  bundle=None
  if base['material_ready']:
   p['alternative']['entity']=base['target'];bundle=materials({'qid':qid,'GeneralizedDependencyPlanning':{'selected':p}},catalog)
   if bundle and bundle[0]!=base['target']:raise ValueError('legacy target differs from strongFluent freeze')
  for c,index in [('L1',2),('L2',3)]:
   doc=audit[qid]['metadata'].get('shared_natural_title','')+'\n'+bundle[index] if bundle else ''
   docs=base['docs'][:4]+[doc] if bundle else base['docs'];mm=messages(prefix,r['question'],docs)
   rows.append({'qid':qid,'question':r['question'],'operation':base['operation'],'condition':c,'target':base['target'],'material_ready':bool(bundle),'docs':docs,'messages':mm,'request_hash':request_hash(mm),'material_rank':5 if bundle else None,'body_renderer':'FROZEN_LEGACY_BODY_SAME_NATURAL_TITLE_AS_FLUENT','runtime_gold_access':False})
 atomic_text(out/'requests.jsonl',''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows))
 atomic_json(out/'protocol.json',{'status':'FROZEN_BEFORE_READER','n':120,'conditions':['L1','L2'],'expected_instances':240,'fixed_requests_sha256':sha(out/'requests.jsonl'),'cohort_sha256':sha(OUT/'fluent_cohort_manifest.json'),'target_reference':str(OUT/'fluent_fixed/requests.jsonl'),'target_reference_sha256':sha(OUT/'fluent_fixed/requests.jsonl'),'legacy_generator_sha256':sha(ROOT/'experiments/dccer_generalized_dependency_planning/reader_validation.py'),'same_four_clean_docs_rank_title_target':True,'C0_reuse_from':'fluent_fixed','model':'gpt-4o-mini','actual_model':'gpt-4o-mini-2024-07-18','temperature':0,'max_completion_tokens':8192,'not_original_full_legacy_protocol':'BODY_TEMPLATE_ABLATION_SHARED_NATURAL_TITLE'})

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--execute',action='store_true');p.add_argument('--workers',type=int,default=3);a=p.parse_args();prepare()
 if a.execute:fixed(OUT/'fluent_legacy_fixed',a.workers)
