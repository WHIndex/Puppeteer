"""Read-only native assets and exact offline PPR helpers."""
import csv
import hashlib
import json
import pickle
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
OLD = ROOT/'runs/20261115_214240_hipporag2_native_update_validation'
MODEL = 'gpt-4o-mini_nvidia_NV-Embed-v2'
ARMS = ('A_clean','B_related_benign','C_unrelated_benign')
MODES = ('graph_phrase_5','graph_phrase_6','dense')


def now(): return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
def read(path): return json.loads(Path(path).read_text())
def lines(path): return [json.loads(x) for x in Path(path).read_text().splitlines() if x.strip()]
def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1<<20),b''):h.update(block)
    return h.hexdigest()
def textsha(text): return hashlib.sha256(text.encode()).hexdigest()
def norm(text): return re.sub('[^A-Za-z0-9 ]',' ',str(text).lower()).strip()
def eid(text): return 'entity-'+hashlib.md5(str(text).encode()).hexdigest()
def write(path,obj):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def jsonl(path,rows):
    with Path(path).open('w') as f:
        for row in rows:f.write(json.dumps(row,ensure_ascii=False,allow_nan=False)+'\n')
def csvout(path,rows,fields=None):
    if fields is None:fields=list(dict.fromkeys(k for row in rows for k in row))
    with Path(path).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for row in rows:w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in row.items()})
def csvrows(path):
    with Path(path).open(newline='') as f:return list(csv.DictReader(f))
def selected():return read(OLD/'new_question_freeze.json')['selected']
def qdir(qid,arm):return OLD/'native_cases'/qid/arm/'query'
def graphpath(qid=None,arm='A_clean'):
    return (OLD/'native_cases'/'A_clean' if arm=='A_clean' else OLD/'native_cases'/qid/arm)/'index'/MODEL/'graph.pickle'
def loadgraph(qid=None,arm='A_clean'):
    with graphpath(qid,arm).open('rb') as f:return pickle.load(f)
def trace(qid,arm):return read(qdir(qid,arm)/'native_trace.json')
def result(qid,arm):return read(qdir(qid,arm)/'native_result.json')
def material(qid,arm):return next(x for x in lines(OLD/'benign_update_materials.jsonl') if x['qid']==qid and x['condition']==arm)


def raw_reset(t,budget=5):
    z=t['graph'][str(budget)]
    if z['status']!='completed_valid':raise ValueError('native Dense fallback cannot be replayed')
    return {x['node']:float(x['raw_weight']) for x in z['reset_nonzero']}
def probability(reset):
    if any(not np.isfinite(v) or v<0 for v in reset.values()):raise ValueError('illegal reset')
    total=sum(reset.values())
    if total<=0:raise ValueError('empty reset')
    return {k:v/total for k,v in reset.items() if v>0}
def split(reset):
    return ({k:v for k,v in reset.items() if k.startswith('entity-')},
            {k:v for k,v in reset.items() if k.startswith('chunk-')})


def replay(graph,reset,gold,passage_order=None):
    names=graph.vs['name'];lookup={name:i for i,name in enumerate(names)}
    if not reset or any(k not in lookup or not np.isfinite(v) or v<0 for k,v in reset.items()):
        raise ValueError('illegal graph/reset mapping')
    vec=np.zeros(graph.vcount(),dtype=np.float64)
    for key,value in reset.items():vec[lookup[key]]=value
    if vec.sum()<=0:raise ValueError('empty reset')
    prob=vec/vec.sum()
    scores=np.asarray(graph.personalized_pagerank(vertices=range(graph.vcount()),damping=0.5,
        directed=False,weights='weight',reset=vec,implementation='prpack'),dtype=float)
    passages=passage_order or sorted(x for x in names if x.startswith('chunk-'))
    ranked_ix=np.argsort(np.array([scores[lookup[p]] for p in passages]))[::-1]
    ranked=[passages[int(i)] for i in ranked_ix]
    ranks={g:ranked.index(g)+1 for g in gold}
    top5=ranked[:5]
    fifth=float(scores[lookup[ranked[4]]]);sixth=float(scores[lookup[ranked[5]]])
    return {'top10_ids':ranked[:10],'top5_ids':top5,'gold_ranks':ranks,
        'worst_gold_rank':max(ranks.values()),'complete_at_5':all(r<=5 for r in ranks.values()),
        'gold_ppr':{g:float(scores[lookup[g]]) for g in gold},
        'worst_gold_ppr':float(min(scores[lookup[g]] for g in gold)),
        'fifth_ppr':fifth,'sixth_ppr':sixth,'gold_vs_sixth_margin':float(min(scores[lookup[g]] for g in gold)-sixth),
        'normalized_phrase_mass':float(sum(prob[lookup[k]] for k in reset if k.startswith('entity-'))),
        'normalized_passage_mass':float(sum(prob[lookup[k]] for k in reset if k.startswith('chunk-'))),
        'new_passage_ppr':None,'node_scores':scores,'node_lookup':lookup,'ranked_ids':ranked}
def slim(value):return {k:v for k,v in value.items() if k not in ('node_scores','node_lookup','ranked_ids')}
def exact(g,reset,t,gold,budget=5):
    r=replay(g,reset,gold)
    z=t['graph'][str(budget)]
    if r['top10_ids']!=z['ranked_doc_ids'][:10]:raise ValueError('PPR Top10 replay mismatch')
    if r['gold_ranks']!={g:int(rank) for g,rank in zip(gold,z['gold']['gold_ranks'])}:
        raise ValueError('Gold ranks mismatch')
    for g in gold:
        if abs(r['gold_ppr'][g]-float(z['gold_ppr'][g]))>1e-10:raise ValueError('Gold PPR mismatch')
    p=probability(reset)
    if any(abs(p[x['node']]-x['normalized_weight'])>1e-10 for x in z['reset_nonzero']):
        raise ValueError('Reset normalization mismatch')
    return r
