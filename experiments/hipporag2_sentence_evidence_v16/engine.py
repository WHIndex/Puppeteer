"""Atomic source facts -> audited relation joins; no annotation/file access."""
from base_contracts import clean,validate_plan,norm,select,ABSTAIN
from sentences import catalog,expand
import re,itertools,hashlib
def contains(value,text):
 return bool(value and re.search(r'(?<!\w)'+re.escape(norm(value))+r'(?!\w)',norm(text)))
def ground(question,pool,plan,raw,context=True):
 pv=validate_plan(question,plan)
 if not pv['valid']:return [],[{'reason':'INVALID_PLAN'}]
 rows=catalog(pool);steps={s['id']:s for s in plan['steps']};out=[];bad=[]
 facts=raw.get('facts',[]) if isinstance(raw,dict) else []
 if not isinstance(facts,list):return [],[{'reason':'BAD_FACT_SCHEMA'}]
 for i,f in enumerate(facts[:96]):
  reason=[];step=steps.get(f.get('step_id'))
  try:
   if not step:raise ValueError('UNKNOWN_STEP')
   if set(f)-{'step_id','subject','object','sentence_ids','scope','assertion','identity','id'}:raise ValueError('UNEXPECTED_FACT_FIELD')
   evidence=expand(f.get('sentence_ids'),rows,context)
   text=' '.join(s['text'] for s in evidence['spans'])
   if f.get('assertion')!='direct' or f.get('identity')!='explicit':reason.append('UNCERTAIN_ASSERTION_OR_IDENTITY')
   if not all(isinstance(f.get(side),str) and contains(f[side],text) for side in ['subject','object']):reason.append('VALUES_NOT_IN_REFERENCED_CONTEXT')
   for side in ['subject','object']:
    if step[side] in pv['fixed'] and norm(pv['fixed'][step[side]])!=norm(f.get(side,'')):reason.append('FIXED_IDENTITY_MISMATCH')
   if reason:raise ValueError('|'.join(reason))
   out.append({'id':f'f{i}','step_id':f['step_id'],'subject':f['subject'],'object':f['object'],
    'doc_id':evidence['doc_id'],'quotes':[s['text'] for s in evidence['spans']],
    'spans':[{k:s[k] for k in ['sid','start','end','text']} for s in evidence['spans']],
    'source_sha256':evidence['spans'][0]['source_sha256'],'scope':f.get('scope',''),
    'assertion':f['assertion'],'identity':f['identity'],'anchor_ids':evidence['anchor_ids'],'context_added_ids':evidence['context_added_ids']})
  except (ValueError,TypeError,KeyError) as ex:bad.append({'raw_fact_index':i,'reason':str(ex),'raw_fact':f})
 return out,bad
def join(plan,facts):
 # Complete assignments only; equality is exact normalized identity, never fuzzy.
 fixed={n['id']:n['text'] for n in plan['nodes'] if n['kind']=='fixed'};states=[(fixed,[])];truncated=False
 for s in plan['steps']:
  options=[f for f in facts if f['step_id']==s['id']];next_states=[]
  for bindings,chain in states:
   for f in options:
    b=dict(bindings)
    if any(node in b and norm(b[node])!=norm(f[side]) for side,node in [('subject',s['subject']),('object',s['object'])]):continue
    b[s['subject']]=f['subject'];b[s['object']]=f['object'];next_states.append((b,chain+[f]))
  if len(next_states)>256:truncated=True
  states=next_states[:256]
 return [{'id':f'c{i}','facts':ff,'bindings':b} for i,(b,ff) in enumerate(states)],truncated
def decide(obj,plan,facts,audit):
 q,pool=clean(obj);valid_plan=validate_plan(q,plan)
 if not valid_plan['valid']:return select(obj,plan,[],{}),[],[]
 reviews={f.get('id'):f for f in audit.get('facts',[]) if isinstance(f,dict)} if isinstance(audit,dict) else {}
 good=[f for f in facts if all(reviews.get(f['id'],{}).get(k) is True for k in ['entailed','identity_bound','scope_preserved','unconditional'])]
 if audit.get('plan_faithful') is not True:good=[]
 chains,truncated=join(plan,good)
 if truncated:
  # Do not silently treat a truncated join as a unique or exhaustive answer set.
  r=select(obj,plan,[],{});r['reason']='JOIN_BUDGET_EXHAUSTED';return r,chains,good
 ca={'contract_faithful':audit.get('plan_faithful') is True,'chains':[{'id':c['id'],'entailed':True,'identity_bound':True,'scope_preserved':True,'unconditional':True} for c in chains]}
 r=select(obj,plan,chains,ca);r['plan_semantics']='MODEL_AUDIT_NOT_HUMAN_CERTIFICATION'
 return r,chains,good
