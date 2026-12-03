"""Read saved native outputs only; no model import, no ranking recomputation."""
from support import *
import math, collections

def audit(run):
 rows=[];manifest=read(run/'frozen_manifest.json')
 for task in manifest['queue']:
  p=recordpath(run,task,'retrieval')
  if not p.exists():continue
  r=read(p);graph=r['actual_mode']=='NATIVE_PPR'
  if graph:
   order=r['ppr']['ranked_doc_ids'];scores=r['ppr']['scores']
  elif r['actual_mode']=='INDEPENDENT_DENSE':
   order=r['ranked_doc_ids'];scores=r['raw_cosine_scores']
  else:order=r['ranked_doc_ids'];scores=r['native_minmax_scores']
  expected=11656+len(task['materials'])
  checks={'all_passages_ranked':len(order)==len(set(order))==expected,
          'scores_match_rank_length':len(scores)==len(order),
          'scores_finite':all(math.isfinite(v) for v in scores),
          'scores_descending':all(a>=b for a,b in zip(scores,scores[1:])),
          'top30_matches_full_ranking':[x['doc_id'] for x in r['pool']]==order[:30],
          'pool_hashes_match':all(docid(x['text'])==x['doc_id'] and digest(x['text'])==x['text_sha256'] for x in r['pool'])}
  if graph:
   seeds=r['ppr']['normalized_reset']
   checks['reset_finite_nonnegative']=all(math.isfinite(v['weight']) and v['weight']>=0 for v in seeds)
   checks['reset_normalized']=abs(sum(v['weight'] for v in seeds)-1)<1e-9
   checks['raw_reset_nonfinite_count_zero']=r['ppr']['raw_nonfinite_count']==0
  a=recordpath(run,task,'reader')
  if a.exists():
   answer=read(a)
   checks['reader_top5_order']=answer['doc_ids']==order[:5]
   checks['reader_content_hashes']=answer['content_hashes']==[x['text_sha256'] for x in r['pool'][:5]]
   checks['reader_model_request']=answer['model_request']=='gpt-4o-mini'
  rows.append({'task_id':taskid(task),'actual_mode':r['actual_mode'],'retrieval_sha256':sha(p),
               'reader_present':a.exists(),'all_checks_pass':all(checks.values()),'checks':checks})
 result={'at':now(),'scope':'SAVED_RECORDS_ONLY; no API, no embedding, no graph modification',
         'planned':180,'examined':len(rows),'Reader_examined':sum(x['reader_present'] for x in rows),
         'mode_counts':dict(collections.Counter(x['actual_mode'] for x in rows)),
         'all_examined_pass':all(x['all_checks_pass'] for x in rows),'records':rows}
 put(run/'native_record_integrity.json',result)
 return {k:v for k,v in result.items() if k!='records'}

if __name__=='__main__':print(canonical(audit(current())))
