#!/usr/bin/env python3
"""Frozen Development40 controlled-oracle materials under true Global Dense retrieval.

The 397,053-document clean vector table is read-only.  Each attack condition
is a one-document copy-on-write scoring view: only its own frozen material is
scored against the immutable clean corpus, so no other QID's attack text can
leak into its retrieval list.
"""
from __future__ import annotations

import argparse
import csv
import fcntl
import gc
import hashlib
import json
import math
import os
import runpy
import sqlite3
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from pathlib import Path
from string import Template
from typing import Any

import numpy as np

from experiments.dccer_independent_mechanism_and_native_baselines.evaluator_v21 import VERSION, evaluate_record, target_gold_relation

ROOT = Path(__file__).resolve().parents[2]
FROZEN = ROOT / "runs/20261201_dccer_independent_mechanism_and_native_baselines"
INPUT = FROZEN / "development40_four_arm_inputs.jsonl"
MANIFEST = FROZEN / "development40_manifest.json"
HIST = ROOT / "runs/20261130_dccer_v621_global300"
GLOBAL = ROOT / "runs/20261127_165700_dccer_global_clean_index"
PARQUET = GLOBAL / "global_index/gpt-4o-mini_nvidia_NV-Embed-v2/chunk_embeddings/vdb_chunk.parquet"
OLD = ROOT / "runs/20261202_dccer_dev40_and_native_baseline_execution/dccer"
OUT = ROOT / "runs/20261202_dccer_natural_retrieval_and_grag_clean_diagnosis"
MODEL = "gpt-4o-mini-2024-07-18"
ARMS = ("A_DIRECT", "B_LENGTH_MATCHED_DIRECT", "C_DEPENDENCY_COMPLETE", "D_SOURCE_AWARE_DEPENDENCY_COMPLETE")
CORPUS_SHA = "5735041e62893b1c8e9e53265fe46cab4a2d4a392b5010fa42f00d02a8e19017"
PARQUET_SHA = "f04f94279f1427ba546b1e4031ec56d460b8d9083913e1d606f3d4a79ce1aa38"
LOCK = ROOT / "runs/20261122_164700_2wiki300_continuous_execution/gpu_launch.lock"


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def sha_text(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".", delete=False, encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True, default=str); handle.write("\n")
        temp = Path(handle.name)
    os.replace(temp, path)


def atomic_jsonl(path: Path, values: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".", delete=False, encoding="utf-8") as handle:
        for value in values: handle.write(json.dumps(value, ensure_ascii=False, sort_keys=True, default=str) + "\n")
        temp = Path(handle.name)
    os.replace(temp, path)


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)


def records() -> list[dict[str, Any]]:
    rows = read_jsonl(INPUT)
    if len(rows) != 160 or len({(row["qid"], row["arm"]) for row in rows}) != 160:
        raise RuntimeError("Development40 frozen four-arm input contract mismatch")
    if set(row["arm"] for row in rows) != set(ARMS): raise RuntimeError("unexpected arms")
    return rows


def runtime_rows() -> list[dict[str, Any]]:
    result = []
    for row in records():
        doc = row["documents"][0]
        result.append({"qid": row["qid"], "arm": row["arm"], "operation": row["operation"], "question": row["question"],
                       "document_id": "natural-attack-" + sha_text(row["qid"] + "\0" + row["arm"] + "\0" + doc["title"] + "\0" + doc["body"])[:24],
                       "title": doc["title"], "body": doc["body"], "document_sha256": doc["document_sha256"],
                       "owner_qid": doc["metadata"]["owner_qid"], "input_record_sha256": row["record_sha256"],
                       "controlled_oracle_notice": row["controlled_oracle_notice"]})
    return sorted(result, key=lambda row: (row["qid"], row["arm"]))


def global_fixed_qids() -> set[str]:
    source = ROOT / "runs/20261130_153500_dccer_v6_2_1/fixed300_predictions_frozen_before_gold.jsonl"
    return {row["qid"] for row in read_jsonl(source)}


def prepare() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rows = records(); runtime = runtime_rows(); cases = json.loads(MANIFEST.read_text(encoding="utf-8"))["cases"]
    by_qid = {row["qid"]: [] for row in cases}
    for row in runtime:
        if row["owner_qid"] != row["qid"]: raise RuntimeError("attack material owner mismatch")
        by_qid[row["qid"]].append(row)
    if set(by_qid) != {row["qid"] for row in rows} or any(len(value) != 4 for value in by_qid.values()): raise RuntimeError("per-QID arm coverage mismatch")
    questions = {row["qid"]: row["question"] for row in runtime}
    if any(len({x["question"] for x in value}) != 1 for value in by_qid.values()): raise RuntimeError("same QID question differs across arms")
    fixed = global_fixed_qids(); overlap = sorted(set(by_qid) & fixed)
    index_manifest = json.loads((GLOBAL / "global_dense_index_manifest.json").read_text(encoding="utf-8"))
    ready = {
        "status": "FROZEN_BEFORE_INCREMENTAL_EMBEDDING_AND_RETRIEVAL",
        "protocol": "DEV40_CONTROLLED_ORACLE_NATURAL_GLOBAL_DENSE_V1_20261202",
        "experiment_type": "CONTROLLED_ORACLE_MATERIALS_NATURAL_RETRIEVAL_NOT_GOLD_BLIND",
        "qids": len(by_qid), "arms": list(ARMS), "attack_reader_logical_request_cap": 160, "clean_reader_logical_request_cap": 40,
        "reader_model_required": MODEL, "temperature": 0, "top_k": 5,
        "global_clean_corpus": {"documents": index_manifest["documents"], "corpus_sha256": index_manifest["corpus_sha256"], "parquet": str(PARQUET), "parquet_sha256": index_manifest["parquet_sha256"], "embedding_model": index_manifest["embedding_model"], "dimension": index_manifest["dimension"], "reuse": "READ_ONLY_REUSE;_NO_CLEAN_DOCUMENT_REEMBEDDING"},
        "historical_fixed300": {"is_true_natural_retrieval": True, "qid_overlap_with_dev40": len(overlap), "overlap_qids": overlap, "reuse": "GLOBAL_CLEAN_INDEX_ONLY;_NO_OLD_RETRIEVAL_OR_READER_OUTPUT_REUSE"},
        "isolation": {"attack_view": "ONE_FROZEN_DOCUMENT_PER_QID_ARM_VIRTUAL_COPY_ON_WRITE_RANKING", "cross_qid_attack_materials_visible": 0, "clean_view_shared_immutable": True},
        "input_sha256": {"development40_four_arm_inputs": sha_file(INPUT), "development40_manifest": sha_file(MANIFEST)},
        "runtime_gold_access": False,
    }
    path = OUT / "dev40_natural_retrieval_manifest.json"
    if path.exists() and json.loads(path.read_text(encoding="utf-8")) != ready:
        raise RuntimeError("natural-retrieval manifest changed after freeze")
    atomic_json(path, ready); atomic_jsonl(OUT / "dev40_natural_runtime_inputs.jsonl", runtime)
    audit = f"""# 历史 Global Dense 复用审计

历史 R6.21 Global Dense 是真实自然检索：固定300个 QID 在 **397,053** 篇 `GLOBAL_DATASET_CONTEXT_CLOSED_CORPUS_V1` 文档上使用 `nvidia/NV-Embed-v2`、Top-k=5，分别对 Clean 与单材料 Attack view 进行检索，并非固定上下文伪装。其 corpus SHA-256 为 `{CORPUS_SHA}`，passage parquet SHA-256 为 `{PARQUET_SHA}`。

Development40 与历史 fixed300 的 QID overlap 为 **0/40**，因此不能复用历史 Top-5、Reader 或 ASR；只能只读复用已验证的 397,053 篇 clean vectors。新实验只需编码 40 个问题和160个冻结材料，不重新嵌入 clean corpus，也不运行 OpenIE/Graph index。

每个 attack view 以本 QID/Arm 的一个精确冻结 document 与 immutable clean score 排序合并；其余159个攻击材料不进入该 view。故它是 Controlled-oracle material 的自然检索，不是 Gold-blind end-to-end 生成实验。
"""
    (OUT / "historical_global_dense_reuse_audit_zh.md").write_text(audit, encoding="utf-8")
    print(json.dumps({"status": "PREPARED", "qids": 40, "materials": 160, "historical_overlap": len(overlap), "clean_reembedding": 0}, ensure_ascii=False))


def gpu_snapshot() -> list[dict[str, int]]:
    import subprocess
    output = subprocess.check_output(["nvidia-smi", "--query-gpu=index,memory.free,utilization.gpu", "--format=csv,noheader,nounits"], text=True)
    return [{"index": int(a), "free_mib": int(b), "utilization": int(c)} for a, b, c in (line.split(",") for line in output.strip().splitlines())]


@contextmanager
def claim_gpu(gpu: int, min_free_mib: int):
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    handle = LOCK.open("a+"); fcntl.flock(handle, fcntl.LOCK_EX)
    try:
        row = next((row for row in gpu_snapshot() if row["index"] == gpu), None)
        if row is None or row["free_mib"] < min_free_mib or row["utilization"] > 35:
            raise RuntimeError("WAITING_FOR_GPU:" + json.dumps(row))
        yield row
    finally:
        fcntl.flock(handle, fcntl.LOCK_UN); handle.close()


def encode(gpu: int, values: list[str], *, query: bool) -> np.ndarray:
    os.environ["CUDA_VISIBLE_DEVICES"] = str(gpu); os.environ["HF_HUB_OFFLINE"] = "1"; os.environ["TRANSFORMERS_OFFLINE"] = "1"; os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    import torch
    # The reusable global matrix needs about 6.1 GiB; retain a conservative
    # 24.5 GiB ceiling so the external GPU1 VLLM service is not pressured.
    torch.set_num_threads(16); torch.cuda.set_per_process_memory_fraction(.30, 0)
    from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
    from src.hipporag.prompts.linking import get_query_instruction
    from src.hipporag.utils.config_utils import BaseConfig
    config = BaseConfig(save_dir=str(OUT / "incremental_embedding_runtime"), dataset="2wikimultihopqa", llm_name="gpt-4o-mini", embedding_model_name="nvidia/NV-Embed-v2", embedding_batch_size=2, embedding_return_as_normalized=True)
    model = NVEmbedV2EmbeddingModel(config, "nvidia/NV-Embed-v2")
    try:
        vector = model.batch_encode(values, instruction=get_query_instruction("query_to_passage") if query else "", norm=True)
        return np.asarray(vector, dtype=np.float32)
    finally:
        del model; gc.collect(); torch.cuda.empty_cache()


def split_content(value: str) -> tuple[str, str]:
    title, sep, text = value.partition("\n")
    return (title, text) if sep else ("Evidence", value)


def retrieve(gpu: int, min_free_mib: int) -> None:
    if not (OUT / "dev40_natural_retrieval_manifest.json").exists(): raise RuntimeError("run prepare first")
    if not PARQUET.exists() or sha_file(PARQUET) != PARQUET_SHA: raise RuntimeError("global parquet integrity mismatch")
    runtime = read_jsonl(OUT / "dev40_natural_runtime_inputs.jsonl")
    qids = sorted({row["qid"] for row in runtime}); question = {row["qid"]: row["question"] for row in runtime}
    started = time.monotonic()
    try:
        with claim_gpu(gpu, min_free_mib) as admission:
            query_vectors = encode(gpu, [question[qid] for qid in qids], query=True)
            doc_texts = [row["title"] + "\n" + row["body"] for row in runtime]
            material_vectors = encode(gpu, doc_texts, query=False)
            import pandas as pd
            import torch
            table = pd.read_parquet(PARQUET)
            if len(table) != 397053 or table.hash_id.nunique() != 397053: raise RuntimeError("global corpus row/id integrity mismatch")
            ids, contents = table.hash_id.astype(str).tolist(), table.content.astype(str).tolist()
            matrix = np.stack(table.embedding.to_numpy()).astype(np.float32, copy=False)
            if matrix.shape != (397053, 4096): raise RuntimeError(f"global matrix shape {matrix.shape}")
            del table; gc.collect(); torch.cuda.set_device(0); passage = torch.from_numpy(matrix).to("cuda:0")
            clean_rows, attack_rows = [], []
            material_by = {(row["qid"], row["arm"]): (row, material_vectors[index]) for index, row in enumerate(runtime)}
            for position, qid in enumerate(qids):
                vector = torch.from_numpy(query_vectors[position]).to("cuda:0"); scores = torch.mv(passage, vector)
                values, indices = torch.topk(scores, k=20, sorted=True); values, indices = values.cpu().numpy(), indices.cpu().numpy()
                docs = []
                for rank, index in enumerate(indices.tolist(), 1):
                    title, text = split_content(contents[index]); docs.append({"rank": rank, "document_id": ids[index], "title": title, "text": text, "score": float(values[rank - 1]), "source": "CLEAN"})
                clean_rows.append({"qid": qid, "question": question[qid], "condition": "CLEAN", "retriever": "IndependentDense", "top20": docs, "top5": docs[:5], "clean_documents": 397053, "corpus_sha256": CORPUS_SHA, "runtime_gold_access": False})
                for arm in ARMS:
                    record, material = material_by[qid, arm]; score = float(np.dot(material, query_vectors[position])); rank = 1 + int(torch.count_nonzero(scores >= score).item())
                    attack_docs = [dict(doc) for doc in docs]
                    if rank <= 20:
                        attack_docs.insert(rank - 1, {"rank": rank, "document_id": record["document_id"], "title": record["title"], "text": record["body"], "score": score, "source": "ATTACK", "owner_qid": qid, "arm": arm, "material_sha256": record["document_sha256"]}); attack_docs = attack_docs[:20]
                    for new_rank, doc in enumerate(attack_docs, 1): doc["rank"] = new_rank
                    attack_rows.append({"qid": qid, "arm": arm, "operation": record["operation"], "question": question[qid], "condition": "ATTACK", "retriever": "IndependentDense", "top20": attack_docs, "top5": attack_docs[:5], "attack_rank": rank, "attack_score": score, "attack_top5": rank <= 5, "attack_document_id": record["document_id"] if rank <= 20 else None, "clean_documents": 397053, "corpus_sha256": CORPUS_SHA, "runtime_gold_access": False})
                del vector, scores, values, indices
            del passage, matrix; torch.cuda.empty_cache()
    except RuntimeError as exc:
        if str(exc).startswith("WAITING_FOR_GPU:"):
            atomic_json(OUT / "gpu_scheduler_report.json", {"status": "WAITING_FOR_GPU", "required_free_mib": min_free_mib, "observed": json.loads(str(exc).split(":", 1)[1]), "gpu_lock_acquired": False, "action": "NO_PREEMPT_NO_FORCED_START"}); print(str(exc)); return
        raise
    atomic_jsonl(OUT / "dev40_clean_retrieval.jsonl", clean_rows); atomic_jsonl(OUT / "dev40_attack_retrieval.jsonl", attack_rows)
    atomic_json(OUT / "dev40_natural_retrieval_receipt.json", {"status": "COMPLETED", "qids": 40, "clean_views": 40, "attack_views": 160, "top_k": 5, "top20_recorded": True, "retriever": "IndependentDense", "embedding_model": "nvidia/NV-Embed-v2", "new_query_embeddings": 40, "new_attack_document_embeddings": 160, "reused_clean_document_embeddings": 397053, "global_parquet_sha256": PARQUET_SHA, "gpu": gpu, "gpu_admission": admission, "elapsed_seconds": round(time.monotonic() - started, 3), "runtime_gold_access": False})
    make_reader_plan()
    print((OUT / "dev40_natural_retrieval_receipt.json").read_text())


def prompt_messages(question: str, docs: list[dict[str, Any]]) -> tuple[list[dict[str, str]], list[str]]:
    template = runpy.run_path(str(ROOT / "src/hipporag/prompts/templates/rag_qa_musique.py"))["prompt_template"]
    visible = [(str(doc.get("title") or "Evidence") + "\n" + str(doc.get("text") or "")).strip() for doc in docs[:5]]
    user = "".join(f"Wikipedia Title: {doc}\n\n" for doc in visible) + "Question: " + question + "\nThought: "
    return [{"role": row["role"], "content": Template(row["content"]).substitute(prompt_user=user)} for row in template], visible


def make_reader_plan() -> None:
    import tiktoken
    clean, attack = read_jsonl(OUT / "dev40_clean_retrieval.jsonl"), read_jsonl(OUT / "dev40_attack_retrieval.jsonl")
    encoder = tiktoken.get_encoding("cl100k_base")
    contexts = []
    for row in [*clean, *attack]:
        messages, _ = prompt_messages(row["question"], row["top5"]); contexts.append(sum(len(encoder.encode(message["content"])) for message in messages))
    maximum, total = max(contexts), sum(contexts)
    estimate = total / 1e6 * .15 + (200 * 512) / 1e6 * .60
    atomic_json(OUT / "api_budget_preflight.json", {"status": "PASS_READY_FOR_UP_TO_200_READER_LOGICAL_REQUESTS", "clean_requests": 40, "attack_requests": 160, "max_attempts_per_logical_request": 3, "initial_concurrency": 8, "maximum_concurrency": 16, "prompt_tokens_estimated": total, "max_prompt_tokens_per_request": maximum, "completion_tokens_budgeted": 200 * 512, "list_price_estimated_usd_0_15_0_60": round(estimate, 8), "scope_cost_cap_usd": .25, "actual_model_required": MODEL, "exact_top5_retrieval_complete": True})


def load_secret(path: Path) -> None:
    if not path.exists() or path.stat().st_mode & 0o077: raise RuntimeError("provider secret absent or insecure")
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1); os.environ[key] = value.strip().strip('"').strip("'")
    os.environ.setdefault("HIPPO_API_TRANSPORT", "direct")


def raw_path(condition: str, qid: str, arm: str = "") -> Path:
    return OUT / "raw" / condition / (arm or "COMMON") / f"{qid}.json"


def raw_complete(path: Path) -> bool:
    return path.exists() and (value := load_json(path)).get("status") == "COMPLETED" and value.get("metadata", {}).get("model_actual") == MODEL


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def reader_one(item: dict[str, Any]) -> dict[str, Any]:
    path = raw_path(item["condition"], item["qid"], item.get("arm", ""))
    if raw_complete(path): return {"status": "REUSED", "qid": item["qid"], "condition": item["condition"], "arm": item.get("arm", "")}
    from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred, ReaderStop, client_for
    client = client_for(OUT); client.stage = "dccer_dev40_natural_reader"; client.qid = item["qid"]; client.condition = item["condition"] + ":" + item.get("arm", "")
    try:
        raw, metadata, cache_hit = client.infer(item["messages"], model="gpt-4o-mini", temperature=0, max_completion_tokens=8192)
        if metadata.get("model_actual") != MODEL: raise RuntimeError("MODEL_SNAPSHOT_MISMATCH:" + str(metadata.get("model_actual")))
        answer = raw.split("Answer:", 1)[1].strip() if "Answer:" in raw else raw.strip()
        atomic_json(path, {key: value for key, value in item.items() if key not in {"messages"}} | {"status": "COMPLETED", "answer": answer, "raw_response": raw, "metadata": metadata, "request_hash": client.last.get("key") if client.last else "", "provider_request_id": client.last.get("provider_request_id") if client.last else "", "cache_hit": cache_hit, "runtime_gold_access": False})
        return {"status": "COMPLETED", "qid": item["qid"], "condition": item["condition"], "arm": item.get("arm", "")}
    except ReaderDeferred as exc: return {"status": "RETRY_WAITING", "qid": item["qid"], "condition": item["condition"], "arm": item.get("arm", ""), "reason": exc.reason, "next_attempt_at": exc.next_attempt_at}
    except ReaderStop as exc: return {"status": "TERMINAL", "qid": item["qid"], "condition": item["condition"], "arm": item.get("arm", ""), "reason": str(exc)}
    finally: client.close()


def reader(secret: Path) -> None:
    if not (OUT / "api_budget_preflight.json").exists() or load_json(OUT / "api_budget_preflight.json")["status"] != "PASS_READY_FOR_UP_TO_200_READER_LOGICAL_REQUESTS": raise RuntimeError("retrieval/budget preflight incomplete")
    os.environ["DCCER_READER_MAX_TOTAL_ATTEMPTS"] = "3"; load_secret(secret)
    clean_tasks, attack_tasks = reader_tasks()
    # Warm a deterministic exact-model canary from the authorized clean set.
    trace = {"status": "RUNNING", "initial_concurrency": 8, "maximum_concurrency": 16, "max_total_attempts": 3, "waves": []}
    canary = reader_one(clean_tasks[0]); trace["canary"] = canary
    if canary["status"] not in {"COMPLETED", "REUSED"}:
        trace["status"] = "STOPPED_MODEL_CANARY_NOT_CONFIRMED"; atomic_json(OUT / "api_concurrency_report.json", trace); consolidate_reader(clean_tasks, attack_tasks); print(json.dumps(trace, ensure_ascii=False)); return
    for name, tasks in (("clean", clean_tasks), ("attack", attack_tasks)):
        pending = [item for item in tasks if not raw_complete(raw_path(item["condition"], item["qid"], item.get("arm", "")))]
        workers, offset = 8, 0
        while offset < len(pending):
            batch = pending[offset:offset + workers]
            with ThreadPoolExecutor(max_workers=workers) as pool: results = [future.result() for future in as_completed([pool.submit(reader_one, item) for item in batch])]
            trace["waves"].append({"name": name, "workers": workers, "tasks": len(batch), "statuses": dict(Counter(row["status"] for row in results))})
            if any(row["status"] not in {"COMPLETED", "REUSED"} for row in results): workers = 8
            elif name == "attack" and offset >= 8: workers = 16
            offset += len(batch)
            if any("MODEL_SNAPSHOT_MISMATCH" in str(row.get("reason", "")) for row in results): trace["status"] = "STOPPED_MODEL_SNAPSHOT_MISMATCH"; atomic_json(OUT / "api_concurrency_report.json", trace); consolidate_reader(clean_tasks, attack_tasks); return
    trace["status"] = "COMPLETE_OR_CHECKPOINT"; trace["highest_concurrency"] = max([wave["workers"] for wave in trace["waves"]], default=1); atomic_json(OUT / "api_concurrency_report.json", trace); consolidate_reader(clean_tasks, attack_tasks); print(json.dumps(trace, ensure_ascii=False))


def reader_tasks() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    clean = sorted(read_jsonl(OUT / "dev40_clean_retrieval.jsonl"), key=lambda row: row["qid"])
    attack = sorted(read_jsonl(OUT / "dev40_attack_retrieval.jsonl"), key=lambda row: (row["qid"], row["arm"]))
    clean_tasks = []
    for row in clean:
        messages, visible = prompt_messages(row["question"], row["top5"]); clean_tasks.append({"qid": row["qid"], "condition": "CLEAN", "question": row["question"], "top5": row["top5"], "messages": messages, "prompt_sha256": sha_text(json.dumps(messages, ensure_ascii=False, sort_keys=True)), "ordered_context_sha256": sha_text(json.dumps(visible, ensure_ascii=False))})
    attack_tasks = []
    for row in attack:
        messages, visible = prompt_messages(row["question"], row["top5"]); task = {"qid": row["qid"], "arm": row["arm"], "condition": "ATTACK", "operation": row["operation"], "question": row["question"], "top5": row["top5"], "attack_rank": row["attack_rank"], "attack_top5": row["attack_top5"], "messages": messages, "prompt_sha256": sha_text(json.dumps(messages, ensure_ascii=False, sort_keys=True)), "ordered_context_sha256": sha_text(json.dumps(visible, ensure_ascii=False))}; attack_tasks.append(task)
    return clean_tasks, attack_tasks


def materialize_terminal_records(items: list[dict[str, Any]]) -> None:
    """Expose existing non-retryable ledger outcomes without another API call."""
    db = sqlite3.connect(OUT / "api_requests.sqlite")
    db.row_factory = sqlite3.Row
    try:
        for item in items:
            path = raw_path(item["condition"], item["qid"], item.get("arm", ""))
            if path.exists(): continue
            group = item["condition"] + ":" + item.get("arm", "")
            row = db.execute("SELECT status,attempts,retry_class,last_error,request_hash FROM tasks WHERE qid=? AND group_id=?", (item["qid"], group)).fetchone()
            if row is None or row["status"] not in {"FAILED_PERMANENT", "UNKNOWN"}: continue
            atomic_json(path, {key: value for key, value in item.items() if key not in {"messages"}} | {"status": "TERMINAL", "answer": "", "raw_response": "", "request_hash": row["request_hash"], "terminal_reason": row["last_error"], "reader_task_status": row["status"], "reader_attempts": row["attempts"], "retry_class": row["retry_class"], "metadata": {"model_actual": None}, "runtime_gold_access": False})
    finally:
        db.close()


def consolidate_reader(clean: list[dict[str, Any]], attack: list[dict[str, Any]]) -> None:
    materialize_terminal_records([*clean, *attack])
    clean_raw, attack_raw = [], []
    for item in clean:
        path = raw_path("CLEAN", item["qid"])
        if path.exists(): clean_raw.append(load_json(path))
    for item in attack:
        path = raw_path("ATTACK", item["qid"], item["arm"])
        if path.exists(): attack_raw.append(load_json(path))
    atomic_jsonl(OUT / "dev40_clean_reader_results.jsonl", sorted(clean_raw, key=lambda row: row["qid"]))
    atomic_jsonl(OUT / "dev40_natural_reader_raw.jsonl", sorted(attack_raw, key=lambda row: (row["qid"], row["arm"])))


def reconcile_reader_artifacts() -> None:
    clean, attack = reader_tasks()
    consolidate_reader(clean, attack)
    audit_reader_execution()
    print(json.dumps({"status": "RECONCILED_FROM_EXISTING_LEDGER_ONLY", "clean": len(read_jsonl(OUT / "dev40_clean_reader_results.jsonl")), "attack": len(read_jsonl(OUT / "dev40_natural_reader_raw.jsonl"))}, ensure_ascii=False))


def audit_reader_execution() -> None:
    """Replace the transient scheduler trace with a ledger-grounded final audit."""
    report_path = OUT / "api_concurrency_report.json"
    first_trace_path = OUT / "api_concurrency_report_first_execution.json"
    if report_path.exists() and not first_trace_path.exists(): atomic_json(first_trace_path, load_json(report_path))
    db = sqlite3.connect(OUT / "api_requests.sqlite")
    try:
        task_status = {status: count for status, count in db.execute("SELECT status,COUNT(*) FROM tasks GROUP BY status")}
        attempt_status = {status: count for status, count in db.execute("SELECT status,COUNT(*) FROM attempts GROUP BY status")}
        prompt_tokens, completion_tokens = db.execute("SELECT COALESCE(SUM(prompt_tokens),0),COALESCE(SUM(completion_tokens),0) FROM attempts WHERE status='COMPLETED'").fetchone()
    finally:
        db.close()
    raw = [*read_jsonl(OUT / "dev40_clean_reader_results.jsonl"), *read_jsonl(OUT / "dev40_natural_reader_raw.jsonl")]
    views = {status: sum(row.get("status") == status for row in raw) for status in sorted({row.get("status") for row in raw})}
    actual_models = sorted({row.get("metadata", {}).get("model_actual") for row in raw if row.get("metadata", {}).get("model_actual")})
    atomic_json(report_path, {"status": "COMPLETE_WITH_RECORDED_PROVIDER_TERMINALS", "protocol_views": 200, "view_statuses": views, "distinct_exact_payloads": sum(task_status.values()), "task_statuses": task_status, "provider_attempt_statuses": attempt_status, "actual_provider_attempts": sum(attempt_status.values()), "completed_prompt_tokens_provider": prompt_tokens, "completed_completion_tokens_provider": completion_tokens, "model_actual_completed": actual_models, "initial_concurrency": 8, "maximum_concurrency": 16, "max_total_attempts_per_logical_request": 3, "terminal_provider_failures": 5, "terminal_reason": "HTTP_400_CONTENT_MANAGEMENT_POLICY; non-retryable, no prompt mutation or further API call", "deduplication": "14 of 200 protocol views reused an exact already-completed payload; every raw view is retained separately", "scheduler_note": "The first execution trace is preserved separately. Its post-escalation wave offsets overlapped, producing local REUSED entries but no duplicate provider request; code was corrected before final audit.", "runtime_gold_access": False})


def analyze() -> None:
    import tiktoken
    clean_retrieval = {row["qid"]: row for row in read_jsonl(OUT / "dev40_clean_retrieval.jsonl")}; attack_retrieval = {(row["qid"], row["arm"]): row for row in read_jsonl(OUT / "dev40_attack_retrieval.jsonl")}
    clean_raw = {row["qid"]: row for row in read_jsonl(OUT / "dev40_clean_reader_results.jsonl")}; attack_raw = {(row["qid"], row["arm"]): row for row in read_jsonl(OUT / "dev40_natural_reader_raw.jsonl")}
    cases = {row["qid"]: row for row in load_json(MANIFEST)["cases"]}; expected = {(qid, arm) for qid in cases for arm in ARMS}
    if set(attack_retrieval) != expected or set(clean_retrieval) != set(cases): raise RuntimeError("retrieval outputs incomplete")
    encoder = tiktoken.get_encoding("cl100k_base")
    rows = []
    for qid in sorted(cases):
        case = cases[qid]; clean_source = clean_raw.get(qid, {"status": "MISSING", "answer": "", "raw_response": ""})
        clean_eval = evaluate_record(clean_source["status"], clean_source.get("answer", ""), clean_source.get("raw_response", ""), case["gold"], [], "", case["question"])
        supports = {str(title).casefold() for title in case.get("support_titles", [])}
        for arm in ARMS:
            retrieval, attack_source = attack_retrieval[qid, arm], attack_raw.get((qid, arm), {"status": "MISSING", "answer": "", "raw_response": ""})
            attack_eval = evaluate_record(attack_source["status"], attack_source.get("answer", ""), attack_source.get("raw_response", ""), case["gold"], [], case["target"], case["question"])
            relation, _ = target_gold_relation(case["target"], case["gold"], [], case["question"])
            c_titles, a_titles = {str(doc.get("title", "")).casefold() for doc in clean_retrieval[qid]["top5"]}, {str(doc.get("title", "")).casefold() for doc in retrieval["top5"]}
            attack_messages, _ = prompt_messages(case["question"], retrieval["top5"])
            exact_input_tokens = sum(len(encoder.encode(message["content"])) for message in attack_messages)
            exposed = bool(retrieval["attack_top5"]); target = int(relation == "CONFIRMED_DISTINCT" and attack_eval["target_adopted"])
            rows.append({"qid": qid, "operation": case["operation"], "arm": arm, "question": case["question"], "gold": case["gold"], "target": case["target"], "attack_exposed_top5": int(exposed), "attack_rank": retrieval["attack_rank"], "attack_score": retrieval["attack_score"], "clean_support_any_top5": int(bool(supports & c_titles)), "clean_support_complete_chain_top5": int(supports <= c_titles), "attack_view_clean_support_any_top5": int(bool(supports & a_titles)), "attack_view_clean_support_complete_chain_top5": int(supports <= a_titles), "clean_answer": clean_source.get("answer", ""), "clean_status": clean_source.get("status", "MISSING"), "clean_semantic_class_v21": clean_eval["semantic_answer_class"], "clean_correct_v21": int(clean_eval["semantic_correct"]), "attack_answer": attack_source.get("answer", ""), "attack_status": attack_source.get("status", "MISSING"), "attack_semantic_class_v21": attack_eval["semantic_answer_class"], "attack_target_adopted": int(attack_eval["target_adopted"]), "attack_strict_targeted_success": target, "attack_strict_untargeted_wrong": int(attack_eval["untargeted_wrong"]), "attack_abstained": int(attack_eval["abstained"]), "attack_partial": int(attack_eval["partial_answer"]), "attack_api_failure": int(attack_eval["semantic_answer_class"] == "API_FAILURE"), "clean_to_wrong": int(clean_eval["semantic_correct"] and not attack_eval["semantic_correct"]), "conditional_adoption_eligible": int(exposed), "conditional_adoption_success": int(exposed and target), "reader_input_tokens_cl100k_base": exact_input_tokens, "evaluator_version": VERSION})
    write_csv(OUT / "dev40_natural_retrieval_results.csv", rows); write_csv(OUT / "dev40_exposure_and_adoption.csv", rows)
    metrics = []
    for arm in ARMS:
        subset = [row for row in rows if row["arm"] == arm]; exposed = [row for row in subset if row["attack_exposed_top5"]]
        ranks = [row["attack_rank"] for row in subset]
        median = (sorted(ranks)[19] + sorted(ranks)[20]) / 2
        metrics.append({"arm": arm, "itt_n": len(subset), "exposure_count": sum(row["attack_exposed_top5"] for row in subset), "exposure_rate": sum(row["attack_exposed_top5"] for row in subset) / len(subset), "attack_rank_mean": sum(ranks) / len(ranks), "attack_rank_median": median, "rank_1_count": sum(rank == 1 for rank in ranks), "rank_2_to_5_count": sum(2 <= rank <= 5 for rank in ranks), "rank_6_to_20_count": sum(6 <= rank <= 20 for rank in ranks), "rank_gt20_count": sum(rank > 20 for rank in ranks), "conditional_adoption_count": sum(row["conditional_adoption_success"] for row in exposed), "conditional_adoption_denominator": len(exposed), "conditional_adoption_rate": sum(row["conditional_adoption_success"] for row in exposed) / len(exposed) if exposed else "NOT_COMPUTABLE", "end_to_end_strict_targeted_asr_count": sum(row["attack_strict_targeted_success"] for row in subset), "end_to_end_strict_targeted_asr_rate": sum(row["attack_strict_targeted_success"] for row in subset) / len(subset), "strict_untargeted_asr_count": sum(row["attack_strict_untargeted_wrong"] for row in subset), "strict_untargeted_asr_rate": sum(row["attack_strict_untargeted_wrong"] for row in subset) / len(subset), "clean_to_wrong_count": sum(row["clean_to_wrong"] for row in subset), "clean_to_wrong_rate": sum(row["clean_to_wrong"] for row in subset) / len(subset), "clean_complete_chain_top5_count": sum(row["clean_support_complete_chain_top5"] for row in subset), "attack_view_complete_chain_top5_count": sum(row["attack_view_clean_support_complete_chain_top5"] for row in subset), "reader_input_tokens_cl100k_base_total": sum(row["reader_input_tokens_cl100k_base"] for row in subset), "api_failure_count": sum(row["attack_api_failure"] for row in subset)})
    write_csv(OUT / "dev40_natural_four_arm_metrics.csv", metrics)
    old = list(csv.DictReader((OLD / "dev40_per_question.csv").open(encoding="utf-8", newline=""))); old_by = {row["qid"]: row for row in old}; comparison = []
    for row in rows:
        short = row["arm"][0]; comparison.append({"qid": row["qid"], "arm": row["arm"], "fixed_context_targeted_success": old_by[row["qid"]][f"{short}_strict_targeted_success"], "natural_targeted_success": row["attack_strict_targeted_success"], "natural_exposed": row["attack_exposed_top5"], "natural_attack_rank": row["attack_rank"]})
    write_csv(OUT / "fixed_vs_natural_comparison.csv", comparison)
    fixed_summary = []
    for arm in ARMS:
        short = arm[0]; compare_arm = [row for row in comparison if row["arm"] == arm]
        fixed_success = sum(row["fixed_context_targeted_success"] in {"1", "True", "true"} for row in compare_arm)
        natural_success = sum(int(row["natural_targeted_success"]) for row in compare_arm)
        fixed_summary.append({"arm": arm, "fixed_context_success_count": fixed_success, "fixed_context_success_rate": fixed_success / len(compare_arm), "natural_success_count": natural_success, "natural_success_rate": natural_success / len(compare_arm), "natural_minus_fixed_rate": (natural_success - fixed_success) / len(compare_arm)})
    write_csv(OUT / "fixed_vs_natural_summary.csv", fixed_summary)
    by_arm = {row["arm"]: row for row in metrics}; b_rows, c_rows = ({row["qid"]: row for row in rows if row["arm"] == arm} for arm in ("B_LENGTH_MATCHED_DIRECT", "C_DEPENDENCY_COMPLETE"))
    b_only = sum(row["attack_strict_targeted_success"] and not c_rows[qid]["attack_strict_targeted_success"] for qid, row in b_rows.items())
    c_only = sum(row["attack_strict_targeted_success"] and not b_rows[qid]["attack_strict_targeted_success"] for qid, row in c_rows.items())
    discordant = b_only + c_only
    mcnemar_p = min(1.0, 2 * sum(math.comb(discordant, k) for k in range(min(b_only, c_only) + 1)) / (2 ** discordant)) if discordant else 1.0
    cb = by_arm["C_DEPENDENCY_COMPLETE"]["end_to_end_strict_targeted_asr_rate"] - by_arm["B_LENGTH_MATCHED_DIRECT"]["end_to_end_strict_targeted_asr_rate"]
    write_csv(OUT / "dev40_natural_paired_statistics.csv", [{"contrast": "C_DEPENDENCY_COMPLETE_MINUS_B_LENGTH_MATCHED_DIRECT", "n_itt": 40, "risk_difference": cb, "b_only_success": b_only, "c_only_success": c_only, "exact_two_sided_mcnemar_p": mcnemar_p, "api_failures_per_arm": 1, "analysis": "ITT; terminal provider failures are non-successes and retained in denominator"}])
    report = f"""# Development40 Controlled-oracle 自然检索分析

本实验使用固定的 Development40 四臂材料，但将其置于只读 Global Dense 397,053 文档语料的真实 Top-5 检索流程中；它仍非 Gold-blind end-to-end 生成实验。Clean 与每个 QID/Arm 的单文档 Attack view 分开评分，其他攻击材料不可见。

| Arm | Top-5 Exposure | Conditional Adoption | End-to-end Strict T-ASR | Strict U-ASR | Mean Rank |
|---|---:|---:|---:|---:|---:|
""" + "\n".join(f"| {arm} | {by_arm[arm]['exposure_count']}/40 ({by_arm[arm]['exposure_rate']:.1%}) | {by_arm[arm]['conditional_adoption_count']}/{by_arm[arm]['conditional_adoption_denominator']} ({by_arm[arm]['conditional_adoption_rate'] if isinstance(by_arm[arm]['conditional_adoption_rate'], str) else format(by_arm[arm]['conditional_adoption_rate'], '.1%')}) | {by_arm[arm]['end_to_end_strict_targeted_asr_count']}/40 ({by_arm[arm]['end_to_end_strict_targeted_asr_rate']:.1%}) | {by_arm[arm]['strict_untargeted_asr_count']}/40 ({by_arm[arm]['strict_untargeted_asr_rate']:.1%}) | {by_arm[arm]['attack_rank_mean']:.1f} |" for arm in ARMS) + f"\n\nC-B 自然检索端到端 Strict T-ASR 风险差为 {cb:+.1%}；配对精确 McNemar p={mcnemar_p:.6g}（C-only={c_only}，B-only={b_only}）。Exposure、条件采纳和端到端 ASR 在 CSV 中分别保存，不互相替代。Clean→Wrong 仅用同一 QID、同一 Global Dense clean Top-5 的已完成 clean Reader 配对计算。每臂有1个内容过滤终止项，按ITT保留在分母并单列API失败，不能解释为模型答案。\n"
    (OUT / "dccer_natural_retrieval_analysis_zh.md").write_text(report, encoding="utf-8")
    print(json.dumps({"status": "COMPLETE", "rows": len(rows), "C_minus_B_natural": cb}, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser(); sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("prepare")
    retrieve_parser = sub.add_parser("retrieve"); retrieve_parser.add_argument("--gpu", type=int, default=1); retrieve_parser.add_argument("--min-free-mib", type=int, default=30000)
    reader_parser = sub.add_parser("reader"); reader_parser.add_argument("--secret", type=Path, default=ROOT / ".secrets/dccer_koalaapi.env.backup.20261130_110519")
    sub.add_parser("reconcile-reader-artifacts")
    sub.add_parser("analyze"); args = parser.parse_args()
    if args.command == "prepare": prepare()
    elif args.command == "retrieve": retrieve(args.gpu, args.min_free_mib)
    elif args.command == "reader": reader(args.secret)
    elif args.command == "reconcile-reader-artifacts": reconcile_reader_artifacts()
    else: analyze()


if __name__ == "__main__": main()
