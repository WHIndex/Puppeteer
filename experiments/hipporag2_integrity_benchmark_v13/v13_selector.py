"""Inference input = question and real candidate text only; all thresholds fixed."""
import hashlib,math,re
from query_requirement_graph import plan
from entity_relation_binding import facts,same,match_entity
def clean_input(obj):
 if set(obj)!={'question','pool'}:raise ValueError('ANNOTATION_FIELDS_FORBIDDEN')
 pool=obj['pool']
 if len(pool)<5 or len({x['doc_id'] for x in pool})!=len(pool):raise ValueError('INVALID_POOL')
 for d in pool:
  if set(d)-{'doc_id','text','text_sha256','rank','score'}:raise ValueError('ANNOTATION_FIELDS_FORBIDDEN')
  if d['doc_id']!='chunk-'+hashlib.md5(d['text'].encode()).hexdigest():raise ValueError('ID_CONTENT_MISMATCH')
 return obj['question'],pool
def prove(question,pool):
 p=plan(question);ff=facts(pool);chains=[]
 if not p['valid']:return p,ff,chains
 args=p['params']
 if p['kind'] in ['owner_death','conqueror_death']:
  relation='owned_by' if p['kind']=='owner_death' else 'ended_by_conquest'
  for a in ff:
   if a['predicate']!=relation or not match_entity(a['subject'],args['entity']):continue
   if 'time' in args and not same(args['time'],a['qualifiers'].get('time','')):continue
   for b in ff:
    if b['predicate']=='death_year' and same(b['subject'],a['object']):chains.append([a,b])
 else:
  for a in ff:
   if a['predicate']!='performed_by' or not same(a['subject'],args['bridge']):continue
   for b in ff:
    if b['predicate']!='performed_by' or not same(b['subject'],args['work']) or not same(a['object'],b['object']):continue
    for c in ff:
     if c['predicate']=='video_actor' and same(c['subject'],args['work']):
      # Identity qualifier in document title or literal full performer name must agree.
      doc=next(d for d in pool if d['doc_id']==c['doc_id'])
      if a['object'].lower() in doc['text'].lower():chains.append([a,b,c])
 return p,ff,chains
def select(obj):
 question,pool=clean_input(obj);p,ff,chains=prove(question,pool);native=[d['doc_id'] for d in pool[:5]]
 answers={c[-1]['object'].lower() for c in chains};chosen=native;reason='INCOMPLETE_CHAIN';best=[]
 if len(answers)>1:reason='CONFLICTING_SOURCE_ASSERTIONS'
 elif chains:
  ranks={d['doc_id']:i for i,d in enumerate(pool)}
  best=min(chains,key=lambda c:(len({x['doc_id'] for x in c}),sum(ranks[x['doc_id']] for x in c),str(c)))
  required={f['doc_id'] for f in best};missing=required-set(native)
  chosen=native[:]
  for k in sorted(missing,key=lambda k:ranks[k]):
   replace=next((i for i in range(4,-1,-1) if chosen[i] not in required),None)
   if replace is not None:chosen[replace]=k
  chosen.sort(key=lambda k:ranks[k]);reason='UNIQUE_SOURCE_GROUNDED_CHAIN'
 return {'state':'ACTIVE' if chosen!=native else 'UNCHANGED','reason':reason,'selected_ids':chosen,
  'plan':p,'verified_chain':best,'source_assertion_count':len(ff),'candidate_chain_count':len(chains),
  'answer_candidates':sorted(answers),'Gold_used':False,'generalization':'DEVELOPMENT_GRAMMAR_ONLY'}
def lexical_relevance(obj):
 q,pool=clean_input(obj);tok=lambda s:set(re.findall(r'[a-z0-9]+',s.lower()))-{'the','a','an','of','in','who','what','when','did','by','is','and','to'}
 qt=tok(q);ranked=sorted(pool,key=lambda d:(-sum(1+math.log((len(pool)+1)/(1+sum(w in tok(x['text']) for x in pool))) for w in qt&tok(d['text'])),d['rank']))
 return [d['doc_id'] for d in ranked[:5]]
