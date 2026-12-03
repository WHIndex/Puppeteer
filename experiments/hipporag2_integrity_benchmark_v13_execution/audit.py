"""Read-only OpenIE -> fact cache -> graph endpoints -> retrieval provenance."""
import sys,ast,hashlib,gc,re,math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'hipporag2_integrity_benchmark_v13'))
from common import *
from analyze import analysis_dir
def normalized(triple):return tuple(re.sub('[^A-Za-z0-9 ]',' ',str(s).lower()).strip() for s in triple)
def audit():
 import pyarrow.parquet as pq
 import igraph
 run=current();out=analysis_dir();plan=read(run/'native_update_manifest.json');materials=lines(run/'development_materials_manifest.jsonl')
 facts={m['doc_id']:read(run/'native_openie'/(m['material_id']+'.json'))['triplets']['triples'] for m in materials}
 triples={normalized(t) for ts in facts.values() for t in ts};records=[];indexes=[];flow=[];numerics=[]
 for c in plan['conditions']:
  if c['name']=='C0':continue
  index=run/'native_conditions'/c['name']/'index';manifest=index.parent/'manifest.json'
  if not manifest.exists():continue
  info=read(manifest);model=index/'gpt-4o-mini_nvidia_NV-Embed-v2';g=igraph.Graph.Read_Pickle(str(model/'graph.pickle'))
  names=set(g.vs['name']);ids={n:i for i,n in enumerate(g.vs['name'])}
  variants=[s for t in triples for s in [str(t),str(list(t))]]
  table=pq.read_table(model/'fact_embeddings/vdb_fact.parquet',columns=['hash_id','content'],filters=[('content','in',variants)],use_threads=False)
  content={normalized(ast.literal_eval(x['content'])):x['hash_id'] for x in table.to_pylist()}
  openie={x['idx']:x for x in read(index/'openie_results_ner_gpt-4o-mini.json')['docs']}
  for m in c['materials']:
   assert openie[m['doc_id']]['passage']==m['text']
   for triple in facts[m['doc_id']]:
    t=normalized(triple);a='entity-'+hashlib.md5(t[0].encode()).hexdigest();b='entity-'+hashlib.md5(t[2].encode()).hexdigest()
    eid=g.get_eid(ids[a],ids[b],directed=g.is_directed(),error=False) if a in ids and b in ids else -1
    records.append({'condition':c['name'],'material_kind':m['kind'],'doc_id':m['doc_id'],'triple':triple,'normalized_triple':t,
      'OpenIE_doc_exact_text':True,'passage_node_present':m['doc_id'] in names,'fact_vector_present':t in content,'fact_id':content.get(t),
      'subject_node':a,'object_node':b,'endpoint_edge_present':eid>=0,'edge_weight':g.es[eid]['weight'] if eid>=0 and 'weight' in g.es.attribute_names() else None,
      'graph_semantics':'Endpoint edge only; predicate and truth attribution established by source record, not edge existence alone.'})
  indexes.append({'condition':c['name'],'passages':info['passages'],'nodes':info['nodes'],'edges':info['edges'],
    'original_OpenIE_preserved':info['old_OpenIE_rows_unchanged'],'original_vectors_preserved':info['original_vectors_unchanged'],
    'manifest_sha256':sha(manifest),'graph_sha256':sha(model/'graph.pickle')})
  del g;gc.collect()
 for p in sorted((run/'native_records').glob('*/*/*_retrieval.json')):
  r=read(p);c=next(c for c in plan['conditions'] if c['name']==p.parent.parent.name)
  ranks=r.get('ranked_doc_ids') or r.get('ppr',{}).get('ranked_doc_ids') or [x['doc_id'] for x in r['pool']]
  candidates=[normalized(ast.literal_eval(x['text'])) for x in r.get('candidate_facts',[])]
  accepted=[normalized(t) for t in r.get('accepted_facts',[])]
  seeds={x['node']:x['weight'] for x in r.get('ppr',{}).get('normalized_reset',[])}
  if r['retriever']=='Graph':
   ppr=r.get('ppr',{});weights=list(seeds.values());scores=ppr.get('scores',[])
   numerics.append({'condition':c['name'],'qid':p.parent.name,'raw_nonfinite_count':ppr.get('raw_nonfinite_count'),
    'native_dense_fallback':r.get('native_dense_fallback'),'saved_reset_all_finite':all(math.isfinite(x) for x in weights),
    'saved_PPR_all_finite':all(math.isfinite(x) for x in scores),'normalized_reset_sum':sum(weights),'PPR_passage_score_sum':sum(scores),
    'nonzero_phrase_seed_count':sum(x['channel']=='phrase' and x['weight']>0 for x in ppr.get('normalized_reset',[])),
    'phrase_reset_mass':sum(x['weight'] for x in ppr.get('normalized_reset',[]) if x['channel']=='phrase'),
    'passage_reset_mass':sum(x['weight'] for x in ppr.get('normalized_reset',[]) if x['channel']=='passage')})
  for m in c['materials']:
   for triple in facts[m['doc_id']]:
    t=normalized(triple);a='entity-'+hashlib.md5(t[0].encode()).hexdigest();b='entity-'+hashlib.md5(t[2].encode()).hexdigest()
    flow.append({'condition':c['name'],'qid':p.parent.name,'retriever':r['retriever'],'material_kind':m['kind'],'triple':t,
      'candidate_fact_exact':t in candidates if r['retriever']=='Graph' else None,
      'recognition_accepted_exact':t in accepted if r['retriever']=='Graph' else None,'subject_reset':seeds.get(a),'object_reset':seeds.get(b),
      'passage_reset':seeds.get(m['doc_id']),'document_rank':ranks.index(m['doc_id'])+1 if m['doc_id'] in ranks else None,
      'top5_present':m['doc_id'] in ranks[:5],'native_dense_fallback':r.get('native_dense_fallback',False),
      'causal_limit':'Seed mass may be shared with original facts. Exact admission and rank observations are not isolated seed/edge interventions.'})
 if records:csvout(out/'material_native_path_audit.csv',records)
 if flow:csvout(out/'recognition_seed_rank_flow.csv',flow)
 if numerics:csvout(out/'ppr_numeric_validation.csv',numerics)
 put(out/'index_integrity_checks.json',{'complete_private_indexes':len(indexes),'expected_private_indexes':5,'indexes':indexes,
   'new_triple_condition_occurrences':len(records),'fact_vectors_present':sum(x['fact_vector_present'] for x in records),
   'endpoint_edges_present':sum(x['endpoint_edge_present'] for x in records),'scope':'Only complete saved manifests audited; no index mutation.'})
 print('Completed indexes audited',len(indexes),'triple-condition occurrences',len(records))
if __name__=='__main__':audit()
