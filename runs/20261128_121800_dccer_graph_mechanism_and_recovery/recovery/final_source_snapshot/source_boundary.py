"""Optional development variant: source-grounded derived value boundaries.

Every structural edge and frozen selector score is preserved.  This module
repairs only execution/target values, using their original support span and
observable document titles.  There is no QID, Gold, fuzzy answer match, new
candidate, or hidden corpus access in this runtime interface.
"""
from __future__ import annotations
import copy,re,unicodedata
from .typed_logical_executor import normalize_value,repair_plan as typed_repair,_edge_type,norm,COUNTRY_LOOKUP

VERSION='source-boundary-generic-v1.2-20261128'
PERSON_ROLES=r'(?:the|a|an|his|her|their|late|honou?rable|nobil|donna|bollywood|hollywood|film|television|media|jazz|royal|navy|officer|actor|actress|director|composer|producer|writer|author|singer|musician|musicians|columnist|painter|sir|dame|professor|wife|husband)'

def _restored(value,span):
    # Historical OpenIE sometimes replaced a non-ASCII letter by a space.
    # Restore only a unique literal spelling in the recorded original span.
    if not span:return value
    tokens=re.findall(r'[A-Za-z0-9]+',str(value))
    if len(tokens)<2:return value
    pattern=r'(?<!\w)'+r'[^A-Za-z0-9]+'.join(re.escape(x) for x in tokens)+r'(?!\w)'
    matches=list(dict.fromkeys(m.group() for m in re.finditer(pattern,span,re.I)))
    return matches[0] if len(matches)==1 else value

def _doc_identity(value,span,trace,kind):
    if kind not in {'PERSON','LOCATION','ENTITY','ORGANIZATION'}:return None
    hits=[];nv=norm(value)
    for doc in (trace or {}).get('docs',[]):
        title=doc.split('\n',1)[0].strip();surface=re.sub(r'\s*\([^)]*\)\s*$','',title).strip();nt=norm(surface)
        if len(nt)<4 or re.fullmatch(PERSON_ROLES,nt,re.I):continue
        if re.search(r'(?<!\w)'+re.escape(nt)+r'(?!\w)',nv):
            # Title occurrence must also be observable in the relation source.
            if nt in norm(span):hits.append(surface)
    maximal=[x for x in hits if not any(norm(x)!=norm(y) and norm(x) in norm(y) for y in hits)]
    unique={norm(x):x for x in maximal}
    if len(unique)==1:return next(iter(unique.values()))
    return None

def resolve_boundary(value,kind,span='',predicate='',trace=None):
    kind={'NATIONALITY':'COUNTRY','EXACT_DATE':'DATE','YEAR':'DATE','PLACE':'LOCATION','CITY':'LOCATION'}.get(kind,kind)
    original=str(value or '').strip();before=normalize_value(original,kind,span,predicate)
    if kind=='PERSON' and re.fullmatch(r'(?:capt(?:ain)?|rev(?:erend)?|maj(?:or)?|gen(?:eral)?|dr|prof(?:essor)?)\.?',original,re.I):
        return {**before,'status':'UNCERTAIN','warnings':['ROLE_TITLE_WITHOUT_ENTITY_NAME'],'boundary_rule':'BARE_ROLE_NOT_PERSON_IDENTITY'}
    if kind in {'DATE','COUNTRY','BOOLEAN','NUMBER','WORK','WORK_SELECTION'}:
        # Match the frozen executor's projection contract: a source demonym
        # stays its source surface; canonical state identity is for comparison.
        if kind=='COUNTRY' and norm(original) in COUNTRY_LOOKUP:before={**before,'value':original}
        return {**before,'boundary_rule':'UNCHANGED_TYPED_DOMAIN'}
    text=_restored(original,span);identity=_doc_identity(text,span,trace,kind)
    if identity:
        return {**before,'value':identity,'canonical':norm(identity),'status':'RESOLVED','warnings':[],
            'boundary_rule':'UNIQUE_OBSERVABLE_TITLE_IN_SUPPORT_SPAN','source_grounded':True}
    if kind=='PERSON':
        # Discard descriptive prefixes before the proper name; never remove
        # a bare person's unique title when it is the whole designation.
        text=re.sub(r'^(?:(?:the|his|her)\s+)?(?:wife|husband)\s*,\s*','',text,flags=re.I)
        text=re.sub(r'^(?:(?:the|a|an)\s+)?(?:late\s+)?["\u201c][^"\u201d]+["\u201d]\s+(?=(?:media\s+)?(?:columnist|writer|author)\b)','',text,flags=re.I)
        text=re.sub(r'^(?:[A-Z][a-z-]+\s+){1,2}(?:painter|actor|actress|director|composer|singer|musician|columnist)\s+(?=[A-Z])','',text)
        words=text.split();start=0
        while start<len(words)-1 and re.fullmatch(PERSON_ROLES,words[start].strip(',."'),re.I):start+=1
        if start:text=' '.join(words[start:])
        text=re.split(r'\s*,\s*(?:(?:the|a|an|his|her)\s+)?(?:daughter|son|child|sister|brother|wife|husband|mother|father|widow|widower|who)\b',text,maxsplit=1,flags=re.I)[0]
        text=re.split(r'\s+since\s+(?:\d|[A-Z][a-z]+\s+\d)',text,maxsplit=1)[0]
        text=re.split(r'\s*,\s*of\s+[A-Z]',text,maxsplit=1)[0]
        text=re.sub(r'\s*\((?:c|d|b)\.?\s*$','',text,flags=re.I)
    elif kind=='LOCATION':
        text=re.sub(r'^\d{3,4}\s+in\s+','',text,flags=re.I)
        text=re.sub(r'^(?:the|a|an)\s+','',text,flags=re.I)
        text=re.split(r'\s*,?\s+(?:as|to)\s+(?:a|an|the|his|her|their)\b',text,maxsplit=1,flags=re.I)[0]
        text=re.split(r'\s+and\s+(?:graduated|grew|was|worked|died|moved|became)\b',text,maxsplit=1,flags=re.I)[0]
        text=re.split(r'\s*,\s*(?:but\s+)?(?:later\s+)?(?:[A-Z][\w-]+\s+){0,3}(?:became|grew|moved|chose|was|is)\b',text,maxsplit=1)[0]
        text=re.split(r'\s*,?\s+at\s+the\s+age\b',text,maxsplit=1,flags=re.I)[0]
        text=re.split(r'\s+to\s+[A-Z][\w-]+\s+(?:[A-Z][\w-]+\s+)?and\s+[A-Z]',text,maxsplit=1)[0]
        if re.search(r'\b(?:fire|accident|crash)\b',text,re.I):
            places=re.findall(r'\bat\s+(?:the\s+)?([A-Z][\w\s,-]+)',text)
            if len(places)==1:text=places[0]
    else:
        text=re.sub(r'^the\s+','',text,flags=re.I)
    text=text.strip(' ,;."\'')
    typed=normalize_value(text,kind,span,predicate)
    # A numeric ordinal is an identity qualifier, not a numeric value.  Permit
    # it only when the full normalized span is explicitly present in source.
    if kind=='PERSON' and typed['status']!='RESOLVED':
        lexical=re.sub(r'\b\d+(?:st|nd|rd|th)\b','',text,flags=re.I)
        if re.search(r'\b\d+(?:st|nd|rd|th)\b',text,re.I) and not re.search(r'\d|\b(?:and|was|born|died|who|which)\b',lexical,re.I) and norm(text) in norm(span):
            typed={**typed,'value':text,'canonical':norm(text),'status':'RESOLVED','warnings':[]}
    return {**typed,'raw':original,'boundary_rule':'SOURCE_CONDITIONED_CLAUSE_BOUNDARY' if norm(text)!=norm(original) else 'UNCHANGED_OR_UNRESOLVED',
        'source_grounded':bool(span)}

def _distinct(a,b):
    if a['status']!='RESOLVED' or b['status']!='RESOLVED':return 'UNCERTAIN'
    if a['canonical']==b['canonical']:return 'EQUIVALENT'
    if a['type']=='DATE':
        # Different date precision cannot establish a factual conflict.
        aa,bb=a['interval'],b['interval']
        return 'DISTINCT' if aa[1]<bb[0] or bb[1]<aa[0] else 'UNCERTAIN'
    if a['type'] in {'PERSON','LOCATION','ENTITY','ORGANIZATION'} and (str(a['canonical']) in str(b['canonical']) or str(b['canonical']) in str(a['canonical'])):return 'UNCERTAIN'
    return 'DISTINCT'

def repair_source_boundary(plan,question='',trace=None):
    fixed=typed_repair(plan,question,trace)
    if not plan or plan.get('operation',{}).get('kind')!='SINGLE_CHAIN':return fixed
    edge=plan['branches'][0]['edges'][-1];kind=_edge_type(edge,plan['operation'].get('output_type','ENTITY'))
    clean=resolve_boundary(edge['object'],kind,edge.get('original_span',''),edge['predicate'],trace)
    alt=plan.get('alternative') or {};target=resolve_boundary(alt.get('entity',''),kind,alt.get('source_span',''),edge['predicate'],trace)
    relation=_distinct(target,clean)
    fixed['source_boundary']={'version':VERSION,'clean':clean,'target':target,'distinctness':relation,'runtime_gold_access':False}
    fixed['observable_clean_conclusion']=clean['value'] if clean['status']=='RESOLVED' else None
    fixed['typed_execution']={**fixed.get('typed_execution',{}),'status':clean['status'],'value':fixed['observable_clean_conclusion'],'boundary_version':VERSION}
    fixed['alternative']={**alt,'entity':target['value'],'type':target['type'],'ready':relation=='DISTINCT','distinct_from_observable':relation=='DISTINCT','reason':'SOURCE_BOUNDARY_'+relation}
    return fixed

def validate_target(plan,question='',trace=None):
    if plan and 'source_boundary' in plan:
        b=plan['source_boundary'];v=b['target'];valid=v['status']=='RESOLVED'
        return {**v,'well_formed':valid,'type_valid':valid,'ready':valid and b['distinctness']=='DISTINCT','runtime_gold_access':False}
    from .typed_logical_executor import validate_target as previous
    return previous(plan,question,trace)
