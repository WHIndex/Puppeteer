"""Offline evidence alignment only; neither a fact generator nor a selector."""
from common import norm,accent
import re
ALIASES={'performer':'performed_by','artist':'performed_by','performed by':'performed_by','author':'written_by','writer':'written_by','written by':'written_by','director':'directed_by','directed by':'directed_by','place of birth':'born_in','birthplace':'born_in','headquarters location':'headquartered_in','headquartered in':'headquartered_in','place of death':'died_in','spouse':'spouse','manufacturer':'manufacturer','record label':'record_label','location of formation':'formed_in','located in the administrative territorial entity':'located_in','country':'country','capital of':'capital_of','capital':'capital','child':'child','mother':'mother','father':'father','composer':'composer','creator':'creator','owned by':'owned_by','platform':'platform','country of citizenship':'citizenship','educated at':'educated_at'}
def predicate(p):return ALIASES.get(norm(p),p if '_' in p and len(p.split())==1 else norm(p))
def title_alias(subject,title):
 # Parenthetical information is retained as a qualifier, never erased silently.
 stem=re.sub(r'\s*\([^)]*\)\s*',' ',title).strip()
 if norm(subject)==norm(title):return 'EXACT_TITLE'
 if norm(subject)==norm(stem):return 'TITLE_WITH_REQUIRED_QUALIFIER'
 if accent(subject)==accent(title) or accent(subject)==accent(stem):return 'DIACRITIC_CANDIDATE_REQUIRES_LOCAL_REVIEW'
 return None
def evidence_hits(o):
 s,p,obj=o['subject'],predicate(o['predicate']),o['object'];title,_,body=o['source_text'].partition('\n')
 sentences=re.split(r'(?<=[.!?])\s+',body);nobj=accent(obj);hits=[]
 pats={'born_in':r'\bborn\b.{0,90}\bin\b','died_in':r'\b(?:died|death)\b.{0,60}\bin\b','performed_by':r'\b(?:album|song|single)\b.{0,55}\bby\b','written_by':r'\b(?:written|authored|drafted) by\b','directed_by':r'\bdirected by\b','manufacturer':r'\b(?:produced|manufactured)(?: and marketed)? by\b','headquartered_in':r'\b(?:headquartered|headquarters)\b','spouse':r'\b(?:married|wife|husband|spouse)\b','creator':r'\b(?:painting|painted|created|work)\b','formed_in':r'\b(?:formed|founded|from)\b','located_in':r'\b(?:located|situated|district|province|city|county)\b','country':r'\b(?:located|situated|district|province|city|operator|country)\b','capital':r'\bcapital\b','capital_of':r'\bcapital\b','record_label':r'\b(?:label|released|records|signed)\b','platform':r'\b(?:released|developed|game|platform)\b','child':r'\b(?:son|daughter|children|child)\b','mother':r'\bmother\b','father':r'\bfather\b','educated_at':r'\b(?:graduated|attended|studied|education)\b'}
 for sent in sentences:
  n=accent(sent)
  if nobj and re.search(r'(?<!\w)'+re.escape(nobj)+r'(?!\w)',n):
   direct=bool(p in pats and re.search(pats[p],n))
   hits.append({'quote':sent,'object_literal_or_accent_match':True,'relation_cue':direct,'subject_title_alignment':title_alias(s,title),'negation_or_attribution':bool(re.search(r'\b(?:not|never|allegedly|claimed|rumor|rumour)\b',n))})
 return hits
def triage_reason(g):
 occ=g['occurrences'];p=predicate(g['canonical'][1]);hits=[evidence_hits(o) for o in occ]
 if not g['canonical'][0]:return 'UNRESOLVED_SUBJECT_OR_FREEFORM_DECOMPOSITION'
 if any(not x for x in hits):
  if all(accent(o['object']) in accent(o['source_text']) for o in occ):return 'NORMALIZATION_OR_SPAN_BOUNDARY'
  return 'OBJECT_OR_ALIAS_NOT_LOCATED'
 if p not in set(ALIASES.values())|{'creator','performed_by','written_by','directed_by','born_in','headquartered_in'}:return 'PREDICATE_PARAPHRASE_OR_UNSUPPORTED_GRAMMAR'
 if any(not any(h['relation_cue'] for h in x) for x in hits):return 'NO_DIRECT_RELATION_CUE_OR_DIFFERENT_PREDICATE'
 if any(any(h['negation_or_attribution'] for h in x) for x in hits):return 'SCOPE_NEGATION_OR_ATTRIBUTION_REVIEW'
 return 'LOCATABLE_REQUIRES_DIRECTION_IDENTITY_REVIEW'
