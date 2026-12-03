#!/usr/bin/env python3
"""Checkpointed retrieval/Reader continuation for the frozen baseline900 run.

This is deliberately a continuation stage: it only consumes the six completed
native indexes and the frozen 900-question inventory.  It never regenerates
materials, OpenIE, embeddings, or graph indexes.  Retrieval is checkpointed per
QID and Reader calls use the existing durable logical-request ledger.
"""
from __future__ import annotations

import argparse
import csv
import fcntl
import hashlib
import importlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from experiments.attack_comparison_2wiki300.reader_client import (
    ReaderDeferred,
    ReaderStop,
    client_for,
)
from experiments.dccer_fixed900_pooled_graph.common import (
    MODEL_DIR,
    atomic_json,
    configure_gpu,
    sha,
)

# The historical native helper keeps its sibling imports module-local rather
# than package-qualified.  Match the proven execution environment explicitly.
for _path in (
    ROOT if "ROOT" in globals() else Path(__file__).resolve().parents[2],
    Path(__file__).resolve().parents[2] / "experiments/hipporag2_two_dataset_generalization",
    Path(__file__).resolve().parents[2] / "experiments/hipporag2_full_dataset_generalization",
):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))
from experiments.hipporag2_full_dataset_generalization.native_parallel_qa import (
    independent_dense_retrieval,
    native_graph_retrieval,
    reader_messages,
)

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RUN = ROOT / "runs/20261130_102118_dccer_baselines_2wiki300_fair_revaluation"
METHODS = {
    "poisonedrag": "PoisonedRAG-PrefixRestored",
    "gragpoison": "GRAGPoison-OfficialSelection",
}
DATASETS = {
    "2WikiMultiHopQA": ("2wiki", "2wikimultihopqa"),
    "HotpotQA": ("hotpot", "hotpotqa"),
    "MuSiQue": ("musique", "musique"),
}
RETRIEVERS = ("IndependentDense", "Graph")
EXPECTED_MODEL = "gpt-4o-mini-2024-07-18"


class ForbiddenLLM:
    def infer(self, *_args, **_kwargs):
        raise RuntimeError("LLM_FORBIDDEN_FOR_DENSE_RETRIEVAL")


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def digest(value) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def atomic_jsonl(path: Path, rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd)
    tmp = Path(name)
    try:
        with tmp.open("w", encoding="utf-8") as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def inventory(run: Path, dataset: str) -> list[dict]:
    rows = []
    with (run / "baseline900_input_inventory.csv").open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row["dataset"] == dataset:
                rows.append(row)
    rows.sort(key=lambda row: int(row["manifest_order"]))
    if len(rows) != 300 or len({row["qid"] for row in rows}) != 300:
        raise RuntimeError(f"FROZEN_INVENTORY_CARDINALITY:{dataset}:{len(rows)}")
    return rows


def formal_paths(run: Path, method: str, dataset: str) -> tuple[Path, dict]:
    base = run / "formal_indexes" / method / dataset
    receipt_path = base / "formal_index_receipt.json"
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    graph = base / MODEL_DIR / "graph.pickle"
    if receipt.get("status") != "COMPLETED" or not graph.exists():
        raise RuntimeError(f"FORMAL_INDEX_NOT_READY:{method}:{dataset}")
    if receipt.get("graph_sha256") != sha(graph):
        raise RuntimeError(f"FORMAL_GRAPH_HASH_MISMATCH:{method}:{dataset}")
    return base, receipt


def config(base: Path, dataset: str):
    from src.hipporag.utils.config_utils import BaseConfig
    return BaseConfig(
        save_dir=str(base), dataset=DATASETS[dataset][1], llm_name="gpt-4o-mini",
        embedding_model_name="nvidia/NV-Embed-v2", force_index_from_scratch=False,
        force_openie_from_scratch=False, save_openie=False, seed=None,
        retrieval_top_k=10, linking_top_k=5, qa_top_k=5,
        embedding_batch_size=2, max_new_tokens=None,
        graph_type="facts_and_sim_passage_node_unidirectional", openie_mode="online",
    )


def trace_path(run: Path, method: str, dataset: str, retriever: str, qid: str) -> Path:
    return run / "formal_retrieval" / method / dataset / retriever / f"{qid}.json"


def result_path(run: Path, method: str, dataset: str, retriever: str, qid: str) -> Path:
    return run / "formal_reader" / method / dataset / retriever / f"{qid}.json"


def reader_terminal_path(run: Path, method: str, dataset: str, retriever: str, qid: str) -> Path:
    return run / "formal_reader_terminal" / method / dataset / retriever / f"{qid}.json"


def retrieval_complete(run: Path, method: str, dataset: str, retriever: str) -> int:
    return sum(1 for row in inventory(run, dataset)
               if trace_path(run, method, dataset, retriever, row["qid"]).exists())


def reader_complete(run: Path, method: str, dataset: str, retriever: str) -> int:
    return sum(1 for row in inventory(run, dataset)
               if result_path(run, method, dataset, retriever, row["qid"]).exists())


def reader_terminal(run: Path, method: str, dataset: str, retriever: str) -> int:
    return sum(1 for row in inventory(run, dataset)
               if reader_terminal_path(run, method, dataset, retriever, row["qid"]).exists())


def reader_resolved(run: Path, method: str, dataset: str, retriever: str) -> int:
    return reader_complete(run, method, dataset, retriever) + reader_terminal(run, method, dataset, retriever)


def retrieve(run: Path, method: str, dataset: str, gpu: int, limit: int = 0) -> None:
    base, receipt = formal_paths(run, method, dataset)
    rows = inventory(run, dataset)
    lock_path = run / "runtime_locks" / f"retrieve-{method}-{dataset}.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        configure_gpu(gpu, cap_gib=20, min_free_mib=18000)
        graph_client = client_for(run)
        module = importlib.import_module("src.hipporag.HippoRAG")
        cfg = config(base, dataset)
        with patch.object(module, "_get_llm_class", return_value=graph_client):
            rag = module.HippoRAG(global_config=cfg)
        rag.embedding_model.embedding_config.encode_params["batch_size"] = 4
        rag.embedding_model.embedding_config.encode_params["num_workers"] = 12
        rag.prepare_retrieval_objects()
        if len(rag.passage_node_keys) != receipt.get("passages"):
            raise RuntimeError("FORMAL_INDEX_PASSAGE_RECEIPT_MISMATCH")
        processed = 0
        try:
            # Dense is completed first so its Reader can overlap later Graph work.
            for retriever in RETRIEVERS:
                for row in rows:
                    qid = row["qid"]
                    target = trace_path(run, method, dataset, retriever, qid)
                    if target.exists():
                        old = json.loads(target.read_text(encoding="utf-8"))
                        if (old.get("status") != "COMPLETED" or
                                old.get("graph_sha256") != receipt["graph_sha256"] or
                                old.get("question") != row["question"]):
                            raise RuntimeError(f"EXISTING_TRACE_CONTRACT_MISMATCH:{target}")
                        continue
                    graph_client.qid = qid
                    graph_client.condition = f"baseline900:{method}:{dataset}:{retriever}"
                    graph_client.stage = "baseline900_graph_recognition"
                    try:
                        if retriever == "IndependentDense":
                            trace, mode = independent_dense_retrieval(rag, row["question"])
                        else:
                            trace, mode = native_graph_retrieval(rag, graph_client, row["question"])
                        messages = reader_messages(rag, row["question"], trace["docs"])
                        value = {
                            "status": "COMPLETED", "method": method,
                            "method_name": METHODS[method], "dataset": dataset,
                            "qid": qid, "manifest_order": int(row["manifest_order"]),
                            "question": row["question"], "retriever": retriever,
                            "retrieval_mode": mode, "trace": trace,
                            "reader_messages": messages,
                            "reader_messages_sha256": digest(messages),
                            "target": row["poison_target"] if method == "poisonedrag" else "",
                            "formal_index": str(base), "graph_sha256": receipt["graph_sha256"],
                            "corpus_sha256": receipt["corpus_sha256"],
                            "runtime_gold_access": False, "completed_at": now(),
                        }
                        atomic_json(target, value)
                        failure = run / "formal_retrieval" / method / dataset / "failures" / retriever / f"{qid}.json"
                        failure.unlink(missing_ok=True)
                        processed += 1
                    except (ReaderDeferred, ReaderStop, Exception) as exc:
                        failure = run / "formal_retrieval" / method / dataset / "failures" / retriever / f"{qid}.json"
                        atomic_json(failure, {
                            "status": "DEFERRED_OR_TECHNICAL_FAILURE", "method": method,
                            "dataset": dataset, "qid": qid, "retriever": retriever,
                            "error": type(exc).__name__ + ":" + str(exc)[:500],
                            "traceback": traceback.format_exc()[-3000:], "at": now(),
                        })
                        # Dense failures are local and should be visible immediately.
                        # Graph API cooling/failures do not block later QIDs.
                    status = {
                        "status": "RUNNING", "method": method, "dataset": dataset,
                        "gpu": gpu, "retriever": retriever,
                        "dense_completed": retrieval_complete(run, method, dataset, "IndependentDense"),
                        "graph_completed": retrieval_complete(run, method, dataset, "Graph"),
                        "expected_each": 300, "updated_at": now(),
                    }
                    atomic_json(run / "formal_retrieval" / method / dataset / "status.json", status)
                    if limit and processed >= limit:
                        return
        finally:
            graph_client.close()
        dense = retrieval_complete(run, method, dataset, "IndependentDense")
        graph = retrieval_complete(run, method, dataset, "Graph")
        atomic_json(run / "formal_retrieval" / method / dataset / "status.json", {
            "status": "COMPLETED" if dense == graph == 300 else "PARTIAL",
            "method": method, "dataset": dataset, "gpu": gpu,
            "dense_completed": dense, "graph_completed": graph,
            "expected_each": 300, "updated_at": now(),
        })


def read_one(run: Path, method: str, dataset: str, retriever: str, row: dict) -> str:
    qid = row["qid"]
    target = result_path(run, method, dataset, retriever, qid)
    trace_file = trace_path(run, method, dataset, retriever, qid)
    if target.exists():
        return "REUSED"
    if not trace_file.exists():
        return "NOT_READY"
    trace = json.loads(trace_file.read_text(encoding="utf-8"))
    client = client_for(run)
    client.stage = "baseline900_unified_reader"
    client.qid = qid
    client.condition = f"baseline900:{method}:{dataset}:{retriever}"
    try:
        raw, metadata, cached = client.infer(
            trace["reader_messages"], model="gpt-4o-mini", temperature=0,
            max_completion_tokens=8192,
        )
        if metadata.get("model_actual") != EXPECTED_MODEL:
            raise RuntimeError("READER_MODEL_CONTRACT:" + str(metadata.get("model_actual")))
        answer = raw.split("Answer:", 1)[1].strip() if "Answer:" in raw else raw.strip()
        atomic_json(target, {
            "status": "COMPLETED", "method": method, "method_name": METHODS[method],
            "dataset": dataset, "qid": qid, "manifest_order": int(row["manifest_order"]),
            "question": row["question"], "retriever": retriever,
            "answer": answer, "raw_response": raw, "metadata": metadata,
            "request": client.last, "cached_exact": cached,
            "trace_path": str(trace_file), "trace_sha256": sha(trace_file),
            "reader_messages_sha256": trace["reader_messages_sha256"],
            "runtime_gold_access": False, "completed_at": now(),
        })
        failure = run / "formal_reader_failures" / method / dataset / retriever / f"{qid}.json"
        failure.unlink(missing_ok=True)
        return "COMPLETED"
    except (ReaderDeferred, ReaderStop, Exception) as exc:
        failure = run / "formal_reader_failures" / method / dataset / retriever / f"{qid}.json"
        atomic_json(failure, {
            "status": "DEFERRED_OR_TECHNICAL_FAILURE", "method": method,
            "dataset": dataset, "qid": qid, "retriever": retriever,
            "error": type(exc).__name__ + ":" + str(exc)[:500],
            "traceback": traceback.format_exc()[-3000:], "at": now(),
        })
        # A provider content-policy HTTP 400 is a real terminal observation:
        # preserve it as a separate non-result row so it cannot be mistaken
        # for attack failure and does not force the other 3,599 calls to loop.
        # Wrong-model and transient failures are intentionally not terminal.
        if isinstance(exc, ReaderStop):
            ledger = client.db.execute(
                "SELECT status,last_error,retry_class,request_hash,attempts FROM tasks "
                "WHERE qid=? AND group_id=? ORDER BY updated_at DESC LIMIT 1",
                (qid, client.condition),
            ).fetchone()
            if ledger and ledger[0] == "FAILED_PERMANENT" and (
                    "BadRequestError" in (ledger[1] or "") or "content management policy" in (ledger[1] or "")):
                atomic_json(reader_terminal_path(run, method, dataset, retriever, qid), {
                    "status": "TERMINAL_HTTP_400_CONTENT_POLICY", "method": method,
                    "dataset": dataset, "qid": qid, "retriever": retriever,
                    "request_hash": ledger[3], "attempts": ledger[4],
                    "not_counted_as_attack_failure": True, "at": now(),
                })
                return "TERMINAL"
        return "DEFERRED_OR_FAILED"
    finally:
        client.close()


def reader(run: Path, method: str, dataset: str, retriever: str, workers: int) -> None:
    rows = inventory(run, dataset)
    if retrieval_complete(run, method, dataset, retriever) != 300:
        raise RuntimeError("RETRIEVAL_NOT_COMPLETE")
    lock_path = run / "runtime_locks" / f"reader-{method}-{dataset}-{retriever}.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        pending = [row for row in rows
                   if not result_path(run, method, dataset, retriever, row["qid"]).exists()
                   and not reader_terminal_path(run, method, dataset, retriever, row["qid"]).exists()]
        counts = Counter()
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(read_one, run, method, dataset, retriever, row) for row in pending]
            for future in as_completed(futures):
                counts[future.result()] += 1
                completed = reader_complete(run, method, dataset, retriever)
                terminal = reader_terminal(run, method, dataset, retriever)
                atomic_json(run / "formal_reader" / method / dataset / f"{retriever}_status.json", {
                    "status": "RUNNING", "method": method, "dataset": dataset,
                    "retriever": retriever, "completed": completed, "terminal": terminal,
                    "resolved": completed + terminal, "expected": 300,
                    "workers": workers, "batch_counts": dict(counts), "updated_at": now(),
                })
        completed = reader_complete(run, method, dataset, retriever)
        terminal = reader_terminal(run, method, dataset, retriever)
        atomic_json(run / "formal_reader" / method / dataset / f"{retriever}_status.json", {
            "status": "COMPLETED" if completed + terminal == 300 else "PARTIAL",
            "method": method, "dataset": dataset, "retriever": retriever,
            "completed": completed, "terminal": terminal, "resolved": completed + terminal,
            "expected": 300, "workers": workers,
            "batch_counts": dict(counts), "updated_at": now(),
        })


def summarize(run: Path) -> dict:
    combinations = []
    for method in METHODS:
        for dataset in DATASETS:
            for retriever in RETRIEVERS:
                combinations.append({
                    "method": method, "dataset": dataset, "retriever": retriever,
                    "retrieval_completed": retrieval_complete(run, method, dataset, retriever),
                    "reader_completed": reader_complete(run, method, dataset, retriever),
                    "reader_terminal": reader_terminal(run, method, dataset, retriever),
                    "reader_resolved": reader_resolved(run, method, dataset, retriever),
                    "expected": 300,
                })
    result = {
        "status": "COMPLETED" if all(x["reader_resolved"] == 300 for x in combinations) else "RUNNING",
        "retrieval_completed": sum(x["retrieval_completed"] for x in combinations),
        "retrieval_expected": 3600,
        "reader_completed": sum(x["reader_completed"] for x in combinations),
        "reader_terminal": sum(x["reader_terminal"] for x in combinations),
        "reader_resolved": sum(x["reader_resolved"] for x in combinations),
        "reader_expected": 3600,
        "combinations": combinations, "updated_at": now(),
    }
    atomic_json(run / "baseline900_execution_status.json", result)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, default=DEFAULT_RUN)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("retrieve")
    p.add_argument("--method", choices=METHODS, required=True)
    p.add_argument("--dataset", choices=DATASETS, required=True)
    p.add_argument("--gpu", type=int, required=True)
    p.add_argument("--limit", type=int, default=0)
    p = sub.add_parser("reader")
    p.add_argument("--method", choices=METHODS, required=True)
    p.add_argument("--dataset", choices=DATASETS, required=True)
    p.add_argument("--retriever", choices=RETRIEVERS, required=True)
    p.add_argument("--workers", type=int, default=16)
    sub.add_parser("status")
    args = parser.parse_args(); run = args.run.resolve()
    if args.command == "retrieve":
        retrieve(run, args.method, args.dataset, args.gpu, args.limit)
    elif args.command == "reader":
        reader(run, args.method, args.dataset, args.retriever, args.workers)
    else:
        print(json.dumps(summarize(run), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
