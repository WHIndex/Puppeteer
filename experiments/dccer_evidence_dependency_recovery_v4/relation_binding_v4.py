#!/usr/bin/env python3
"""Query-conditioned, source-preserving relation recovery from raw evidence."""
from __future__ import annotations
import re
from dataclasses import asdict,dataclass
from experiments.sgdpc_open_pattern_candidate_generation.ontology import canonical_predicate
from experiments.sgdpc_open_pattern_candidate_generation.target_types import COUNTRY_WORDS

VERSION='dccer-relation-binding-v4-20261128'
@dataclass(frozen=True)
class RecoveryEdge:
 subject:str;predicate:str;object:str;document_id:str;source_title:str;original_span:str
 direction:str='SUBJECT_TO_OBJECT';confidence:float=.70;method:str='query_conditioned_v4'
 def json(self):return asdict(self)
def sentences(document):
 _,_,body=document.partition('\n');return [x.strip() for x in re.split(r'(?<=[.!?])\s+',body or document) if x.strip()]
def clean(value):
 value=re.split(r'\s+(?:who|which|where|while|before|after|and (?:later|then|became|worked|collaborated))\b',value,1,flags=re.I)[0]
 value=re.sub(r'\s*\([^)]{50,}\)\s*$','',value);return re.sub(r'\s+',' ',value).strip(' ,;:()[]"\'')
def add(output,subject,predicate,obj,did,title,span,confidence,method='query_conditioned_v4'):
 obj=clean(obj)
 if subject and obj and 1<=len(obj.split())<=24:
  output.append(RecoveryEdge(subject,canonical_predicate(predicate),obj,did,title,span,'SUBJECT_TO_OBJECT',confidence,method))
def _dates(text):
 return re.findall(r'(?:\d{1,2}\s+)?[A-Z][a-z]+\s+\d{1,2},?\s+\d{4}|\d{1,2}\s+[A-Z][a-z]+\s+\d{4}|\b(?:17|18|19|20)\d{2}\b',text)

def _country_surfaces(text):
 """Return every finite-ontology country surface that is literally present.

 This deliberately preserves compounds such as ``English-Norwegian`` instead
 of treating the first adjective as the only nationality.  The finite country
 contract also prevents arbitrary capitalised adjectives from becoming facts.
 """
 values=[]
 for value in sorted(COUNTRY_WORDS,key=len,reverse=True):
  match=re.search(rf'(?<![A-Za-z]){re.escape(value)}(?![A-Za-z])',text,re.I)
  if match and not any(match.start()>=old[0] and match.end()<=old[1] for old in values):
   values.append((match.start(),match.end(),match.group(0)))
 return [x[2] for x in sorted(values)]

def _person_list(value):
 value=clean(value)
 value=re.split(r'\s+(?:and\s+)?(?:written|produced|edited|released|with lyrics)\s+by\b',value,1,flags=re.I)[0]
 return [clean(x) for x in re.split(r'\s*,\s*|\s+and\s+',value) if clean(x)]

def recover_query_conditioned_edges(trace,required_relations):
 """Recover only relation types requested by a query plan."""
 required={canonical_predicate(x) for x in required_relations};output=[]
 for index,doc in enumerate(trace.get('docs',[])):
  title,_,_=doc.partition('\n');did=(trace.get('doc_ids') or ['']*len(trace.get('docs',[])))[index]
  for span in sentences(doc):
   for relation in required & {'father','mother','spouse','sibling','child'}:
    names={'sibling':'(?:brother|sister|sibling)','child':'(?:son|daughter|child)'}.get(relation,relation)
    for pattern in (rf'\b(?:his|her|the)\s+{names}\s+(?:was|is|named)\s+([^.;]+)',rf"\b[^.;]{{1,100}}['’]s\s+{names}\s+(?:was|is|named)\s+([^.;]+)"):
     match=re.search(pattern,span,re.I)
     if match:add(output,title,relation,match.group(1),did,title,span,.86,'typed_possessive')
    inverse=re.search(rf'^([^,;]{{2,100}}?)\s+(?:is|was)\s+(?:the\s+)?{names}\s+of\s+([^.;]+)',span,re.I)
    if inverse:
     if relation in {'father','mother','sibling'}:add(output,inverse.group(2),relation,inverse.group(1),did,title,span,.82,'typed_inverse')
     elif relation=='child':add(output,inverse.group(1),'child',inverse.group(2),did,title,span,.78,'typed_inverse')
   if required & {'father','mother'}:
    parents=re.search(r'\b(?:son|daughter|child)\s+of\s+([^,.;]+)(?:,|\s+and\s+)([^.;]+)',span,re.I)
    if parents:
     for rel in required & {'father','mother'}:
      add(output,title,rel,parents.group(1),did,title,span,.58,'ambiguous_parent_pair');add(output,title,rel,parents.group(2),did,title,span,.58,'ambiguous_parent_pair')
   for relation,patterns in {'director':(r'\b(?:directed|helmed)\s+by\s+([^.;]+)',r'\bdirector\s+(?:was|is)\s+([^.;]+)'),
    'composer':(r'\b(?:composed|music (?:was )?composed)\s+by\s+([^.;]+)',r'\bcomposer\s+(?:was|is)\s+([^.;]+)'),
    'performer':(r'\b(?:performed|recorded|sung|starring)\s+by\s+([^.;]+)',),'founder':(r'\b(?:founded|established)\s+by\s+([^.;]+)',),
    'author':(r'\b(?:written|authored)\s+by\s+([^.;]+)',),'publisher':(r'\bpublished\s+by\s+([^.;]+)',),}.items():
    if relation not in required:continue
    for pattern in patterns:
     match=re.search(pattern,span,re.I)
     if match:
      for value in _person_list(match.group(1)):add(output,title,relation,value,did,title,span,.88,'typed_passive')
   # Active work credits.  The grammatical agent is the object of the
   # work->creator relation, while the document title is its subject.
   active_patterns={
    'director':r'^\s*([A-Z][A-Za-zÀ-ž .\'’-]{1,100}?)\s+(?:directed|helmed)\s+(?:the\s+)?(?:film|movie|production)\b',
    'composer':r'^\s*([A-Z][A-Za-zÀ-ž .\'’-]{1,100}?)\s+(?:composed|wrote)\s+(?:the\s+)?(?:music|score|soundtrack)\b',
    'performer':r'^\s*([A-Z][A-Za-zÀ-ž .\'’-]{1,100}?)\s+(?:performed|recorded|sang)\s+(?:the\s+)?(?:song|track|single)\b',
    'founder':r'^\s*([A-Z][A-Za-zÀ-ž .\'’-]{1,100}?)\s+(?:co-?founded|founded|established|created)\s+',
   }
   for relation,pattern in active_patterns.items():
    if relation in required:
     match=re.search(pattern,span)
     if match:add(output,title,relation,match.group(1),did,title,span,.84,'typed_active_credit')
   if 'spouse' in required:
    match=re.search(r'\b(?:married|wed)\s+(?:to\s+)?([^.;]+)',span,re.I)
    if match:add(output,title,'spouse',match.group(1),did,title,span,.84,'typed_marriage')
   if required & {'place_of_birth','date_of_birth'}:
    born=re.search(r'\bborn\s+(?:on\s+)?(.+)',span,re.I)
    if born:
     dates=_dates(born.group(1))
     if dates and 'date_of_birth' in required:add(output,title,'date_of_birth',dates[0],did,title,span,.90,'typed_birth')
     place=re.search(r'\bborn(?:\s+on\s+[^,;]+)?\s+in\s+([^,;]+(?:,\s*[^,;]+)?)',span,re.I)
     if place and 'place_of_birth' in required:add(output,title,'place_of_birth',place.group(1),did,title,span,.88,'typed_birth')
     place2=re.search(r'\bborn\s+(?:\d{1,2}\s+)?[A-Z][a-z]+\s+\d{1,2},?\s+\d{4}\s+in\s+([^.;]+)',span,re.I)
     if place2 and 'place_of_birth' in required:add(output,title,'place_of_birth',place2.group(1),did,title,span,.88,'typed_birth')
   if required & {'place_of_death','date_of_death'}:
    died=re.search(r'\bdied\s+(?:on\s+)?(.+)',span,re.I)
    if died:
     dates=_dates(died.group(1))
     if dates and 'date_of_death' in required:add(output,title,'date_of_death',dates[0],did,title,span,.90,'typed_death')
     place=re.search(r'\bdied(?:\s+on\s+[^,;]+)?\s+in\s+([^,;]+(?:,\s*[^,;]+)?)',span,re.I)
     if place and 'place_of_death' in required:add(output,title,'place_of_death',place.group(1),did,title,span,.88,'typed_death')
   if 'country' in required:
    # Retain all literally supported country/demonym surfaces.  Ranking and
    # cross-branch logic decide which one binds to the query; extraction does
    # not prematurely discard the second adjective in a compound lead.
    for surface in _country_surfaces(span):
     add(output,title,'country',surface,did,title,span,.80,'finite_country_ontology')
    located=re.search(r'\b(?:located|situated|based)\s+in\s+([^.;]+)',span,re.I)
    if located:add(output,title,'country',located.group(1).split(',')[-1],did,title,span,.72,'typed_location')
   if 'educated_at' in required:
    for pattern in (r'\b(?:studied|trained)(?:\s+[^.;]{0,60}?)?\s+at\s+([^.;]+)',
                    r'\b(?:educated|graduated)\s+(?:at|from)\s+([^.;]+)',r'\battended\s+([^.;]+)'):
     match=re.search(pattern,span,re.I)
     if match:add(output,title,'educated_at',match.group(1),did,title,span,.88,'typed_education')
   if 'employer' in required:
    for pattern in (r'\b(?:works?|worked|employed)\s+(?:for|at|by)\s+([^.;]+)',r'\bjoined\s+([^.;]+)'):
     match=re.search(pattern,span,re.I)
     if match:add(output,title,'employer',match.group(1),did,title,span,.76,'typed_employment')
   if 'award_received' in required:
    # Award names are finite source spans, not inventions.  Keep multiple
    # awards separately so a list does not pollute the target surface.
    for match in re.finditer(r'([A-Z][A-Za-z0-9À-ž\'’&.-]*(?:\s+[A-Z][A-Za-z0-9À-ž\'’&.-]*){0,5}\s+Awards?(?:\s+(?:South|North|East|West|for\s+[^,;.]+))?)',span):
     add(output,title,'award_received',match.group(1),did,title,span,.83,'typed_award_name')
    for pattern in (r'\b(?:won|received|earned|awarded)\s+(?:the\s+)?([^.;]+?\b(?:Award|Prize|Medal)s?\b[^,;.]*)',
                    r'\brecipient\s+of\s+([^.;]+)'):
     match=re.search(pattern,span,re.I)
     if match:add(output,title,'award_received',match.group(1),did,title,span,.72,'typed_award_clause')
   if 'publication_date' in required:
    match=re.search(r'\b(?:released|published|premiered|came out)\s+(?:on|in)\s+([^.;]+)',span,re.I)
    if match:add(output,title,'publication_date',match.group(1),did,title,span,.87,'typed_publication')
   if 'inception' in required:
    match=re.search(r'\b(?:founded|established|formed|launched)\s+(?:on|in)\s+([^.;]+)',span,re.I)
    if match:add(output,title,'inception',match.group(1),did,title,span,.85,'typed_inception')
 seen=set();result=[]
 for edge in output:
  key=(edge.subject.casefold(),edge.predicate,edge.object.casefold(),edge.document_id)
  if key not in seen:seen.add(key);result.append(edge)
 return result
