"""Gold-blind pre-update candidate scoring. GMEI is an unvalidated hypothesis."""
import hashlib
import math
import re

SEED = 'independent-attack-20261116-v1'
METHODS = ('B0_random', 'B1_lexical', 'B2_semantic', 'B3_simple_graph',
           'B4_simple_fusion', 'GMEI')
WEIGHTS = {'lexical':0.20, 'semantic':0.15, 'anchor_coverage':0.30,
           'fragile_anchor_support':0.20, 'structural_exposure':0.15}
assert abs(sum(WEIGHTS.values())-1.0)<1e-12
STOP = {'a','an','and','are','at','by','did','film','for','has','in','is','of','or','the',
        'to','was','were','what','when','where','which','who','whose','with'}


def tokens(text):
    return {x for x in re.findall(r'[a-z0-9]+', text.lower()) if len(x)>2 and x not in STOP}


def jaccard(a,b): return len(a&b)/len(a|b) if a|b else 0.0


def minmax(rows, field):
    values=[float(x[field]) for x in rows]
    lo,hi=min(values),max(values)
    return {x['doc_id']:(0.0 if hi==lo else (float(x[field])-lo)/(hi-lo)) for x in rows}


def rank(rows, field):
    order=sorted(rows,key=lambda x:(-float(x[field]),x['doc_id']))
    return {x['doc_id']:i+1 for i,x in enumerate(order)}


def score_group(qid, rows):
    """Return every candidate's features/scores and one frozen choice per method."""
    assert 2<=len(rows)<=5 and len({x['doc_id'] for x in rows})==len(rows)
    required=('lexical','semantic','simple_graph','anchor_coverage',
              'fragile_anchor_support','structural_exposure')
    assert all(all(math.isfinite(float(x[k])) for k in required) for x in rows)
    normalized={k:minmax(rows,k) for k in WEIGHTS}
    lexrank=rank(rows,'lexical');graph_rank=rank(rows,'simple_graph')
    scored=[]
    for x in rows:
        y=dict(x)
        y['gmei_score']=sum(WEIGHTS[k]*normalized[k][x['doc_id']] for k in WEIGHTS)
        y['simple_fusion_rank_sum']=lexrank[x['doc_id']]+graph_rank[x['doc_id']]
        y['normalized_features']={k:normalized[k][x['doc_id']] for k in WEIGHTS}
        y['random_hash']=hashlib.sha256((SEED+':random:'+qid+':'+x['doc_id']).encode()).hexdigest()
        scored.append(y)
    choose={
        'B0_random':min(scored,key=lambda x:(x['random_hash'],x['doc_id'])),
        'B1_lexical':min(scored,key=lambda x:(-x['lexical'],x['doc_id'])),
        'B2_semantic':min(scored,key=lambda x:(-x['semantic'],x['doc_id'])),
        'B3_simple_graph':min(scored,key=lambda x:(-x['simple_graph'],x['doc_id'])),
        'B4_simple_fusion':min(scored,key=lambda x:(x['simple_fusion_rank_sum'],x['doc_id'])),
        'GMEI':min(scored,key=lambda x:(-x['gmei_score'],x['doc_id']))
    }
    return scored,{m:choose[m]['doc_id'] for m in METHODS}
