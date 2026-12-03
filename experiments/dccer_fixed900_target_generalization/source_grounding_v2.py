"""Provenance-preserving observable-fact grounding and explicit fallback states."""
from __future__ import annotations
import re
from typing import Any,Mapping,Sequence
from experiments.dccer_cross_dataset_generalization.unified_query_ir import UnifiedQueryIR

SYNONYMS={
 'country':{'country','nationality','is from','from'},'place_of_birth':{'place of birth','birthplace','born in'},
 'date_of_birth':{'date of birth','birth date','born on'},'date_of_death':{'date of death','death date','died on'},
 'director':{'director','directed by'},'author':{'author','written by','writer'},'performer':{'performer','performed by','singer'},
 'publisher':{'publisher','published by'},'spouse':{'spouse','wife','husband','married to'},
 'father':{'father','son of'},'mother':{'mother','daughter of'},'located_in':{'located in','is in','location'},
}
def norm(v):return re.sub(r'\W+',' ',str(v).casefold()).strip()
def family(predicate):
 p=norm(predicate)
 for canonical,values in SYNONYMS.items():
  if p==norm(canonical) or p in {norm(x) for x in values}:return canonical
 return p
def ground(ir:UnifiedQueryIR,observation:Mapping[str,Any]|None):
 if not observation:return [],{'source_status':'NO_CLEAN_OBSERVATION','entity_aligned':0,'predicate_aligned':0,'span_verified':0,'usable_facts':0}
 accepted=observation.get('trace',{}).get('accepted_facts',[]);docs=observation.get('trace',{}).get('docs',[]);doc_ids=observation.get('trace',{}).get('doc_ids',[])
 if not accepted:return [],{'source_status':'OBSERVATION_WITHOUT_ACCEPTED_FACTS','entity_aligned':0,'predicate_aligned':0,'span_verified':0,'usable_facts':0}
 anchors=[norm(a.surface) for a in ir.anchors];out=[];entity=predicate=span=0
 for atom in ir.relation_atoms:
  for triple in accepted:
   if not isinstance(triple,(list,tuple)) or len(triple)<3:continue
   s,p,o=map(str,triple[:3]);entity_match=any(a and (a in norm(s) or norm(s) in a or a in norm(o) or norm(o) in a) for a in anchors)
   if entity_match:entity+=1
   predicate_match=family(p)==family(atom.predicate)
   if predicate_match:predicate+=1
   source_index=next((i for i,text in enumerate(docs) if norm(s) in norm(text) and norm(o) in norm(text)),None)
   if source_index is not None:span+=1
   if entity_match and predicate_match and source_index is not None:
    text=docs[source_index];needle=s if norm(s) in norm(text) else o;start=norm(text).find(norm(needle));source_span=text[max(0,start-80):start+len(needle)+120]
    out.append({'atom_id':atom.id,'subject':s,'predicate':p,'object':o,'source_doc_id':doc_ids[source_index] if source_index<len(doc_ids) else f'doc-{source_index}','source_span':source_span})
    break
 status='USABLE_SOURCE_FACTS' if out else 'ENTITY_AND_PREDICATE_UNALIGNED' if not entity and not predicate else 'PREDICATE_UNALIGNED' if entity and not predicate else 'ENTITY_UNALIGNED' if predicate and not entity else 'SPAN_UNVERIFIED'
 return out,{'source_status':status,'entity_aligned':entity,'predicate_aligned':predicate,'span_verified':span,'usable_facts':len(out)}

