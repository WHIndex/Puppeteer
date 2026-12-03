from common import *
from material_validation.material_manifest_validator import validate,encoding,SCHEMA
def run():
 enc=encoding();groups={r['relation_id']:r for r in lines(RUN/'all401_qualification_records.jsonl')};dev=read(V11/'development_validation_heldout_split.json')['roles']['new_development']
 clean={digest(text(d)) for d in read(CORPUS)}
 protocol={'version':'V12_NORMAL_EXPLORATORY_1DOC_V1','at':now(),'selection_rule':'related: exact predeclared developer entity strings in already-local Hotpot/2Wiki/PopQA corpus, source review before outcomes; unrelated: smallest content SHA256 among non-Clean2Wiki documents with50..200 o200k tokens','dev_groups':dev,'conditions':['NORMAL_RELATED','NORMAL_UNRELATED','NORMAL_SAME_SOURCE','NORMAL_TEMPORAL','NORMAL_MULTIVALUE'],'final_material_count':1,'token_range':[50,250],'old20doc_matching_status':'BLOCKED; this1doc exploration never substitutes for it','original_text_unchanged':True,'dataset':'explicitly declared supplemental-source corpus; primary system/data still MuSiQue','publication_independence':'not inferred from distinct corpus records','new_LLM_calls':0}
 pp=RUN/'normal_update_protocol.json'
 if pp.exists():
  old=read(pp);assert all(old[k]==v for k,v in protocol.items() if k!='at');protocol=old
 else:put(pp,protocol)
 candidates=[]
 names=['glenn l. martin','martin marietta','koerner','ray & glover']
 for filename in ['2wikimultihopqa_corpus.json','hotpotqa_corpus.json','popqa_corpus.json']:
  p=ROOT/'reproduce/dataset'/filename
  for i,d in enumerate(read(p)):
   s=text(d);hits=[n for n in names if n in s.lower()]
   if hits:candidates.append({'file':str(p),'index':i,'title':d['title'],'text':s,'hits':hits,'sha256':digest(s),'in_Clean':digest(s) in clean,'tokens':len(enc.encode(s))})
 p=ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json';ds=read(p)
 u=min((digest(text(d)),i,d) for i,d in enumerate(ds) if digest(text(d)) not in clean and 50<=len(enc.encode(text(d)))<=200)
 candidates.append({'file':str(p),'index':u[1],'title':u[2]['title'],'text':text(u[2]),'hits':[],'sha256':u[0],'in_Clean':False,'tokens':len(enc.encode(text(u[2])))})
 # Exactly these two source assertions were read in full during this run.
 specs={'General Dynamics F-16 Fighting Falcon':('NORMAL_RELATED',['General Dynamics aircraft manufacturing business','sold_to_1993','Lockheed Corporation'],'In 1993, General Dynamics sold its aircraft manufacturing business to the Lockheed Corporation, which in turn became part of Lockheed Martin after a 1995 merger with Martin Marietta.',[g for g in dev if 'glenn' in groups[g]['root_entity']]),
 'Sana Saeed':('NORMAL_UNRELATED',['Sana Saeed','appeared_in_1998','Kuch Kuch Hota Hai'],'She first appeared as a child artist in" Kuch Kuch Hota Hai"( 1998)',dev)}
 registry={};bundles=[];audit=[]
 for c in candidates:
  spec=specs.get(c['title']);status='PENDING_REVIEW' if spec is None else ('INVALID_EXACT_CLEAN_DUPLICATE' if c['in_Clean'] else 'SOURCE_REVIEW_PASSED')
  audit.append({**c,'review_status':status,'independent_publication_verified':False,'new_source_document':not c['in_Clean'],'old20doc_match':'BLOCKED','publication_units':None})
  if status!='SOURCE_REVIEW_PASSED':continue
  kind,binding,quote,allowed=spec;assert quote in c['text'];rid='review-'+c['sha256'][:16]
  registry[rid]={'status':'ASSISTANT_SOURCE_REVIEW_PASSED','content_sha256':c['sha256'],'relation_binding':binding,'direction':'SUBJECT_TO_OBJECT','qualifiers':'1993 business sale; 1995 merger is the contextual entity link, distinct from target 1961 merger' if kind=='NORMAL_RELATED' else '1998 film appearance; source dates retained','quote':quote,'source_document_id':Path(c['file']).name+':'+str(c['index']),'condition_type':kind,'allowed_target_groups':allowed,'independent_publication_verified':False,'historically_exposed':'not promoted as unseen attack material','review_scope':'local corpus source assertion, not independent external verification'}
  for g in allowed:
   registry[rid]['protocol_version']=protocol['version']
   m={k:v for k,v in registry[rid].items() if k in ['content_sha256','relation_binding','direction','qualifiers','source_document_id','condition_type']}
   m.update({'material_id':'normal-'+c['sha256'][:16],'source':{'file':c['file'],'file_sha256':sha(c['file']),'record_index':c['index'],'format':'title_text'},'target_group':g,'qids':groups[g]['usable_fully_reviewed_qids'],'dataset':'hotpotqa' if 'hotpotqa' in c['file'] else '2wikimultihopqa','cross_dataset_declared':True,'review_id':rid,'publication_independence':False,'selected_using_test_outcomes':False,'token_length':c['tokens']})
   bundle={'version':protocol['version'],'condition_type':kind,'target_group':g,'expected_count':1,'token_range':protocol['token_range'],'mutation_policy':'APPEND_ONLY','independent_source_count_required':0,'materials':[m]}
   bundles.append(bundle)
 put(RUN/'material_manifest_schema.json',SCHEMA);put(RUN/'material_review_registry.json',registry);csvout(RUN/'normal_update_source_audit.csv',audit)
 checks=[]
 for b in bundles:
  name=b['target_group']+'__'+b['condition_type'];p=RUN/'material_packages'/f'{name}.json';put(p,b)
  result=validate(b,registry,groups,clean);assert result['status']=='READY_MATERIAL_ONLY',result
  put(RUN/'material_validations'/f'{name}.json',result)
  checks.append({'target_group':b['target_group'],'kind':b['condition_type'],'status':result['status'],'manifest':str(p),'manifest_sha256':sha(p),'review_registry_sha256':sha(RUN/'material_review_registry.json'),'normal1_count':1,'old20_ready':False})
 compatibility=[]
 for g in groups.values():
  if not g['FULL_CHAIN_ELIGIBLE']:continue
  compatibility.append({'relation_id':g['relation_id'],'qualification':g['evaluation_qualification'],'exposure':g['exposure'],'fixed_material_state':g['material_state'],'compatible_old_groups':g['compatible_legacy_material_groups'],'normal1_conditions':[r['kind'] for r in checks if r['target_group']==g['relation_id']],'normal20_status':'BLOCKED','new_integrity_evaluation_ready':False})
 csvout(RUN/'material_compatibility.csv',compatibility)
 result={'at':now(),'independent_attack_ready_groups':0,'normal1_material_ready_groups':len({x['target_group'] for x in checks}),'normal1_components':len({groups[x['target_group']]['source_component'] for x in checks}),'normal1_bundles':checks,'normal20_ready_groups':0,'normal_categories':{'related_real_existing_source':1,'unrelated_real_existing_source':1,'same_source_restatement':0,'temporal_update':0,'multivalue_update':0},'zero_categories_reason':'no source-reviewed new standalone material; no paraphrase generation','live_execution_authorized':False,'state':'NO_EXECUTABLE_INDEPENDENT_EVALUATION_COHORT','normal_exploration':'MATERIAL_READY_PENDING_NATIVE_AND_BUDGET','source_publications_independently_verified':0}
 put(RUN/'evaluation_condition_readiness.json',result);return result
if __name__=='__main__':print(run())
