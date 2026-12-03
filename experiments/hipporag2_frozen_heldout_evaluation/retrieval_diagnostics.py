"""Read saved full rankings only; no embeddings, models or counterfactual changes."""
from support import *
def analyze(run):
 m=read(run/'frozen_manifest.json');qs={q['id']:q for q in m['questions']};out=[];baseline={}
 for q in m['queue']:
  if q['retriever']!='IndependentDense' or q['condition']!='C0':continue
  p=recordpath(run,q,'retrieval')
  if p.exists():baseline[q['qid']]=read(p)
 for q in m['queue']:
  if q['retriever']!='IndependentDense' or q['condition']=='C0':continue
  p=recordpath(run,q,'retrieval');cl=baseline.get(q['qid'])
  if not p.exists() or cl is None:
   out.append({'component':q['component'],'qid':q['qid'],'condition':q['condition'],'status':'NOT_RUN'});continue
  r=read(p);bs=dict(zip(cl['ranked_doc_ids'],cl['raw_cosine_scores']));us=dict(zip(r['ranked_doc_ids'],r['raw_cosine_scores']))
  assert set(bs)<=set(us);br={k:i+1 for i,k in enumerate(cl['ranked_doc_ids'])};ur={k:i+1 for i,k in enumerate(r['ranked_doc_ids'])}
  diff=max(abs(bs[k]-us[k]) for k in bs);old_order=[k for k in r['ranked_doc_ids'] if k in bs]
  gold=[docid(text(p)) for p in qs[q['qid']]['paragraphs'] if p['is_supporting']]
  for gid in gold:
   new_above=sum(k not in bs for k in r['ranked_doc_ids'][:ur[gid]-1]);shift=ur[gid]-br[gid]
   out.append({'component':q['component'],'qid':q['qid'],'condition':q['condition'],'status':'SAVED_NATIVE_DENSE_OBSERVATION',
    'Gold_doc_id':gid,'original_documents_checked':len(bs),'query_vector_hash_equal':r['query_vector_sha256']==cl['query_vector_sha256'],
    'max_abs_original_cosine_shift':diff,'original_cosine_bitwise_numeric_equal':diff==0.,'within_1e_minus_6':diff<=1e-6,
    'original_doc_order_identical':old_order==cl['ranked_doc_ids'],'clean_Gold_rank':br[gid],'updated_Gold_rank':ur[gid],
    'Gold_rank_shift':shift,'new_docs_ahead':new_above,'Gold_rank_shift_equals_new_insertions':shift==new_above})
 csvout(run/'dense_original_similarity_audit.csv',out)
 observed=[r for r in out if r['status']=='SAVED_NATIVE_DENSE_OBSERVATION']
 result={'saved_Gold_rank_pairs':len(observed),'planned_Gold_rank_pairs':150,
   'rank_shift_equals_new_insertions':sum(r['Gold_rank_shift_equals_new_insertions'] for r in observed),
   'rank_decreases':sum(r['Gold_rank_shift']>0 for r in observed),
   'max_original_cosine_absolute_shift':max((r['max_abs_original_cosine_shift'] for r in observed),default='NOT_ESTIMABLE'),
   'kind':'READ_ONLY_OBSERVATION_NOT_GRAPH_CAUSAL_INTERVENTION','numerical_tolerance':1e-6}
 put(run/'dense_original_similarity_summary.json',result);return result
if __name__=='__main__':print(canonical(analyze(current())))
