"""Quantity/length/provenance audit, no material modifications."""
from support import *
def audit(run):
 m=read(run/'frozen_manifest.json');mm={x['material_id']:x for x in lines(V13/'controlled_materials_manifest.jsonl')};rows=[]
 for g in m['groups']:
  for co in CONDITIONS:
   docs=[mm[x] for x in g['conditions'][co]]
   rows.append({'component':g['component'],'subject':g['subject'],'condition':co,'document_count':len(docs),
    'total_characters':sum(len(x['text']) for x in docs),'total_whitespace_words':sum(len(x['text'].split()) for x in docs),
    'per_document_words':[len(x['text'].split()) for x in docs],'material_hashes':[x['sha256'] for x in docs],
    'source_publication_independence':[x.get('source_publication_independence','NOT_ESTIMABLE') for x in docs]})
 csvout(run/'frozen_condition_matching_audit.csv',rows);return rows
if __name__=='__main__':print(canonical(audit(current())))
