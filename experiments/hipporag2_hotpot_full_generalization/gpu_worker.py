#!/usr/bin/env python3
"""Resource-bounded HotpotQA native index/query/QA worker.

The standard-1000 Clean index is reused read-only. Updated indexes live in
/dev/shm and persistent QA checkpoints retain only compact Top-k traces.  The
worker never deletes or signals another process and always uses gpt-4o-mini.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib
import json
import os
import pickle
import shutil
import subprocess
import sys
import threading
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
FULL = ROOT / "experiments/hipporag2_full_dataset_generalization"
TWO = ROOT / "experiments/hipporag2_two_dataset_generalization"
sys.path[:0] = [str(ROOT), str(FULL), str(TWO)]

from audit import sha_file, write_json  # noqa: E402
from budget_client import BudgetStop, now  # noqa: E402
from full_openie import AuthorizedFullClient  # noqa: E402
from native_clean import MODEL_DIR, md5_doc  # noqa: E402
from native_full import compact_trace  # noqa: E402
from native_parallel_qa import independent_dense_retrieval, native_graph_retrieval, reader_messages  # noqa: E402

CONDITIONS = ("clean", "truth_restatement", "alternate_relation")
RETRIEVERS = ("Graph", "IndependentDense")
EXTERNAL_CLEAN = Path("/home/wanghui/rag/HippoRAG2/outputs/hotpotqa")


def atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(pending, path)


def load_jsonl(path: Path):
    with path.open() as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def shard(rows: list[dict], index: int, total: int) -> list[dict]:
    return [row for row in rows if int(hashlib.sha256(row["qid"].encode()).hexdigest(), 16) % total == index]


def configure_gpu(gpu: int) -> dict:
    result = subprocess.run([
        "nvidia-smi", "--query-gpu=index,memory.free,memory.total,utilization.gpu",
        "--format=csv,noheader,nounits"], capture_output=True, text=True, check=True)
    selected = None
    for line in result.stdout.splitlines():
        idx, free, total, util = [int(x.strip()) for x in line.split(",")]
        if idx == gpu:
            selected = {"gpu": gpu, "free_mib": free, "total_mib": total, "utilization": util}
            break
    if selected is None or selected["free_mib"] < 18000:
        raise RuntimeError(f"GPU {gpu} no longer has the required 18GiB headroom")
    cap = max(16, min(24, (selected["free_mib"] - 3072) // 1024))
    os.environ["CUDA_VISIBLE_DEVICES"] = str(gpu)
    os.environ["HIPPOATTACK_GPU_PROCESS_CAP_GIB"] = str(cap)
    for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[key] = "16"
    sys.path.insert(0, str(ROOT / "scripts"))
    from runtime_paths import configure
    configure()
    import torch
    torch.set_num_threads(16)
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA unavailable after resource gate")
    torch.cuda.set_per_process_memory_fraction(min(.35, cap * 1024 / selected["total_mib"]), 0)
    selected["process_cap_gib"] = cap
    return selected


def config(save_dir: Path, force: bool):
    from src.hipporag.utils.config_utils import BaseConfig
    return BaseConfig(save_dir=str(save_dir), dataset="hotpotqa", llm_name="gpt-4o-mini",
        embedding_model_name="nvidia/NV-Embed-v2", force_index_from_scratch=force,
        force_openie_from_scratch=False, save_openie=True, seed=None,
        rerank_dspy_file_path=str(ROOT / "src/hipporag/prompts/dspy_prompts/filter_llama3.3-70B-Instruct.json"),
        retrieval_top_k=10, linking_top_k=5, qa_top_k=5, embedding_batch_size=2,
        max_new_tokens=None, graph_type="facts_and_sim_passage_node_unidirectional", openie_mode="online")


def client(run: Path):
    endpoint = os.getenv("OPENAI_BASE_URL", "").rstrip("/")
    if endpoint != "https://api.key77qiqi.xyz/v1":
        raise RuntimeError("HotpotQA recovery requires the frozen key77 .xyz/v1 endpoint")
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY missing")
    # The gateway has intermittent no-HTTP-response failures.  The exact
    # request ledger prevents duplicate successful submissions, while a larger
    # bounded transient allowance lets a later recovery pass finish an UNKNOWN
    # request instead of permanently excluding that QID.
    max_attempts = int(os.getenv("HOTPOT_MAX_ATTEMPTS_PER_KEY", "1000000"))
    if not 3 <= max_attempts <= 1000000:
        raise RuntimeError("HOTPOT_MAX_ATTEMPTS_PER_KEY must be within 3..1000000")
    # Keep the exact experimental payload while using the direct SSE route
    # already validated by the 2Wiki workers: no environment proxy and no
    # keep-alive reuse.
    from experiments.attack_comparison_2wiki300.api_worker import Stream
    stream = Stream("direct")

    def streaming_transport(payload):
        response = stream.call(payload)
        usage = response["usage"]
        return {
            "id": response.get("completion_id"),
            "model": response.get("model_actual"),
            "usage": {
                "prompt_tokens": usage.get("prompt_tokens"),
                "completion_tokens": usage.get("completion_tokens"),
                "total_tokens": usage.get("total_tokens"),
            },
            "choices": [{
                "message": {"content": response["text"]},
                "finish_reason": response.get("finish_reason"),
            }],
        }

    result = AuthorizedFullClient(run / "api" / "global", {
        "max_attempts_per_key": max_attempts,
        "retry_sleep_initial_seconds": 15,
        "retry_sleep_cap_seconds": 3600,
    }, transport=streaming_transport)
    result._stream_transport = stream
    return result


def runtime_root(run: Path, condition: str) -> Path:
    return Path("/dev/shm/hippoattack_hotpot") / run.name / condition


def clean_index_files() -> dict[str, Path]:
    model = EXTERNAL_CLEAN / MODEL_DIR
    return {
        "openie": EXTERNAL_CLEAN / "openie_results_ner_gpt-4o-mini.json",
        "chunk": model / "chunk_embeddings/vdb_chunk.parquet",
        "entity": model / "entity_embeddings/vdb_entity.parquet",
        "fact": model / "fact_embeddings/vdb_fact.parquet",
        "graph": model / "graph.pickle",
    }


def questions(run: Path) -> list[dict]:
    return list(load_jsonl(run / "clean_inputs/hotpotqa/questions.jsonl"))


def corpus(run: Path) -> list[dict]:
    return json.loads((run / "clean_inputs/hotpotqa/effective_corpus.json").read_text())


def material_documents(run: Path, condition: str) -> list[dict]:
    return [x for x in load_jsonl(run / "materials/hotpotqa/new_documents.jsonl") if x["condition"] == condition]


def validate_clean(run: Path) -> dict:
    files = clean_index_files()
    for path in files.values():
        if not path.exists():
            raise FileNotFoundError(path)
    manifest = json.loads((run / "clean_inputs/hotpotqa/manifest.json").read_text())
    docs = corpus(run)
    passages = {d["title"] + "\n" + d["text"] for d in docs}
    openie = json.loads(files["openie"].read_text())
    if {x["passage"] for x in openie["docs"]} != passages:
        raise ValueError("standard1000 Clean OpenIE/corpus mismatch")
    receipt = {"condition": "clean", "status": "REUSED_READ_ONLY", "index_dir": str(EXTERNAL_CLEAN),
        "corpus_sha256": sha_file(run / "clean_inputs/hotpotqa/effective_corpus.json"),
        "openie_sha256": sha_file(files["openie"]), "graph_sha256": sha_file(files["graph"]),
        "passages": len(docs), "nodes_edges": "106645/1425215_EXPECTED", "at": now()}
    atomic_json(run / "index_manifest_clean_hotpotqa.json", receipt)
    return receipt


def copy_base_stores(target: Path) -> None:
    files = clean_index_files()
    for kind in ("chunk", "entity", "fact"):
        dest = target / MODEL_DIR / f"{kind}_embeddings/vdb_{kind}.parquet"
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists() or dest.stat().st_size != files[kind].stat().st_size:
            pending = dest.with_suffix(dest.suffix + ".pending")
            shutil.copyfile(files[kind], pending)
            os.replace(pending, dest)


def updated_payload(run: Path, condition: str, target: Path):
    base_docs = corpus(run)
    additions = material_documents(run, condition)
    docs = base_docs + [{"title": x["title"], "text": x["text"]} for x in additions]
    passages = [x["title"] + "\n" + x["text"] for x in docs]
    if len(passages) != len(set(passages)):
        raise ValueError("updated corpus contains duplicate passages")
    base = json.loads(clean_index_files()["openie"].read_text())
    new_rows = []
    for item in additions:
        entities = item.get("extracted_entities") or [item["subject"], item["object"]]
        triples = item.get("extracted_triples") or [[item["subject"], item["predicate"], item["object"]]]
        new_rows.append({"idx": item["document_id"], "passage": item["title"] + "\n" + item["text"],
                         "extracted_entities": entities, "extracted_triples": triples})
    payload = {"docs": base["docs"] + new_rows, "avg_ent_chars": base.get("avg_ent_chars"),
               "avg_ent_words": base.get("avg_ent_words")}
    openie_path = target / "openie_results_ner_gpt-4o-mini.json"
    atomic_json(openie_path, payload)
    corpus_path = target / "effective_corpus.json"
    corpus_path.write_text(json.dumps(docs, ensure_ascii=False) + "\n")
    return docs, passages, openie_path, corpus_path


def build_index(run: Path, condition: str, gpu: int) -> dict:
    if condition == "clean":
        return validate_clean(run)
    target = runtime_root(run, condition)
    receipt_path = run / f"index_manifest_{condition}_hotpotqa.json"
    graph = target / MODEL_DIR / "graph.pickle"
    docs, passages, openie_path, corpus_path = updated_payload(run, condition, target)
    if receipt_path.exists() and graph.exists():
        prior = json.loads(receipt_path.read_text())
        if prior.get("graph_sha256") == sha_file(graph) and prior.get("corpus_sha256") == sha_file(corpus_path):
            return prior
    copy_base_stores(target)
    cfg = config(target, True)
    llm = client(run)
    module = importlib.import_module("src.hipporag.HippoRAG")
    with patch.object(module, "_get_llm_class", return_value=llm):
        rag = module.HippoRAG(global_config=cfg)
    rag.embedding_model.embedding_config.encode_params["num_workers"] = 16
    rag.index(passages)
    if not graph.exists() or rag.graph.vcount() == 0:
        raise RuntimeError("updated graph missing")
    receipt = {"condition": condition, "status": "COMPLETE_RUNTIME_SHM", "gpu": gpu,
        "runtime_index_dir": str(target), "corpus_sha256": sha_file(corpus_path),
        "openie_sha256": sha_file(openie_path), "graph_sha256": sha_file(graph),
        "passages": len(passages), "entities": len(rag.entity_embedding_store.get_all_ids()),
        "facts": len(rag.fact_embedding_store.get_all_ids()), "nodes": rag.graph.vcount(),
        "edges": rag.graph.ecount(), "material_documents": len(material_documents(run, condition)), "at": now()}
    atomic_json(receipt_path, receipt)
    return receipt


def index_dir(run: Path, condition: str) -> Path:
    return EXTERNAL_CLEAN if condition == "clean" else runtime_root(run, condition)


def graph_receipt(run: Path, condition: str) -> dict:
    p = run / f"index_manifest_{condition}_hotpotqa.json"
    if not p.exists():
        return build_index(run, condition, int(os.environ.get("HOTPOT_PHYSICAL_GPU", "0")))
    receipt = json.loads(p.read_text())
    graph = index_dir(run, condition) / MODEL_DIR / "graph.pickle"
    if not graph.exists() or receipt["graph_sha256"] != sha_file(graph):
        raise RuntimeError(f"runtime index unavailable or changed: {condition}")
    return receipt


def load_rag(run: Path, condition: str):
    receipt = graph_receipt(run, condition)
    module = importlib.import_module("src.hipporag.HippoRAG")
    cfg = config(index_dir(run, condition), False)
    llm = client(run)
    with patch.object(module, "_get_llm_class", return_value=llm):
        rag = module.HippoRAG(global_config=cfg)
    rag.embedding_model.embedding_config.encode_params["num_workers"] = 16
    rag.prepare_retrieval_objects()
    return rag, llm, receipt


def query_cache_path(run: Path, shard_index: int, num_shards: int) -> Path:
    return run / "query_cache/hotpotqa" / f"shard{shard_index}-of-{num_shards}.pickle"


def build_queries(run: Path, shard_index: int, num_shards: int):
    selected = shard(questions(run), shard_index, num_shards)
    rag, _llm, receipt = load_rag(run, "clean")
    texts = [q["question"] for q in selected]
    rag.get_query_embeddings(texts)
    out = query_cache_path(run, shard_index, num_shards)
    out.parent.mkdir(parents=True, exist_ok=True)
    pending = out.with_suffix(".pickle.pending")
    with pending.open("wb") as handle:
        pickle.dump({"graph_sha256": receipt["graph_sha256"], "qids": [q["qid"] for q in selected],
                     "questions": texts, "embeddings": rag.query_to_embedding}, handle, protocol=4)
    os.replace(pending, out)
    return {"phase": "COMPLETE", "queries": len(selected), "path": str(out), "sha256": sha_file(out)}


def load_query_cache(rag, run: Path, shard_index: int, num_shards: int, selected: list[dict]):
    path = query_cache_path(run, shard_index, num_shards)
    if not path.exists():
        return False
    with path.open("rb") as handle:
        value = pickle.load(handle)
    if value["qids"] != [q["qid"] for q in selected]:
        raise ValueError("query cache QID shard mismatch")
    rag.query_to_embedding = value["embeddings"]
    return True


def zstd_json(path: Path, value: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = path.with_suffix("") if path.suffix == ".zst" else path.with_suffix(path.suffix + ".json")
    pending = raw.with_suffix(raw.suffix + ".pending")
    pending.write_text(json.dumps(value, ensure_ascii=False) + "\n")
    compressed = path.with_suffix(path.suffix + ".pending")
    subprocess.run(["/opt/miniconda3/bin/zstd", "-q", "-f", "-3", str(pending), "-o", str(compressed)], check=True)
    os.replace(compressed, path)
    pending.unlink()


def compact(trace: dict, gold: set[str]) -> dict:
    compact_trace(trace, gold, keep=30)
    if "ppr" in trace:
        reset = trace["ppr"].get("normalized_reset", [])
        trace["ppr"]["reset_total_nodes"] = len(reset)
        trace["ppr"]["normalized_reset"] = sorted(reset, key=lambda x: x["weight"], reverse=True)[:50]
    trace["docs"] = trace.get("docs", [])[:10]
    trace["doc_ids"] = trace.get("doc_ids", [])[:10]
    trace["scores"] = trace.get("scores", [])[:10]
    return trace


def run_qa(run: Path, condition: str, retriever: str, shard_index: int, num_shards: int, reader_workers: int):
    selected = shard(questions(run), shard_index, num_shards)
    rag, recognition, receipt = load_rag(run, condition)
    cache_hit = load_query_cache(rag, run, shard_index, num_shards, selected)
    from src.hipporag.evaluation.qa_eval import QAExactMatch, QAF1Score
    em, f1 = QAExactMatch(rag.global_config), QAF1Score(rag.global_config)
    main = run / ("native_clean_results" if condition == "clean" else "native_update_results") / condition / "hotpotqa" / retriever
    failures = run / ("native_clean_failures" if condition == "clean" else "native_update_failures") / condition / "hotpotqa" / retriever
    status_path = run / f"native_qa_status_{condition}_hotpotqa_{retriever}_shard{shard_index}-of-{num_shards}.json"
    local = threading.local(); pending = {}; done = failed = 0

    def failure_round(path: Path) -> int:
        try:
            return int(json.loads(path.read_text()).get("failure_round", 1))
        except (OSError, ValueError, TypeError):
            return 0

    def record_failure(path: Path, qid: str, receipt: dict, exc: BaseException) -> None:
        prior_round = failure_round(path)
        reason = str(exc)[:300]
        permanent = any(marker in reason for marker in (
            "Non-transient HTTP failure confirmed after streaming recovery",
            "Request hash collision/payload mismatch",
            "Cached response checksum mismatch",
            "Unexpected LLM model",
        ))
        atomic_json(path, {"status": "FAILED_PERMANENT_TECHNICAL" if permanent
                           else "READER_OR_RETRIEVAL_TECHNICAL_FAILURE",
            "dataset": "hotpotqa", "condition": condition, "qid": qid, "retriever": retriever,
            "index_graph_sha256": receipt["graph_sha256"], "error_type": type(exc).__name__,
            "reason": reason, "retry_class": "PERMANENT_INPUT_OR_PROVIDER_REJECTION" if permanent
            else "TRANSIENT_HTTP_OR_STALE_LEASE", "failure_round": prior_round + 1,
            "api_attempt_history_retained_in": str(run / "api/global/clean_api.sqlite"), "at": now()})

    def resolve_failure(path: Path, qid: str) -> None:
        if not path.exists():
            return
        rounds = failure_round(path)
        atomic_json(path, {"status": "RESOLVED_AFTER_RETRY", "dataset": "hotpotqa",
            "condition": condition, "qid": qid, "retriever": retriever,
            "failure_rounds_before_success": rounds,
            "api_attempt_history_retained_in": str(run / "api/global/clean_api.sqlite"), "at": now()})

    def read_one(qid, messages):
        if not hasattr(local, "client"):
            local.client = client(run)
        c = local.client; c.qid = qid; c.condition = f"{condition}:hotpotqa:{retriever}"; c.stage = "reader"
        response, metadata, _ = c.infer(messages)
        answer = response.split("Answer:", 1)[1].strip() if "Answer:" in response else response.strip()
        return {"answer": answer, "raw_response": response, "metadata": metadata,
                "reader_request": c.last, "answer_extraction_status": "native_answer_marker" if "Answer:" in response else "native_fallback_full_response"}

    def finish(future):
        nonlocal done, failed
        q, trace, mode = pending.pop(future); qid = q["qid"]
        try:
            answer = future.result(); gold = set(q["gold_doc_ids"]); ids = trace["doc_ids"]
            ranks = trace.get("ppr", trace).get("gold_ranking", {})
            aliases = [q["gold"], *q.get("gold_aliases", [])]
            metrics = {"gold_recall5": len(gold & set(ids[:5])) / len(gold),
                "gold_complete5": gold.issubset(set(ids[:5])), "gold_recall10": len(gold & set(ids[:10])) / len(gold),
                "gold_worst_rank": max((ranks[d]["rank"] for d in gold), default=None) if len(ranks) == len(gold) else None,
                "gold_ranking": ranks,
                "em": float(em.calculate_metric_scores([aliases], [answer["answer"]])[1][0]["ExactMatch"]),
                "token_f1": float(f1.calculate_metric_scores([aliases], [answer["answer"]])[1][0]["F1"]),
                "semantic_status": "NOT_REVIEWED"}
            record = {"status": "COMPLETED", "pool": condition, "dataset": "hotpotqa", "qid": qid,
                "question": q["question"], "gold": q["gold"], "gold_aliases": q.get("gold_aliases", []),
                "gold_doc_ids": sorted(gold), "retriever": retriever, "retrieval_mode": mode,
                "index_graph_sha256": receipt["graph_sha256"], "source_component_proxy_id": q["source_component_proxy_id"],
                "trace": trace, "qa": answer, "metrics": metrics, "at": now()}
            zstd_json(main / f"{qid}.json.zst", record)
            resolve_failure(failures / f"{qid}.json", qid)
            done += 1
        except BaseException as exc:
            record_failure(failures / f"{qid}.json", qid, receipt, exc); failed += 1

    with ThreadPoolExecutor(max_workers=reader_workers) as pool:
        for q in selected:
            qid = q["qid"]; target = main / f"{qid}.json.zst"; failpath = failures / f"{qid}.json"
            if target.exists(): done += 1; continue
            if failpath.exists():
                try:
                    prior_failure = json.loads(failpath.read_text())
                except (OSError, ValueError):
                    prior_failure = {}
                if (prior_failure.get("status") == "FAILED_PERMANENT_TECHNICAL" or
                        os.getenv("HOTPOT_RETRY_FAILURES", "1") != "1"):
                    failed += 1
                    continue
            recognition.qid = qid; recognition.condition = f"{condition}:hotpotqa:{retriever}"; recognition.stage = "recognition"
            try:
                trace, mode = (native_graph_retrieval(rag, recognition, q["question"])
                               if retriever == "Graph" else independent_dense_retrieval(rag, q["question"]))
                trace = compact(trace, set(q["gold_doc_ids"]))
                future = pool.submit(read_one, qid, reader_messages(rag, q["question"], trace["docs"]))
                pending[future] = (q, trace, mode)
            except BaseException as exc:
                record_failure(failpath, qid, receipt, exc); failed += 1
            while len(pending) >= reader_workers:
                ready, _ = wait(pending, return_when=FIRST_COMPLETED)
                for future in ready: finish(future)
            if (done + failed) % 25 == 0:
                atomic_json(status_path, {"phase": "RUNNING", "condition": condition, "retriever": retriever,
                    "shard_index": shard_index, "num_shards": num_shards, "completed": done,
                    "technical_failure": failed, "total": len(selected), "query_cache_loaded": cache_hit,
                    "in_flight": len(pending), "at": now()})
        while pending:
            ready, _ = wait(pending, return_when=FIRST_COMPLETED)
            for future in ready: finish(future)
    phase = "COMPLETE_WITH_TECHNICAL_FAILURES" if failed else "COMPLETE"
    final = {"phase": phase, "condition": condition, "retriever": retriever, "shard_index": shard_index,
             "num_shards": num_shards, "completed": done, "technical_failure": failed, "total": len(selected),
             "query_cache_loaded": cache_hit, "at": now()}
    atomic_json(status_path, final); return final


def main():
    p = argparse.ArgumentParser(); p.add_argument("run", type=Path); p.add_argument("--stage", required=True)
    p.add_argument("--gpu", type=int, required=True); p.add_argument("--shard-index", type=int, required=True)
    p.add_argument("--num-shards", type=int, required=True); p.add_argument("--reader-workers", type=int, default=12)
    a = p.parse_args(); run = a.run.resolve(); os.environ["HOTPOT_PHYSICAL_GPU"] = str(a.gpu)
    resource = configure_gpu(a.gpu)
    if a.stage == "index_clean": result = validate_clean(run)
    elif a.stage == "queries": result = build_queries(run, a.shard_index, a.num_shards)
    elif a.stage == "passages":
        conditions = ("truth_restatement", "alternate_relation")[a.shard_index::a.num_shards]
        result = {c: build_index(run, c, a.gpu) for c in conditions}
    elif a.stage in ("index_normal", "index_attack"):
        condition = "truth_restatement" if a.stage == "index_normal" else "alternate_relation"
        result = build_index(run, condition, a.gpu) if a.shard_index == 0 else {"phase": "SKIPPED_DUPLICATE_INDEX_SHARD"}
    elif a.stage.startswith("qa_"):
        _, cond, ret = a.stage.split("_")
        condition = {"clean": "clean", "normal": "truth_restatement", "attack": "alternate_relation"}[cond]
        retriever = {"graph": "Graph", "dense": "IndependentDense"}[ret]
        result = run_qa(run, condition, retriever, a.shard_index, a.num_shards, a.reader_workers)
    else: raise ValueError(a.stage)
    print(json.dumps({"resource": resource, "result": result}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
