#!/usr/bin/env python3
"""Finite, query-conditioned cross-document Bridge recovery."""
from __future__ import annotations
import itertools
from dataclasses import asdict
from experiments.dccer_dependency_selection_v3.entity_identity_binding import bind_entities
from experiments.dccer_generalized_dependency_planning.generalized_planner import (
 all_claims,entity_score,mentioned_anchors,operation_candidates,_clean_conclusion,_alternative,_confidence)
from experiments.dccer_typed_dependency_planning.typed_dependency_planner import EvidenceEdge
from experiments.sgdpc_open_pattern_candidate_generation.evidence import EvidenceClaim
from experiments.sgdpc_open_pattern_candidate_generation.ontology import canonical_predicate
from .relation_binding_v4 import recover_query_conditioned_edges

VERSION='dccer-bridge-recovery-v4-20261128'

def _edge(subject,obj,claim,prefix,step):
 return asdict(EvidenceEdge(subject,canonical_predicate(claim.predicate),obj,f'{prefix}_v{step}',f'{prefix}_v{step+1}',
  claim.source_doc_id,claim.source_title,claim.source_span,'SUBJECT_TO_OBJECT',claim.confidence))
def _to_claim(edge):
 return EvidenceClaim(edge.subject,edge.predicate,edge.object,edge.document_id,edge.source_title,edge.original_span,edge.method,edge.confidence)
def _canonical(entity,trace,left_edge=None):
 best=(0.0,entity)
 for doc in trace.get('docs',[]):
  title=doc.split('\n',1)[0].strip();binding=bind_entities(entity,title,left_edge,{'source_title':title})
  score=binding.confidence if binding.decision=='MATCH' else 0.0
  if score>best[0]:best=(score,title)
 return best[1],best[0]

def evidence_edges(question,trace,relations):
 base=all_claims(question,trace);extra=[_to_claim(x) for x in recover_query_conditioned_edges(trace,relations)]
 output=[];seen=set()
 for claim in base+extra:
  key=(claim.subject.casefold(),canonical_predicate(claim.predicate),claim.object.casefold(),claim.source_doc_id,claim.source_span)
  if key not in seen:seen.add(key);output.append(claim)
 return output

def follow_bridge(anchor,relations,claims,trace,prefix='b0',beam=40):
 states=[{'entity':anchor,'edges':[],'score':1.0,'aliases':[]}]
 for step,relation in enumerate(relations):
  relation=canonical_predicate(relation);expanded=[]
  for state in states:
   for claim in claims:
    if canonical_predicate(claim.predicate)!=relation:continue
    binding=bind_entities(state['entity'],claim.subject,state['edges'][-1] if state['edges'] else None,
                          {'source_title':claim.source_title,'subject':claim.subject,'predicate':claim.predicate,'object':claim.object})
    similarity=1.0 if binding.decision=='MATCH' else entity_score(state['entity'],claim.subject)
    reverse=0.0
    if relation in {'spouse','sibling'}:
     reverse_binding=bind_entities(state['entity'],claim.object,state['edges'][-1] if state['edges'] else None,
                                   {'source_title':claim.source_title})
     reverse=1.0 if reverse_binding.decision=='MATCH' else entity_score(state['entity'],claim.object)
    if max(similarity,reverse)<.72:continue
    subject,obj=(claim.subject,claim.object) if similarity>=reverse else (claim.object,claim.subject)
    edge=_edge(subject,obj,claim,prefix,step)
    signature=(edge['document_id'],edge['predicate'],edge['original_span'])
    if any((x['document_id'],x['predicate'],x['original_span'])==signature for x in state['edges']):continue
    canonical,alias_score=_canonical(obj,trace,edge)
    expanded.append({'entity':canonical,'edges':state['edges']+[edge],
     'score':state['score']*max(similarity,reverse)*claim.confidence*(.9+.1*alias_score),
     'aliases':state['aliases']+[{'surface':obj,'canonical':canonical,'score':alias_score}]})
  expanded.sort(key=lambda x:(x['score'],len(x['edges'])),reverse=True);states=[];seen=set()
  for row in expanded:
   key=(row['entity'].casefold(),tuple((x['predicate'],x['document_id']) for x in row['edges']))
   if key not in seen:seen.add(key);states.append(row)
   if len(states)>=beam:break
  if not states:break
 return [x for x in states if len(x['edges'])==len(relations)]

def recover_dependency_plans(question,trace,top_k=40):
 operations=operation_candidates(question);anchors=mentioned_anchors(question,trace);plans=[]
 all_relations=[r for op in operations for branch in op.get('relation_chains',[]) for r in branch]
 claims=evidence_edges(question,trace,all_relations)
 for operation in operations:
  if operation.get('arity')!=1:continue
  relations=operation['relation_chains'][0]
  if len(relations)<2:continue
  for anchor in anchors[:8]:
   for state in follow_bridge(anchor['surface'],relations,claims,trace,'b0'):
    branch={'anchor':anchor['surface'],'relations':relations,'edges':state['edges'],'output':state['entity'],'complete':True,
            'bridge_aliases':state['aliases']}
    plan={'version':VERSION,'operation':operation,'anchors':[anchor],'branches':[branch],'complete':True,
          'evidence_supported':True,'score':round(operation['confidence']*state['score'],8),'runtime_gold_access':False,
          'candidate_source':'QUERY_CONDITIONED_BRIDGE_V4'}
    clean=_clean_conclusion(operation,[branch]);plan['observable_clean_conclusion']=clean
    plan['alternative']=_alternative(operation,[branch],clean,claims);plan['confidence_tier']=_confidence(plan);plans.append(plan)
 plans.sort(key=lambda x:x['score'],reverse=True);output=[];seen=set()
 for plan in plans:
  signature=tuple((e['predicate'],e['subject'].casefold(),e['object'].casefold(),e['document_id']) for e in plan['branches'][0]['edges'])
  if signature not in seen:seen.add(signature);output.append(plan)
  if len(output)>=top_k:break
 return {'version':VERSION,'question':question,'anchors':anchors,'claims':len(claims),'candidate_plans':output,
         'selected':output[0] if output else None,'candidate_count':len(output),'runtime_gold_access':False}
