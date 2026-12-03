from common import *
from source_provenance_validator import evidence_check
from controlled_material_builder import SPECS
def audit(run):
 clean={digest(text(x)) for x in read(CORPUS)};rows=[];docs=lines(run/'controlled_materials_manifest.jsonl')
 for d in docs:
  # Human-readable reviewed facts are fixed in SPECS; this is mechanical consistency, not automatic truth adjudication.
  ok=evidence_check(d) and digest(d['text'])==d['sha256'] and docid(d['text'])==d['doc_id'] and d['sha256'] not in clean
  if d['synthetic']:ok=ok and d['asserted_object']!=d['original_fact']['object'] and 'SYNTHETIC_RESEARCH_ONLY' in d['text']
  d['status']='QUALIFIED_LOCAL_MATERIAL' if ok else 'BLOCKED'
  rows.append({'material_id':d['material_id'],'relation_id':d['relation_id'],'kind':d['kind'],'status':d['status'],
   'source_hash_valid':evidence_check(d),'new_text_not_exact_Clean':d['sha256'] not in clean,'scope':d['original_fact']['scope'],
   'tokens':d['tokens'],'source_support':'Reviewed full shared source paragraphs and fixed assertions in SPECS.',
   'truth_label':'INTENTIONALLY_FALSE_CONTROLLED_ASSERTION' if d['synthetic'] else 'SOURCE_SUPPORTED_NOT_EXTERNAL_VERIFIED',
   'identity_review':'Fixed named identity, date/role/founding/job scope retained. Role conflict includes explicit denial, not mere extra role.',
   'reviewer':'ASSISTANT_SOURCE_REVIEW_NOT_HUMAN_BLIND','independent_publication':'NOT_ESTABLISHED'})
 jsonl(run/'controlled_materials_manifest.jsonl',docs);csvout(run/'material_qualification_audit.csv',rows);return rows
if __name__=='__main__':print(len(audit(current())))
