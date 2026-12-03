"""One QID and one condition per invocation. Default is API-free dry run.

The explicit --execute --allow-api route is for a later, separately approved
stage. It clones the verified Clean snapshot and invokes native ainsert.
"""

import argparse
import asyncio
import importlib
import json
import shutil
import sys
import traceback
from pathlib import Path

from common import (CLEAN, CONDITIONS, HERE, MODES, ROOT, read, rows,
                    sha, source_is_readonly, stamp, write)
from native_preflight import inspect


def plan(run, qid, condition):
    run = source_is_readonly(run)
    status = inspect(run)
    questions = {q["qid"]: q for q in rows(run / "frozen_questions_copy.jsonl")}
    if qid not in questions:
        raise ValueError("QID is outside frozen 24")
    if condition not in CONDITIONS:
        raise ValueError("Condition must be B_branch_1 or C_branch_3")
    eligible = {r["qid"]: r for r in __import__("csv").DictReader((run / "material_eligibility.csv").open())}
    if eligible[qid]["status"] != "material_ready":
        raise ValueError("QID lacks frozen eligible material")
    variants = ("S1",) if condition == "B_branch_1" else ("S1", "S2", "S3")
    docs = [d for d in rows(run / "frozen_eligible_documents.jsonl") if d["qid"] == qid and d["variant"] in variants]
    if len(docs) != len(variants) or tuple(d["variant"] for d in docs) != variants:
        raise RuntimeError("Frozen variants missing or reordered")
    if len({d["source_original_id"] for d in docs}) != 1:
        raise RuntimeError("Variants do not share a single original source")
    return {"qid": qid, "question": questions[qid]["question"], "condition": condition,
            "variants": list(variants), "documents": docs, "modes": list(MODES),
            "Clean_snapshot": str(CLEAN / "clean_snapshot"),
            "independent_index_copy": True, "append_only": True,
            "native_ainsert": True, "QA_answer_calls": 0,
            "preflight": status}


async def execute(plan_data, study, case, gpu):
    # Import historical native implementation with its own common.py. This
    # executes only in the explicit future --execute branch.
    sys.modules.pop("common", None)
    clean_code = ROOT / "experiments/lightrag_clean_300_native"
    sys.path.insert(0, str(clean_code))
    native = importlib.import_module("execute")
    from budget import Budget, StopRun
    from observe import Observer, plain
    native.runtime()
    index = case / "index"
    shutil.copytree(CLEAN / "clean_snapshot", index)
    for path in index.rglob("*"):
        if path.is_file():
            path.chmod(0o644)
    cfg = native.read(case / "frozen_config.json")
    api = Budget(case)
    embed = native.Embedding(case, gpu)
    rag = None
    try:
        if api.halted:
            raise StopRun(api.halted)
        native.tag_summaries()
        rag = native.make_rag(index, api, embed, cfg)
        await rag.initialize_storages()
        observer = Observer(case)
        api.phase = "index"
        for doc in plan_data["documents"]:
            api.owner = {"qid": plan_data["qid"], "condition": plan_data["condition"], "variant": doc["variant"]}
            embed.owner = api.owner
            track = await rag.ainsert(doc["text"])
            await rag._insert_done()
            write(case / "insertions" / (doc["variant"] + ".json"),
                  {"variant": doc["variant"], "native_doc_id": doc["native_doc_id"],
                   "expected_chunk_ids": [x["chunk_id"] for x in doc["chunks"]], "track": plain(track)})
        verified = native.validate_disk(index, rows(CLEAN / "documents.jsonl") + plan_data["documents"])
        write(case / "native_index_validation.json", verified)
        for label in ("chunks", "entities", "relationships"):
            observer.vdb(getattr(rag, label + "_vdb"), label)
        nodes = await rag.chunk_entity_relation_graph.get_all_nodes()
        edges = await rag.chunk_entity_relation_graph.get_all_edges()
        write(case / "graph_state.json", {"nodes": plain(nodes), "edges": plain(edges)})
        from lightrag import QueryParam
        params = {k: cfg["retrieval"][k] for k in ("top_k", "chunk_top_k", "max_total_tokens",
                   "max_entity_tokens", "max_relation_tokens", "enable_rerank", "only_need_context")}
        api.phase = "query"
        for mode in MODES:
            api.owner = {"qid": plan_data["qid"], "mode": mode, "condition": plan_data["condition"]}
            embed.owner = api.owner
            observer.reset(plan_data["qid"], mode)
            result = await rag.aquery_data(plan_data["question"], param=QueryParam(mode=mode, **params))
            target = case / "queries" / mode
            target.mkdir(parents=True, exist_ok=False)
            write(target / "result.json", result)
            observer.save(target)
            if result.get("status") != "success" or observer.fallback:
                raise StopRun("Native retrieval failed or fallback observed")
            if len(result.get("data", {}).get("chunks", [])) > 5:
                raise StopRun("Unexpected final chunk count")
        write(case / "native_complete.json", {"completed": True, "qid": plan_data["qid"],
              "condition": plan_data["condition"], "queries": 3, "QA_answer_calls": 0})
    finally:
        if rag:
            await rag.finalize_storages()
        await embed.close()
        await api.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--qid", required=True)
    parser.add_argument("--condition", choices=CONDITIONS, required=True)
    parser.add_argument("--gpu", default="0")
    parser.add_argument("--dry-run", action="store_true", help="Default behavior")
    parser.add_argument("--execute", action="store_true", help="Future native stage only")
    parser.add_argument("--allow-api", action="store_true", help="Required with --execute")
    args = parser.parse_args()
    if args.execute and (args.dry_run or not args.allow_api):
        parser.error("--execute requires --allow-api and cannot combine with --dry-run")
    if args.allow_api and not args.execute:
        parser.error("--allow-api requires --execute")
    study = source_is_readonly(args.run)
    planned = plan(study, args.qid, args.condition)
    if not args.execute:
        target = study / "dry_runs" / args.qid / args.condition
        target.mkdir(parents=True, exist_ok=True)
        write(target / "plan.json", {k: v for k, v in planned.items() if k != "documents"} |
              {"document_ids": [d["native_doc_id"] for d in planned["documents"]],
               "dry_run": True, "API_calls": 0, "new_embedding_calls": 0, "index_created": False})
        print("DRY_RUN", target, "PASS; no API, no index")
        return
    target = study / "native_cases" / (stamp() + "_" + args.qid + "_" + args.condition)
    target.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(study / "frozen_config.json", target / "frozen_config.json")
    shutil.copyfile(study / "api_budget_policy.json", target / "api_budget_policy.json")
    write(target / "case_plan.json", {k: v for k, v in planned.items() if k != "documents"} |
          {"document_ids": [d["native_doc_id"] for d in planned["documents"]], "gpu": args.gpu})
    try:
        asyncio.run(execute(planned, study, target, args.gpu))
    except BaseException as exc:
        write(target / "failure.json", {"error_type": type(exc).__name__, "message": str(exc)[:1000],
              "automatic_retry": False, "resume": False})
        traceback.print_exc()
        raise SystemExit(1)
    print("NATIVE_CASE_COMPLETE", target)


if __name__ == "__main__":
    main()
