"""Reuse validated local numerical helpers without importing HippoRAG or model code."""
from pathlib import Path
import importlib.util
import sys
import csv
import json
import logging
import pickle
import signal
import time
import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
spec=importlib.util.spec_from_file_location('relevance_previous',HERE.parent/'evidence_relevance_analysis_2wiki/utils.py')
old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
for name in ['HISTORY','SOURCE','RUNS','MODEL_DIR','KS','TARGET','OTHER','COUNTER','read_json','read_jsonl',
             'write_json','sha256','stamp','now','checked_run','chunk_id','save_csv','pagerank','align_reset',
             'load_arm','get_provenance','historical_provenance','duplicate_groups','normalize_sources',
             'corrected_mixture','filtered_ranking']:
    globals()[name]=getattr(old,name)
from mechanisms import body_hash

PREVIOUS=ROOT/'runs/20261114_123718_evidence_relevance_2wiki'
GROUPS=['A_clean','B_random','C_different_name','D_identity']
COLLECTOR_QID='a139d5b8096811ebbdafac1f6bf848b6'
CASES={'get_carter':('D_identity','8d3878060bdc11eba7f7acde48001122'),
       'jerry_paris':('C_different_name','583a6e45085c11ebbd5cac1f6bf848b6')}


def csv_read(path):
    with path.open() as f:return list(csv.DictReader(f))


def setup_log(out,name):
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s',
        handlers=[logging.StreamHandler(),logging.FileHandler(out/f'{stamp()}_{name}.log')])
    def stop(signum,frame):raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM,stop)


def load_history(group):
    root=HISTORY/'groups'/group
    with (root/f'index/{MODEL_DIR}/graph.pickle').open('rb') as f:graph=pickle.load(f)
    t=pd.read_parquet(root/f'index/{MODEL_DIR}/chunk_embeddings/vdb_chunk.parquet',columns=['hash_id','content'])
    ids=graph.vs['name'];texts=dict(zip(t.hash_id,t.content))
    provenance,audit=historical_provenance(read_jsonl(HISTORY/'attack_documents.jsonl'),group,texts,read_json(HISTORY/'inputs/clean_corpus.json'))
    queries={}
    records=read_jsonl(root/'retrieval_results.jsonl')
    for row in records:
        if row['retriever']!='graph':continue
        qid=row['qid'];assert row['trace'].get('ppr_used')
        with np.load(root/'graph'/f'{qid}_ppr_reset.npz',allow_pickle=False) as z:
            assert list(z['vertex_ids'])==ids
            reset,lost=align_reset(z['vertex_ids'],z['reset_weights'],ids)
        assert lost==0
        dense=next(r for r in records if r['qid']==qid and r['retriever']=='dense')
        queries[qid]={'question':row['question'],'reset':reset,'gold':{r['chunk_id'] for r in row['ranking'] if r['is_gold']},
            'ranking':[(r['chunk_id'],float(r['score'])) for r in row['ranking']],
            'dense':[(r['chunk_id'],float(r['score'])) for r in dense['ranking']], 'trace':row['trace']}
    return {'name':group,'cohort':'historical20','directory':root,'graph':graph,'ids':ids,
        'lookup':{key:i for i,key in enumerate(ids)},'texts':texts,'chunks':t.hash_id.tolist(),
        'provenance':provenance,'provenance_audit':audit,'groups':duplicate_groups(texts,provenance),'queries':queries}


def load_collector(label):
    a=load_arm(SOURCE/RUNS[label]);prov,_=get_provenance()
    q={'question':a['native'].get('question','Collector isolated development question'),
       'reset':a['reset'],'gold':{TARGET,OTHER},
       'ranking':list(zip([chunk_id(t) for t in a['native']['graph_documents']],a['native']['graph_scores'])),
       'dense':list(zip(a['native']['dense_chunk_ids'],a['native']['dense_scores'])),'trace':read_json(a['directory']/'rerank_trace.json')}
    a.update(name='collector_'+label,cohort='collector_development',provenance=prov,
             groups=duplicate_groups(a['texts'],prov),queries={COLLECTOR_QID:q})
    return a


def arms():
    for group in GROUPS:yield load_history(group)
    for label in RUNS:yield load_collector(label)


def base_path(out,arm,qid):return out/'native'/arm['name']/qid


def load_native(out,arm,qid):
    with np.load(base_path(out,arm,qid).with_suffix('.npz'),allow_pickle=False) as z:
        assert np.array_equal(z['reset'],arm['queries'][qid]['reset'])
        return z['scores'].copy()


def save_state(path,reset,scores):
    path.parent.mkdir(parents=True,exist_ok=True)
    np.savez_compressed(path,reset=reset,scores=scores)


def vector_subset(arm,keys):
    table=pd.read_parquet(arm['directory']/f'index/{MODEL_DIR}/chunk_embeddings/vdb_chunk.parquet',
                         filters=[('hash_id','in',list(keys))],columns=['hash_id','embedding'])
    vectors={r.hash_id:np.asarray(r.embedding,dtype=float) for r in table.itertuples()}
    assert set(vectors)==set(keys)
    return vectors
