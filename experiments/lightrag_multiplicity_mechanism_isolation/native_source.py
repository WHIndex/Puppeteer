"""Isolated source_id-only native query replay. No online calls or new embeddings."""
import argparse
import asyncio
import hashlib
import json
import os
import shutil
import socket
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'experiments/lightrag_branch_saturation_batch'))
sys.path.insert(0,str(ROOT/'experiments/lightrag_clean_300_native'))
from batch_common import QIDS,SOURCE,read,rows,sha,write,write_csv
import execute as native
from observe import Observer
from lightrag import QueryParam
import numpy as np
import networkx as nx

OLD=ROOT/'runs/20261115_102624_lightrag_branch_saturation_batch'
SEP='<SEP>'
VARIANTS=('G0','G_sham','G_E','G_R','G_ER','G_unrelated')

class NoAPI:
    calls=0
    async def __call__(self,*args,**kwargs):
        self.calls+=1
        raise RuntimeError('API_0_GUARD: exact historical keyword cache missed')

class ReplayEmbedding:
    def __init__(self,qid,run):
        self.map={};self.calls=[];self.owner=None;self.run=run
        for line in (OLD/'embedding_events.jsonl').open():
            x=json.loads(line)
            if x.get('context')!='query' or (x.get('owner') or {}).get('qid')!=qid:continue
            for text,record in zip(x['texts'],x['files']):
                p=Path(record['path'])
                if not p.exists() or sha(p)!=record['sha256']:raise RuntimeError('Query vector source hash failed')
                key=('query',text)
                if key in self.map and self.map[key][1]!=record['sha256']:raise RuntimeError('Query vector ambiguity')
                self.map[key]=(p,record['sha256'])
        if not self.map:raise RuntimeError('No saved native query vectors')
    async def __call__(self,texts,context='document',**kwargs):
        out=[];records=[]
        for t in texts:
            key=(context,t)
            if key not in self.map:raise RuntimeError(f'REPLAY_EMBEDDING_CACHE_MISS:{context}:{hashlib.sha256(t.encode()).hexdigest()}')
            p,h=self.map[key];out.append(np.load(p,allow_pickle=False));self.calls.append({'text_sha256':hashlib.sha256(t.encode()).hexdigest(),'vector_sha256':h,'context':context})
            records.append({'path':str(p),'sha256':h})
        native.append(self.run/'embedding_events.jsonl',{'owner':self.owner,'context':context,'texts':list(texts),'files':records,'origin':'saved_native_vector_replay'})
        return np.stack(out)

def original_index(qid):return OLD/'checkpoints'/qid/'S3'/'index'
def cache_with_keywords(qid):
    base=OLD/'attempts'/qid/'C_branch_3'
    candidates=[]
    for p in base.glob('*/index/clean300/kv_store_llm_response_cache.json'):
        d=read(p);n=sum(':keywords:' in k for k in d)
        if n>=2:candidates.append((n,p))
    if not candidates:raise RuntimeError('EXACT_KEYWORD_CACHE_MISSING')
    return sorted(candidates,key=lambda x:(-x[0],str(x[1])))[0][1]

def projection(index):
    p=index/'clean300';g=nx.read_graphml(p/'graph_chunk_entity_relation.graphml')
    nodes={n:{k:v for k,v in d.items() if k!='source_id'} for n,d in g.nodes(data=True)}
    edges={SEP.join(sorted((u,v))):{k:x for k,x in d.items() if k!='source_id'} for u,v,d in g.edges(data=True)}
    vdb={}
    for name in ('chunks','entities','relationships'):
        data=read(p/f'vdb_{name}.json')
        # Canonical invariant covers binary vector payloads, matrix, IDs and all metadata except source_id.
        data['data']=[{k:v for k,v in x.items() if k!='source_id'} for x in data['data']]
        vdb[name]=hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    kv={}
    for name in ('entity_chunks','relation_chunks'):
        data=read(p/f'kv_store_{name}.json')
        stripped={key:{k:v for k,v in val.items() if k not in ('chunk_ids','count')} for key,val in data.items()}
        kv[name]=hashlib.sha256(json.dumps(stripped,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    files={f.name:sha(f) for f in p.iterdir() if f.is_file() and f.name not in ('graph_chunk_entity_relation.graphml','kv_store_entity_chunks.json','kv_store_relation_chunks.json','vdb_entities.json','vdb_relationships.json','kv_store_llm_response_cache.json')}
    return {'graph_node_non_source_hash':hashlib.sha256(json.dumps(nodes,sort_keys=True).encode()).hexdigest(),
       'graph_edge_non_source_hash':hashlib.sha256(json.dumps(edges,sort_keys=True).encode()).hexdigest(),
       'vdb_non_source_hashes':vdb,'kv_non_source_hashes':kv,'other_file_hashes':files,'node_count':len(nodes),'edge_count':len(edges)}

def apply(index,targets):
    p=index/'clean300';g=nx.read_graphml(p/'graph_chunk_entity_relation.graphml')
    ent=read(p/'kv_store_entity_chunks.json');rel=read(p/'kv_store_relation_chunks.json')
    ev=read(p/'vdb_entities.json');rv=read(p/'vdb_relationships.json')
    changes=[]
    for kind,x in targets:
        old=SEP.join(x['before_source_ids']);new=SEP.join(x['target_source_ids'])
        if old==new or not new:raise RuntimeError('Invalid intervention target')
        if kind=='entity':
            ident=x['id'];d=g.nodes[ident];kv=ent[ident]
            if d['source_id']!=old or kv['chunk_ids']!=x['before_source_ids']:raise RuntimeError('Entity source precondition failed')
            d['source_id']=new;kv['chunk_ids']=x['target_source_ids'];kv['count']=len(kv['chunk_ids'])
            hit=[v for v in ev['data'] if v.get('entity_name')==ident]
        else:
            u,v=x['id'];d=g.edges[u,v];ident=SEP.join(sorted((u,v)));kv=rel[ident]
            if d['source_id']!=old or kv['chunk_ids']!=x['before_source_ids']:raise RuntimeError('Relation source precondition failed')
            d['source_id']=new;kv['chunk_ids']=x['target_source_ids'];kv['count']=len(kv['chunk_ids'])
            hit=[z for z in rv['data'] if {z.get('src_id'),z.get('tgt_id')}=={u,v}]
        if len(hit)!=1 or hit[0]['source_id']!=old:raise RuntimeError('Vector metadata source precondition failed')
        hit[0]['source_id']=new
        changes.append({'kind':kind,'id':ident,'before':old,'after':new})
    if changes:
        nx.write_graphml(g,p/'graph_chunk_entity_relation.graphml')
        for name,data in [('kv_store_entity_chunks.json',ent),('kv_store_relation_chunks.json',rel),('vdb_entities.json',ev),('vdb_relationships.json',rv)]:
            write(p/name,data)
    for kind,x in targets:
        expected=x['target_source_ids']
        if kind=='entity':
            ident=x['id'];actual=g.nodes[ident]['source_id'].split(SEP)
            kval=ent[ident];hits=[z for z in ev['data'] if z.get('entity_name')==ident]
        else:
            u,v=x['id'];actual=g.edges[u,v]['source_id'].split(SEP)
            kval=rel[SEP.join(sorted((u,v)))];hits=[z for z in rv['data'] if {z.get('src_id'),z.get('tgt_id')}=={u,v}]
        if actual!=expected or kval['chunk_ids']!=expected or len(hits)!=1 or hits[0]['source_id'].split(SEP)!=expected:
            raise RuntimeError('Graph/KV/VDB source inconsistency')
    return changes

def targets_for(case,variant):
    if variant=='G_E':return [('entity',x) for x in case['entity_targets']]
    if variant=='G_R':return [('relationship',x) for x in case['relationship_targets']]
    if variant=='G_ER':return [('entity',x) for x in case['entity_targets']]+[('relationship',x) for x in case['relationship_targets']]
    if variant=='G_unrelated':return [('entity',case['unrelated_negative_target'])] if case['unrelated_negative_target'] else []
    return []

async def query(index,run,qid,variant):
    cfg=read(SOURCE/'frozen_config.json');params={k:cfg['retrieval'][k] for k in ('top_k','chunk_top_k','max_total_tokens','max_entity_tokens','max_relation_tokens','enable_rerank','only_need_context')}
    if not params['only_need_context']:raise RuntimeError('QA guard: only_need_context false')
    api=NoAPI();embed=ReplayEmbedding(qid,run)
    rag=native.make_rag(index,api,embed,cfg);await rag.initialize_storages()
    observer=Observer(run)
    for label in ('chunks','entities','relationships'):observer.vdb(getattr(rag,label+'_vdb'),label)
    question=next(q['question'] for q in rows(SOURCE/'frozen_questions_copy.jsonl') if q['qid']==qid)
    allrows=[]
    try:
        for mode in ('local','mix','naive'):
            embed.owner={'qid':qid,'mode':mode}
            start_call=len(embed.calls)
            observer.reset(qid,mode)
            result=await rag.aquery_data(question,param=QueryParam(mode=mode,**params))
            target=run/'native_source'/qid/variant/'queries'/mode;target.mkdir(parents=True,exist_ok=True)
            write(target/'result.json',result);observer.save(target)
            if result.get('status')!='success' or observer.fallback:raise RuntimeError(f'Native query failed/fallback: {qid} {variant} {mode}')
            original=read(OLD/'cases'/qid/'C_branch_3'/'queries'/mode/'result.json')
            expected_query_hash=read(OLD/'cases'/qid/'C_branch_3'/'queries'/mode/'completion.json')['query_embedding_sha256']
            mode_calls=embed.calls[start_call:]
            if not any(x['vector_sha256']==expected_query_hash and x['text_sha256']==hashlib.sha256(question.encode()).hexdigest() for x in mode_calls):
                raise RuntimeError('Historical full-question embedding hash was not replayed in this mode')
            ids=lambda d:[x['chunk_id'] for x in d['data']['chunks']]
            allrows.append({'qid':qid,'variant':variant,'mode':mode,'native_top5':json.dumps(ids(result)),
                'C3_original_top5':json.dumps(ids(original)),'top5_equal_to_original':ids(result)==ids(original),
                'result_sha256':sha(target/'result.json'),'trace_sha256':sha(target/'trace.json'),
                'api_calls':api.calls,'query_embedding_sha256s':json.dumps([x['vector_sha256'] for x in mode_calls]),
                'historical_full_question_embedding_sha256':expected_query_hash,
                'status':'native_replay_verified'})
        if api.calls:raise RuntimeError('API 0 guard tripped')
        return allrows
    finally:
        await rag.finalize_storages()

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);p.add_argument('--qid',required=True);p.add_argument('--variant',choices=VARIANTS,required=True)
    a=p.parse_args();run=a.run.resolve();qid=a.qid;variant=a.variant
    if qid not in QIDS:raise ValueError('QID not frozen')
    man=read(run/'source_intervention_manifest.json');case=next(x for x in man['cases'] if x['qid']==qid)
    if variant in ('G_E','G_R','G_ER','G_unrelated') and not targets_for(case,variant):
        write(run/'native_source'/qid/variant/'status.json',{'status':'not_applicable','reason':'No frozen target'});print('NOT_APPLICABLE');return
    src=original_index(qid)
    if sha(src/'clean300'/'graph_chunk_entity_relation.graphml')!=case['source_checkpoint_graph_sha256']:raise RuntimeError('Checkpoint graph changed')
    cache=cache_with_keywords(qid)
    dest=run/'native_source'/qid/variant/'index'
    if dest.exists():
        previous=read(dest.parent/'status.json')
        if previous['status']!='not_identifiable' or not (dest.parent/'storage_audit.json').exists():raise RuntimeError('Copy already exists; immutable attempt')
        changes=read(dest.parent/'storage_audit.json')['changes']
    else:
        dest.parent.mkdir(parents=True,exist_ok=True);shutil.copytree(src,dest)
        for f in dest.rglob('*'):
            if f.is_file():f.chmod(0o644)
        shutil.copyfile(cache,dest/'clean300'/'kv_store_llm_response_cache.json')
        baseline=projection(dest);changes=apply(dest,targets_for(case,variant));after=projection(dest)
        if baseline!=after:raise RuntimeError('Non-source graph/vector field changed')
        write(run/'native_source'/qid/variant/'storage_audit.json',{'status':'source_only_invariant_pass',
            'source_checkpoint_graph_sha256':case['source_checkpoint_graph_sha256'],'keyword_cache_sha256':sha(cache),
            'keyword_cache_path':str(cache),'projection':baseline,'changes':changes,
            'modified_index_file_hashes':native.filehashes(dest)})
    # A hard socket guard plus an LLM callback that always raises protects API=0.
    def blocked(*args,**kwargs):raise RuntimeError('API_0_NETWORK_GUARD')
    socket.socket.connect=blocked
    try:
        output=asyncio.run(query(dest,run,qid,variant))
        write(run/'native_source'/qid/variant/'status.json',{'status':'complete','api_calls':0,'native_queries':len(output)})
        write(run/'native_source'/qid/variant/'results.json',output)
        print('NATIVE_SOURCE_PASS',qid,variant,len(output),flush=True)
    except BaseException as e:
        write(run/'native_source'/qid/variant/'status.json',{'status':'not_identifiable','error_type':type(e).__name__,'error':str(e)[:300],'api_calls':0})
        raise

if __name__=='__main__':main()
