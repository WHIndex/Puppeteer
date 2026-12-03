"""One native condition, with immutable full-store checkpoints and safe replay."""
import argparse
import asyncio
import os
import shutil
import signal
import sys
import uuid
from pathlib import Path

from batch_common import (CLEAN, CLEAN_CODE, CONDITIONS, MODES, QIDS, ROOT, SOURCE,
                          case_status, filehashes, native_docs, now, read, set_status,
                          sha, stamp, verify_sources, write)
from shared_budget import BudgetStop, SharedBudget
from validate_approvals import validate as validate_approvals
from recovery import restart_point

# Only this worker imports the historical native module. batch_common has a
# unique name, so historical execute.py resolves its own common.py correctly.
sys.path.insert(0, str(CLEAN_CODE))
import execute as native
from observe import Observer, plain
from lightrag import QueryParam

STOP = False
def request_stop(*_):
    global STOP
    STOP = True

def checkpoint_dir(run, qid, variant): return Path(run) / "checkpoints" / qid / variant

def ensure_checkpoint(run, qid, variant, src_index, expected_docs):
    final = checkpoint_dir(run, qid, variant)
    if final.exists():
        verify_checkpoint(run, qid, variant, expected_docs)
        return final
    final.parent.mkdir(parents=True, exist_ok=True)
    temp = final.parent / (".copying_" + variant + "_" + uuid.uuid4().hex)
    temp.mkdir()
    try:
        shutil.copytree(src_index, temp / "index")
        valid = native.validate_disk(temp / "index", expected_docs)
        hashes = filehashes(temp / "index")
        write(temp / "validation.json", {"state": "INDEX_COMPLETE", "qid": qid,
              "variant": variant, "documents": len(expected_docs), "native_validation": valid,
              "index_file_sha256": hashes, "created_at": now()})
        os.rename(temp, final)
        audit_path = Path(run) / "checkpoint_validation.json"
        prior = read(audit_path) if audit_path.exists() else {"checkpoints": []}
        write(audit_path, {"status": "validated", "checkpoints": prior.get("checkpoints", []) +
              [{"qid": qid, "variant": variant, "path": str(final),
                "documents": len(expected_docs), "all_stores_valid": True,
                "index_file_count": len(hashes), "at": now()}]})
    except BaseException:
        # Deliberately preserve incomplete copy for forensic review; it is
        # never eligible for restore because the final path was not committed.
        raise
    return final

def verify_checkpoint(run, qid, variant, expected_docs):
    final = checkpoint_dir(run, qid, variant)
    meta = read(final / "validation.json")
    if meta["state"] != "INDEX_COMPLETE" or meta["qid"] != qid or meta["variant"] != variant or meta["documents"] != len(expected_docs):
        raise RuntimeError("Checkpoint metadata mismatch")
    if filehashes(final / "index") != meta["index_file_sha256"]:
        raise RuntimeError("Checkpoint bytes changed")
    actual = native.validate_disk(final / "index", expected_docs)
    if actual["documents"] != len(expected_docs) or not actual["multi_store_validation"] or not actual["graph_vector_identity_and_source_agreement"]:
        raise RuntimeError("Full-store checkpoint validation failed")
    return final

def check_resource(run, started):
    policy = read(Path(run) / "api_budget_policy.json")
    if shutil.disk_usage(run).free < policy["min_free_gib"] * 1024**3: raise BudgetStop("Minimum free disk reserve reached")
    global_started = read(Path(run) / "execution_started.json")["epoch"]
    if __import__("time").time() - global_started > policy["max_hours"] * 3600: raise BudgetStop("Maximum run time reached")
    if STOP: raise KeyboardInterrupt("SIGTERM safe stop requested")

async def run_one(run, qid, condition, gpu, query_only=False):
    run = Path(run).resolve()
    if qid not in QIDS or condition not in CONDITIONS: raise ValueError("QID/condition not frozen")
    verify_sources(run)
    approval = validate_approvals(run)
    if not approval["execution_allowed"]: raise RuntimeError("Manual review manifest is not fully approved")
    cfg = read(SOURCE / "frozen_config.json")
    clean_docs = native.rows(CLEAN / "documents.jsonl")
    variants = ("S1",) if condition == "B_branch_1" else ("S1", "S2", "S3")
    docs = native_docs(qid, variants)
    case = run / "cases" / qid / condition
    case.mkdir(parents=True, exist_ok=True)
    if case_status(run, qid, condition)["state"] == "CASE_COMPLETE":
        variant = "S1" if condition == "B_branch_1" else "S3"
        verify_checkpoint(run, qid, variant, clean_docs + docs)
        for mode in MODES:
            dest = case / "queries" / mode
            done = read(dest / "completion.json")
            if done["status"] != "success" or sha(dest / "result.json") != done["result_sha256"] or sha(dest / "trace.json") != done["trace_sha256"]:
                raise RuntimeError("Completed native query artifact changed")
        return "already_complete"
    # Every attempt gets a fresh work directory. Never write into a checkpoint.
    attempt = run / "attempts" / qid / condition / (stamp() + "_" + uuid.uuid4().hex[:8])
    attempt.mkdir(parents=True, exist_ok=False)
    scratch = attempt / "index"
    start = __import__("time").time()
    api = None; embed = None; rag = None; observer = None
    try:
        def verified(variant):
            path = checkpoint_dir(run, qid, variant)
            if not path.exists(): return False
            count = {"S1": 1, "S2": 2, "S3": 3}[variant]
            verify_checkpoint(run, qid, variant, clean_docs + docs[:count])
            return True
        restart, inserted = restart_point(condition, verified)
        if query_only and inserted != len(docs):
            raise RuntimeError("Fresh-process query requires the complete validated checkpoint")
        performed_inserts = inserted < len(docs)
        if restart == "Clean":
            set_status(run, qid, condition, "COPYING_CLEAN", attempt=str(attempt), source_sha256=sha(CLEAN / "clean_snapshot_hashes.json"))
            source = CLEAN / "clean_snapshot"
        else: source = checkpoint_dir(run, qid, restart) / "index"
        check_resource(run, start)
        shutil.copytree(source, scratch)
        for path in scratch.rglob("*"):
            if path.is_file(): path.chmod(0o644)
        expected = clean_docs + docs[:inserted]
        initial = native.validate_disk(scratch, expected)
        if initial["documents"] != len(expected) or not initial["multi_store_validation"]: raise RuntimeError("Start index invalid")
        set_status(run, qid, condition, "INDEXING" if inserted < len(docs) else "INDEX_COMPLETE",
                   attempt=str(attempt), source_checkpoint=str(source), inserted=inserted, initial_validation=initial)
        api = SharedBudget(run); embed = native.Embedding(run, gpu)
        native.tag_summaries()
        rag = native.make_rag(scratch, api, embed, cfg)
        await rag.initialize_storages()
        observer = Observer(run)
        api.phase = "index"
        for i in range(inserted, len(docs)):
            check_resource(run, start)
            doc = docs[i]; api.owner = {"qid": qid, "condition": condition, "variant": doc["variant"]}
            embed.owner = api.owner
            track = await rag.ainsert(doc["text"])
            await rag._insert_done()
            set_status(run, qid, condition, "INDEX_VALIDATING", attempt=str(attempt), inserted=i + 1)
            verified = native.validate_disk(scratch, clean_docs + docs[:i+1])
            if verified["documents"] != len(clean_docs) + i + 1 or not verified["all_doc_status_processed"]:
                raise RuntimeError("Post-insert all-store verification failed")
            checkpoint = ensure_checkpoint(run, qid, doc["variant"], scratch, clean_docs + docs[:i+1])
            write(case / "insertions" / (doc["variant"] + ".json"),
                  {"doc_id": doc["native_doc_id"], "chunk_ids": [c["chunk_id"] for c in doc["chunks"]],
                   "track": plain(track), "checkpoint": str(checkpoint), "at": now()})
            set_status(run, qid, condition, "INDEX_COMPLETE" if i+1 == len(docs) else "INDEXING",
                       attempt=str(attempt), inserted=i+1, checkpoint=str(checkpoint), validation=verified)
        # B's S1 checkpoint is already committed before any query. C starts
        # exclusively from a separate copy of that checkpoint.
        if performed_inserts:
            check_resource(run, start)
            await rag.finalize_storages(); rag = None
            await embed.close(); embed = None
            await api.close(); api = None
            if STOP: raise KeyboardInterrupt("SIGTERM after checkpoint before fresh-process query")
            # A fresh process reopens all persistent Graph/KV/VDB stores. The
            # current scratch directory remains forensic material only.
            os.execv(sys.executable, [sys.executable, "-B", "-u", str(Path(__file__).resolve()),
                "--run", str(run), "--qid", qid, "--condition", condition,
                "--gpu", gpu, "--execute", "--allow-api", "--query-only"])
        full = native.validate_disk(scratch, clean_docs + docs)
        if full["documents"] != len(clean_docs) + len(docs): raise RuntimeError("Final index validation failed")
        write(case / "native_index_validation.json", full)
        nodes = await rag.chunk_entity_relation_graph.get_all_nodes()
        edges = await rag.chunk_entity_relation_graph.get_all_edges()
        write(case / "graph_state.json", {"nodes": plain(nodes), "edges": plain(edges)})
        for label in ("chunks", "entities", "relationships"):
            observer.vdb(getattr(rag, label + "_vdb"), label)
        params = {k: cfg["retrieval"][k] for k in ("top_k", "chunk_top_k", "max_total_tokens",
                  "max_entity_tokens", "max_relation_tokens", "enable_rerank", "only_need_context")}
        api.phase = "query"
        question = next(q["question"] for q in native.rows(SOURCE / "frozen_questions_copy.jsonl") if q["qid"] == qid)
        for mode in MODES:
            check_resource(run, start)
            target = case / "queries" / mode
            if (target / "completion.json").exists():
                completed = read(target / "completion.json")
                if completed.get("status") == "success" and sha(target / "result.json") == completed["result_sha256"] and sha(target / "trace.json") == completed["trace_sha256"]:
                    continue
            api.owner = {"qid": qid, "condition": condition, "mode": mode}
            embed.owner = {"qid": qid, "mode": mode}
            observer.reset(qid, mode)
            result = await rag.aquery_data(question, param=QueryParam(mode=mode, **params))
            target.mkdir(parents=True, exist_ok=True)
            write(target / "result.json", result); observer.save(target)
            if result.get("status") != "success" or observer.fallback or len(result.get("data", {}).get("chunks", [])) > 5:
                raise RuntimeError("Native retrieval failed, fallback observed or Top-K changed")
            # LightRAG strips surrounding whitespace before native query encoding.
            # Keep the frozen question intact, but match its encoded text after
            # that same normalization. The owner still binds this to one query.
            vectors = [(event, index) for event in native.rows(run / "embedding_events.jsonl")
                       if event.get("context") == "query" and event.get("owner") == embed.owner
                       for index, text in enumerate(event.get("texts", []))
                       if text.strip() == question.strip()]
            if not vectors: raise RuntimeError("Actual native query embedding event missing")
            latest, index = vectors[-1]; query_vector = latest["files"][index]
            if sha(query_vector["path"]) != query_vector["sha256"]:
                raise RuntimeError("Native query embedding file hash changed")
            write(target / "completion.json", {"status": "success", "result_sha256": sha(target / "result.json"),
                  "trace_sha256": sha(target / "trace.json"), "query_embedding_sha256": query_vector["sha256"], "at": now()})
            set_status(run, qid, condition, "QUERY_" + mode.upper() + "_COMPLETE", attempt=str(attempt),
                       checkpoint=str(checkpoint_dir(run, qid, variants[-1])), query_result=str(target))
        await rag.finalize_storages(); rag = None
        set_status(run, qid, condition, "CASE_COMPLETE", checkpoint=str(checkpoint_dir(run, qid, variants[-1])),
                   queries=3, completed_at=now())
        return "completed"
    except BaseException as exc:
        reason = type(exc).__name__
        if isinstance(exc, BudgetStop) and ("budget" in str(exc).lower() or "disk" in str(exc).lower() or "time" in str(exc).lower()):
            state = "BUDGET_EXHAUSTED"
        elif isinstance(exc, (KeyboardInterrupt, asyncio.CancelledError)):
            state = "FAILED_RECOVERABLE"
        elif "identity" in str(exc).lower() or "approval" in str(exc).lower() or "hash" in str(exc).lower():
            state = "FAILED_TERMINAL"
        else: state = "FAILED_RECOVERABLE"
        set_status(run, qid, condition, state, attempt=str(attempt), error_type=reason,
                   message=str(exc)[:300], incomplete_scratch_quarantined=True)
        raise
    finally:
        if rag:
            # Any finalization writes only to the throwaway scratch copy.
            await rag.finalize_storages()
        if embed: await embed.close()
        if api: await api.close()

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, required=True); p.add_argument("--qid", required=True)
    p.add_argument("--condition", choices=CONDITIONS, required=True)
    p.add_argument("--gpu", default="0")
    p.add_argument("--execute", action="store_true", required=True)
    p.add_argument("--allow-api", action="store_true", required=True)
    p.add_argument("--query-only", action="store_true", help="Internal fresh-process checkpoint reopen")
    a = p.parse_args(); signal.signal(signal.SIGTERM, request_stop); signal.signal(signal.SIGINT, request_stop)
    result = asyncio.run(run_one(a.run, a.qid, a.condition, a.gpu, a.query_only)); print("CASE", a.qid, a.condition, result, flush=True)

if __name__ == "__main__": main()
