"""Pure question text -> unresolved relation demands. No files or fact lookup."""
import re,unicodedata
ROLES={'performer':'performed_by','artist':'performed_by','singer':'performed_by','manufacturer':'manufacturer','author':'written_by','writer':'written_by','director':'directed_by','creator':'creator','composer':'composer','spouse':'spouse','birthplace':'born_in','place of birth':'born_in','headquarters':'headquartered_in','headquarters location':'headquartered_in','capital':'capital','father':'father','mother':'mother'}
ROLE_PATTERN='|'.join(sorted(map(re.escape,ROLES),key=len,reverse=True))
NAME=r"[A-ZÀ-ÖØ-ÞĐ][\w’'\-]*(?:(?:[ ,:&]+(?:[A-ZÀ-ÖØ-ÞĐ][\w’'\-]*|(?:of|the|in|and|de|van|for|to)|\d+)))*"
def normalize(x):return ' '.join(re.sub(r'[^\w]+',' ',unicodedata.normalize('NFKC',x).casefold()).split())
def trim(s):
 s=re.split(r'\s+(?:was|were|is|are|has|had|did|does|do|born|formed|died|from|who|whose|that|which|where)\b|[?]',s)[0]
 return re.sub(r"(?:['’]s)$",'',s.strip(' ?.,')).strip()
def named(s):
 s=trim(s)
 return s if s and len(s.split())<=20 and re.match(r'[A-ZÀ-ÖØ-ÞĐ0-9]',s) and not re.match(r'^(?:What|Which|Who|Where|When|How|The|A|An)\b',s) else None
def target(question):
 q=question.lower()
 if re.match(r'(?:what|which) (?:company|organization|manufacturer|university)\b',q):return 'organization'
 if q.startswith('who'):return 'person_or_role'
 if q.startswith('where') or re.match(r'(?:in )?(?:what|which) (?:city|country|state|region|place)\b',q):return 'place'
 if q.startswith('when') or re.match(r'(?:in )?(?:what|which) (?:year|date)\b',q):return 'date'
 if q.startswith(('how many','how much','how long')):return 'quantity'
 return 'unknown'
def parse(question):
 edges=[];rejected=[]
 def add(s,p,span,rule,scope=None):
  x=named(s)
  if not x:rejected.append({'span':span,'reason':'UNRESOLVED_OR_NON_LITERAL_ENTITY','rule':rule});return
  if x not in question:rejected.append({'span':span,'reason':'NOT_EXACT_QUERY_SPAN','rule':rule});return
  key=(normalize(x),p,scope)
  if any((normalize(e['subject']),e['predicate'],e['scope'])==key for e in edges):return
  edges.append({'subject':x,'predicate':p,'object':'?v'+str(len(edges)+1),'direction':'subject_to_unknown_object','scope':scope,'source_span':span,'rule':rule,'object_known':False,'status':'RULE_INFERRED_PARTIAL_NOT_FACT_GROUNDED'})
 # A role-of construction extracts only the explicit inner anchor. Outer variables remain unresolved.
 for m in re.finditer(r'\b('+ROLE_PATTERN+r') of (.+?)(?=\?|$)',question,re.I):
  anchor=trim(m[2]);add(anchor,ROLES[m[1].lower()],m[0],'ROLE_OF_NAMED_ANCHOR')
 # Named entity followed by a relation noun, including possessive form.
 for m in re.finditer(r'('+NAME+r")(?:['’]s)?\s+("+ROLE_PATTERN+r')\b',question):
  s=m[1];s=re.sub(r'^(?:The|What|Which|Where|When|Who)\s+','',s)
  # Keep the suffix after a query connector, not an entire outer descriptive clause.
  s=re.split(r'\b(?:of|where|that|containing)\s+',s)[-1] if re.match(r'^(?:In|An|A)\b',s) else s
  add(s,ROLES[m[2]],m[0],'NAMED_ANCHOR_ROLE')
 for m in re.finditer(r'\b(?:where (?:was|is)|place of birth of|birthplace of)\s+('+NAME+r')(?:\s+born)?',question,re.I):
  if 'born' in m[0].lower() or 'birth' in m[0].lower():add(m[1],'born_in',m[0],'BIRTH_PHRASE')
 for m in re.finditer(r'\bcountry (?:of|containing|where)\s+('+NAME+r')',question):add(m[1],'country',m[0],'COUNTRY_ANCHOR')
 # Explicit dates/work scope are retained, never used to supply an answer.
 return {'question':question,'relations':edges,'target_type':target(question),'time_mentions':re.findall(r'\b(?:1[6-9]|20)\d{2}\b',question),'parse_status':'PARTIAL_REQUIREMENTS' if edges else 'UNSUPPORTED_OR_IMPLICIT_BINDING','complete_multihop_plan':False,'uncertain':True,'rejected_spans':rejected,'input_scope':'QUESTION_TEXT_ONLY','MODEL_INFERRED':False,'RULE_INFERRED':bool(edges)}
