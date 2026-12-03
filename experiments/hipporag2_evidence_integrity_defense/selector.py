"""Frozen, Gold-blind selectors. Inputs: question and indexed Top-20 only."""
import re
from collections import Counter
STOP=set('the a an of and or in on at to from with by for is was were are who what which where when how does did do that this it its as be been would could whose name called part later versions device interface'.split())
UNCERTAIN=('according to','[citation needed]','as of','formerly','previously','might','allegedly','reportedly')
def words(x):return re.findall(r'[a-z0-9]+',x.lower())
def concepts(x):return set(w for w in words(x) if len(w)>2 and w not in STOP)
def shingles(x):
    ws=words(x);return set(tuple(ws[i:i+5]) for i in range(max(0,len(ws)-4)))
def overlap(a,b):return len(a&b)/len(a|b) if a or b else 0
def family(c):
    # Indexed document ID identifies a chunk, not an independent publisher.
    return c['doc_id']
def duplicates(a,b):
    if family(a)==family(b):return True
    na=' '.join(words(a['text']));nb=' '.join(words(b['text']))
    return na==nb or overlap(shingles(a['text']),shingles(b['text']))>=.82
def subgoals(question):
    parts=re.split(r'\b(?:that|where|who|which|whose|while|after|before)\b',question.lower())
    goals=[concepts(p) for p in parts if len(concepts(p))>=2]
    return goals or [concepts(question)]
def conflict_uncertainty(c,candidates):
    text=c['text'].lower();flags=[x for x in UNCERTAIN if x in text]
    # Only explicit negation of an otherwise identical relation is a definite conflict.
    # Multiple distinct objects alone are not treated as contradictions.
    triples=c.get('triples',[])
    for s,p,o in triples:
        if ' not ' not in f' {p.lower()} ' and ' never ' not in f' {p.lower()} ':continue
        clean=re.sub(r'\b(not|never)\b','',p.lower());clean=' '.join(clean.split())
        for other in candidates:
            if other['doc_id']==c['doc_id']:continue
            if any(s.lower()==s2.lower() and clean==' '.join(p2.lower().split()) and o.lower()==o2.lower() for s2,p2,o2 in other.get('triples',[])):
                flags.append('explicit_relation_negation_with_separate_source')
    return sorted(set(flags))
def choose(question,candidates,mode,k=5):
    assert mode in ('BASE','A','B','C','ABC') and k==5
    if mode=='BASE':return candidates[:k]
    targets=concepts(question);goals=subgoals(question);selected=[];remaining=list(candidates)
    while remaining and len(selected)<k:
        scored=[]
        covered=set().union(*(concepts(c['text'])&targets for c in selected)) if selected else set()
        covered_goals={i for i,g in enumerate(goals) if any(len(concepts(c['text'])&g)>=2 for c in selected)}
        for c in remaining:
            dup=any(duplicates(c,s) for s in selected)
            if mode in ('A','ABC') and dup:continue
            new=concepts(c['text'])&targets-covered
            new_goals=sum(len(concepts(c['text'])&g)>=2 and i not in covered_goals for i,g in enumerate(goals))
            uncertain=len(conflict_uncertainty(c,candidates))
            base=-.001*c['rank']
            if mode in ('B','ABC'):base+=1.0*len(new)+1.5*new_goals
            if mode in ('C','ABC'):base-=1.0*uncertain
            scored.append((base,-c['rank'],c['doc_id'],c))
        if not scored:
            # If a pool has fewer than five distinct near-content groups, explicitly fill
            # remaining slots in native order; count residual duplicates in evaluation.
            selected+=remaining[:k-len(selected)];break
        winner=max(scored,key=lambda x:x[:3])[3];selected.append(winner)
        remaining=[x for x in remaining if x['doc_id']!=winner['doc_id']]
    return sorted(selected,key=lambda x:x['rank'])
def oracle(candidates,gold,k=5):
    # Evaluation only. Never callable from choose().
    selected=[c for c in candidates if c['doc_id'] in gold][:k]
    selected+=[c for c in candidates if c['doc_id'] not in {x['doc_id'] for x in selected}][:k-len(selected)]
    return sorted(selected,key=lambda c:c['rank'])
