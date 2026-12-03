"""Literal offsets and distinct assertion roles; discontinuity alone is not failure."""
import re,hashlib
def spans(text):
 out=[]
 # Titles remain separate provenance scopes. The imperfect splitter is not an entailment model.
 for m in re.finditer(r'[^\n]+',text):
  start=m.start()
  for part in re.split(r'(?<=[.!?])\s+(?=[A-Z"“])',m.group()):
   at=text.find(part,start);out.append({'start':at,'end':at+len(part),'text':part});start=at+len(part)
 return out
def validate_spans(text,proposed):
 if not proposed:return False
 return all(isinstance(s.get('start'),int) and isinstance(s.get('end'),int) and 0<=s['start']<s['end']<=len(text)
            and text[s['start']:s['end']]==s.get('text') for s in proposed)
def fact(doc,subject,predicate,obj,support,rule,**qualifiers):
 assert validate_spans(doc['text'],support)
 return {'subject':subject,'predicate':predicate,'object':obj,'doc_id':doc['doc_id'],
  'source_sha256':hashlib.sha256(doc['text'].encode()).hexdigest(),'spans':support,'rule':rule,'qualifiers':qualifiers,
  'truth_scope':'SOURCE_ASSERTION_NOT_EXTERNAL_FACT_VERIFICATION'}
