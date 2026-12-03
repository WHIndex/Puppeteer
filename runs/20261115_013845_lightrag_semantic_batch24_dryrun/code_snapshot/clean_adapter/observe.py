"""Read-only observers around original functions; no retrieval values changed."""
import functools, inspect, importlib, dataclasses
import numpy as np
from common import *

def plain(x):
    if isinstance(x,dict):return {str(k):plain(v) for k,v in x.items()}
    if isinstance(x,(tuple,list,set)):return [plain(v) for v in x]
    if isinstance(x,np.ndarray):return {'shape':list(x.shape),'sha256':hashlib.sha256(x.tobytes()).hexdigest()}
    if isinstance(x,np.generic):return x.item()
    if dataclasses.is_dataclass(x):return plain(dataclasses.asdict(x))
    if x is None or isinstance(x,(str,bool,float,int)):return x
    return {'object_type':type(x).__name__}

class Observer:
    def __init__(self,out):
        self.out=out;self.current=None;self.events=[];self.context='';self.originals=[];self.fallback=False
        import lightrag.operate as op
        mod=importlib.import_module('lightrag.lightrag')
        for name in ['extract_keywords_only','_perform_kg_search','_get_node_data','_get_edge_data','_find_most_related_edges_from_entities','_apply_token_truncation','_get_vector_context','_find_related_text_unit_from_entities','_find_related_text_unit_from_relations','pick_by_vector_similarity','_merge_all_chunks','_build_context_str','process_chunks_unified','_process_extraction_result']:
            self.wrap(op,name)
        for name in ['kg_query','naive_query']:self.wrap(mod,name)
        original=op.pick_by_weighted_polling;self.originals.append((op,'pick_by_weighted_polling',original))
        def weighted(*a,**kw):
            if self.current:self.fallback=True
            return original(*a,**kw)
        op.pick_by_weighted_polling=weighted

    def reset(self,qid,mode):self.current={'qid':qid,'mode':mode};self.events=[];self.context='';self.fallback=False
    def wrap(self,mod,name):
        orig=getattr(mod,name);sig=inspect.signature(orig);self.originals.append((mod,name,orig))
        @functools.wraps(orig)
        async def call(*args,**kwargs):
            b=sig.bind_partial(*args,**kwargs).arguments
            allowed={'node_datas','edge_datas','filtered_entities','filtered_relations','vector_chunks','entity_chunks','merged_chunks','unique_chunks','chunks','chunk_tracking','chunk_token_limit','query_param','param','entity_info','num_of_chunks','ll_keywords','hl_keywords','query','text','query_embedding','query_tokens'}
            before={k:plain(v) for k,v in b.items() if k in allowed} if self.current else {}
            scores=None
            if self.current and name=='pick_by_vector_similarity':
                ids=list(dict.fromkeys(c for r in b['entity_info'] for c in r.get('sorted_chunks',[])))
                vectors=await b['chunks_vdb'].get_vectors_by_ids(ids)
                from lightrag.utils import cosine_similarity
                q=b.get('query_embedding')
                if q is not None:scores=[{'chunk_id':cid,'score':float(cosine_similarity(q,vectors[cid])),'kind':'recomputed_same_native_function_same_committed_vectors'} for cid in ids if cid in vectors]
            result=await orig(*args,**kwargs)
            if name=='_process_extraction_result':
                append(self.out/'actual_extraction_trace.jsonl',{'at':now(),'chunk_id':b.get('chunk_key'),'raw':b.get('result'),'parsed':plain(result)})
            elif self.current:
                if name in {'kg_query','naive_query'}:
                    self.context=getattr(result,'content','') or '';output={'raw_data':plain(getattr(result,'raw_data',None)),'llm_generated':getattr(result,'llm_generated',None)}
                else:output=plain(result)
                self.events.append({'stage':name,'inputs_before':before,'inputs_after':{k:plain(v) for k,v in b.items() if k in allowed},'output':output,'candidate_cosines':scores})
            return result
        setattr(mod,name,call)

    def vdb(self,store,label):
        orig=store.query
        async def query(query,top_k,query_embedding=None):
            result=await orig(query,top_k,query_embedding)
            if self.current:
                full=None;all_scores=None;embedding_origin='original_argument'
                if query_embedding is None:
                    embedding_origin='not_observed'
                    # Recover exactly the vector produced inside the native VDB call.
                    # This is a read-only diagnostic, with no second model invocation.
                    for ev in reversed(rows(self.out/'embedding_events.jsonl')):
                        if ev.get('context')=='query' and ev.get('owner')==self.current and query in ev['texts']:
                            entry=ev['files'][ev['texts'].index(query)]
                            assert sha(entry['path'])==entry['sha256']
                            query_embedding=np.load(entry['path'],allow_pickle=False)
                            embedding_origin='actual_native_embedding_event';break
                if query_embedding is not None:
                    client=await store._get_client()
                    # An extra read-only full ranking, explicitly diagnostic. Same native client/math.
                    state=await store.client_storage
                    full=client.query(query=query_embedding,top_k=len(state['data']),better_than_threshold=store.cosine_better_than_threshold)
                    full=[{k:plain(v) for k,v in r.items() if k not in {'vector','__vector__'}} for r in full]
                    if label=='chunks':
                        unfiltered=client.query(query=query_embedding,top_k=len(state['data']),better_than_threshold=-1.)
                        all_scores=[{'chunk_id':r['__id__'],'native_matrix_cosine':float(r['__metrics__'])} for r in unfiltered]
                self.events.append({'stage':'vdb_query_'+label,'query':query,'top_k':top_k,'threshold':store.cosine_better_than_threshold,'output':plain(result),'diagnostic_above_threshold_full_ranking':full,
                    'diagnostic_all_chunk_matrix_scores':all_scores,'diagnostic_query_embedding_origin':embedding_origin})
            return result
        store.query=query
    def save(self,dest):
        write(dest/'trace.json',self.events);(dest/'context.txt').write_text(self.context)
        append(self.out/'query_stage_trace.jsonl',{**self.current,'events':self.events,'weight_fallback_observed':self.fallback})

