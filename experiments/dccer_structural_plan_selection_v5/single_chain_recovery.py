"""Bounded, source-only repair of missing single-chain dependencies.

V4 is unchanged.  This module supplements source sentence segmentation, role
coordination and explicit document aliases, retaining every previous plan.
"""
from __future__ import annotations
import copy,re
from dataclasses import asdict
from experiments.dccer_evidence_dependency_recovery_v4.query_conditioned_evidence_recovery import (
    query_dependency_operations,recover_claims,_plan_signature,infer_terminal_relation,_output_type)
from experiments.dccer_evidence_dependency_recovery_v4.bridge_entity_recovery import follow_bridge
from experiments.dccer_generalized_dependency_planning.generalized_planner import (
    mentioned_anchors,_clean_conclusion,_alternative,_confidence)
from experiments.sgdpc_open_pattern_candidate_generation.evidence import EvidenceClaim
from experiments.sgdpc_open_pattern_candidate_generation.ontology import canonical_predicate
from experiments.native_v2_provenance_dependency.algorithm import norm

VERSION='dccer-v5-single-chain-source-repair-20261128'
DATE=r'(?:\d{1,2}\s+[A-Z][a-z]+\s+\d{3,4}|[A-Z][a-z]+\s+\d{1,2},?\s+\d{3,4}|\b\d{3,4}\b)'

def source_sentences(body):
    """Do not split initials or Mr./Dr./Jr. inside an entity name."""
    protected=re.sub(r'\b([A-Z])\.(?=\s)',lambda m:m.group(1)+'\u2024',body)
    protected=re.sub(r'\b(Mr|Mrs|Ms|Dr|Jr|Sr|St)\.(?=\s)',lambda m:m.group(1)+'\u2024',protected)
    return [x.replace('\u2024','.').strip() for x in re.split(r'(?<=[.!?])\s+(?=[A-Z"“])',protected) if x.strip()]

def base_name(value):
    return re.sub(r'\s*\([^)]*\)\s*',' ',value).strip()

def lead_aliases(doc):
    title,_,body=doc.partition('\n');out=[title,base_name(title)]
    lead=re.match(r'^\s*["“]?([^\n()]{2,100}?)(?=\s*\(|\s+(?:is|was|were|ruled|also known)\b)',body)
    if lead:
        value=lead.group(1).strip(' ,"“”')
        if len(value.split())<=12:out.append(value)
    # Explicit alias phrases, never an arbitrary surname similarity.
    for m in re.finditer(r'(?:known (?:professionally )?as|stage name|sometimes spelled|also known as)\s+([^,();.]+)',body[:800],re.I):
        value=m.group(1).strip(' "“”')
        if 1<=len(value.split())<=8:out.append(value)
    return list(dict.fromkeys(x for x in out if x))

def name_values(fragment,aliases):
    """Extract independently observable entity spans; preserve initials."""
    fragment=re.split(r'\s+(?:who|which|where|about|while|from which|and (?:written|produced|released|was|is|lives|had))\b',fragment,1,flags=re.I)[0]
    fragment=re.split(r'\s+(?:on|in)\s+(?=\d|January|February|March|April|May|June|July|August|September|October|November|December)',fragment,1)[0]
    fragment=re.sub(r'\([^)]*\)',' ',fragment)
    found=[]
    # A known document entity literally mentioned in the role argument is
    # stronger than a long argument phrase. Require a token-boundary match.
    for alias,canonical in aliases:
        m=re.search(r'(?<!\w)'+re.escape(alias)+r'(?!\w)',fragment,re.I)
        if m:found.append((m.start(),-(m.end()-m.start()),alias,canonical))
    occupied=[];values=[]
    for pos,neglen,alias,canonical in sorted(found):
        end=pos-neglen
        if any(pos>=a and end<=b for a,b in occupied):continue
        occupied.append((pos,end));values.append((alias,canonical))
    if values:return values[:8]
    for part in re.split(r'\s+and\s+|,\s*(?=[A-Z][a-z]+\s+[A-Z])',fragment):
        part=re.sub(r'^(?:(?:a|an|the|future|former|then)\s+)*(?:(?:radio|film|television)\s+)?(?:actor(?:/writer/director)?|actress|director|composer|Representative|Governor)\s+','',part,flags=re.I)
        part=re.sub(r'\s+',' ',part).strip(' ,.;:"“”')
        if 1<=len(part.split())<=10 and re.search(r'[A-ZÀ-ž]',part) and not re.match(r'^(?:him|her|his|their|and)\b',part,re.I):values.append((part,part))
    return values[:8]

def supplemental_claims(question,trace):
    docs=trace.get('docs',[]);ids=trace.get('doc_ids',[])
    aliases=[(alias,doc.split('\n',1)[0]) for doc in docs for alias in lead_aliases(doc) if len(alias)>2]
    claims=[]
    def add(subject,rel,obj,did,title,span,method,confidence=.86):
        obj=re.sub(r'\s+',' ',obj).strip(' ,.;:"“”')
        if not obj or len(obj)>180:return
        claims.append(EvidenceClaim(subject,canonical_predicate(rel),obj,did,title,span,method,confidence))
    role_verbs={'director':'directed','composer':'composed','author':'written','founder':'founded|established','creator':'created','performer':'recorded|performed|sung'}
    for i,doc in enumerate(docs):
        title,_,body=doc.partition('\n');did=ids[i] if i<len(ids) else '';alias=lead_aliases(doc)
        subjects=list(dict.fromkeys([title]+alias[2:3]))
        work_song=bool(re.search(r'\b(?:song|single|album|composition|piece)\b',body[:300],re.I))
        for span in source_sentences(body):
            for rel,verb in role_verbs.items():
                pattern=rf'\b(?:{verb})(?:\s+and\s+(?:written|directed|produced|composed|created))?\s+by\s+(.+)'
                for match in re.finditer(pattern,span,re.I):
                    for value,canonical in name_values(match.group(1),aliases):
                        for subject in subjects:
                            add(subject,rel,value,did,title,span,'v5_coordinated_role')
                            if canonical!=value:add(subject,rel,canonical,did,title,span,'v5_explicit_title_alias',.84)
                if rel=='composer' and work_song:
                    match=re.search(r'\bwritten\s+by\s+(.+)',span,re.I)
                    if match:
                        for value,canonical in name_values(match.group(1),aliases):add(title,rel,value,did,title,span,'v5_song_writing_role',.81)
            for rel,pattern in (
                ('director',r'\bfilm\s+by\s+(?:filmmaker\s+)?(.+)'),
                ('performer',r'\b(?:song|single|album)\s+(?:recorded\s+)?by\s+(.+)'),
                ('composer',r'\b(?:music|musical score|score)\s+by\s+(.+)'),
                ('spouse',r'\bmarried\s+(?:to\s+)?(.+)'),
                ('spouse',r'\b(?:his|her|then[- ]?)\s*(?:husband|wife)(?:\s+and\s+[^,]+)?\s*,\s*(.+)'),
                ('spouse',r'\b(?:wife|husband)\s+of\s+(?:[^,]+,\s*)?(.+)'),
                ('father',r'\b(?:only\s+)?son\s+of\s+(.+)'),
                ('father',r"\bfather\s*,\s*(.+)"),
            ):
                match=re.search(pattern,span,re.I)
                if match:
                    for value,canonical in name_values(match.group(1),aliases):
                        for subject in subjects:
                            add(subject,rel,value,did,title,span,'v5_argument_boundary')
                            if canonical!=value:add(subject,rel,canonical,did,title,span,'v5_explicit_title_alias',.84)
            for predicate,event in [('place_of_birth','born'),('place_of_death','died')]:
                m=re.search(rf'\b{event}\s+(?:and raised\s+)?(?:(?:on\s+)?{DATE}\s*[,;]?\s*)?(?:in\s+|,\s*)([^.;)]+)',span,re.I)
                if m:
                    value=re.split(r'\s*[-–—]\s*(?:died|\d)|,\s*(?:he|she)\b|\s+and\s+(?:died|became)\b',m.group(1),1,flags=re.I)[0]
                    for subject in subjects:add(subject,predicate,value,did,title,span,'v5_event_location')
            date_range=re.search(rf'\((?:born\s+)?({DATE})\s*[–—-]\s*({DATE})\)',span)
            if date_range:
                for subject in subjects:
                    add(subject,'date_of_birth',date_range.group(1),did,title,span,'v5_date_range',.9)
                    add(subject,'date_of_death',date_range.group(2),did,title,span,'v5_date_range',.9)
    return claims

def recover(question,trace,existing_planner):
    """Return V4 candidates plus bounded additional plans; never modify input."""
    operations=query_dependency_operations(question)
    # Strip document titles before reading query roles: '(author)' in an
    # anchor label must not override the actual possessive spouse dependency.
    skeleton=question
    for doc in sorted(trace.get('docs',[]),key=len,reverse=True):
        title=doc.split('\n',1)[0]
        skeleton=re.sub(re.escape(title),' ENTITY ',skeleton,flags=re.I)
    repaired=query_dependency_operations(skeleton)
    for op in repaired:
        if op['kind']=='SINGLE_CHAIN' and sum(map(len,op['relation_chains']))>=2 and op not in operations:operations.append(op)
    terminal=infer_terminal_relation(skeleton)
    if terminal and re.search(r'\bcreator\b',skeleton,re.I):
        operations.append({'kind':'SINGLE_CHAIN','operator':'PROJECT','arity':1,'relation_chains':[['creator',terminal]],'output_type':_output_type(question,terminal),'confidence':.90,'mode':'V5_CREATOR_ROLE'})
    claims=recover_claims(question,trace,operations)+supplemental_claims(question,trace)
    anchors=mentioned_anchors(question,trace);new=[]
    for operation in operations:
        if operation['kind']!='SINGLE_CHAIN' or operation['arity']!=1:continue
        relations=operation['relation_chains'][0]
        if len(relations)<2:continue
        for anchor in anchors[:8]:
            for state in follow_bridge(anchor['surface'],relations,claims,trace,'v5sc',beam=48):
                branch={'anchor':anchor['surface'],'relations':relations,'edges':state['edges'],'output':state['entity'],'complete':True,'bridge_aliases':state['aliases']}
                plan={'version':VERSION,'operation':operation,'anchors':[anchor],'branches':[branch],'complete':True,'evidence_supported':True,
                      'score':round(operation['confidence']*state['score'],8),'runtime_gold_access':False,'candidate_source':'SINGLE_CHAIN_SOURCE_REPAIR_V5'}
                clean=_clean_conclusion(operation,[branch]);plan['observable_clean_conclusion']=clean
                plan['alternative']=_alternative(operation,[branch],clean,claims);plan['confidence_tier']=_confidence(plan);new.append(plan)
    new.sort(key=lambda p:(p['confidence_tier']=='HIGH_CONFIDENCE',p['confidence_tier']=='MEDIUM_CONFIDENCE',p['score']),reverse=True)
    old=list(existing_planner.get('candidate_plans',[]));oldsign={_plan_signature(p) for p in old};novel=[]
    for p in new:
        sig=_plan_signature(p)
        if sig not in oldsign:oldsign.add(sig);novel.append(p)
    # Return supplemental candidates separately. The caller freezes the finite
    # old/new budget; no prior candidate is deleted or reordered here.
    merged=old+novel[:40]
    out=dict(existing_planner);out.update({'version':VERSION,'candidate_plans':merged,'candidate_count':len(merged),
       'selected':merged[0] if merged else None,'supplemental_candidate_count':len(novel),
       'supplemental_candidates':novel[:40],'runtime_gold_access':False})
    return out
