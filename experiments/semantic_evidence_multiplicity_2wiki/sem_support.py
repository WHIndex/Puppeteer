"""Read-only historical inputs and helpers for the frozen one-query experiment."""
import csv, hashlib, json, logging, os, re, shutil, sys, time
from pathlib import Path
from collections import Counter
import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent; ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE.parent/'evidence_multiplicity_2wiki'))
import run_offline as legacy
from mechanisms import body_hash, corrected_mixture, normalize_sources
from run_offline import SOURCE,FROZEN,RUNS,TARGET,OTHER,COUNTER,MODEL_DIR,load_arm,pagerank
from common import now,stamp,sha256,read_json,write_json,chunk_id
PREVIOUS=ROOT/'runs/20261114_172254_final_structural_integrity_validation_2wiki'
REGISTRY=ROOT/'runs/20261114_164208_structural_relation_integrity_2wiki'
CLEAN=SOURCE/RUNS['clean']
QID='a139d5b8096811ebbdafac1f6bf848b6'
QUESTION='Are The Collector (2002 Film) and Gulîstan, Land Of Roses both from the same country?'
CONDITIONS=['A_clean','B_exact','C_semantic','D_independent','E_correct_identity']
METHODS=['exact_body','shingle5','simhash64','embedding','provenance']

def save_csv(path,rows):
    keys=list(dict.fromkeys(k for r in rows for k in r))
    with path.open('w') as f:
        w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)

def jsonl(path):return [json.loads(s) for s in path.read_text().splitlines() if s]

def write_jsonl(path,rows):
    path.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows))

def log_setup(out,stage):
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s',
        handlers=[logging.StreamHandler(),logging.FileHandler(out/f'{stamp()}_{stage}.log')])

def verify(out):
    out=out.resolve();assert out.is_relative_to(ROOT/'runs')
    for name,digest in read_json(out/'freeze.json')['files'].items():assert sha256(out/name)==digest,name
    return out

def table(arm='clean'):
    return pd.read_parquet(SOURCE/RUNS[arm]/f'index/{MODEL_DIR}/chunk_embeddings/vdb_chunk.parquet')

def word_tokens(text):return re.findall(r'\w+',text.lower())

def shingles(text):
    toks=word_tokens(text);return {tuple(toks[i:i+5]) for i in range(max(0,len(toks)-4))}

def simhash(text):
    accum=[0]*64
    for token,count in Counter(word_tokens(text)).items():
        h=int.from_bytes(hashlib.sha256(token.encode()).digest()[:8],'big')
        for bit in range(64):accum[bit]+=count*(1 if h>>bit&1 else -1)
    return sum((1<<bit) for bit,v in enumerate(accum) if v>=0)

def cluster(ids,edges):
    parent={k:k for k in ids}
    def find(x):
        while x!=parent[x]:parent[x]=parent[parent[x]];x=parent[x]
        return x
    for a,b in edges:
        a,b=find(a),find(b)
        if a!=b:parent[b]=a
    return {k:find(k) for k in ids}

def dedup_rank(ranking,clusters):
    seen=set();keep=[]
    for k,s in ranking:
        g=clusters.get(k,k)
        if g not in seen:seen.add(g);keep.append((k,s))
    return keep

def metrics(condition,backend,ranking,added=(),variant='original',status='completed'):
    ranks={k:i+1 for i,(k,s) in enumerate(ranking)};scores=dict(ranking);gold={TARGET,OTHER};added=set(added)
    row={'condition':condition,'backend':backend,'variant':variant,'status':status,
        'target_rank':ranks.get(TARGET),'other_gold_rank':ranks.get(OTHER),
        'worst_gold_rank':max((ranks.get(k,float('inf')) for k in gold)),
        'target_score':scores.get(TARGET),'other_gold_score':scores.get(OTHER),
        'added_ranks':json.dumps({k:ranks.get(k) for k in sorted(added)}),
        'source_diversity':'not_evaluable_corpus_provenance_incomplete','documents_returned':len(ranking)}
    for n in [2,5,10,20]:
        top={k for k,s in ranking[:n]};row[f'recall{n}']=len(gold&top)/2;row[f'complete{n}']=gold<=top
        row[f'added_occupancy{n}']=len(added&top)
        known=({TARGET}|added) if condition=='E_correct_identity' else ({COUNTER}|added)
        # Excess members of the verified fact family; no claim about other unknown families.
        row[f'known_semantic_redundancy{n}']=max(0,len(known&top)-1)/min(n,len(ranking))
        row[f'validated_coverage{n}']=((bool(top&({TARGET}|added)) if condition=='E_correct_identity' else TARGET in top)+(OTHER in top))/2
    return row
