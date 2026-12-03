"""Frozen question-only grammar and conservative cached-OpenIE evidence selector.

No gold IDs, answers, evaluation flags, or per-question exceptions are accepted.
True means text-grounded cached extraction, NOT an independently verified fact.
Nationality/origin descriptors are a proxy, not proof of legal citizenship.
"""
import re
import unicodedata
from functools import lru_cache
import pycountry


@lru_cache(maxsize=100000)
def norm(s):
    s=unicodedata.normalize('NFKD',s).encode('ascii','ignore').decode().lower()
    return ' '.join(re.findall(r'[a-z0-9]+',s))


@lru_cache(maxsize=100000)
def base(s):
    s=re.sub(r'\([^)]*\)','',s)
    s=re.sub(r'^(?:Profile|Background|Overview)\s*:\s*','',s,flags=re.I)
    s=re.split(r'\s+[—–]\s+',s)[0]
    return norm(s)


def entity(s):
    s=s.strip(' ,?');qual=re.findall(r'\(([^)]*)\)',s)
    typ='film' if any('film' in x.lower() for x in qual) else ('song' if any('song' in x.lower() for x in qual) else 'unspecified')
    return {'name':s,'base':base(s),'qualifiers':qual,'type':typ,
            'years':re.findall(r'\b(?:1[0-9]{3}|20[0-9]{2})\b',' '.join(qual))}


def compile_question(question):
    plan={'question':question,'status':'unsupported','roots':{},'requirements':[],'structure':None}
    def chain(label,name,relations):
        root=label+'0';plan['roots'][root]=entity(name)
        for i,rel in enumerate(relations):
            plan['requirements'].append({'id':label+str(i+1),'subject':label+str(i),'relation':rel,'object':label+str(i+1),
                'depends_on':None if i==0 else label+str(i),'hop':i+1})
    q=question.strip().rstrip('?');pairs=None;relations=None
    m=re.match(r'Are (?:both )?directors of films (.+) and (.+) from the same country$',q,re.I)
    if not m:m=re.match(r'Do both films, (.+) and (.+), have the directors who are from the same country$',q,re.I)
    if m:pairs=m.groups();relations=['director','national_descriptor']
    if not m:
        m=re.match(r'Which film has the director who died first, (.+) or (.+)$',q,re.I)
        if m:pairs=m.groups();relations=['director','death_date']
    if not m:
        m=re.match(r'Are (?:both )?(.+) and (.+?)(?: both)? (?:from the same country|of the same nationality|located in the same country)$',q,re.I)
        if m:pairs=m.groups();relations=['located_country' if 'located' in q.lower() else 'national_descriptor']
    if pairs:
        for label,name in zip(('a','b'),pairs):chain(label,name,relations)
        plan['structure']='comparison';plan['comparison']='earliest' if 'died first' in q.lower() else 'equality'
    else:
        m=re.match(r'Who is the (paternal grandmother|maternal grandfather) of (.+)$',q,re.I)
        if m:
            chain('a',m[2],['father','mother'] if m[1].lower().startswith('paternal') else ['mother','father'])
        else:
            m=re.search(r"(.+?)'s (mother|father|husband|wife)(?: die| is from)?$",q,re.I)
            if m:
                name=re.sub(r'^(?:When did|Which country|What is the date of death of)\s+','',m[1],flags=re.I)
                last='national_descriptor' if 'which country' in q.lower() else 'death_date'
                chain('a',name,[m[2].lower(),last])
            else:
                m=re.search(r'(director|composer|performer) of (?:film|song) (.+?)(?: born| die| is from| study)$',q,re.I)
                if m:
                    last='birth_place' if 'born' in q.lower() else 'education' if q.lower().endswith('study') else 'national_descriptor' if 'country' in q.lower() else 'death_place'
                    chain('a',m[2],[m[1].lower(),last])
                else:
                    m=re.search(r'(?:place of birth|place of death) of the (director|composer|performer) of (?:film|song) (.+)$',q,re.I)
                    if m:chain('a',m[2],[m[1].lower(),'birth_place' if 'birth' in q.lower() else 'death_place'])
        if plan['requirements']:plan['structure']='chain'
    if plan['requirements']:plan['status']='parsed'
    else:plan['failure']='Outside frozen chain/comparison grammar; use labelled native fallback'
    return plan


def same_name(a,b,title=''):
    if base(a)==base(b):return True
    # A short subject alias is accepted only when grounded by the full document title.
    t=base(title)
    return (base(a)==t and base(b)==base(title.split(',')[0])) or (base(b)==t and base(a)==base(title.split(',')[0]))


def identity(root,doc):
    title=doc['text'].split('\n',1)[0];first=doc['text'].split('\n',1)[-1].split('. ')[0]
    related=same_name(root['name'],title,title) or any(same_name(root['name'],t[0],title) for t in doc['triples'] if len(t)==3)
    if not related:return 'NotApplicable'
    if not root['qualifiers']:return 'True'
    # Exact qualified title is the strongest available local identity evidence.
    if norm(root['name'])==norm(title):return 'True'
    years=root['years']
    if years:
        # Film year only from explicit title or introductory "is a YEAR ... film".
        if root['type']=='film':
            observed=re.findall(r'\b(?:1[0-9]{3}|20[0-9]{2})\b',' '.join(re.findall(r'\(([^)]*film[^)]*)\)',title,re.I)))
            observed+=re.findall(r'\b((?:1[0-9]{3}|20[0-9]{2}))\s+(?:[\w-]+\s+){0,5}film\b',first,re.I)
        else:observed=re.findall(r'\b(?:1[0-9]{3}|20[0-9]{2})\b',title+' '+first)
        if observed and not set(years).issubset(observed):return 'False'
        if not set(years).issubset(observed):return 'Unknown'
    words=[w for qual in root['qualifiers'] for w in norm(qual).split() if not w.isdigit() and w not in {'of','the','born'}]
    return 'True' if all(w in norm(title+' '+first).split() for w in words) else 'Unknown'


NATIONAL=re.compile(r'\b(american|british|english|scottish|welsh|irish|french|german|thai|canadian|indian|sri lankan|polish|austrian|argentine|argentinian|brazilian|turkish|italian|spanish|portuguese|swedish|norwegian|danish|finnish|dutch|belgian|chinese|japanese|korean|australian|new zealand|russian|soviet|kenyan|south african|mexican|cuban|czech|hungarian|romanian|swiss|greek|egyptian|israeli|pakistani|bangladeshi)\b')
COUNTRIES={norm(getattr(country,field)) for country in pycountry.countries for field in ('name','official_name','common_name') if hasattr(country,field)}
COUNTRIES.update({'usa','u s a','us','u s','uk','u k'})


def relation_edge(triple,relation,loose=False):
    if len(triple)!=3:return None
    s,p,o=triple;p=norm(p);v=norm(o)
    if loose:return (s,o)
    if set(p.split())&{'not','never','no'}:return None
    if relation=='director':
        if re.search(r'(?:directed by|director is|has director)',p):return s,o
        if p in {'directed','is director of','is the director of','was director of'}:return o,s
    if relation=='composer':
        if re.search(r'(?:composed by|music by|composer is)',p):return s,o
        if p in {'composed','composed music for','is composer of'}:return o,s
    if relation=='performer':
        if re.search(r'(?:performed by|sung by|recorded by)',p):return s,o
        if p in {'performed','sang','recorded'}:return o,s
    if relation in {'mother','father'}:
        if p in {'has '+relation,relation,relation+' is'}:return s,o
        if p in {'is the '+relation+' of','is '+relation+' of','was the '+relation+' of'}:return o,s
        # "child of X" does not disclose X's gender: Unknown, no guessing.
    if relation in {'husband','wife'}:
        if p in {'has '+relation,relation+' is','was married to','is married to','married','spouse'}:return s,o
    if relation=='birth_place' and re.search(r'\b(?:born in|born at|birthplace|place of birth)\b',p) and not re.search(r'\d',v):return s,o
    if relation=='death_place' and re.search(r'\b(?:died in|died at|place of death)\b',p) and not re.search(r'\d',v):return s,o
    if relation=='death_date' and ('died' in p or 'death date' in p) and re.search(r'\b\d{3,4}\b',v):return s,o
    if relation=='education' and re.search(r'\b(?:studied|educated|attended|graduated)\b',p):return s,o
    if relation=='national_descriptor':
        if p in {'nationality','has nationality'}:return s,o
        if p in {'is from','country','country of origin','has country of origin'} and v in COUNTRIES:return s,o
        if p in {'is','was','is a','was a','is an','was an','is of'} and NATIONAL.search(v):return s,o
    if relation=='located_country' and re.search(r'\b(?:located in|country|flows through|is in)\b',p) and v in COUNTRIES:return s,o
    return None


def grounded(triple,doc):
    text=norm(doc['text']);title=doc['text'].split('\n',1)[0]
    def present(term):return norm(term) in text or base(term) in text or same_name(term,title,title)
    return present(triple[0]) and present(triple[2])


def verify(plan,docs,ablation=None):
    """Forward existential witnesses, each retains its own complete binding path."""
    bindings={k:[{'value':v['name'],'path':[],'bindings':{k:v['name']}}] for k,v in plan['roots'].items()}
    witnesses={r['id']:[] for r in plan['requirements']}
    for req in plan['requirements']:
        for doc in docs:
            for triple in doc['triples']:
                if len(triple)!=3 or not grounded(triple,doc):continue
                edge=relation_edge(triple,req['relation'],ablation=='no_relation')
                if edge is None:continue
                subj,obj=edge;title=doc['text'].split('\n',1)[0]
                parents=bindings.get(req['subject'],[])
                if ablation=='no_binding' and req['depends_on']:parents=[{'value':subj,'path':[],'bindings':{}}]
                for parent in parents:
                    if not same_name(subj,parent['value'],title):continue
                    ident=identity(plan['roots'][req['subject']],doc) if req['subject'] in plan['roots'] else 'True'
                    if ablation!='no_identity' and ident!='True':continue
                    b={**parent['bindings'],req['object']:obj}
                    witness={'value':obj,'path':parent['path']+[doc['id']],'bindings':b,'doc_id':doc['id'],
                        'triple':triple,'identity_status':ident,'support':'text-grounded cached OpenIE; extraction not independently verified'}
                    witnesses[req['id']].append(witness)
        # Dedup equivalent bindings but retain doc-level witnesses separately.
        seen=set();bindings[req['object']]=[]
        for w in witnesses[req['id']]:
            key=(norm(w['value']),tuple(sorted((k,norm(v)) for k,v in w['bindings'].items())))
            if key not in seen:bindings[req['object']].append(w);seen.add(key)
    covered=[k for k,v in witnesses.items() if v]
    return {'covered':covered,'coverage':len(covered)/len(witnesses) if witnesses else None,
            'complete':bool(witnesses) and len(covered)==len(witnesses),'witnesses':witnesses}


def select(plan,docs,budget=5,ablation=None):
    if plan['status']!='parsed':return docs[:budget],[{'status':'parse_failed_native_fallback'}]
    selected=[];used=set();trace=[]
    while len(selected)<budget:
        before=set(verify(plan,selected,ablation)['covered']);options=[]
        for i,doc in enumerate(docs):
            if doc['id'] in {d['id'] for d in selected} or doc['copy_group'] in used:continue
            status=[identity(r,doc) for r in plan['roots'].values()]
            result=verify(plan,selected+[doc],ablation);gain=len(set(result['covered'])-before)
            if gain==0 and 'False' in status and ablation!='no_identity':continue
            options.append((gain,-i,doc,result))
        if not options:break
        gain,_,doc,result=max(options,key=lambda x:(x[0],x[1]))
        selected.append(doc);used.add(doc['copy_group'])
        trace.append({'id':doc['id'],'new_verified_requirements':gain,'covered':result['covered'],
                      'role':'verified_gain' if gain else 'unverified_PPR_filler'})
    return selected,trace
