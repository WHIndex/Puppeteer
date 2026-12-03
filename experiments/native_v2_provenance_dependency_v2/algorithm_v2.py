from __future__ import annotations
from dataclasses import dataclass,asdict
from experiments.native_v2_provenance_dependency.algorithm import claims_from_trace,predicate_class,query_schema
from .entities import norm,resolve,score
from .sentence_claims import extract

@dataclass
class Candidate:
 anchor:str;bridge:str;target_predicate:str;first_hop_predicate:str;source_doc_id:str;source_span:str
 extraction_method:str;directness:str;identity_decision:str;identity_score:float;rank_vector:tuple;terminal_supported:bool;source_grounded:bool
 def json(self):
  x=asdict(self);x['rank_vector']=list(self.rank_vector);return x

def schema_v2(q:str):
 inner,target=query_schema(q);n=norm(q)
 if 'grandchild of' in n:inner='child';target='child'
 if 'uncle' in n:inner='father';target='sibling'
 if 'sibling in law' in n:inner='spouse';target='sibling'
 return inner,target

def _anchor_priority(entity:str,q:str,inner:str)->tuple:
 ne,nq=norm(entity),norm(q);exact=int(bool(ne) and f' {ne} ' in f' {nq} ');work=0
 if inner in {'director','composer','performer','publisher'}:
  marker='film' if 'film ' in nq else 'song' if 'song ' in nq else ''
  if marker:
   tail=nq.split(marker,1)[1].strip();work=2 if tail.startswith(ne) else 0
 return work,exact,score(entity,q),len(ne.split())

def _openie_paths(question,trace,use_identity=True):
 inner,target=schema_v2(question);docs=list(trace.get('docs',[]));ids=list(trace.get('doc_ids',[]));out=[]
 for c in claims_from_trace(trace):
  p=norm(c.predicate);fits=[]
  if inner=='father':fits=[('subject',any(x in p for x in ('son of','daughter of','born to'))),('object','father of' in p)]
  elif inner=='mother':fits=[('subject',any(x in p for x in ('daughter of','son of','born to'))),('object','mother of' in p)]
  elif inner=='spouse':fits=[('subject',any(x in p for x in ('wife','husband','spouse','married'))),('object',any(x in p for x in ('wife','husband','spouse','married')))]
  elif inner=='director':fits=[('subject',any(x in p for x in ('directed by','director of','shot by'))),('object',any(x in p for x in ('directed','director')))]
  elif inner=='composer':fits=[('subject',any(x in p for x in ('composed by','music by','wrote','composer'))),('object',any(x in p for x in ('composed','wrote','composer')))]
  elif inner=='performer':fits=[('subject',p=='by' or any(x in p for x in ('song by','recorded by','first recorded','performed by'))),('object',any(x in p for x in ('recorded','performed','sang')))]
  elif inner=='publisher':fits=[('subject',any(x in p for x in ('published by','operates under'))),('object','published' in p)]
  elif inner=='child':fits=[('subject',any(x in p for x in ('had son','had daughter','child'))),('object',any(x in p for x in ('son of','daughter of','child of')))]
  else:fits=[]
  for side,fit in fits:
   if not fit:continue
   anchor=c.subject if side=='subject' else c.object;bridge=c.object if side=='subject' else c.subject
   anchor_resolution=resolve(anchor,docs,ids,True)
   ap=_anchor_priority(anchor_resolution.canonical,question,inner) if anchor_resolution.decision.startswith('MERGED') else _anchor_priority(anchor,question,inner)
   if not ap[1] and not ap[0]:continue
   er=resolve(bridge,docs,ids,use_identity);term=any(predicate_class(t.predicate)==target and max(score(er.canonical,t.subject),score(er.canonical,t.object))>=.72 for t in claims_from_trace(trace))
   grounded=bool(c.evidence_span and score(anchor_resolution.canonical,c.evidence_span)>=.72 and score(er.canonical,c.evidence_span)>=.72)
   role_specific=0 if inner in {'father','mother'} and any(x in p for x in ('son of','daughter of','born to')) else 1
   vec=(ap[0],ap[1],role_specific,int(er.decision=='MERGED_UNIQUE_TITLE'),int(grounded),int(term),ap[2],-c.source_rank)
   out.append(Candidate(anchor_resolution.canonical,er.canonical,target,c.predicate,c.source_doc_id,c.evidence_span,'openie', 'DIRECT',er.decision,er.score,vec,term,grounded))
 return out

def predict(question:str,trace:dict,*,use_sentence=True,use_identity=True,use_predicate_binding=True,use_cross_hop=True,use_provenance=True):
 inner,target=schema_v2(question);docs=list(trace.get('docs',[]));ids=list(trace.get('doc_ids',[]));cands=[]
 if use_cross_hop:cands+=_openie_paths(question,trace,use_identity)
 if use_sentence and use_cross_hop:
  for c in extract(question,trace):
   compatible=c.predicate==inner or (inner=='performer' and c.predicate=='performer_association')
   if not compatible:continue
   ap=_anchor_priority(c.subject,question,inner)
   if not ap[0] and not ap[1]:continue
   er=resolve(c.object,docs,ids,use_identity)
   # Direct statements outrank inferred album association. A uniquely resolved
   # source title is an identity constraint, not an added fact.
   # NORMALIZED preserves an explicit parent pair while assigning its two
   # typed slots; it remains separately labelled and is never reported as a
   # verbatim father/mother assertion.
   grounded=c.directness in {'DIRECT','NORMALIZED'} and bool(c.source_span)
   role_specific=int(c.directness=='DIRECT')
   vec=(ap[0],ap[1],role_specific,int(er.decision=='MERGED_UNIQUE_TITLE'),int(grounded),0,ap[2],-c.char_start)
   cands.append(Candidate(c.subject,er.canonical,target,c.predicate,c.source_doc_id,c.source_span,
                          c.extraction_method,c.directness,er.decision,er.score,vec,False,grounded))
 # Direct one-edge fallback remains functional for no-cross-hop ablation.
 if not inner or not use_cross_hop:
  for c in claims_from_trace(trace):
   if predicate_class(c.predicate)!=target:continue
   ap=max(_anchor_priority(c.subject,question,inner),_anchor_priority(c.object,question,inner))
   er=resolve(c.subject,docs,ids,use_identity)
   grounded=bool(c.evidence_span and score(c.subject,c.evidence_span)>=.72 and score(c.object,c.evidence_span)>=.72)
   cands.append(Candidate(c.subject,er.canonical,target,c.predicate,c.source_doc_id,c.evidence_span,'openie_terminal','DIRECT',er.decision,er.score,(0,ap[1],1,int(er.decision=='MERGED_UNIQUE_TITLE'),int(grounded),1,ap[2],-c.source_rank),True,grounded))
 # Joint predicate binding forbids a path from silently substituting an
 # evidence predicate for the query target; without it evidence-only terminal
 # predicate is retained as a fair ablation.
 if not use_predicate_binding:
  for x in cands:
   x.target_predicate=predicate_class(x.first_hop_predicate)
 cands.sort(key=lambda x:x.rank_vector,reverse=True)
 uniq=[];seen=set()
 for x in cands:
  k=(norm(x.bridge),x.target_predicate)
  if k not in seen:seen.add(k);uniq.append(x)
 selected=uniq[0] if uniq else None
 has_source=bool(selected and selected.source_span and selected.source_doc_id and selected.source_grounded)
 accepted=bool(selected and (has_source or not use_provenance) and selected.directness in {'DIRECT','NORMALIZED'})
 return {'schema':{'inner_relation':inner,'target_predicate':target},'selected':selected.json() if selected else None,
         'candidates':[x.json() for x in uniq[:10]],'accepted':accepted,'abstain':not accepted,
         'provenance_required':use_provenance,'runtime_gold_access':False}

