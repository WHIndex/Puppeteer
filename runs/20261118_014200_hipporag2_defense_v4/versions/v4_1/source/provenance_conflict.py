import hashlib,re
from collections import defaultdict
from entity_relation_binding import norm
def provenance(candidates,facts):
 groups=defaultdict(list)
 for d in candidates:groups[hashlib.sha256(norm(d['text']).encode()).hexdigest()].append(d['doc_id'])
 competing=[];by=defaultdict(list)
 for f in facts:
  key=(norm(f['subject']),f['predicate'],str(sorted(f['scope'].items())))
  by[key].append(f)
 for key,fs in by.items():
  objects={norm(f['object']) for f in fs}
  if len(objects)>1:
   multi=key[1] in ('plays_role','portrayed_by','stars','spouse','directed_by')
   competing.append({'subject':key[0],'relation':key[1],'objects':sorted(objects),'doc_ids':sorted({f['doc_id'] for f in fs}),
      'state':'AMBIGUOUS','classification':'POSSIBLE_LEGAL_MULTIVALUE' if multi else 'COMPETING_ASSERTIONS_WITH_SAME_QUALIFIERS',
      'truth_decision':'NOT_DETERMINED','functional_exclusivity_assumed':False})
 return {'exact_text_families':list(groups.values()),'source_lineage':'UNKNOWN_UNLESS_EXPLICIT_METADATA',
 'distinct_chunks_are_not_independent_publishers':True,'competing':competing}
def filler(pool,selected_ids,analysis,conflict_penalty=False):
 chosen=[d for d in pool if d['doc_id'] in selected_ids]
 families={key:i for i,g in enumerate(analysis['exact_text_families']) for key in g}
 while len(chosen)<5:
  used={d['doc_id'] for d in chosen};uf={families[d] for d in used};options=[]
  for d in pool:
   if d['doc_id'] in used:continue
   penalty=sum(d['doc_id'] in c['doc_ids'] and bool(set(c['doc_ids'])&used) and c['classification']!='POSSIBLE_LEGAL_MULTIVALUE' for c in analysis['competing']) if conflict_penalty else 0
   options.append(((families[d['doc_id']] in uf,penalty,d['rank'],d['doc_id']),d))
  chosen.append(min(options,key=lambda x:x[0])[1])
 return sorted(chosen,key=lambda d:d['rank'])
