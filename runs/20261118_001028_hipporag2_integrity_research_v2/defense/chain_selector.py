"""Frozen beam search over source-bound relation paths; exactly five final passages."""
from relation_requirement_parser import parse
from evidence_binding import construct,norm
from source_conflict_analysis import analyze,fill
MODES=('BASE','RELATION','BINDING','SOURCE','FULL')
def choose(question,candidates,mode='FULL'):
 assert mode in MODES and len(candidates)>=5
 req=parse(question);facts=[f for c in candidates for f in construct(c)];source=analyze(candidates,facts)
 details={'requirements':req,'facts':facts,'source_analysis':source,'mode':mode,'reader':'NOT_RUN'}
 if mode in ('BASE','SOURCE') or not req['requirements']:
  selected=candidates[:5] if mode!='SOURCE' else fill(candidates,[])
  details['chain_status']='NO_CHAIN_SEARCH' if mode in ('BASE','SOURCE') else 'UNSUPPORTED_QUERY_BASELINE_FALLBACK'
  return selected,details
 rank={c['doc_id']:c['rank'] for c in candidates};states=[([],{},set())]
 for r in req['requirements']:
  new=[]
  for path,bindings,docs in states:
   for f in facts:
    if f['predicate']!=r['predicate'] or f['polarity']!='positive':continue
    if mode in ('BINDING','FULL'):
     if not f['surface_bound']:continue
     subject=bindings.get(r['subject']) if r['subject'].startswith('?') else norm(r['subject'])
     if subject is None or f['subject']!=subject:continue
     if r['scope'] and f['scope']!=norm(r['scope']):continue
    nb=dict(bindings);nb[r['object']]=f['object'];nd=docs|{f['doc_id']}
    if len(nd)<=5:new.append((path+[f],nb,nd))
  if not new:break
  states=sorted(new,key=lambda x:(-len(x[0]),sum(rank[d] for d in x[2]),str(sorted(x[2]))))[:64]
 best=states[0];required={x['doc_id'] for x in best[0]};initial=[c for c in candidates if c['doc_id'] in required]
 if mode=='FULL':selected=fill(candidates,initial)
 else:selected=sorted(initial+[c for c in candidates if c['doc_id'] not in required][:5-len(initial)],key=lambda c:c['rank'])
 details['selected_chain']=best[0];details['chain_status']='COMPLETE_PARSED_CHAIN' if len(best[0])==len(req['requirements']) else 'PARTIAL_PARSED_CHAIN'
 return selected,details
