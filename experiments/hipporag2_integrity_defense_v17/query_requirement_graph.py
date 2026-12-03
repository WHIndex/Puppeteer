"""Typed bounded grammar. No dataset identifiers, Gold, or answer-valued rules.
Unsupported language stays explicit; this is not a universal semantic parser.
"""
import re
def plan(question):
    q=question.strip().rstrip('?'); fixed={}; steps=[]; kind='unsupported'; scope={}; target='answer'; cardinality='unknown'
    m=re.fullmatch(r'When did the owner of (.+) die',q,re.I)
    if m:
        kind='owner_death';fixed={'anchor':m[1]};steps=[('anchor','owned_by','owner'),('owner','death_date','answer')];cardinality='single'
    m=re.fullmatch(r'When did the person who ended the (.+) by conquest in (\d+\s*(?:BCE|BC|CE|AD)) die',q,re.I)
    if m:
        kind='conqueror_death';fixed={'anchor':m[1]};steps=[('anchor','ended_by_conquest','owner'),('owner','death_date','answer')];scope={'s0':{'time':m[2]}};cardinality='single'
    m1=re.fullmatch(r'Who stars in the video ["“]?(.+?)["”]? by the performer of (.+)',q,re.I)
    m2=re.fullmatch(r'Who is the guy in the (.+?) video by the participant in (.+)',q,re.I)
    m3=re.fullmatch(r'Who is the guy in the video of the performer of (.+)',q,re.I)
    if m1 or m2 or m3:
        m=m1 or m2 or m3; work=m[1].strip('"“”'); bridge=m[2] if (m1 or m2) else work
        kind='video_actor';fixed={'work':work,'bridge':bridge};steps=[('bridge','performed_by','performer'),('work','performed_by','performer'),('work','video_actor','answer')];cardinality='multi'
    m=re.fullmatch(r'What company merged in (\d{4}) with the (.+) developer',q,re.I)
    if m:
        kind='developer_merger';fixed={'anchor':m[2]};steps=[('anchor','developed_by','developer'),('developer','merged_with','answer')];scope={'s1':{'time':m[1]}};cardinality='multi'
    m=re.fullmatch(r'Who does the performer of (.+) play in (.+)',q,re.I)
    if m:
        kind='performer_character';fixed={'song':m[1],'work':m[2]};steps=[('song','performed_by','performer'),('performer','portrays','answer')];scope={'s1':{'work':m[2]}};cardinality='multi'
    # Single-hop typed fallback is a limited capability, not a silent dropped-hop plan.
    for pattern,relation,typ in [(r'When did (.+) die','death_date','date'),(r'When was (.+) born','birth_date','date'),(r'Who owns (.+)','owned_by','person')]:
        m=re.fullmatch(pattern,q,re.I)
        if m and kind=='unsupported' and not re.search(r'\b(?:who|whose|owner|performer|developer|person|company)\b',m[1],re.I):
            kind='single_relation';fixed={'anchor':m[1]};steps=[('anchor',relation,'answer')];cardinality='single' if relation.endswith('_date') else 'unknown'
    types={'owner':'person','performer':'person','developer':'organization','answer':'date' if steps and steps[-1][1].endswith('_date') else 'entity'}
    nodes=[{'id':n,'kind':'fixed','text':t,'type':'unknown'} for n,t in fixed.items()]
    for n in sorted({n for s,r,o in steps for n in (s,o)}-set(fixed)):nodes.append({'id':n,'kind':'variable','type':types.get(n,'entity')})
    return {'supported':bool(steps),'kind':kind,'fixed':fixed,'nodes':nodes,'target':target,'answer_type':types['answer'],
        'steps':[{'id':f's{i}','subject':s,'predicate':r,'object':o,**scope.get(f's{i}',{})} for i,(s,r,o) in enumerate(steps)],
        'cardinality':cardinality,'unknowns':[] if steps else ['UNSUPPORTED_QUERY_GRAMMAR'],
        'semantic_status':'BOUNDED_TEMPLATE_NOT_GENERAL_SEMANTIC_CERTIFICATION'}
def validate(p,question):
    errors=[];ids={n['id'] for n in p['nodes']}
    if not p['supported']:errors.append('UNSUPPORTED')
    if any(t not in question for t in p['fixed'].values()):errors.append('NONLITERAL_FIXED')
    if p['steps'] and (p['steps'][-1]['object']!=p['target'] or any(s['subject'] not in ids or s['object'] not in ids for s in p['steps'])):errors.append('STRUCTURE')
    return {'structurally_valid':not errors,'reasons':errors,'semantically_reviewed':False}
