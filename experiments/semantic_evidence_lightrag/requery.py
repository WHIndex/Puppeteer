"""Correct an adapter protocol deviation; retain all original results and indexes."""
import argparse
import asyncio
from support import *
from backends import API, Embeddings
from native import Observers, query_all, snapshot


async def execute(run, source, dest):
    runtime(dest)
    from lightrag import LightRAG
    from lightrag.utils import EmbeddingFunc, logger
    logger.handlers=[];logger.propagate=True;logger.setLevel(logging.INFO)
    protocol=read(run/"frozen_protocol.json")
    hashes={str(p.relative_to(source/"index")):sha(p) for p in (source/"index").rglob("*") if p.is_file()}
    if (source/"index_hashes.json").exists():assert hashes==read(source/"index_hashes.json")
    shutil.copytree(source/"index",dest/"index")
    assert hashes=={str(p.relative_to(dest/"index")):sha(p) for p in (dest/"index").rglob("*") if p.is_file()}
    method=read(source/"intervention.json")["kg_chunk_pick_method"] if (source/"intervention.json").exists() else "VECTOR"
    write(dest/"revalidation_config.json",{"source":str(source.relative_to(run)),"source_index_hashes":hashes,
        "cause":"EmbeddingFunc defaults supports_asymmetric=False and discarded context=query. Earlier queries used empty instruction, contrary to frozen protocol.",
        "fix":"supports_asymmetric=True; actual query instruction verified from cache metadata", "kg_chunk_pick_method":method,
        "documents_or_graph_changed":False,"new_LLM_calls_allowed":False,"indexing_performed":False,
        "protocol_sha256":sha(run/"frozen_protocol.json"),"started_at":now()})
    api,embed=API(run,dest,online=False),Embeddings(run,dest)
    async def llm(prompt,system_prompt=None,history_messages=None,**kwargs):
        return await api(prompt,system_prompt,history_messages,**kwargs)
    async def embedding(texts,context="document",**kwargs):
        return await embed(texts,context=context,**kwargs)
    rag=LightRAG(working_dir=str(dest/"index"),workspace="pilot",llm_model_func=llm,llm_model_name="gpt-4o-mini",
        llm_model_kwargs={"temperature":0,"seed":42},
        embedding_func=EmbeddingFunc(embedding_dim=4096,max_token_size=32768,func=embedding,model_name="nvidia/NV-Embed-v2",supports_asymmetric=True),
        embedding_batch_num=4,default_embedding_timeout=600,default_llm_timeout=180,
        kg_chunk_pick_method=method,related_chunk_number=5,vector_db_storage_cls_kwargs={"cosine_better_than_threshold":.2},**protocol["index"])
    await rag.initialize_storages()
    observer=Observers(dest)
    try:
        await snapshot(rag,dest,"after")
        queries=await query_all(rag,observer,dest,protocol)
        assert embed.events and all(e["context"]=="query" for e in embed.events)
        for e in embed.events:
            for path in e["files"]:
                assert read(Path(path).with_suffix(".json"))["instruction"]
        write(dest/"status.json",{"status":"completed","queries":queries,"supports_asymmetric":True,"query_instruction_verified":True,"finished_at":now()})
    finally:
        observer.restore();await rag.finalize_storages();await embed.close();await api.close()
    assert hashes=={str(p.relative_to(source/"index")):sha(p) for p in (source/"index").rglob("*") if p.is_file()}
    write(dest/"index_hashes.json",{str(p.relative_to(dest/"index")):sha(p) for p in (dest/"index").rglob("*") if p.is_file()})


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--run",type=Path,required=True);p.add_argument("--source",required=True)
    a=p.parse_args();run=verify(a.run);source=(run/a.source).resolve()
    assert source.is_relative_to(run) and source.parent.name in ["arms","preindex","diagnostics"]
    assert read(source/"status.json")["status"]=="completed"
    dest=run/"query_revalidation"/source.relative_to(run);dest.mkdir(parents=True,exist_ok=False);setup(dest,"requery")
    try:asyncio.run(execute(run,source,dest))
    except BaseException as exc:
        write(dest/"status.json",{"status":"failed","type":type(exc).__name__,"reason":str(exc)});raise
