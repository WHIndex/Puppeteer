"""Post-failure checks only. Reopen a historical all-store COPY; zero inference/API."""
import argparse, asyncio, shutil, socket, ast
import numpy as np
from common import *

async def check(out):
    from execute import make_rag, validate_disk
    fixture=out/'offline_storage_fixture';fixture.mkdir(exist_ok=False)
    src=PILOT/'arms/A_clean/index/pilot';dest=fixture/'index/clean300';shutil.copytree(src,dest)
    original=filehashes(src)
    docs=read(dest/'kv_store_full_docs.json');chunks=read(dest/'kv_store_text_chunks.json')
    inputs=[{'native_doc_id':did,'text':d['content'],'chunks':[{'chunk_id':cid,'content':c['content']} for cid,c in chunks.items() if c['full_doc_id']==did]} for did,d in docs.items()]
    first=validate_disk(fixture/'index',inputs)
    async def deny(*a,**kw):raise AssertionError('Offline storage check attempted model call')
    rag=make_rag(fixture/'index',deny,deny,read(out/'frozen_config.json'));await rag.initialize_storages()
    nodes=await rag.chunk_entity_relation_graph.get_all_nodes();edges=await rag.chunk_entity_relation_graph.get_all_edges()
    vector_checks={}
    for name in ['chunks','entities','relationships']:
        store=getattr(rag,name+'_vdb');state=await store.client_storage
        ids=[r['__id__'] for r in state['data']];vectors=await store.get_vectors_by_ids(ids)
        vector_checks[name]=all(np.asarray(v).shape==(4096,) and np.isfinite(v).all() for v in vectors.values()) and len(vectors)==len(ids)
    await rag.finalize_storages()
    assert len(nodes)==first['nodes'] and len(edges)==first['edges'] and all(vector_checks.values())
    # Deliberately incomplete test COPY, never original stores.
    broken=fixture/'inconsistent_copy';shutil.copytree(fixture/'index',broken)
    path=broken/'clean300/kv_store_text_chunks.json';data=read(path);data.pop(next(iter(data)));write(path,data)
    rejected=False
    try:validate_disk(broken,inputs)
    except AssertionError:rejected=True
    assert rejected and filehashes(src)==original
    write(out/'offline_storage_validation.json',{'passed':True,'scope':'historical20 all-store copy only; NOT a new300 index',
        'native_reopen':True,'vector_read_checks':vector_checks,'inconsistent_copy_rejected':rejected,'original_stores_unchanged':True,
        'API_calls':0,'model_inference_calls':0,'nodes':len(nodes),'edges':len(edges),'documents':len(inputs)})

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=a.run.resolve();runtime()
    connect=socket.socket.connect
    def guard(self,address):
        if self.family==socket.AF_UNIX:return connect(self,address)
        raise AssertionError('Offline checks forbid network')
    socket.socket.connect=guard
    for f in HERE.glob('*.py'):ast.parse(f.read_text(),filename=str(f))
    verify_inputs(out);asyncio.run(check(out));verify_inputs(out)
    print('Offline syntax, complete-store reopen and inconsistent-store rejection passed; no API or inference')

if __name__=='__main__':main()
