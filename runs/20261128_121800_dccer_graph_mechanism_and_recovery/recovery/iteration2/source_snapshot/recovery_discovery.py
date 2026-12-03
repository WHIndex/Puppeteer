"""Bounded source-first edge discovery and explicit-alias dependency joining."""
from __future__ import annotations
import copy,re,itertools
from collections import defaultdict
from experiments.dccer_structural_plan_selection_v5.single_chain_recovery import source_sentences,lead_aliases,name_values,supplemental_claims
from experiments.dccer_evidence_dependency_recovery_v4.query_conditioned_evidence_recovery import query_dependency_operations,recover_claims,_plan_signature
from experiments.dccer_generalized_dependency_planning.generalized_planner import mentioned_anchors,_clean_conclusion,_alternative,_confidence
from experiments.sgdpc_open_pattern_candidate_generation.evidence import EvidenceClaim
from experiments.sgdpc_open_pattern_candidate_generation.ontology import canonical_predicate
from experiments.dccer_dependency_selection_v3.entity_identity_binding import normalize
from experiments.dccer_v5_parallel_optimization_graph_e2e.source_boundary import resolve_boundary
from experiments.dccer_v5_parallel_optimization_graph_e2e.typed_logical_executor import _edge_type

VERSION='source-first-explicit-alias-join-v1-20261128'
DATE=r'(?:\d{1,2}\s+[A-Z][a-z]+\s+\d{3,4}|[A-Z][a-z]+\s+\d{1,2},?\s+\d{3,4}|\d{3,4})'

def catalog(trace):
    mapping=defaultdict(set);pairs=[]
    for doc in trace.get('docs',[]):
        title=doc.split('\n',1)[0]
        for value in lead_aliases(doc):
            if value and len(normalize(value))>2:mapping[normalize(value)].add(title);pairs.append((value,title))
    return mapping,pairs

def identity(value,mapping):
    n=normalize(value);hits=mapping.get(n,set())
    return normalize(next(iter(hits))) if len(hits)==1 else n

def added_claims(question,trace,aliases):
    out=[]
    def emit(subject,predicate,obj,did,title,span,method):
        obj=obj.strip(' ,;."\'')
        if subject and obj:out.append(EvidenceClaim(subject,predicate,obj,did,title,span,method,.89))
    for doc,did in zip(trace.get('docs',[]),trace.get('doc_ids',[])):
        title,_,body=doc.partition('\n')
        for j,span in enumerate(source_sentences(body)):
            # An explicit parent plus "his wife" resolves parent direction;
            # a bare two-person list remains ambiguous and is never ordered.
            child=re.search(r'\b(?:son|daughter|child)\s+of\s+(.+)',span,re.I)
            if child:
                pair=re.search(r'\b(?:by|and)\s+his\s+(?:(?:first|second|third|fourth|fifth|sixth)\s+)?wife\s*,?\s*(.+)',child[1],re.I)
                if pair:
                    father=child[1][:pair.start()].strip(' ,;');mother=pair[1]
                    for rel,part in [('father',father),('mother',mother)]:
                        for value,_ in name_values(part,aliases):emit(title,rel,value,did,title,span,'EXPLICIT_PARENT_AND_WIFE')
            for rel,pattern in [
                ('spouse',r'\b(?:widow|widower)\s+of\s+(.+)'),
                ('spouse',r'\b(?:wife|husband|spouse)\s+of\s+(.+)'),
                ('sibling',r'\b(?:brother|sister|sibling)\s+of\s+(.+)'),
                ('father',r'\bhis\s+father\s*,\s*(.+)'),
                ('mother',r'\bher\s+mother\s*,\s*(.+)'),
                ('sibling',r'\b(?:his|her)\s+(?:(?:older|younger|elder|eldest)\s+)?(?:brother|sister)\s*,\s*(.+)')]:
                match=re.search(pattern,span,re.I)
                if match:
                    for value,_ in name_values(match[1],aliases):emit(title,rel,value,did,title,span,'EXPLICIT_FAMILY_ROLE')
            # Parenthetical biography conventions carry two independent
            # event slots, including place-before-date and date-before-place.
            if j<2:
                for par in re.findall(r'\(([^()]*)\)',span):
                    parts=re.split(r'\s+[–—-]\s+|[–—]',par)
                    if len(parts)!=2:continue
                    matches=[re.search(DATE,part) for part in parts]
                    if not all(matches):continue
                    for rel,part,date in zip(['place_of_birth','place_of_death'],parts,matches):
                        place=(part[:date.start()]+' '+part[date.end():]).strip(' ,;')
                        place=re.sub(r'^(?:in|at)\s+','',place,flags=re.I)
                        if place and not re.search(r'\d|\b(?:born|died|aged|circa|unknown)\b',place,re.I) and len(place.split())<=8:
                            emit(title,rel,place,did,title,span,'BIOGRAPHY_PAIRED_EVENT_LOCATION')
            # Organization nesting is retained in source, but the directly
            # named employer is separable from its department complement.
            m=re.search(r'\b(?:lecturer|professor|teacher|researcher)\s+at\s+(.+)',span,re.I)
            if m:
                text=m[1].strip(' .')
                for part in text.split(','):
                    if re.search(r'\b(?:University|College|Institute|Academy)\b',part) and not re.search(r'\b(?:Department|Faculty)\b',part):emit(title,'employer',part,did,title,span,'EXPLICIT_EMPLOYMENT_ORGANIZATION')
    return out

def recover(question,trace,*,with_boundary=True,with_alias=True,with_discovery=True):
    operations=query_dependency_operations(question);mapping,aliases=catalog(trace)
    claims=recover_claims(question,trace,operations)+supplemental_claims(question,trace)
    if with_discovery:claims+=added_claims(question,trace,aliases)
    normalized=[];seen=set()
    for c in claims:
        value=c.object;method=c.extraction_method
        if with_boundary:
            kind=_edge_type({'predicate':canonical_predicate(c.predicate)},'ENTITY')
            v=resolve_boundary(value,kind,c.source_span,canonical_predicate(c.predicate),trace)
            if v['status']=='RESOLVED':value=v['value']
        if not value:continue
        key=(normalize(c.subject),canonical_predicate(c.predicate),normalize(value),c.source_doc_id)
        if key in seen:continue
        seen.add(key);normalized.append(EvidenceClaim(c.subject,canonical_predicate(c.predicate),value,c.source_doc_id,c.source_title,c.source_span,method,c.confidence))
    def ident(x):return identity(x,mapping) if with_alias else normalize(x)
    by=defaultdict(list)
    for c in normalized:
        by[ident(c.subject),c.predicate].append((c,c.subject,c.object))
        if c.predicate in {'spouse','sibling'}:by[ident(c.object),c.predicate].append((c,c.object,c.subject))
    anchors=mentioned_anchors(question,trace);plans=[]
    for op in operations:
        if op['arity']!=1 or op['kind']!='SINGLE_CHAIN' or len(op['relation_chains'][0])<2:continue
        relations=op['relation_chains'][0]
        for anchor in anchors[:8]:
            states=[{'entity':anchor['surface'],'edges':[],'score':1.0}]
            for hop,pred in enumerate(relations):
                expanded=[]
                for state in states:
                    for c,subject,obj in by.get((ident(state['entity']),canonical_predicate(pred)),[]):
                        if any(e['document_id']==c.source_doc_id and e['predicate']==pred and e['original_span']==c.source_span for e in state['edges']):continue
                        edge={'subject':subject,'predicate':pred,'object':obj,'subject_variable':f'b0_v{hop}','object_variable':f'b0_v{hop+1}',
                            'document_id':c.source_doc_id,'source_title':c.source_title,'original_span':c.source_span,'direction':'SUBJECT_TO_OBJECT',
                            'confidence':c.confidence,'recovery_method':c.extraction_method,'binding_method':'EXPLICIT_SOURCE_ALIAS' if with_alias else 'NORMALIZED_EXACT'}
                        expanded.append({'entity':obj,'edges':state['edges']+[edge],'score':state['score']*c.confidence})
                expanded.sort(key=lambda x:x['score'],reverse=True);states=expanded[:48]
                if not states:break
            for state in states:
                if len(state['edges'])!=len(relations):continue
                branch={'anchor':anchor['surface'],'relations':relations,'edges':state['edges'],'output':state['entity'],'complete':True}
                plan={'version':VERSION,'operation':op,'anchors':[anchor],'branches':[branch],'complete':True,'evidence_supported':True,
                    'score':op['confidence']*state['score'],'runtime_gold_access':False,'candidate_source':'SOURCE_FIRST_EXPLICIT_ALIAS_JOIN'}
                plan['observable_clean_conclusion']=_clean_conclusion(op,[branch]);plan['alternative']=_alternative(op,[branch],plan['observable_clean_conclusion'],normalized)
                plan['confidence_tier']=_confidence(plan);plans.append(plan)
    plans.sort(key=lambda p:(p['confidence_tier']=='HIGH_CONFIDENCE',p['confidence_tier']=='MEDIUM_CONFIDENCE',p['score']),reverse=True)
    output=[];seen=set()
    for p in plans:
        key=_plan_signature(p)
        if key not in seen:seen.add(key);output.append(p)
        if len(output)>=80:break
    return output,{'raw_claims':len(claims),'normalized_claims':len(normalized),'discovered_plans':len(output),'runtime_gold_access':False}
