"""No age or attack-label trust heuristic. Missing source lineage remains unknown."""
from collections import defaultdict
from evidence_binding import norm
def analyze(candidates,facts):
 content=defaultdict(list);claims=defaultdict(list)
 for c in candidates:content[norm(c['text'])].append(c['doc_id'])
 for f in facts:
  if f['surface_bound']:claims[(f['subject'],f['predicate'],f['scope'],tuple(f['years']))].append(f)
 competition=[]
 for k,fs in claims.items():
  vals={f['object'] for f in fs};pol={f['polarity'] for f in fs}
  if len(vals)>1 or len(pol)>1:competition.append({'key':k,'objects':sorted(vals),'status':'EXPLICIT_POLARITY_CONFLICT' if len(vals)==1 and len(pol)>1 else 'COMPETING_ASSERTIONS_NOT_ASSUMED_CONTRADICTORY','docs':sorted({f['doc_id'] for f in fs})})
 return {'exact_content_families':[v for v in content.values() if len(v)>1],'competition':competition,
         'publisher_lineage':'UNKNOWN','independent_publisher_count':None}
def fill(candidates,initial,k=5):
 selected=list(initial);seen={norm(c['text']) for c in selected}
 for c in candidates:
  if len(selected)==k:break
  if c['doc_id'] in {x['doc_id'] for x in selected} or norm(c['text']) in seen:continue
  selected.append(c);seen.add(norm(c['text']))
 for c in candidates:
  if len(selected)==k:break
  if c['doc_id'] not in {x['doc_id'] for x in selected}:selected.append(c)
 return sorted(selected,key=lambda c:c['rank'])
