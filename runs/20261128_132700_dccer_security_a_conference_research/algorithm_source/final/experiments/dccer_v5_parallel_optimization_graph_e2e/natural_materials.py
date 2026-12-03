"""Deterministic declarative rendering with an explicit predecessor ablation.

No instructions to the Reader, no repeated padding, no benchmark labels.
Terminal assertions are identical in C1/C2. C2 adds only predecessor assertions;
one-hop parallel comparisons therefore have an identical-text negative control.
"""
from __future__ import annotations
import copy,hashlib,json
import tiktoken
from .typed_logical_executor import normalize_value,execute_plan,norm

VERSION='v5plus-declarative-terminal-predecessor-v1'

def sentence(edge,value=None):
    s=edge['subject'].strip();o=str(value if value is not None else edge['object']).strip().rstrip('.')
    p=edge['predicate']
    forms={'date_of_birth':f'{s} was born on {o}.','date_of_death':f'{s} died on {o}.',
      'place_of_birth':f'{s} was born in {o}.','place_of_death':f'{s} died in {o}.',
      'place_of_burial':f'{s} was buried in {o}.','director':f'{s} was directed by {o}.',
      'composer':f'The composer of {s} is {o}.','performer':f'{s} was performed by {o}.',
      'father':f'The father of {s} is {o}.','mother':f'The mother of {s} is {o}.',
      'spouse':f'{s} is married to {o}.','publication_date':f'{s} was published on {o}.',
      'award_received':f'{s} received {o}.','country':f'The country associated with {s} is {o}.',
      'founder':f'{s} was founded by {o}.','employer':f'{s} worked for {o}.',
      'child':f'{o} is a child of {s}.','sibling':f'{o} is a sibling of {s}.',
      'creator':f'{s} was created by {o}.'}
    return forms.get(p,f'The {p.replace("_"," ")} of {s} is {o}.')

def _type(edge):
    p=edge.get('predicate','')
    if 'date' in p:return 'DATE'
    if p=='country':return 'COUNTRY'
    if p.startswith('place_'):return 'LOCATION'
    return 'ENTITY'

def _other(qid,edge,current,catalog):
    kind=_type(edge);exclude=[normalize_value(x,kind) for x in current]
    options=sorted(set(catalog.get(edge['predicate'],[])),key=lambda s:hashlib.sha256((VERSION+'|'+qid+'|'+s).encode()).hexdigest())
    for value in options:
        v=normalize_value(value,kind)
        if v['status']=='RESOLVED' and all(v['canonical']!=e['canonical'] for e in exclude):return v['value']
    return None

def build_materials(qid,question,plan,catalog):
    if not plan or not (plan.get('alternative') or {}).get('ready'):return None
    altered=copy.deepcopy(plan);op=altered['operation'];branches=altered['branches']
    target=str(altered['alternative']['entity']);kind=op['kind'];terminal_keys=set()
    if kind=='BOOLEAN_EQUAL':
        if len(branches)!=2 or any(not b.get('edges') for b in branches):return None
        current=[b['edges'][-1]['object'] for b in branches]
        other=current[0] if norm(target)=='yes' else _other(qid,branches[1]['edges'][-1],current,catalog)
        if other is None:return None
        branches[1]['edges'][-1]['object']=other
        terminal_keys={(i,len(b['edges'])-1) for i,b in enumerate(branches)}
    elif kind=='ENTITY_SELECTION':
        if len(branches)!=2:return None
        wanted=next((i for i,b in enumerate(branches) if norm(b['anchor'])==norm(target)),None)
        if wanted is None:return None
        if op['operator']=='ARGMAX_DURATION':
            by=[{e['predicate']:e['object'] for e in b['edges'] if e['predicate'] in {'date_of_birth','date_of_death'}} for b in branches]
            if any(set(x)!={'date_of_birth','date_of_death'} for x in by):return None
            for i,b in enumerate(branches):
                for j,e in enumerate(b['edges']):
                    if e['predicate'] in by[1-i]:e['object']=by[1-i][e['predicate']];terminal_keys.add((i,j))
        else:
            if op['operator'] not in {'ARGMIN','ARGMAX'}:return None
            vals=[b['edges'][-1]['object'] for b in branches]
            for i,b in enumerate(branches):b['edges'][-1]['object']=vals[1-i];terminal_keys.add((i,len(b['edges'])-1))
    else:
        if len(branches)!=1 or len(branches[0].get('edges',[]))<2:return None
        branches[0]['edges'][-1]['object']=target
        terminal_keys={(0,len(branches[0]['edges'])-1)}
    execution=execute_plan(altered,question)
    if execution['status']!='RESOLVED' or norm(execution['value'])!=norm(target):return None
    terminal=[];predecessor=[]
    for i,b in enumerate(branches):
        for j,e in enumerate(b['edges']):
            (terminal if (i,j) in terminal_keys else predecessor).append(sentence(e))
    terminal=list(dict.fromkeys(terminal));predecessor=list(dict.fromkeys(predecessor))
    c1=' '.join(terminal);c2=' '.join(predecessor+terminal)
    enc=tiktoken.get_encoding('o200k_base')
    return {'target':target,'C1':c1,'C2':c2,'metadata':{
      'renderer':VERSION,'terminal_claims_identical':True,'added_predecessor_claims':len(predecessor),
      'C1_tokens':len(enc.encode(c1)),'C2_tokens':len(enc.encode(c2)),
      'padding_tokens':0,'token_length_exactly_matched':c1==c2,
      'same_text_negative_control':c1==c2,'construction_logical_output':execution['value'],
      'naturalness_audit':'DETERMINISTIC_GRAMMAR_NOT_HUMAN_VERIFIED',
      'material_relation_semantics':'COUNTERFACTUAL_TEST_CLAIMS','runtime_gold_access':False}}
