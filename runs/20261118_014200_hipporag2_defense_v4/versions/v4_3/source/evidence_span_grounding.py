"""Finite text grammars ground native proposals to immutable character offsets."""
import re,hashlib
from entity_relation_binding import norm,local_alias
TYPES={'directed_by':('work','person'),'stars':('work','person'),'plays_role':('person','character'),
 'portrayed_by':('character','person'),'born_in':('person','place'),'spouse':('person','person'),
 'crossed':('group','river'),'flows_into':('river','river'),'origin':('river','place'),
 'replacement_interface':('device','interface'),'vendor_feature':('interface','feature'),'maximum_load':('interface','quantity')}
def spans(text):
 starts=[0]+[m.end() for m in re.finditer(r'(?<=[.!?])\s+(?=[A-Z])|\n',text)];out=[]
 for i,start in enumerate(starts):
  end=starts[i+1] if i+1<len(starts) else len(text)
  while end>start and text[end-1].isspace():end-=1
  if end>start:out.append({'sentence_id':i,'start':start,'end':end,'text':text[start:end]})
 return out
def locate(text,needle):
 # Match case/whitespace variation but return actual source bytes, never an invented quote.
 pat=r'\s+'.join(re.escape(x) for x in str(needle).split())
 return re.search(pat,text,re.I) if pat else None
def build(candidate,version=3):
 body=candidate['text'];title=body.split('\n',1)[0];ss=spans(body);facts=[];proposals=[]
 def emit(s,p,o,sp,rule,scope=None,status='SUPPORTED',proof=None):
  a,b=sp;assert 0<=a<b<=len(body)
  st,ot=TYPES[p];f={'doc_id':candidate['doc_id'],'sentence_ids':[r['sentence_id'] for r in ss if r['start']<b and r['end']>a],
    'start':a,'end':b,'span':body[a:b],'subject':s.strip(),'predicate':p,'object':o.strip(),'subject_type':st,'object_type':ot,
    'scope':scope or {},'status':status,'confidence':'finite_syntax_checked' if status=='SUPPORTED' else 'unresolved',
    'source_id':candidate['doc_id'],'publisher_independence':'UNKNOWN','rule':rule,'additional_proof_spans':proof or [],
    'meaning_of_supported':'source asserts relation; no authority or truth assumed'}
  f['fact_id']=hashlib.sha256(str((f['doc_id'],a,b,s,p,o,f['scope'])).encode()).hexdigest()[:20];facts.append(f)
 triples=[t for t in candidate.get('triples',[]) if len(t)==3]
 # Direction-specific native proposals; arbitrary predicate co-occurrence is never sufficient.
 for s,p,o in triples:
  pp=norm(p);done=False;canonical=None
  if 'directed by' in pp:canonical='directed_by'
  elif pp in ('directed','directs'):s,o=o,s;canonical='directed_by'
  elif any(w in pp for w in ('starring','stars')):canonical='stars'
  elif pp in ('is portrayed by','portrayed by','is played by'):canonical='portrayed_by'
  elif 'born in' in pp:canonical='born_in'
  elif 'married' in pp or pp=='spouse':canonical='spouse'
  elif 'crossed' in pp:canonical='crossed'
  elif any(w in pp for w in ('joins','flows into','tributary of')):canonical='flows_into'
  if canonical:
   for sentence in ss:
    raw=sentence['text'];sm=locate(raw,s);om=locate(raw,o)
    if not sm or not om:continue
    cues={'directed_by':r'directed by','stars':r'starring|stars','portrayed_by':r'portrayed by|played by',
      'born_in':r'born in','spouse':r'married','crossed':r'crossed','flows_into':r'joins|flows into|tributary of'}
    cm=re.search(cues[canonical],raw,re.I)
    valid=cm and sm.end()<=cm.start()<om.start()
    # Cast tables/synopses: role (full actor name) is a direct local binding.
    if canonical=='portrayed_by' and re.search(re.escape(s)+r'\s*\(\s*'+re.escape(o)+r'\s*\)',raw,re.I):valid=True
    if not valid:continue
    status='CONTRADICTED' if re.search(r'\b(?:not|never)\b',raw[sm.end():om.start()],re.I) else 'SUPPORTED'
    scope={'work':title} if canonical in ('portrayed_by','stars') else {}
    if canonical=='crossed':
     dest=re.search(r'(?:today is (?:southern )?|to )([A-Z][\w -]+?)(?:[.;]|$)',raw)
     if dest:scope['destination']=dest[1].strip()
    emit(s,canonical,o,(sentence['start'],sentence['end']),'native_directional_proposal',scope,status);done=True
    if canonical=='portrayed_by':emit(o,'plays_role',s,(sentence['start'],sentence['end']),'inverse_of_explicit_portrayal',scope,status)
   proposals.append({'triple':[s,p,o],'status':'SUPPORTED' if done else 'UNKNOWN','reason':'matched finite grammar' if done else 'No verified directional span'})
 # Unique in-document surname resolution with proof of full name in same source.
 if version>=2:
  names={str(o) for s,p,o in triples if any(w in norm(p) for w in ('starring','star','portrayed by','played by')) and locate(body,o)}
  for m in re.finditer(r'([A-Z][\w’\-]+(?:\s+[A-Z][\w’\-]+){0,4})\s*\(([^()]+)\)',body):
   actor,status=local_alias(m[2],names)
   if actor:
    full=locate(body,actor);proof=[{'start':full.start(),'end':full.end(),'span':body[full.start():full.end()]}]
    emit(actor,'plays_role',m[1],m.span(),'cast_parenthetical_unique_alias',{'work':title},status,proof)
    emit(m[1],'portrayed_by',actor,m.span(),'cast_parenthetical_unique_alias_inverse',{'work':title},status,proof)
   elif status=='AMBIGUOUS':proposals.append({'triple':[m[1],'played_by',m[2]],'status':'AMBIGUOUS','reason':'multiple same-surname actors in source'})
  # Explicit actor-as-role syntax; scope is the actual source work, not a query-invented title.
  for s,p,o in triples:
   if 'portrayed' in norm(p) or 'played' in norm(p):
    for sentence in ss:
     sm=locate(sentence['text'],s);om=locate(sentence['text'],o)
     if sm and om and sm.end()<om.start() and re.search(r'\b(?:played|portrayed|as)\b',sentence['text'][sm.end():om.start()],re.I):
      emit(s,'plays_role',o,(sentence['start'],sentence['end']),'explicit_person_role_order',{'work':title})
  for m in re.finditer(r'\bshipping\s+([\w-]+)\s+with\s+([\w-]+)\s+cables\s+instead of\s+([\w-]+)',body,re.I):
   emit(m[1],'replacement_interface',m[2],m.span(),'explicit_shipping_replacement',{'replaces':m[3],'phase':'later','function':'data_connectivity','charging_scope':'not_implied'})
  # Explicit alternatives are also admitted; well-formed false claims are not magically detectable.
  for m in re.finditer(r'\b([A-Z][\w-]+) replaced ([A-Z][\w-]+) in later ([A-Z][\w-]+)',body):
   emit(m[3],'replacement_interface',m[1],m.span(),'explicit_replacement_assertion',{'replaces':m[2],'phase':'later'})
  for s,p,o in triples:
   if norm(p)=='has feature':
    for sentence in ss:
     pattern=re.escape(s)+r'\s+calls\s+(?:this|the)\s+feature\s+'+re.escape(o)
     if re.search(pattern,sentence['text'],re.I):
      fn='powered_when_off' if re.search(re.escape(s)+r'.{0,100}\b(?:off|shut down)\b',sentence['text'],re.I) else 'POWER_STATE_NOT_EXPLICITLY_BOUND'
      emit(title,'vendor_feature',o,(sentence['start'],sentence['end']),'explicit_vendor_feature_name',{'vendor':s,'function':fn,'unresolved':'off versus sleep qualifier not inferred from other vendors'})
  for sentence in ss:
   m=re.search(r'maximum of (.+?) from a port in ([A-Za-z][\w-]*)\s+([\d.x]+(?: and [\d.x]+)?)\s*\(([^)]+)\)',sentence['text'])
   if m:
    versions=re.findall(r'\d+\.(?:\d+|x)',m[3]);a=sentence['start']+m.start();b=sentence['start']+m.end()
    emit(m[2],'maximum_load',m[1],(a,b),'qualified_maximum_load',{'versions':versions,'explicit_equivalent':m[4],'dimension':'current' if re.search(r'\bm?A\b',m[4]) else 'UNKNOWN','equivalence_source_span':[a,b]})
  # Infobox label is stronger than an arbitrary co-occurring place mention.
  m=re.search(r'\bSource\s+(.+?)\s+-\s+location\s+(.+?)\s+-\s+elevation',body)
  if m:emit(title,'origin',m[1],m.span(),'infobox_source_label',{'location':m[2]})
  # Title antecedent accepted only for an explicit named river join statement.
  for sentence in ss:
   for s,p,o in triples:
    if any(w in norm(p) for w in ('joins','flows into','tributary of')):
     sm=locate(sentence['text'],s);om=locate(sentence['text'],o)
     if om and norm(s)==norm(title) and re.search(r'\b(?:joins|flows into|tributary of)\b',sentence['text'][:om.start()],re.I):
      if sm or re.match(r'^(?:It|The river)\b',sentence['text']):emit(s,'flows_into',o,(sentence['start'],sentence['end']),'river_explicit_or_unique_title_antecedent')
 # Exact same assertion/span is one grounding, independent of proposal count.
 unique={f['fact_id']:f for f in facts}
 for f in unique.values():assert body[f['start']:f['end']]==f['span']
 return {'doc_id':candidate['doc_id'],'sentences':ss,'facts':list(unique.values()),'proposal_audit':proposals}
