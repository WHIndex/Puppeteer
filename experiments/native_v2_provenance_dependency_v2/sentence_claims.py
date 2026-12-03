from __future__ import annotations
import re
from dataclasses import dataclass,asdict
from .entities import norm

@dataclass
class SentenceClaim:
 subject:str;predicate:str;object:str;direction:str;source_doc_id:str;source_title:str;source_span:str
 char_start:int;char_end:int;extraction_method:str;certainty:str;directness:str
 def json(self):return asdict(self)

def _sentences(doc:str):
 start=0
 for m in re.finditer(r'(?s).*?(?:[.!?](?=\s|$)|$)',doc):
  text=m.group(0).strip()
  if text: yield text,m.start()+len(m.group(0))-len(m.group(0).lstrip()),m.end()
  if m.end()>=len(doc):break

def _clean(x:str)->str:
 x=re.split(r'\s+(?:with|over the course|based on|from his|from her)\s+',x,maxsplit=1,flags=re.I)[0]
 return re.sub(r'\s+',' ',x).strip(' ,;:()[]"')

def extract(question:str,trace:dict)->list[SentenceClaim]:
 out=[];seen=set();docs=list(trace.get('docs',[]));ids=list(trace.get('doc_ids',[]))
 def add(s,p,o,did,title,span,a,b,method,certainty='HIGH',direct='DIRECT'):
  s,o=_clean(s),_clean(o)
  if not s or not o or len(o)>140:return
  key=(norm(s),p,norm(o),did,a,b)
  if key in seen:return
  seen.add(key);out.append(SentenceClaim(s,p,o,'subject_to_object',did,title,span,a,b,method,certainty,direct))
 for di,doc in enumerate(docs):
  title,_,body=doc.partition('\n');did=ids[di] if di<len(ids) else ''
  for sent,a,b in _sentences(body or doc):
   low=sent.lower()
   # Kinship expressed from the article subject. Stop before clauses that
   # introduce a second parent, which are emitted separately below.
   patterns=[
    (r'\b(?:was|is|were|are)\s+(?:(?:the|a|an)\s+)?(?:eldest\s+|youngest\s+|first\s+|second\s+|only\s+|one of the \w+\s+)?sons?\s+(?:born\s+)?(?:of|to)\s+(.+?)(?=,?\s+(?:and|by)\s+(?:his|her|their)\s+(?:first\s+|second\s+)?wife|[.;]|$)','father'),
    (r'\b(?:was|is|were|are)\s+(?:(?:the|a|an)\s+)?(?:eldest\s+|youngest\s+|first\s+|second\s+|only\s+)?daughters?\s+(?:born\s+)?(?:of|to)\s+(.+?)(?=,?\s+(?:and|by)\s+(?:his|her|their)\s+(?:first\s+|second\s+)?wife|[.;]|$)','father'),
    (r'\b(?:was|is|were|are)\s+(?:(?:the|a|an)\s+)?(?:eldest\s+|youngest\s+|first\s+|second\s+|only\s+)?child\s+of\s+(.+?)(?=[.;]|$)','father'),
    (r'\b(?:his|her)\s+father\s+(?:was|is)\s+([^.;]+)','father'),
    (r'\b(?:his|her)\s+mother\s+(?:was|is)\s+([^.;]+)','mother'),
    (r'\b(?:was|is)\s+(?:the\s+)?(?:first\s+|second\s+)?(?:wife|husband|spouse)\s+of\s+([^.;,]+)','spouse'),
    (r'\bmarried\s+(?:to\s+)?([^.;,]+)','spouse')]
   for pat,pred in patterns:
    for m in re.finditer(pat,sent,re.I):
     obj=m.group(1)
     if pred=='father' and ' and ' in obj.lower():
      left,right=re.split(r'\s+and\s+',obj,maxsplit=1,flags=re.I)
      add(title,'father',left,did,title,sent,a,b,'sentence_parent_coordination','MEDIUM','NORMALIZED')
      add(title,'mother',right,did,title,sent,a,b,'sentence_parent_coordination','MEDIUM','NORMALIZED')
     else:add(title,pred,obj,did,title,sent,a,b,'sentence_kinship_regex')
   # General nominal parent construction, including "the second daughter and
   # last child of X and Y" and "and son of X".
   for m in re.finditer(r'\b(?:sons?|daughters?|children|child)\s+(?:born\s+)?(?:of|to)\s+(.+?)(?=[.;]|$)',sent,re.I):
    if ' married ' in sent[:m.start()].lower():continue
    obj=m.group(1);parts=re.split(r',?\s+and\s+(?:(?:his|her|their)\s+(?:first\s+|second\s+)?wife\s+)?',obj,maxsplit=1,flags=re.I)
    add(title,'father',parts[0],did,title,sent,a,b,'sentence_parent_nominal','MEDIUM','NORMALIZED')
    if len(parts)>1:add(title,'mother',parts[1],did,title,sent,a,b,'sentence_parent_nominal','MEDIUM','NORMALIZED')
   # Explicit second parent in "daughter of X and his wife Y".
   for m in re.finditer(r'\b(?:and|by)\s+(?:his|her|their)\s+(?:first\s+|second\s+)?wife\s+([^.;,]+)',sent,re.I):
    add(title,'mother',m.group(1),did,title,sent,a,b,'sentence_parent_coordination')
   # Possessive parent apposition and child named by a pronoun.
   for m in re.finditer(r'\b(?:his|her)\s+father,\s*([^.;,]+)',sent,re.I):add(title,'father',m.group(1),did,title,sent,a,b,'sentence_parent_apposition')
   for m in re.finditer(r'([A-ZÆØŁ][A-Za-zÀ-ž\'’ .-]{1,100}?)\s+was\s+(?:his|her)\s+(?:son|daughter|child)',sent):add(title,'child',m.group(1),did,title,sent,a,b,'sentence_pronoun_child')
   # Inverse kinship: "X, mother/father of Y".
   for m in re.finditer(r'([A-ZÆØŁ][^,.;]{1,100}?)\s+(?:was|is)?\s*(?:the\s+)?(father|mother)\s+of\s+([^.;,]+)',sent):
    add(m.group(1),m.group(2).lower(),m.group(3),did,title,sent,a,b,'sentence_inverse_kinship')
   work_patterns=[
    (r'\b(?:directed|written and directed|shot)\s+by\s+([^.;,]+)','director'),
    (r'\b(?:music and lyrics|music|score|composed)\s+by\s+([^.;,]+)','composer'),
    (r'\b(?:song|track|single)?\s*(?:first\s+)?(?:recorded|performed|sung)\s+by\s+([^.;,]+)','performer'),
    (r'\b(?:is|was)\s+a\s+song\s+by\s+([^.;,]+)','performer'),
    (r'\b(?:published|issued)\s+by\s+([^.;,]+)','publisher')]
   for pat,pred in work_patterns:
    for m in re.finditer(pat,sent,re.I):add(title,pred,m.group(1),did,title,sent,a,b,'sentence_work_relation')
   # Track/album attribution is not a direct performance assertion.
   for m in re.finditer(r'\b(?:track|song)\s+on\s+([^.;,]+?)(?:\'s)?\s+(?:album|record)',sent,re.I):
    obj=re.sub(r"\s*'s\s*\d{4}\s*$",'',m.group(1),flags=re.I)
    add(title,'performer_association',obj,did,title,sent,a,b,'sentence_album_association','LOW','INFERRED_ASSOCIATION')
 return out

