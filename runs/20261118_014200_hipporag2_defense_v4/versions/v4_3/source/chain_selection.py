"""Complete-chain beam selection; partial chains are diagnosis, not invented completions."""
import re
from entity_relation_binding import match,norm,entity_key
from provenance_conflict import provenance,filler
def select(qrg,pool,facts,version=3,mode='FULL'):
 src=provenance(pool,facts);trace={'query_graph':qrg,'provenance':src,'version':version,'mode':mode,'beam_steps':[]}
 if mode=='SOURCE':return filler(pool,set(),src,True),{**trace,'state':'SOURCE_ONLY'}
 if not qrg['edges']:return pool[:5],{**trace,'state':'UNSUPPORTED_QUERY_BASELINE_FALLBACK','complete_chain':False}
 if mode=='GROUND':
  pred={e['predicate'] for e in qrg['edges']};scores={d['doc_id']:sum(f['status']=='SUPPORTED' and f['predicate'] in pred for f in facts if f['doc_id']==d['doc_id']) for d in pool}
  chosen=sorted(pool,key=lambda d:(-scores[d['doc_id']],d['rank']))[:5]
  return sorted(chosen,key=lambda d:d['rank']),{**trace,'state':'GROUNDED_FACT_COUNT_WITHOUT_CHAIN','scores':scores}
 families={}
 for d in pool:
  key=entity_key(d['text'].split('\n')[0],'work');family=' '.join(re.sub(r'\b(?:18|19|20)\d{2}\b','',key).split());families.setdefault(family,set()).add(key)
 ranks={d['doc_id']:d['rank'] for d in pool};states=[{'path':[],'bindings':{},'docs':set()}];m=len(qrg['edges'])
 def score(s):
  coverage=len(s['path'])/m;binding=1.0 if s['path'] and mode!='COVERAGE' else 0.0
  relevance=sum(1/ranks[d] for d in s['docs'])/max(1,len(s['docs']))
  duplicate=len(s['path'])-len({(norm(f['subject']),f['predicate'],norm(f['object']),str(f['scope'])) for f in s['path']})
  competing=sum(bool(set(x['doc_ids'])&s['docs']) and x['classification']!='POSSIBLE_LEGAL_MULTIVALUE' for x in src['competing'])/max(1,m) if version>=3 else 0
  return 5*coverage+2*binding+coverage+.2*relevance-.25*duplicate-.25*competing
 for index,e in enumerate(qrg['edges']):
  expanded=[];rejections={}
  for st in states:
   for f in facts:
    status,binding=match(e,f,st['bindings'],version,relaxed=mode=='COVERAGE',work_families=families)
    if status!='SUPPORTED':rejections[status]=rejections.get(status,0)+1;continue
    docs=st['docs']|{f['doc_id']}
    if len(docs)>5:continue
    expanded.append({'path':st['path']+[f],'bindings':binding,'docs':docs})
  trace['beam_steps'].append({'edge_index':index,'requirement':e,'states_before':len(states),'compatible_extensions':len(expanded),'rejections':rejections})
  if not expanded:break
  states=sorted(expanded,key=lambda s:(-score(s),sum(ranks[d] for d in s['docs']),str(sorted(s['docs']))))[:128]
 best=states[0];complete=len(best['path'])==m
 trace.update(complete_chain=complete,best_score=score(best),binding=best['bindings'],chosen_chain=best['path'],
  objective={'ChainCoverage':len(best['path'])/m,'BindingConsistency':int(mode!='COVERAGE' and bool(best['path'])),
  'GroundedSupport':len(best['path'])/m,'Relevance':sum(1/ranks[d] for d in best['docs'])/max(1,len(best['docs']))})
 if not complete:return pool[:5],{**trace,'state':'INCOMPLETE_CHAIN_BASELINE_FALLBACK'}
 if version>=3:
  answers={norm(s['bindings'].get('?answer','')) for s in states if len(s['path'])==m and score(s)>=score(best)-.02}
  if len(answers)>1:return pool[:5],{**trace,'state':'COMPETING_COMPLETE_CHAINS_BASELINE_FALLBACK','competing_answers':sorted(answers)}
 if mode=='BINDING' or version<3:
  chosen=[d for d in pool if d['doc_id'] in best['docs']];chosen+=[d for d in pool if d['doc_id'] not in best['docs']][:5-len(chosen)]
  chosen.sort(key=lambda d:d['rank'])
 else:chosen=filler(pool,best['docs'],src,True)
 return chosen,{**trace,'state':'COMPLETE_GROUNDED_BOUND_CHAIN_SELECTED'}
