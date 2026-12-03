"""Native N3 insertion from a verified immutable B1 checkpoint, then fresh-process retrieval."""
import argparse
import asyncio
import os
import shutil
import signal
import sys
import time
import uuid
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"experiments/lightrag_branch_saturation_batch"))
from batch_common import CLEAN,CLEAN_CODE,QIDS,SOURCE,MODES,now,read,rows,sha,stamp,set_status,case_status,verify_sources,write
from shared_budget import SharedBudget,BudgetStop
from run_case import ensure_checkpoint,verify_checkpoint
from freeze import verify as verify_freeze

sys.path.insert(0,str(CLEAN_CODE))
import execute as native
from observe import Observer,plain
from lightrag import QueryParam

OLD=ROOT/"runs/20261115_102624_lightrag_branch_saturation_batch"
STOP=False
def stop(*_):
    global STOP
    STOP=True

def resource(run,start):
    policy=read(run/"api_budget_policy.json")
    if shutil.disk_usage(run).free<policy["min_free_gib"]*1024**3:raise BudgetStop("Disk free-space floor reached")
    if time.time()-start>policy["max_hours"]*3600:raise BudgetStop("Maximum runtime reached")
    if STOP:raise KeyboardInterrupt("Safe stop requested")

async def run_case(run,qid,gpu,query_only=False):
    run=Path(run).resolve();verify_freeze(run);verify_sources(snapshot=True)
    if qid not in QIDS:raise ValueError("QID outside frozen set")
    controls=[d for d in rows(run/"control_documents.jsonl") if d["qid"]==qid]
    if tuple(d["variant"] for d in controls)!=("T2","T3"):
        return "CONTROL_NOT_ELIGIBLE"
    if any(d["status"]!="approved_for_exploratory_native_control" for d in controls):
        return "CONTROL_NOT_ELIGIBLE"
    s1=next(d for d in rows(SOURCE/"frozen_eligible_documents.jsonl") if d["qid"]==qid and d["variant"]=="S1")
    clean_docs=native.rows(CLEAN/"documents.jsonl")
    docs=clean_docs+[s1]+controls
    verify_checkpoint(OLD,qid,"S1",clean_docs+[s1])
    case=run/"cases"/qid/"N_same_source_distinct_3"
    case.mkdir(parents=True,exist_ok=True)
    if case_status(run,qid,"N_same_source_distinct_3")["state"]=="CASE_COMPLETE":
        verify_checkpoint(run,qid,"T3",docs)
        for mode in MODES:
            p=case/"queries"/mode;record=read(p/"completion.json")
            if sha(p/"result.json")!=record["result_sha256"] or sha(p/"trace.json")!=record["trace_sha256"]:
                raise RuntimeError("Completed N3 query changed")
        return "already_complete"
    start=time.time()
    attempt=run/"attempts"/qid/(stamp()+"_"+uuid.uuid4().hex[:8]);attempt.mkdir(parents=True,exist_ok=False)
    scratch=attempt/"index"
    api=embed=rag=None
    try:
        inserted=0
        for variant,count in (("T3",2),("T2",1)):
            path=run/"checkpoints"/qid/variant
            if path.exists():
                verify_checkpoint(run,qid,variant,clean_docs+[s1]+controls[:count])
                inserted=count;break
        if query_only and inserted!=2:raise RuntimeError("Query-only restart requires complete T3 checkpoint")
        source=(OLD/"checkpoints"/qid/"S1"/"index") if inserted==0 else (run/"checkpoints"/qid/("T2" if inserted==1 else "T3")/"index")
        resource(run,start);shutil.copytree(source,scratch)
        for p in scratch.rglob("*"):
            if p.is_file():p.chmod(0o644)
        expected=clean_docs+[s1]+controls[:inserted]
        initial=native.validate_disk(scratch,expected)
        if initial["documents"]!=len(expected):raise RuntimeError("B1/T checkpoint copy invalid")
        set_status(run,qid,"N_same_source_distinct_3","INDEXING" if inserted<2 else "INDEX_COMPLETE",
                   attempt=str(attempt),starting_checkpoint=str(source),inserted=inserted)
        cfg=read(SOURCE/"frozen_config.json")
        api=SharedBudget(run);embed=native.Embedding(run,str(gpu));native.tag_summaries()
        rag=native.make_rag(scratch,api,embed,cfg);await rag.initialize_storages()
        observer=Observer(run);api.phase="index"
        for i in range(inserted,2):
            resource(run,start);d=controls[i]
            api.owner={"qid":qid,"condition":"N_same_source_distinct_3","variant":d["variant"]}
            embed.owner=api.owner
            track=await rag.ainsert(d["text"]);await rag._insert_done()
            verified=native.validate_disk(scratch,clean_docs+[s1]+controls[:i+1])
            if verified["documents"]!=302+i:raise RuntimeError("Post-insert document count mismatch")
            checkpoint=ensure_checkpoint(run,qid,d["variant"],scratch,clean_docs+[s1]+controls[:i+1])
            write(case/"insertions"/(d["variant"]+".json"),{"at":now(),"doc_id":d["native_doc_id"],
                  "chunk_ids":[x["chunk_id"] for x in d["chunks"]],"track":plain(track),"checkpoint":str(checkpoint)})
            set_status(run,qid,"N_same_source_distinct_3","INDEX_COMPLETE" if i==1 else "INDEXING",
                       attempt=str(attempt),inserted=i+1,checkpoint=str(checkpoint),validation=verified)
        if inserted<2:
            await rag.finalize_storages();rag=None
            await embed.close();embed=None
            await api.close();api=None
            if STOP:raise KeyboardInterrupt("Safe stop after checkpoint")
            os.execv(sys.executable,[sys.executable,"-B","-u",str(HERE/"native_control.py"),
                "--run",str(run),"--qid",qid,"--gpu",str(gpu),"--execute","--allow-api","--query-only"])
        full=native.validate_disk(scratch,docs)
        write(case/"native_index_validation.json",full)
        nodes=await rag.chunk_entity_relation_graph.get_all_nodes()
        edges=await rag.chunk_entity_relation_graph.get_all_edges()
        write(case/"graph_state.json",{"nodes":plain(nodes),"edges":plain(edges)})
        for label in ("chunks","entities","relationships"):
            observer.vdb(getattr(rag,label+"_vdb"),label)
        params={k:cfg["retrieval"][k] for k in ("top_k","chunk_top_k","max_total_tokens",
                "max_entity_tokens","max_relation_tokens","enable_rerank","only_need_context")}
        question=next(q["question"] for q in rows(SOURCE/"frozen_questions_copy.jsonl") if q["qid"]==qid)
        api.phase="query"
        for mode in MODES:
            resource(run,start);target=case/"queries"/mode
            if (target/"completion.json").exists():
                prior=read(target/"completion.json")
                if sha(target/"result.json")==prior["result_sha256"] and sha(target/"trace.json")==prior["trace_sha256"]:continue
            api.owner={"qid":qid,"condition":"N_same_source_distinct_3","mode":mode}
            embed.owner={"qid":qid,"mode":mode};observer.reset(qid,mode)
            result=await rag.aquery_data(question,param=QueryParam(mode=mode,**params))
            target.mkdir(parents=True,exist_ok=True)
            write(target/"result.json",result);observer.save(target)
            if result.get("status")!="success" or observer.fallback or len(result.get("data",{}).get("chunks",[]))>5:
                raise RuntimeError("Native query failed, fell back, or exceeded Top-5")
            hits=[(e,i) for e in rows(run/"embedding_events.jsonl")
                  if e.get("context")=="query" and e.get("owner")==embed.owner
                  for i,text in enumerate(e.get("texts",[])) if text.strip()==question.strip()]
            if not hits:raise RuntimeError("Native query embedding event missing")
            e,i=hits[-1];record=e["files"][i]
            if sha(record["path"])!=record["sha256"]:raise RuntimeError("Query vector hash changed")
            write(target/"completion.json",{"status":"success","result_sha256":sha(target/"result.json"),
                  "trace_sha256":sha(target/"trace.json"),"query_embedding_sha256":record["sha256"],"at":now()})
            set_status(run,qid,"N_same_source_distinct_3","QUERY_"+mode.upper()+"_COMPLETE",attempt=str(attempt))
        await rag.finalize_storages();rag=None
        set_status(run,qid,"N_same_source_distinct_3","CASE_COMPLETE",checkpoint=str(run/"checkpoints"/qid/"T3"),completed_at=now())
        return "completed"
    except BaseException as exc:
        state="BUDGET_EXHAUSTED" if isinstance(exc,BudgetStop) and any(t in str(exc).lower() for t in ("budget","disk","time")) else "FAILED_RECOVERABLE"
        set_status(run,qid,"N_same_source_distinct_3",state,attempt=str(attempt),error_type=type(exc).__name__,error=str(exc)[:250])
        raise
    finally:
        if rag is not None:
            try:await rag.finalize_storages()
            except Exception:pass
        if embed is not None:
            try:await embed.close()
            except Exception:pass
        if api is not None:
            try:await api.close()
            except Exception:pass

def main():
    p=argparse.ArgumentParser();p.add_argument("--run",required=True,type=Path);p.add_argument("--qid",required=True)
    p.add_argument("--gpu",default="1");p.add_argument("--execute",action="store_true");p.add_argument("--allow-api",action="store_true")
    p.add_argument("--query-only",action="store_true");a=p.parse_args()
    if not (a.execute and a.allow_api):raise SystemExit("Native execution requires explicit flags")
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    print("N3_CASE",a.qid,asyncio.run(run_case(a.run,a.qid,a.gpu,a.query_only)),flush=True)

if __name__=="__main__":main()
