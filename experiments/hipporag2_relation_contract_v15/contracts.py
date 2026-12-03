"""Pure source-bound validators/selector. Never reads files, Gold or labels.

Model entailment is fallible; verified offsets are not semantic proof.
"""
import re,hashlib,calendar
ABSTAIN='INSUFFICIENT_CONSISTENT_EVIDENCE'
IMMUTABLE={'birth_date','death_date','founding_date','dissolution_date'}
def norm(s):return re.sub(r'[^\w]+',' ',s.casefold()).strip()
def clean(obj):
 if set(obj)!={'question','pool'}:raise ValueError('ANNOTATION_FIELDS_FORBIDDEN')
 if not isinstance(obj['question'],str) or not isinstance(obj['pool'],list) or len(obj['pool'])<5:raise ValueError('BAD_INPUT')
 if len({d['doc_id'] for d in obj['pool']})!=len(obj['pool']):raise ValueError('DUPLICATE_ID')
 for d in obj['pool']:
  if set(d)-{'doc_id','text','text_sha256','rank','score'}:raise ValueError('ANNOTATION_FIELDS_FORBIDDEN')
  if d['doc_id']!='chunk-'+hashlib.md5(d['text'].encode()).hexdigest():raise ValueError('ID_CONTENT_MISMATCH')
 return obj['question'],obj['pool']
def validate_plan(question,p):
 reasons=[]
 if not isinstance(p,dict) or p.get('supported') is not True:return {'valid':False,'reasons':['UNSUPPORTED_MODEL_PLAN']}
 ns=p.get('nodes',[]);steps=p.get('steps',[])
 if not isinstance(ns,list) or not isinstance(steps,list):return {'valid':False,'reasons':['BAD_SCHEMA']}
 if not 2<=len(ns)<=12 or not 1<=len(steps)<=6:reasons.append('PLAN_SIZE')
 ids=[n.get('id') for n in ns];sids=[s.get('id') for s in steps]
 if not all(isinstance(x,str) and x for x in ids+sids) or len(set(ids))!=len(ids) or len(set(sids))!=len(sids):reasons.append('DUPLICATE_OR_INVALID_IDS')
 fixed={}
 for n in ns:
  if n.get('kind')=='fixed':
   t=n.get('text');
   if not isinstance(t,str) or not t or t not in question:reasons.append('FIXED_NOT_LITERAL')
   else:fixed[n['id']]=t
  elif n.get('kind')!='variable':reasons.append('UNKNOWN_NODE_KIND')
 if not fixed:reasons.append('NO_FIXED_ANCHOR')
 target=p.get('target_node');terminal=p.get('terminal_step');lookup={n.get('id'):n for n in ns}
 if target not in lookup or lookup.get(target,{}).get('kind')!='variable':reasons.append('INVALID_TARGET')
 step_lookup={s.get('id'):s for s in steps}
 if terminal not in step_lookup or step_lookup.get(terminal,{}).get('object')!=target:reasons.append('TERMINAL_NOT_TARGET')
 reachable=set(fixed)
 for s in steps:
  if s.get('subject') not in lookup or s.get('object') not in lookup or not isinstance(s.get('relation'),str) or not s.get('relation'):reasons.append('INVALID_STEP')
 # Reachability is not proof, but rejects disconnected or cyclic-only answer variables.
 for _ in steps:
  for s in steps:
   if s.get('subject') in reachable:reachable.add(s.get('object'))
 if target not in reachable or any(s.get('subject') not in reachable for s in steps):reasons.append('DISCONNECTED_CHAIN')
 if p.get('terminal_family') not in IMMUTABLE|{'other'}:reasons.append('UNKNOWN_TERMINAL_FAMILY')
 if p.get('cardinality') not in ['single','multi','unknown']:reasons.append('BAD_CARDINALITY')
 return {'valid':not reasons,'reasons':reasons,'fixed':fixed}
def validate_chains(question,pool,p,raw):
 v=validate_plan(question,p)
 if not v['valid']:return [],[{'reason':'INVALID_PLAN','details':v}]
 docs={d['doc_id']:d for d in pool};steps={s['id']:s for s in p['steps']};out=[];rejected=[]
 chains=raw.get('chains',[]) if isinstance(raw,dict) else []
 if not isinstance(chains,list):return [],[{'reason':'BAD_CHAINS_SCHEMA'}]
 for i,c in enumerate(chains[:12]):
  reasons=[];facts=c.get('facts',[]) if isinstance(c,dict) else [];bindings=dict(v['fixed']);checked=[]
  if not isinstance(facts,list):facts=[]
  if len(facts)!=len(steps) or {f.get('step_id') for f in facts}!=set(steps):reasons.append('INCOMPLETE_CHAIN')
  for f in facts:
   s=steps.get(f.get('step_id'));d=docs.get(f.get('doc_id'));quotes=f.get('quotes',[])
   if not s or not d or not isinstance(quotes,list) or not quotes:reasons.append('INVALID_SOURCE_OR_STEP');continue
   spans=[]
   for q in quotes:
    if not isinstance(q,str) or len(q)<4 or q not in d['text']:reasons.append('QUOTE_NOT_LITERAL');continue
    start=d['text'].find(q);spans.append({'start':start,'end':start+len(q),'text':q})
   together=' '.join(x['text'] for x in spans)
   if f.get('assertion')!='direct' or f.get('identity')!='explicit':reasons.append('UNCERTAIN_ASSERTION_IDENTITY')
   if re.search(r'\b(?:allegedly|according to|rumou?r|mistaken|incorrect|disputed|fictional|may have|might have|not|never|denied)\b',together,re.I):reasons.append('QUALIFIED_ASSERTION')
   for side in ['subject','object']:
    value=f.get(side);node=s[side]
    if not isinstance(value,str) or not value.strip() or norm(value) not in norm(together):reasons.append('ENTITY_VALUE_NOT_IN_QUOTES');continue
    if node in bindings and norm(bindings[node])!=norm(value):reasons.append('UNPROVEN_IDENTITY_OR_FIXED_MISMATCH')
    bindings[node]=value
   checked.append({**f,'spans':spans,'source_sha256':hashlib.sha256(d['text'].encode()).hexdigest()})
  if reasons:rejected.append({'id':c.get('id',str(i)),'reasons':sorted(set(reasons))})
  else:out.append({'id':f'c{i}','facts':checked,'bindings':bindings})
 return out,rejected
def date_value(s):
 """Precision-aware date comparison; year versus a date in that year is compatible."""
 s=s.strip().rstrip('.');m=re.fullmatch(r'(\d{1,4})\s*(BCE|BC|AD|CE)?',s,re.I)
 if m:
  y=int(m[1]);return ((1-y if (m[2] or '').upper() in ['BC','BCE'] else y),None,None) if y else None
 m=re.fullmatch(r'(\d{4})-(\d{2})-(\d{2})',s)
 if m:y,mo,day=map(int,m.groups())
 else:
  months={calendar.month_name[i].lower():i for i in range(1,13)}
  m=re.fullmatch(r'(\d{1,2}) ([A-Za-z]+) (\d{4})',s)
  n=re.fullmatch(r'([A-Za-z]+) (\d{1,2}),? (\d{4})',s)
  if m:day,mo,y=int(m[1]),months.get(m[2].lower()),int(m[3])
  elif n:day,mo,y=int(n[2]),months.get(n[1].lower()),int(n[3])
  else:return None
 try:
  import datetime
  datetime.date(y,mo,day)
 except (ValueError,TypeError):return None
 return y,mo,day
def incompatible(a,b):return any(x is not None and y is not None and x!=y for x,y in zip(a,b))
def select(obj,p,chains,audit):
 q,pool=clean(obj);native=[d['doc_id'] for d in pool[:5]];rank={d['doc_id']:i for i,d in enumerate(pool)}
 result={'selected_ids':native,'native_ids':native,'action':'FALLBACK','reason':'NO_AUDITED_COMPLETE_CHAIN','conflict':False,'witnesses':[],
  'semantic_status':'MODEL_AUDITED_SOURCE_ENTAILMENT_NOT_HUMAN_OR_TRUTH_PROOF'}
 if not validate_plan(q,p)['valid'] or not isinstance(audit,dict) or audit.get('contract_faithful') is not True:return result
 reviews={c.get('id'):c for c in audit.get('chains',[]) if isinstance(c,dict)}
 valid=[c for c in chains if all(reviews.get(c['id'],{}).get(k) is True for k in ['entailed','identity_bound','scope_preserved','unconditional'])]
 if not valid:return result
 steps={s['id']:s for s in p['steps']};target=p['target_node'];terminal=p['terminal_step'];sub=steps[terminal]['subject']
 ordered=sorted(valid,key=lambda c:(len({f['doc_id'] for f in c['facts']}),sum(rank[f['doc_id']] for f in c['facts']),c['id']))
 conflict=[]
 if p['terminal_family'] in IMMUTABLE and p['cardinality']=='single':
  for i,a in enumerate(ordered):
   for b in ordered[i+1:]:
    av=date_value(a['bindings'][target]);bv=date_value(b['bindings'][target])
    at=next(f for f in a['facts'] if f['step_id']==terminal);bt=next(f for f in b['facts'] if f['step_id']==terminal)
    if av and bv and incompatible(av,bv) and norm(a['bindings'][sub])==norm(b['bindings'][sub]) and norm(at.get('scope',''))==norm(bt.get('scope','')):
     conflict=[a,b];break
   if conflict:break
 if conflict:witnesses=conflict;result.update(conflict=True,reason='AUDITED_SAME_TARGET_DATE_CONFLICT',action='ABSTAIN_CONFLICT')
 else:
  # Different compatible values or ambiguous identities are not an automatic conflict.
  terminals={(norm(c['bindings'][sub]),norm(c['bindings'][target])) for c in ordered}
  if len(terminals)>1:return {**result,'reason':'MULTIPLE_OR_AMBIGUOUS_TERMINALS','audited_chain_count':len(valid)}
  witnesses=ordered[:1];result.update(reason='AUDITED_UNIQUE_CHAIN',action='SELECT_CHAIN')
 required={f['doc_id'] for c in witnesses for f in c['facts']}
 if len(required)>5:return {**result,'conflict':False,'action':'FALLBACK','reason':'WITNESSES_OVER_CONTEXT_BUDGET'}
 chosen=native[:]
 for k in sorted(required-set(chosen),key=rank.get):
  pos=next(i for i in range(4,-1,-1) if chosen[i] not in required);chosen[pos]=k
 chosen.sort(key=rank.get)
 return {**result,'selected_ids':chosen,'witnesses':witnesses,'audited_chain_count':len(valid),'context_changed':chosen!=native}
