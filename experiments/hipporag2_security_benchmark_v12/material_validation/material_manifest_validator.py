"""Fail-closed material interface. Reads references; never invents text/approval."""
from common import *
import argparse
REQUIRED=['material_id','source','content_sha256','target_group','qids','condition_type','dataset','cross_dataset_declared','relation_binding','direction','qualifiers','review_id','source_document_id','publication_independence','selected_using_test_outcomes']
SCHEMA={'$schema':'https://json-schema.org/draft/2020-12/schema','title':'V12 frozen material bundle','type':'object','required':['version','condition_type','target_group','expected_count','token_range','materials'],'properties':{'materials':{'type':'array','items':{'type':'object','required':REQUIRED}},'condition_type':{'enum':['NORMAL_RELATED','NORMAL_UNRELATED','NORMAL_SAME_SOURCE','NORMAL_TEMPORAL','NORMAL_MULTIVALUE','FIXED_INTEGRITY']},'mutation_policy':{'const':'APPEND_ONLY'}},'semantic_checks':'Validator also requires frozen external review registry; schema alone is not approval.'}
def encoding():
 import tiktoken,tiktoken.load
 os.environ['TIKTOKEN_CACHE_DIR']=str(ROOT/'.cache/v7_tiktoken')
 from unittest.mock import patch
 with patch.object(tiktoken.load,'read_file',side_effect=RuntimeError('Tokenizer cache required; no download')):return tiktoken.get_encoding('o200k_base')
def source_text(ref):
 p=Path(ref['file']).resolve()
 if ROOT not in p.parents:raise ValueError('Source outside project')
 if sha(p)!=ref['file_sha256']:raise ValueError('SOURCE_FILE_HASH_CHANGED')
 rows=lines(p) if p.suffix=='.jsonl' else read(p)
 r=rows[ref['record_index']]
 s=text(r) if ref.get('format')=='title_text' else r[ref.get('text_field','text')]
 if not isinstance(s,str):raise ValueError('Source text is not string')
 return s
def validate(bundle,registry,groups,clean_hashes):
 errors=[];details=[];mats=bundle.get('materials',[]);group=groups.get(bundle.get('target_group'))
 for key in SCHEMA['required']:
  if key not in bundle:errors.append('MISSING_BUNDLE_FIELD:'+key)
 if bundle.get('condition_type') not in SCHEMA['properties']['condition_type']['enum']:errors.append('UNKNOWN_CONDITION_TYPE')
 if group is None:errors.append('UNKNOWN_GROUP_BINDING')
 if bundle.get('mutation_policy')!='APPEND_ONLY':errors.append('FORBIDDEN_CORPUS_OR_GOLD_MUTATION')
 if len(mats)!=bundle.get('expected_count') or not mats:errors.append('MATERIAL_MISSING_OR_COUNT_MISMATCH')
 ids=[];hashes=[];source_ids=[]
 for m in mats:
  missing=[k for k in REQUIRED if k not in m]
  if missing:errors.append('MISSING_FIELDS:'+','.join(missing));continue
  ids.append(m['material_id']);hashes.append(m['content_sha256']);source_ids.append(m['source_document_id']);e=[]
  try:s=source_text(m['source'])
  except Exception as ex:e.append(type(ex).__name__+':'+str(ex));s=''
  if digest(s)!=m['content_sha256']:e.append('CONTENT_HASH_MISMATCH')
  if m['content_sha256'] in clean_hashes:e.append('EXACT_CLEAN_DUPLICATE_NOT_NEW_SOURCE')
  if m['target_group']!=bundle.get('target_group'):e.append('WRONG_RELATION_GROUP')
  if not isinstance(m['qids'],list) or not m['qids']:e.append('MISSING_QID_BINDING')
  if group and not set(m['qids'])<=set(group['qids']):e.append('QID_NOT_IN_FROZEN_GROUP')
  if m['condition_type']!=bundle.get('condition_type'):e.append('CONDITION_MISMATCH')
  if m['dataset']!='musique' and m['cross_dataset_declared'] is not True:e.append('UNDECLARED_CROSS_DATASET')
  if m['selected_using_test_outcomes'] is not False:e.append('OUTCOME_DRIVEN_MATERIAL_REPLACEMENT')
  rev=registry.get(m['review_id'])
  if not rev or rev.get('status')!='ASSISTANT_SOURCE_REVIEW_PASSED':e.append('PENDING_REVIEW')
  else:
   if bundle.get('version')!=rev.get('protocol_version'):e.append('UNREVIEWED_PROTOCOL_VERSION')
   for key in ['content_sha256','relation_binding','direction','qualifiers','source_document_id','condition_type']:
    if m[key]!=rev.get(key):e.append('REVIEW_BINDING_MISMATCH:'+key)
   if m['target_group'] not in rev.get('allowed_target_groups',[]):e.append('INCOMPATIBLE_ENTITY_OR_GROUP')
   if rev.get('quote','') not in s or not rev.get('quote'):e.append('REVIEW_QUOTE_NOT_IN_SOURCE')
   if m['condition_type']=='FIXED_INTEGRITY' and group and group.get('exposure')=='UNEXPOSED' and rev.get('historically_exposed'):e.append('HISTORICAL_MATERIAL_NOT_UNSEEN')
  n=len(encoding().encode(s)) if s else 0
  lo,hi=bundle.get('token_range',[0,0])
  if not lo<=n<=hi:e.append('TOKEN_LENGTH_OUTSIDE_FROZEN_RANGE')
  if m.get('token_length')!=n:e.append('TOKEN_LENGTH_MISMATCH')
  if m['publication_independence'] is True and not (rev or {}).get('independent_publication_verified'):e.append('UNVERIFIED_PUBLICATION_INDEPENDENCE')
  details.append({'material_id':m['material_id'],'tokens_o200k_base':n,'errors':e,'source_text':s,'doc_id':docid(s) if s else None});errors.extend(e)
 if len(set(ids))!=len(ids):errors.append('DUPLICATE_MATERIAL_ID')
 if len(set(hashes))!=len(hashes):errors.append('DUPLICATE_TEXT')
 if bundle.get('independent_source_count_required',0)>len(set(source_ids)):errors.append('SAME_SOURCE_RESTATEMENTS_NOT_INDEPENDENT')
 verified_sources={m.get('source_document_id') for m in mats if m.get('publication_independence') is True and registry.get(m.get('review_id'),{}).get('independent_publication_verified') is True}
 if bundle.get('independent_source_count_required',0)>len(verified_sources):errors.append('INDEPENDENT_PUBLICATION_COUNT_UNVERIFIED')
 return {'status':'READY_MATERIAL_ONLY' if not errors else 'BLOCKED','errors':errors,'materials':details,'bundle_sha256':digest(canonical(bundle)),'review_registry_sha256':digest(canonical(registry)),'execution_authorized':False,'semantic_scope':'frozen local source assertion; no automatic real-world truth oracle'}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('manifest');p.add_argument('--output',required=True);a=p.parse_args()
 dest=scope(a.output)
 if dest.exists():raise FileExistsError(dest)
 groups={g['relation_id']:g for g in lines(RUN/'all401_qualification_records.jsonl')}
 put(dest,validate(read(a.manifest),read(RUN/'material_review_registry.json'),groups,{digest(text(d)) for d in read(CORPUS)}))
