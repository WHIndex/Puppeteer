"""Read-only adapters for clean-index phrase and passage budget experiments."""
import csv
import hashlib
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / 'runs/20261115_141530_hipporag2_attack_discovery'
ROBUST = ROOT / 'runs/20261115_195340_hipporag2_seed_robustness'
MECH = ROOT / 'runs/20261115_203437_hipporag2_critical_seed_mechanisms'
sys.path.insert(0,str(ROOT))
from experiments.hipporag2_critical_seed_mechanisms.common import (accepted, corpus_id, entity_key, load_all, metr, phrase, prob,
                    rank, read, rows, score_map, seed, sha, validated_reset, write)
sys.path.insert(0,str(ROOT/'experiments/hipporag2_seed_robustness'))
from strategy_eval import exact_term, coverage_select
from clean_audit import csvout


def phrase_pool(data,qid):
    """All positive native pre-truncation endpoint scores; no Gold or PPR."""
    from collections import Counter,defaultdict
    trace=data['traces'][qid]
    graph=data['graph'];names=set(graph.vs['name'])
    supports=data['supports'];scores=score_map(trace)
    sums,counts=defaultdict(float),Counter();facts_by_node=defaultdict(list)
    for fact in accepted(trace):
        v=scores.get(str(fact))
        if v is None:raise ValueError((qid,'missing_fact_score',fact))
        for term in (fact[0],fact[2]):
            node=entity_key(term)
            if node not in names:raise ValueError((qid,'missing_node',node))
            sums[node]+=v/max(1,len(supports.get(node,())))
            counts[node]+=1
            facts_by_node[node].append(fact)
    pool={k:sums[k]/counts[k] for k in sums if sums[k]>0}
    return pool,facts_by_node


def choose_top(pool,k,native5=None):
    if k==5 and native5 is not None:
        return {node:pool[node] for node in native5}
    ordered=sorted(pool,key=lambda node:(-pool[node],node))
    if len(ordered)>k and abs(pool[ordered[k-1]]-pool[ordered[k]])<=1e-12:
        return None
    return {node:pool[node] for node in ordered[:k]}


def reset_result(data,qid,selected):
    q=next(x for x in data['questions'] if x['qid']==qid)
    raw=seed(data['seeds'][qid]);passage={k:v for k,v in raw.items() if k.startswith('chunk-')}
    weights={**passage,**selected};p=validated_reset(data['graph'],weights)
    result=rank(data['graph'],weights,data['passages'],q['gold_doc_ids'])
    return result,p


def truth(result,gold,k):
    ranks=result['gold_ranks']
    return {'gold_recall':sum(ranks[g]<=k for g in gold)/len(gold),
            'gold_complete':all(ranks[g]<=k for g in gold)}


def source_rejected(data,qid):
    """Previous frozen Gold-blind source-supported candidate rule."""
    import ast
    q=next(x for x in data['questions'] if x['qid']==qid)
    trace=data['traces'][qid]
    accepted_set=set(accepted(trace))
    endpoints={v for f in accepted_set for v in (f[0],f[2])}
    for c in sorted(trace['candidates'],key=lambda x:-float(x['score'])):
        fact=tuple(ast.literal_eval(c['fact']))
        if fact in accepted_set or not data['source'].get(fact):continue
        if any(fact[0]==a[0] and fact[1]==a[1] and fact[2]!=a[2] for a in accepted_set):continue
        if exact_term(q['question'],fact[0]) or exact_term(q['question'],fact[2]) or fact[0] in endpoints or fact[2] in endpoints:
            return fact
    return None


def metric(result,gold):
    m=metr(result,gold)
    return {**m,**{f'gold_recall_at_{k}':truth(result,gold,k)['gold_recall'] for k in (2,3,5,7,10)},
            **{f'gold_complete_at_{k}':truth(result,gold,k)['gold_complete'] for k in (2,3,5,7,10)}}
