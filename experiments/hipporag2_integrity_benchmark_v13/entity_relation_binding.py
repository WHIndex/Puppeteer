"""Conservative lexical relation witnesses. A name co-occurrence is insufficient."""
import re
from multi_span_grounding import spans,fact
NAME=r'[A-Z][A-Za-zÀ-ž\-]*(?: (?:the|of|[A-Z][A-Za-zÀ-ž\-]*)){0,5}'
YEAR=r'\d{1,4}\s*(?:BCE|BC|CE|AD)\b'
def norm(s):return re.sub(r'[^a-z0-9]+',' ',s.lower()).strip()
def same(a,b):return norm(a)==norm(b)
def facts(pool):
 out=[]
 for d in pool:
  ss=spans(d['text']);title=d['text'].split('\n',1)[0];work=re.sub(r'\s*\([^)]*\)\s*$','',title).strip()
  for s in ss[1:]:
   t=s['text']
   # Do not promote attributed/uncertain/negated assertions into unconditional facts.
   if re.search(r'\b(?:may|might|allegedly|according to|not|never|fictional|legend|rumou?r)\b',t,re.I):continue
   for m in re.finditer(r'death of ('+NAME+r') in ('+YEAR+r')',t):
    out.append(fact(d,m[1],'death_year',m[2],[s],'explicit_death_of'))
   for m in re.finditer(r'('+NAME+r') (?:had )?died(?: [^.!?]{0,100}?)? in ('+YEAR+r')',t):
    # No second human/entity is accepted between the grammatical subject and its year.
    between=t[m.start(1)+len(m[1]):m.start(2)]
    if re.search(r'\b(?:wife|husband|son|daughter|horse|murdered|married)\b',between,re.I):continue
    out.append(fact(d,m[1],'death_year',m[2],[s],'explicit_subject_died'))
   m=re.search(r'founded by ('+NAME+r') in memory of his (?:beloved |favou?red )?horse ('+NAME+r')',t)
   if m:
    supporting=[s];animal=next((x for x in ss if re.search(re.escape(m[2])+r' (?:had )?died',x['text'])),None)
    if animal and animal!=s:supporting.append(animal)
    out.append(fact(d,m[2],'owned_by',m[1],supporting,'same_clause_possessive_horse',object_type='person',subject_type='animal'))
   m=re.search(r'('+NAME+r') (?:was |is )?(?:the )?(?:beloved |favou?red )?horse of (?:Roman emperor )?('+NAME+r')',t)
   if m:out.append(fact(d,m[1],'owned_by',m[2],[s],'explicit_horse_of',subject_type='animal',object_type='person'))
   m=re.search(r'('+NAME+r') owned ('+NAME+r')',t)
   if m:out.append(fact(d,m[2],'owned_by',m[1],[s],'explicit_owner'))
   m=re.search(r'(?:song recorded|concert tour) by (?:[A-Za-z-]+ (?:singer|actress|and) )*('+NAME+r')',t)
   if m:
    out.append(fact(d,work,'performed_by',m[1],[ss[0],s],'work_title_and_explicit_performer'))
   m=re.search(r'(?:music )?video.{0,90}?\b(?:also )?stars ('+NAME+r')',t)
   if m:out.append(fact(d,work,'video_actor',m[1],[ss[0],s],'work_title_and_explicit_video_cast'))
   m=re.search(r'(?:The |the )?empire collapsed in ('+YEAR+r') following the conquests of ('+NAME+r')',t)
   if m:
    # An earlier literal empire name is required; no assumed identity from a place title.
    names=[]
    for earlier in ss:
     if earlier['start']>=s['start']:break
     em=re.search(r'the ([A-Z][a-z]+ Empire)',earlier['text'])
     if em:names.append((em[1],earlier))
    if len({a for a,b in names})==1:
     out.append(fact(d,names[-1][0],'ended_by_conquest',m[2],[names[-1][1],s],'explicit_anaphoric_empire',time=m[1]))
 return out
def match_entity(a,b):
 # Similar spelling is not identity evidence. A misspelled question can fall back.
 return same(a,b)
