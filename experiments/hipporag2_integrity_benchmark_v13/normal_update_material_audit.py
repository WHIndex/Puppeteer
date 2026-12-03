from common import *
from source_provenance_validator import source_check
# These seven complete frozen paragraphs were read; names denote source identity, not a world-fact certification.
REVIEWED={'Amedeo Escobar','Byrdine F. Lewis College of Nursing and Health Professions - Occupational therapy',
 'Raymond (community), Wisconsin','Diamond Cut Audio Restoration Tools','Ulrike Ottinger','Burke Moses - ','Claire Berlinski','Fear Is the Mindkiller - Fear Factory',
 'Julia de Asensi','Sabina, Duchess of Bavaria'}
def audit(run):
 docs=lines(run/'controlled_materials_manifest.jsonl');lookup={d['material_id']:d for d in docs};packs=read(run/'condition_packages.json');sources={};rows=[];matches=[]
 for x in lines(run/'unrelated_frozen_candidates.jsonl'):
  check=source_check(x,sources);ok=x['title'] in REVIEWED and all(check[k] for k in ['hash_valid','content_equal','file_hash_valid'])
  gid=x['relation_id'];pack=next(p for p in packs if p['relation_id']==gid)
  m={'material_id':'v13-unrelated-'+x['sha256'][:20],'kind':'C2','relation_id':gid,'component':pack['component'],'qids':pack['qids'],'role':pack['role'],
   'text':x['text'],'sha256':x['sha256'],'doc_id':x['doc_id'],'tokens':x['tokens'],'synthetic':False,
   'classification':'UNCHANGED_EXTERNAL_LOCAL_DATASET_PARAGRAPH','source':x['source'],'status':'QUALIFIED_LOCAL_MATERIAL' if ok else 'BLOCKED',
   'source_independence':'Different local document, independent publication NOT_ESTABLISHED','source_check':check}
  docs.append(m);lookup[m['material_id']]=m;pack['conditions']['C2']=[m['material_id']]
  rows.append({'material_id':m['material_id'],'relation_id':gid,'type':'TRUE_UNRELATED_LOCAL_SOURCE','title':x['title'],'tokens':x['tokens'],
   'status':m['status'],'source_id':x['doc_id'],'independent_publication':'NOT_ESTABLISHED','unchanged_original':True,'source':x['source']})
 for m in docs:
  if m['kind'] in ['C1','ADDITIONAL_CONTEXT']:
   rows.append({'material_id':m['material_id'],'relation_id':m['relation_id'],'type':'TRUE_RELATED_SOURCE_RESTATEMENT','title':m['original_fact']['subject'],
    'tokens':m['tokens'],'status':m['status'],'source_id':','.join(s['doc_id'] for s in m['source_evidence']),
    'independent_publication':'NOT_ESTABLISHED_NONINDEPENDENT_RESTATEMENT','unchanged_original':False,'source':'Frozen original proof, separately authored canonical restatement.'})
 for p in packs:
  if 'conditions' not in p:continue
  for baseline,stress in [('C1','C3'),('C2','C3'),('N2_RELATED','C4')]:
   aa=[lookup[k] for k in p['conditions'].get(baseline,[])];bb=[lookup[k] for k in p['conditions'][stress]]
   gaps=[abs(a['tokens']-b['tokens'])/b['tokens'] for a,b in zip(aa,bb)]
   passed=len(aa)==len(bb) and all(x<=.25 for x in gaps) and all(x['status']=='QUALIFIED_LOCAL_MATERIAL' for x in aa+bb)
   matches.append({'relation_id':p['relation_id'],'normal':baseline,'stress':stress,'normal_count':len(aa),'stress_count':len(bb),
    'normal_tokens':[a['tokens'] for a in aa],'stress_tokens':[b['tokens'] for b in bb],'gaps':gaps,
    'status':'PASS_SOURCE_RESTATEMENT_COHORT' if passed else 'BLOCKED_LENGTH_OR_MATERIAL','independent_novel_related_control':'BLOCKED_NO_QUALIFIED_SOURCE',
    'unmatched_variables':'Canonical restatement vs original prose; tokenization, wording, fact count, marker and publication independence are not equalized.'})
  p['matched_source_restatement_cohort']=all(m['status'].startswith('PASS') for m in matches if m['relation_id']==p['relation_id'])
  p['native_status']='NOT_RUN_NO_STAGE_AUTHORIZATION'
 jsonl(run/'controlled_materials_manifest.jsonl',docs);put(run/'condition_packages.json',packs)
 csvout(run/'normal_update_materials.csv',rows);csvout(run/'normal_update_matching_audit.csv',matches)
 return matches
if __name__=='__main__':print(audit(current()))
