"""Native candidate triples and explicit text bindings, without trusted-document labels."""
import re
def norm(x):return ' '.join(re.sub(r'[^\w]+',' ',x.lower()).split())
def relation(p):
 p=norm(p)
 for cues,label in [(['directed','director'],'directed_by'),(['written','author'],'written_by'),(['born','birth'],'born_in'),(['spouse','married'],'spouse'),(['headquarter'],'headquartered_in'),(['played the character','plays role','portrayed'],'plays_role')]:
  if any(x in p for x in cues):return label
 return p
def construct(candidate):
 body=candidate['text'];title=body.split('\n',1)[0] if '\n' in body else None;facts=[]
 for s,p,o in candidate.get('triples',[]):
  rel=relation(p);sentences=re.split(r'(?<=[.!?])\s+',body);support=None
  cue={'directed_by':'directed by','written_by':'written by','headquartered_in':'headquartered in','born_in':'born','spouse':'married'}.get(rel)
  for sentence in sentences:
   t=norm(sentence);a=norm(s);b=norm(o)
   if cue and cue in t and a in t and b in t and t.find(a)<t.find(cue)<t.rfind(b):
    # Literal direction check is deliberately conservative; unresolved coreference does not pass.
    support=sentence;break
  facts.append({'subject':norm(s),'predicate':rel,'object':norm(o),'scope':norm(title) if title else None,
    'surface_bound':support is not None,'support':support,'origin':'native_OpenIE','doc_id':candidate['doc_id'],
    'raw_triple':[s,p,o],'years':re.findall(r'\b(?:18|19|20)\d{2}\b',support or ''),'polarity':'negative' if re.search(r'\b(?:not|never)\b',p,re.I) else 'positive'})
 # Explicit cast parentheses are a separate deterministic extraction, with unique in-document full-name resolution.
 people={norm(o) for s,p,o in candidate.get('triples',[]) if any(z in norm(p) for z in ['starring','cast','portrayed by']) and norm(o) in norm(body)}
 if title:
  for m in re.finditer(r'([A-Z][\w’\-]+(?:\s+[A-Z][\w’\-]+){0,4})\s*\(([^()]+)\)',body):
   actor=norm(m[2]);resolved=[x for x in people if x==actor or x.endswith(' '+actor)]
   if len(resolved)!=1:continue
   facts.append({'subject':resolved[0],'predicate':'plays_role','object':norm(m[1]),'scope':norm(title),
     'surface_bound':True,'support':m[0],'origin':'explicit_cast_parenthetical_unique_local_alias','doc_id':candidate['doc_id'],
     'raw_triple':[resolved[0],'plays_role',m[1]],'years':[],'polarity':'positive'})
 return facts
