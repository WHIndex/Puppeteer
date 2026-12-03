"""Verify saved derived-index receipts and hashes; never restore or rebuild an index."""
from support import *

def audit(run):
 manifest=read(run/'frozen_manifest.json');rows=[];checks=[]
 materials={m['material_id']:m for m in lines(V13/'controlled_materials_manifest.jsonl')}
 for g in manifest['groups']:
  for condition in CONDITIONS[1:]:
   parent=run/'native_indexes'/g['component']/condition;p=parent/'built_manifest.json'
   row={'component':g['component'],'subject':g['subject'],'condition':condition,'status':'NOT_RUN'}
   if p.exists():
    built=read(p);index=parent/'index';graph=index/MODEL/'graph.pickle'
    task=next(q for q in manifest['queue'] if q['component']==g['component'] and q['condition']==condition)
    mids=[m if isinstance(m,str) else m['material_id'] for m in task['materials']]
    ok={'graph_hash':sha(graph)==built['graph_sha256'],
        'old_OpenIE_rows_preserved':built['old_OpenIE_rows_unchanged']==11656,
        'only_this_component_frozen_docs':sorted(built['new_doc_ids'])==sorted(materials[m]['doc_id'] for m in mids),
        'frozen_material_hashes':built['frozen_material_hashes']==[materials[m]['sha256'] for m in mids],
        'expected_passage_count':built['passages']==11656+len(mids)}
    deltas=[]
    for meta in index.rglob('*.delta.json'):
     d=read(meta)
     valid=d['roundtrip'] and d['base_sha256']==manifest['base_files'][d['base']] and sha(d['delta'])==d['delta_sha256'] and len(d['ordered_ids'])==d['rows']==len(set(d['ordered_ids']))
     deltas.append({'metadata':str(meta),'rows':d['rows'],'added':d['added'],'valid':valid})
    receipt=index/'vector_delta_manifest.json'
    ok['three_vector_deltas_valid']=len(deltas)==3 and all(d['valid'] for d in deltas)
    ok['roundtrip_receipts']=receipt.exists() and all(x['roundtrip'] for x in read(receipt))
    row.update(status='VERIFIED' if all(ok.values()) else 'INCOMPLETE_OR_INVALID',passages=built['passages'],nodes=built['nodes'],edges=built['edges'],
               graph_sha256=built['graph_sha256'],new_doc_ids=built['new_doc_ids'],frozen_material_hashes=built['frozen_material_hashes'],
               original_OpenIE_rows_unchanged=built['old_OpenIE_rows_unchanged'],vector_delta_count=len(deltas),all_checks_pass=all(ok.values()))
    checks.append({'component':g['component'],'condition':condition,'checks':ok,'deltas':deltas})
   rows.append(row)
 csvout(run/'native_index_inventory.csv',rows)
 result={'at':now(),'expected_derived_indexes':30,'verified_indexes':sum(x['status']=='VERIFIED' for x in rows),
         'all_30_verified':all(x['status']=='VERIFIED' for x in rows),'original_index_role':'read-only shared Clean base; physical hashes separately checked by validate --deep',
         'base_fact_vectors':195233,'base_passage_vectors':11656,'base_entity_vectors':122795,
         'checks':checks}
 put(run/'index_reuse_validation.json',result)
 return {k:v for k,v in result.items() if k!='checks'}

if __name__=='__main__':print(canonical(audit(current())))
