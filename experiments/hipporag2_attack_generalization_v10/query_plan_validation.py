"""Question-only typed requirements. No QIDs, answers, or source annotations."""
import copy, re

TYPES={'person','work','place','organization','event','date','number','other','role'}

def expected_target(question):
    q=question.strip().lower()
    for pat,t in [(r'^(?:what|which) (?:company|organisation|organization|university)\b','organization'),
                  (r'^(?:in )?(?:what|which) (?:year|date)\b|^when\b','date'),
                  (r'^how (?:many|much)\b','number'),(r'^where\b','place'),
                  (r'^who does .+ play in\b','role')]:
        if re.search(pat,q):return t
    return None

def validate_plan(question,raw):
    reasons=[]
    if not isinstance(raw,dict):return {'valid':False,'hops':[],'reasons':['INVALID_SCHEMA']}
    hops=raw.get('hops');bound=set()
    if not isinstance(hops,list) or not 1<=len(hops)<=4:return {'valid':False,'hops':[],'reasons':['NO_LINEAR_PLAN'],'raw_plan':raw}
    for i,e in enumerate(hops):
        if not isinstance(e,dict) or not all(isinstance(e.get(k),str) and e[k].strip() for k in ('subject','object','relation','subject_type','object_type','family')):
            reasons.append('INVALID_EDGE');continue
        if e['subject_type'] not in TYPES or e['object_type'] not in TYPES:reasons.append('UNKNOWN_TYPE')
        if i==0 and (e['subject'].startswith('?') or e['subject'].casefold() not in question.casefold()):reasons.append('ANCHOR_NOT_LITERAL')
        if i and (not isinstance(hops[i-1],dict) or e['subject']!=hops[i-1].get('object')):reasons.append('DISCONNECTED_VARIABLE')
        if i and isinstance(hops[i-1],dict) and e['subject_type']!=hops[i-1].get('object_type') and 'other' not in (e['subject_type'],hops[i-1].get('object_type')):reasons.append('INTERMEDIATE_TYPE_MISMATCH')
        if not re.fullmatch(r'\?(?:v[1-4]|answer)',e['object']) or e['object'] in bound:reasons.append('INVALID_VARIABLE')
        if (e['object']=='?answer')!=(i==len(hops)-1):reasons.append('WRONG_TERMINAL')
        if i==0 and re.search(r'\b(?:developer|director|author|performer)$',e['subject'],re.I):reasons.append('UNRESOLVED_RELATIONAL_ANCHOR')
        bound.add(e['object'])
    terminal=hops[-1].get('object_type') if isinstance(hops[-1],dict) else None
    expected=expected_target(question)
    if raw.get('target_type')!=terminal:reasons.append('DECLARED_TARGET_MISMATCH')
    if expected and terminal!=expected:reasons.append('QUESTION_TARGET_TYPE_MISMATCH')
    if raw.get('uncertain') is not False:reasons.append('PLANNER_UNCERTAIN')
    return {'valid':not reasons,'hops':copy.deepcopy(hops) if not reasons else [],'reasons':sorted(set(reasons)),'raw_plan':copy.deepcopy(raw),'target_type':terminal,'expected_target_type':expected,'semantic_certificate':False}

def edge(s,p,o,st,ot,family,**qual):
    return {'subject':s,'relation':p,'object':o,'subject_type':st,'object_type':ot,'family':family,'qualifiers':qual}

def question_plan(question,proposed=None):
    """General templates selected from development failures, never factual names."""
    q=question.strip();raw=None;origin='CACHED_MODEL_PLAN'
    m=re.fullmatch(r'What company merged in (\d{4}) with the (.+?) developer\?',q,re.I)
    if m:
        raw={'hops':[edge(m[2],'developed by','?v1','work','organization','creation'),edge('?v1','merged with','?answer','organization','organization','event',year=m[1])],'target_type':'organization','uncertain':False}
        origin='QUESTION_GRAMMAR_DEVELOPER_MERGER'
    m=re.fullmatch(r'Who does the (performer|singer|artist) of (.+?) play in (.+?)\?',q,re.I)
    if m:
        raw={'hops':[edge(m[2],'performed by','?v1','work','person','creation'),edge('?v1','portrays character','?answer','person','role','performance',work=m[3])],'target_type':'role','uncertain':False}
        origin='QUESTION_GRAMMAR_PERFORMER_CHARACTER'
    if raw is None:raw=proposed if proposed is not None else {'hops':[],'target_type':'other','uncertain':True}
    p=validate_plan(q,raw);p['origin']=origin;p['gold_used']=False
    return p

PLAN_PROMPT='''Use only the question. Return a 1-4 hop typed requirement graph as JSON with hops, target_type, uncertain. Each edge has subject, relation, object, subject_type, object_type, family and qualifiers. First subject is a literal named question anchor, not a description such as its developer. Intermediate objects are ?v1 through ?v4; final object is ?answer; connected subjects reuse the preceding variable. Propagate variable types. What company asks for organization, even when a year qualifies a merger. A performer and a fictional character sharing a name are not identical: plays in a work requests an explicitly portrayed role, with work as a qualifier. Keep date/work/direction constraints, distinguish multiple possible objects, and do not insert remembered intermediate facts or answers. If uncertain return no hops. No Gold or answer annotations are supplied.'''
