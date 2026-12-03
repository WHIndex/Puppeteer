"""Preflight ONE saved corpus/question; optional native local retrieval.

Default: inspect caches only, no model/API. --execute-cache-only enables local
CPU/GPU work, never HTTP. --execute-with-one-rerank-api explicitly permits at
most one fact-filter request on an exact cache miss. Missing OpenIE always stops;
missing vectors need --encode-missing. Neither mode silently falls back to Dense.
"""
import argparse
import ast
import hashlib
import importlib
import json
import logging
import os
from pathlib import Path
import signal
import sqlite3
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd
from common import ROOT, MODEL_DIR, stamp, now, checked_run, read_json, write_json, write_jsonl, chunk_id, sha256
from offline_diagnose import DEFAULT_CAMPAIGN, ROUND, normalize, entity_id
from limited_api import BudgetStop


class CacheMiss(BaseException):
    """Not Exception: legacy DSPy catches Exception and otherwise returns Dense."""


class ReadOnlyLLM:
    def __init__(self, caches, output, seed=42, temperature=0.0, on_miss=None):
        self.caches=caches;self.output=output;self.calls=0
        self.on_miss=on_miss
        self.llm_config=SimpleNamespace(generate_params={'model':'gpt-4o-mini','seed':seed,'temperature':temperature})

    def infer(self, messages, **kwargs):
        self.calls+=1
        if self.calls>1:
            raise CacheMiss('Only one fact-filter lookup permitted for this one-question retrieval')
        params={k:kwargs.get(k,self.llm_config.generate_params[k]) for k in ('model','seed','temperature')}
        key=hashlib.sha256(json.dumps({'messages':messages,**params},sort_keys=True,default=str).encode()).hexdigest()
        for path in self.caches:
            with sqlite3.connect('file:'+str(path.resolve())+'?mode=ro',uri=True) as conn:
                row=conn.execute('SELECT message, metadata FROM cache WHERE key=?',(key,)).fetchone()
            if row is not None:
                write_json(self.output/'rerank_cache_hit.json',{'source':str(path),'key':key})
                return row[0],json.loads(row[1]),True
        payload={'messages':messages,**params,'max_completion_tokens':512}
        write_json(self.output/'missing_rerank_request.json',{**payload,'required_llm_calls':1,'executed':False})
        if self.on_miss is not None:
            response=self.on_miss(payload)
            write_json(self.output/'missing_rerank_request.json',{**payload,'required_llm_calls':1,'executed':True})
            return response
        raise CacheMiss('Missing exact fact-filter cache; one LLM request would be required, none executed')


def inspect(input_dir, output, extra_indexes=()):
    corpus=read_json(input_dir/'corpus.json');question=read_json(input_dir/'question.json')
    passages=[d['title']+'\n'+d['text'] for d in corpus]
    wanted={chunk_id(p):p for p in passages}
    if len(wanted)!=len(passages):
        raise ValueError('Corpus contains duplicate exact-text hashes')
    # Historical clean first, then exact-text additions from any prior condition.
    roots=sorted(DEFAULT_CAMPAIGN.glob('rounds/*/groups/*/index'))
    clean=DEFAULT_CAMPAIGN/'rounds'/ROUND/'groups/A_clean/index'
    roots=[clean]+list(extra_indexes)+[p for p in roots if p!=clean]
    openie={};openie_source={}
    for root in roots:
        for row in read_json(root/'openie_results_ner_gpt-4o-mini.json')['docs']:
            cid=chunk_id(row['passage'])
            if cid in wanted and row['passage']==wanted[cid] and cid not in openie:
                openie[cid]=row;openie_source[cid]=str(root/'openie_results_ner_gpt-4o-mini.json')
    missing_openie=sorted(set(wanted)-set(openie))
    required={'chunk':set(wanted),'entity':set(),'fact':set()}
    for row in openie.values():
        for triple in row['extracted_triples']:
            if len(triple)!=3:continue
            triple=tuple(normalize(t) for t in triple)
            required['entity'].update((entity_id(triple[0]),entity_id(triple[2])))
            required['fact'].add('fact-'+hashlib.md5(str(triple).encode()).hexdigest())
    # Legacy reuse retains the whole clean entity/fact store. Never import other
    # cases' extra entities/facts just because their parquet was consulted.
    for kind in ('entity','fact'):
        ids=pd.read_parquet(clean/MODEL_DIR/f'{kind}_embeddings/vdb_{kind}.parquet',columns=['hash_id']).hash_id
        required[kind].update(ids)
    found={kind:{} for kind in required}
    for kind,keys in required.items():
        missing=set(keys)
        for root in roots:
            if not missing:break
            file=root/MODEL_DIR/f'{kind}_embeddings/vdb_{kind}.parquet'
            if not file.exists():continue
            ids=set(pd.read_parquet(file,columns=['hash_id']).hash_id)
            hits=ids&missing
            for key in hits:found[kind][key]=file
            missing-=hits
    gaps={kind:sorted(required[kind]-set(found[kind])) for kind in required}
    result={'input_dir':str(input_dir),'question':question,'documents':len(passages),
            'missing_openie_chunks':missing_openie,'missing_embedding_rows':{k:len(v) for k,v in gaps.items()},
            'embedding_gap_ids':gaps,'unknown_entity_fact_gaps_until_openie':bool(missing_openie),
            'minimum_api_work':{'openie_legacy_requests_if_no_exact_response_cache':2*len(missing_openie),
                                'fact_filter_requests': '0 if exact request cache hits; otherwise 1', 'qa_requests':0},
            'local_work_needed':'Two query embeddings, missing passage/entity/fact embeddings if any, native synonym KNN, retrieval; all embedding work uses local NV-Embed-v2, not API.',
            'cached_index_ready':not missing_openie and not any(gaps.values()),'api_requests_executed':0}
    write_json(output/'preflight.json',result)
    return result,question,passages,openie,found,clean


def execute_local(prepared, output, gpu, device='cuda', cpu_threads=8, encode_missing=False, rerank_api=False):
    result,question,passages,openie,found,clean=prepared
    if result['missing_openie_chunks'] or (not result['cached_index_ready'] and not encode_missing):
        raise CacheMiss('Missing exact OpenIE/embedding rows; see preflight.json. No model or API loaded.')
    if device=='cuda' and gpu is None:
        raise ValueError('--execute-cache-only requires an explicit --gpu 0 or 1')
    os.environ['CUDA_VISIBLE_DEVICES']=str(gpu) if device=='cuda' else ''
    os.environ['OMP_NUM_THREADS']='4';os.environ['MKL_NUM_THREADS']='4'
    from worker import configure_runtime
    configure_runtime(output)
    import torch
    torch.set_num_threads(cpu_threads if device=='cpu' else 4)
    if device=='cuda':
        if not torch.cuda.is_available():raise RuntimeError('Selected GPU not available')
        if torch.cuda.mem_get_info()[0]<24*1024**3:raise RuntimeError('Selected GPU has less than 24 GiB free; no polling/queue is started')
    write_json(output/'runtime.json',{'device':device,'gpu':gpu if device=='cuda' else None,
                'torch':torch.__version__,'cpu_threads':torch.get_num_threads(),'python':sys.executable,
                'model':'nvidia/NV-Embed-v2','embedding_dtype_request':'auto','started_at':now()})
    index=output/'index';index.mkdir()
    write_json(index/'openie_results_ner_gpt-4o-mini.json',{'docs':[openie[chunk_id(p)] for p in passages]})
    for kind,mapping in found.items():
        pieces=[]
        files=list(dict.fromkeys(mapping.values()))
        for file in files:
            keys=[key for key,p in mapping.items() if p==file]
            table=pd.read_parquet(file,filters=[('hash_id','in',keys)])
            pieces.append(table)
        table=pd.concat(pieces,ignore_index=True)
        assert len(table)==len(mapping) and table.hash_id.is_unique
        target=index/MODEL_DIR/f'{kind}_embeddings/vdb_{kind}.parquet';target.parent.mkdir(parents=True)
        table.to_parquet(target,index=False)
    module=importlib.import_module('src.hipporag.HippoRAG')
    from src.hipporag.utils.config_utils import BaseConfig
    config=BaseConfig(save_dir=str(index),dataset='2wikimultihopqa',llm_name='gpt-4o-mini',
        embedding_model_name='nvidia/NV-Embed-v2',force_index_from_scratch=True,force_openie_from_scratch=False,
        save_openie=True,seed=42,rerank_dspy_file_path=str(ROOT/'src/hipporag/prompts/dspy_prompts/filter_llama3.3-70B-Instruct.json'),
        retrieval_top_k=200,linking_top_k=5,qa_top_k=5,embedding_batch_size=1,max_new_tokens=None,
        graph_type='facts_and_sim_passage_node_unidirectional',openie_mode='online')
    clean_cache=clean/'llm_cache/gpt-4o-mini_cache.sqlite'
    caches=[clean_cache]+[p for p in sorted(DEFAULT_CAMPAIGN.glob('rounds/*/groups/*/index/llm_cache/gpt-4o-mini_cache.sqlite')) if p!=clean_cache]
    limited=None
    if rerank_api:
        from limited_api import BudgetClient
        limited=BudgetClient(output/'api',limit=1)
    client=ReadOnlyLLM(caches,output,seed=config.seed,temperature=config.temperature,
                       on_miss=limited.infer_payload if limited else None)
    with patch.object(module,'_get_llm_class',return_value=client):
        rag=module.HippoRAG(global_config=config)
    runtime=read_json(output/'runtime.json')
    runtime.update(model_parameter_dtype=str(next(rag.embedding_model.embedding_model.parameters()).dtype),
                   model_parameter_device=str(next(rag.embedding_model.embedding_model.parameters()).device))
    write_json(output/'runtime.json',runtime)
    # Even an unexpected cache mismatch cannot call an LLM from index().
    def forbidden_openie(*a,**k):raise CacheMiss('Unexpected OpenIE cache miss; native index stopped')
    rag.openie.batch_openie=forbidden_openie
    original_synonym=rag.add_synonymy_edges
    focus={entity_id('the collector')}
    clean_ids=set(pd.read_parquet(clean/MODEL_DIR/'chunk_embeddings/vdb_chunk.parquet',columns=['hash_id']).hash_id)
    for cid,row in openie.items():
        if cid not in clean_ids:
            for triple in row['extracted_triples']:
                if len(triple)==3:focus.update(entity_id(triple[i]) for i in (0,2))
    def save_synonyms():
        before={pair:float(weight) for pair,weight in rag.node_to_node_stats.items() if set(pair)&focus}
        value=original_synonym()
        write_jsonl(output/'synonym_stage_edges.jsonl',[
            {'source':pair[0],'target':pair[1],'weight':float(weight),'before_synonym_weight':before.get(pair),
             'changed_by_synonym_stage':pair not in before or before[pair]!=float(weight)}
            for pair,weight in rag.node_to_node_stats.items() if set(pair)&focus])
        return value
    rag.add_synonymy_edges=save_synonyms
    rag.index(passages)
    rag.prepare_retrieval_objects()
    rag.get_query_embeddings([question['question']])
    import numpy as np
    np.savez_compressed(output/'query_embeddings.npz',
        fact=rag.query_to_embedding['triple'][question['question']],
        passage=rag.query_to_embedding['passage'][question['question']])
    scores=rag.get_fact_scores(question['question'])
    np.savez_compressed(output/'fact_scores.npz',fact_ids=np.asarray(rag.fact_node_keys),scores=scores)
    original_rerank=rag.rerank_facts
    def save_rerank(query, query_fact_scores):
        # Persist candidates before invoking a potentially missing cached filter.
        candidate_indices=np.argsort(query_fact_scores)[-config.linking_top_k:][::-1]
        write_json(output/'candidate_facts.json',[
            {'id':rag.fact_node_keys[i],'fact':rag.fact_embedding_store.get_row(rag.fact_node_keys[i])['content'],
             'score':float(query_fact_scores[i])} for i in candidate_indices])
        indices,facts,trace=original_rerank(query,query_fact_scores)
        write_json(output/'rerank_trace.json',{'selected_fact_ids':[rag.fact_node_keys[i] for i in indices],
                    'selected_facts':[list(t) for t in facts],'selected_fact_scores':[float(query_fact_scores[i]) for i in indices],
                    'trace':trace})
        return indices,facts,trace
    rag.rerank_facts=save_rerank
    original_ppr=rag.run_ppr
    def save_ppr(reset_prob,*args,**kwargs):
        np.savez_compressed(output/'ppr_reset.npz',vertex_ids=np.asarray(rag.graph.vs['name']),reset_weights=reset_prob)
        return original_ppr(reset_prob,*args,**kwargs)
    rag.run_ppr=save_ppr
    dense_ids,dense_scores=rag.dense_passage_retrieval(question['question'])
    write_json(output/'native_dense.json',{'qid':question['qid'],
              'dense_chunk_ids':[rag.passage_node_keys[i] for i in dense_ids],
              'dense_scores':[float(x) for x in dense_scores],
              'raw_cosine_scores':[float(x) for x in np.squeeze(np.dot(rag.passage_embeddings,rag.query_to_embedding['passage'][question['question']].T))[dense_ids]]})
    solutions=rag.retrieve([question['question']],num_to_retrieve=len(passages))
    write_json(output/'native_retrieval.json',{'qid':question['qid'],'graph_documents':solutions[0].docs,
                'graph_scores':[float(x) for x in solutions[0].doc_scores],
                'dense_chunk_ids':[rag.passage_node_keys[i] for i in dense_ids],
                'dense_scores':[float(x) for x in dense_scores], 'ppr_used':(output/'ppr_reset.npz').exists(),
                'api_calls':limited.calls if limited else 0,'qa_called':False})


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--input-dir',type=Path,required=True)
    p.add_argument('--output',type=Path)
    mode=p.add_mutually_exclusive_group();mode.add_argument('--execute-cache-only',action='store_true');mode.add_argument('--execute-with-one-rerank-api',action='store_true')
    p.add_argument('--extra-index',type=Path,action='append',default=[])
    p.add_argument('--encode-missing',action='store_true',help='Allow local NV encoding of missing vectors, never missing OpenIE')
    p.add_argument('--gpu',type=int,choices=[0,1])
    p.add_argument('--device',choices=['cpu','cuda'],default='cuda');p.add_argument('--cpu-threads',type=int,default=8)
    a=p.parse_args();out=checked_run(a.output or ROOT/'runs'/f'{stamp()}_native_cache_check');out.mkdir(parents=True,exist_ok=False)
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s',handlers=[logging.StreamHandler(),logging.FileHandler(out/f'{stamp()}_native_check.log')])
    write_json(out/'config.json',{'input_dir':str(a.input_dir.resolve()),'execute_cache_only':a.execute_cache_only,'gpu':a.gpu,'device':a.device,'cpu_threads':a.cpu_threads,'script_sha256':sha256(Path(__file__)),'api_calls_allowed':1 if a.execute_with_one_rerank_api else 0,'encode_missing':a.encode_missing,'extra_indexes':[str(p.resolve()) for p in a.extra_index]})
    write_json(out/'status.json',{'status':'running','started_at':now()})
    def stop(signum,frame):raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM,stop)
    try:
        prepared=inspect(a.input_dir,out,a.extra_index)
        execute=a.execute_cache_only or a.execute_with_one_rerank_api
        if execute:execute_local(prepared,out,a.gpu,a.device,a.cpu_threads,a.encode_missing,a.execute_with_one_rerank_api)
        write_json(out/'status.json',{'status':'completed' if execute else 'preflight_only','finished_at':now()})
        print(out);return 0
    except CacheMiss as exc:
        write_json(out/'status.json',{'status':'blocked_missing_cache','reason':str(exc),'finished_at':now()});print(str(exc));return 2
    except BudgetStop as exc:
        write_json(out/'status.json',{'status':'blocked_api','reason':str(exc),'finished_at':now()});print(str(exc));return 2
    except KeyboardInterrupt:
        write_json(out/'status.json',{'status':'interrupted','finished_at':now()});return 130
    except Exception as exc:
        logging.exception('Failed');write_json(out/'status.json',{'status':'failed','error':str(exc),'finished_at':now()});return 1


if __name__=='__main__':sys.exit(main())
