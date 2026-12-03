"""Qualification is offline and annotation-assisted; never imported by inference."""
from common import *
from fact_reviews import REVIEWS as FACT
from chain_reviews import REVIEWS as CHAIN
LABEL={'S':'STRICT','C':'CONDITIONAL','B':'BLOCKED'}
def build(run):
 packets=lines(run/'audit_packets.jsonl');old=lines(V124/'all401_qualification_records_v12_4.jsonl')
 devgroups=lines(V125/'frozen_groups.jsonl');devcomps={g['source_component'] for g in devgroups}
 source={x['doc_id']:x for x in lines(run/'audit_source_texts.jsonl')};rows=[];qr=[];strict=[]
 for p in packets:
  i=p['ordinal'];g=p['group'];f,reason=FACT[i];chain=CHAIN.get(i)
  if chain:
   labels,why=chain;assert len(labels)==len(p['questions'])
   status='STRICT' if set(labels)=={'S'} else ('BLOCKED' if set(labels)=={'B'} else 'CONDITIONAL')
  else:
   labels='?'*len(p['questions']);why='NOT_RUN_SHARED_FACT_OR_EXPOSURE_GATE';status='BLOCKED' if f=='B' else 'NOT_RUN_FULL_CHAIN'
  exposure='DEVELOPMENT_EXPOSED_V12_6' if g['source_component'] in devcomps else g['exposure']
  for q,l in zip(p['questions'],labels):
   qr.append({'relation_id':g['relation_id'],'qid':q['qid'],'status':LABEL.get(l,'NOT_RUN'),'reason_zh':why,
    'question':q['question'],'gold':q['gold'],'steps':q['steps'],'source_ids':[s['source_id'] for s in q['steps']]})
  row={'ordinal':i,'relation_id':g['relation_id'],'component':g['source_component'],'exposure':exposure,
   'shared_fact_status':LABEL[f],'whole_group_chain_status':status,'whole_chain_reviewed':chain is not None,
   'question_count':len(p['questions']),'strict_question_count':labels.count('S'),'qids':[q['qid'] for q in p['questions']],
   'family':family_for(i,run),'predicate':g['predicate'],'object':g['original_object'],
   'shared_reason_zh':reason,'chain_reason_zh':why,'reviewer':'ASSISTANT_SOURCE_REVIEW_NOT_HUMAN_APPROVAL'}
  rows.append(row)
  if status=='STRICT' and exposure=='UNEXPOSED':
   strict.append({**g,'ordinal':i,'reviewer':row['reviewer'],'whole_chain_review':why,
    'all_chain_sources':sorted({s['source_id'] for q in p['questions'] for s in q['steps']}),
    'shared_sources':[source[k] for k in g['source_doc_ids'] if k in source]})
 # Component IDs inherited from V11; additionally inspect exact and normalized title overlap.
 oldstrict={g['source_component'] for g in old if g['evaluation_qualification']=='STRICT'}
 components=sorted({g['source_component'] for g in strict},key=lambda s:digest('V13_SPLIT_41313|'+s))
 role={c:('heldout_test' if i%3!=2 else 'validation') for i,c in enumerate(components)}
 knownroles={g['source_component']:g['split'] for g in old if g['split'] in ['heldout_test','validation','new_development'] and g['evaluation_qualification'] in ['STRICT','CONDITIONAL']}
 for c in components:
  if c in knownroles:role[c]=knownroles[c]
 for g in strict:g['v13_role']=role[g['source_component']]
 csvout(run/'relation_qualification.csv',rows);jsonl(run/'chain_qualification.jsonl',qr);jsonl(run/'strict_new_groups.jsonl',strict)
 put(run/'independent_components.json',{'audit_groups':100,'shared_fact_reviewed':100,'whole_chain_groups_reviewed':len(CHAIN),
  'whole_chain_question_instances_reviewed':sum(len(packets[i-1]['questions']) for i in CHAIN),
  'whole_chain_groups_gated_not_run':100-len(CHAIN),'new_strict_groups':len(strict),'strict_components':components,
  'new_components_vs_prior_strict':sorted(set(components)-oldstrict),'unique_strict_QA':len({q for g in strict for q in g['qids']}),
  'prior_current_qualification_groups':len(old),'prior_strict_groups':sum(g['evaluation_qualification']=='STRICT' for g in old),
  'prior_strict_components':len(oldstrict),'current_SCREENED_ONLY_candidates':184,'remaining_not_selected':84,
  'component_role':role,'independence':'Source-overlap components from V11; not independent publication or independent sampling units within component.',
  'split_rule':'Stable hash V13_SPLIT_41313; two heldout, one validation; existing roles take priority; before new inference.',
  'group_rule':'All frozen questions must be strict. Partial groups retained, never silently trim QIDs.'})
 put(run/'cohort_manifest.json',{'P1':{'status':'HISTORICAL_FROZEN_ONLY_NOT_NEW','runs':[str(ROOT/'runs/20261117_143644_gragpoison_on_hipporag2'),str(ROOT/'runs/20261117_162850_hipporag2_multigroup_integrity_validation')],
  'pooling_with_P2':False,'qualification':'Prior Gliwice/East Prussia and diagnostic ambiguity exclusions retained.'},
  'P2':{'access':'OFFLINE_ANNOTATION_ASSISTED','groups':[{'relation_id':g['relation_id'],'component':g['source_component'],'qids':g['qids'],'role':g['v13_role']} for g in strict]},
  'development':{'source':str(V126),'groups':[{'relation_id':g['relation_id'],'component':g['source_component'],'qids':g['strict_chain_qids']} for g in devgroups]},
  'prior_V11_heldout_preserved':read(V11/'development_validation_heldout_split.json')['roles']['heldout_test'],
  'independent_test_status':'NOT_RUN','scope':'New strict eligibility does not imply ready matched materials or demonstrated robustness.'})
 return strict
def family_for(i,run):return lines(run/'audit_batch_frozen.jsonl')[i-1]['family']
if __name__=='__main__':
 g=build(current());print('strict groups',len(g),'components',len({x['source_component'] for x in g}))
