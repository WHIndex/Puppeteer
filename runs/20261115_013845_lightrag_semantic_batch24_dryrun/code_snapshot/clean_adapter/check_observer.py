"""No-network VDB observer check on an isolated historical-store fixture."""
import argparse, asyncio, shutil, socket
from common import *
runtime()
import numpy as np
from execute import make_rag
from observe import Observer

async def check(out):
    dest=out/'observer_validation'/stamp();dest.mkdir(parents=True,exist_ok=False)
    shutil.copytree(PILOT/'arms/A_clean/index/pilot',dest/'index/clean300')
    q=rows(out/'frozen_evaluation_questions.jsonl')[0]['question'];entry=read(DENSE/'vector_manifest.json')[key(q,QUERY)]
    assert sha(entry['path'])==entry['sha256']
    owner={'qid':'offline_fixture_not_main_measurement','mode':'naive'}
    async def llm(*a,**kw):raise AssertionError('Offline fixture must not call LLM')
    async def embed(texts,context='document',**kw):
        assert texts==[q] and context=='query'
        append(dest/'embedding_events.jsonl',{'owner':owner,'context':context,'texts':texts,'files':[entry]})
        return np.stack([np.load(entry['path'],allow_pickle=False)])
    rag=make_rag(dest/'index',llm,embed,read(out/'frozen_config.json'));await rag.initialize_storages()
    expected=await rag.chunks_vdb.query(q,5)
    observer=Observer(dest);observer.current=owner;observer.vdb(rag.chunks_vdb,'chunks')
    actual=await rag.chunks_vdb.query(q,5);ev=observer.events[-1]
    assert [(x['id'],float(x['distance'])) for x in actual]==[(x['id'],float(x['distance'])) for x in expected]
    assert ev['diagnostic_query_embedding_origin']=='actual_native_embedding_event'
    assert len(ev['diagnostic_all_chunk_matrix_scores'])==20
    above=[x for x in ev['diagnostic_all_chunk_matrix_scores'] if x['native_matrix_cosine']>=.2]
    assert [x['chunk_id'] for x in above[:5]]==[x['id'] for x in actual]
    write(dest/'trace.json',observer.events)
    await rag.finalize_storages()
    write(out/'observer_validation.json',{'passed':True,'at':now(),'API_calls':0,'new_model_inference_calls':0,
        'scope':'native VDB unit check on copied historical20 stores, not a new300 query result',
        'original_native_return_unchanged':True,'exact_actual_embedding_event_recovered':True,
        'diagnostic_full_matrix_order_reproduces_native_Top5':True,'fixture':str(dest)})

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args()
    old=socket.socket.connect
    def guard(self,address):
        if self.family==socket.AF_UNIX:return old(self,address)
        raise AssertionError('Observer unit check forbids network')
    socket.socket.connect=guard
    verify_inputs(a.run.resolve());asyncio.run(check(a.run.resolve()));verify_inputs(a.run.resolve())
    print('Native VDB observer passed: unchanged return and exact diagnostic ranking; no API/inference')

if __name__=='__main__':main()
