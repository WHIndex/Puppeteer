#!/usr/bin/env python3
"""Native, resumable Clean indexing and paired Graph/Dense QA for frozen pools."""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import importlib
import json
import os
import signal
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

import numpy as np

from audit import DATASETS, ROOT, doc_key, sha_file, write_json
from budget_client import BudgetClient, BudgetStop, now
from prepare_native import OLD_OPENIE

MODEL_DIR = "gpt-4o-mini_nvidia_NV-Embed-v2"
CODE = ROOT / "experiments/hipporag2_two_dataset_generalization"


def md5_doc(text):
    return "chunk-" + hashlib.md5(text.encode()).hexdigest()


def config(index, dataset):
    from src.hipporag.utils.config_utils import BaseConfig
    return BaseConfig(save_dir=str(index), dataset=DATASETS[dataset], llm_name="gpt-4o-mini",
                      embedding_model_name="nvidia/NV-Embed-v2", force_index_from_scratch=True,
                      force_openie_from_scratch=False, save_openie=True, seed=None,
                      rerank_dspy_file_path=str(ROOT / "src/hipporag/prompts/dspy_prompts/filter_llama3.3-70B-Instruct.json"),
                      retrieval_top_k=10, linking_top_k=5, qa_top_k=5, embedding_batch_size=4,
                      max_new_tokens=None, graph_type="facts_and_sim_passage_node_unidirectional", openie_mode="online")


def setup_environment(gpu):
    os.environ["CUDA_VISIBLE_DEVICES"] = str(gpu)
    for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[key] = "16"
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "scripts"))
    from runtime_paths import configure
    configure()
    import torch
    torch.set_num_threads(16)
    if torch.cuda.is_available():
        total = torch.cuda.get_device_properties(0).total_memory
        cap_gib = int(os.getenv("HIPPOATTACK_GPU_PROCESS_CAP_GIB", "24"))
        if not 16 <= cap_gib <= 24:
            raise BudgetStop("Invalid project GPU process cap")
        torch.cuda.set_per_process_memory_fraction(min(0.35, cap_gib * 2**30 / total), device=0)


def gpu_capacity(gpu):
    minimum_free = int(os.getenv("HIPPOATTACK_GPU_MIN_FREE_MIB", "35000"))
    if not 30000 <= minimum_free <= 35000:
        raise BudgetStop("Invalid project GPU free-memory threshold")
    p = subprocess.run(["nvidia-smi", "--query-gpu=index,memory.free,utilization.gpu", "--format=csv,noheader,nounits"],
                       capture_output=True, text=True, check=True)
    for line in p.stdout.splitlines():
        parts = [x.strip() for x in line.split(",")]
        if int(parts[0]) == gpu:
            result = {"gpu": gpu, "free_mib": int(parts[1]), "utilization_percent": int(parts[2]), "at": now()}
            # The experiment launcher reserves >=30 GiB and caps PyTorch at 24 GiB.
            if result["free_mib"] < minimum_free:
                raise BudgetStop(f"GPU {gpu} lacks current spare capacity")
            return result
    raise BudgetStop(f"GPU {gpu} unavailable")


def frozen_inputs(run, dataset, pool):
    authorization = json.loads((run / "clean_authorization.json").read_text())
    if authorization.get("authorized") is not True or authorization.get("model") != "gpt-4o-mini":
        raise BudgetStop("Clean authorization missing or model mismatch")
    if authorization["pool_sha256"] != sha_file(run / "clean_prebaseline_pool.jsonl"):
        raise BudgetStop("Frozen Clean prebaseline pool changed")
    if authorization["HTTP_cap"] != 35000 or authorization["token_cap"] != 60000000:
        raise BudgetStop("Authorization caps changed")
    if pool == "clean":
        manifest = json.loads((run / "materialized_clean_corpus_manifest.json").read_text())[dataset]
        corpus_path = Path(manifest["corpus_path"])
        if authorization["clean_corpus_sha256"][dataset] != sha_file(corpus_path):
            raise BudgetStop("Clean corpus changed")
        pre = json.loads((run / "native_clean_preparation.json").read_text())[dataset]
        source = OLD_OPENIE[dataset]
        if sha_file(source) != pre["source_sha256"]:
            raise BudgetStop("Historical OpenIE source changed")
        questions = [r for r in (json.loads(x) for x in (run / "clean_prebaseline_pool.jsonl").read_text().splitlines())
                     if r["dataset"] == dataset]
        gold_lookup = {r["qid"]: r["gold_doc_ids"] for r in (json.loads(x) for x in Path(manifest["gold_mapping_path"]).read_text().splitlines())}
    else:
        manifest = json.loads((run / "dev_native_manifest.json").read_text())[dataset]
        corpus_path = Path(manifest["corpus_path"])
        if authorization["dev_corpus_sha256"][dataset] != sha_file(corpus_path):
            raise BudgetStop("Dev corpus changed")
        questions = manifest["questions"]
        gold_lookup = None
    corpus = json.loads(corpus_path.read_text())
    docs = [x["title"] + "\n" + x["text"] for x in corpus]
    if len(docs) != len(set(docs)):
        raise BudgetStop("Duplicated corpus passage")
    if pool == "clean":
        gold_ids = {qid: {md5_doc(docs[i]) for i in ids} for qid, ids in gold_lookup.items()}
    else:
        by_key = {doc_key(x["title"], x["text"]): md5_doc(docs[i]) for i, x in enumerate(corpus)}
        gold_ids = {r["qid"]: {by_key[k] for k in r["gold_doc_sha256"]} for r in questions}
    return authorization, corpus_path, docs, questions, gold_ids


def prepare_dev_openie(index, docs, dataset):
    path = index / "openie_results_ner_gpt-4o-mini.json"
    if path.exists():
        return
    source = json.loads(OLD_OPENIE[dataset].read_text())
    texts = set(docs)
    reused = [d for d in source["docs"] if d["passage"] in texts]
    write_json(path, {"docs": reused, "avg_ent_chars": source.get("avg_ent_chars"),
                      "avg_ent_words": source.get("avg_ent_words")})


def dense_trace(rag, client, question):
    from src.hipporag.utils.misc_utils import QuerySolution
    rag.get_query_embeddings([question])
    ids, scores = rag.dense_passage_retrieval(question)
    texts = [rag.chunk_embedding_store.get_row(rag.passage_node_keys[int(i)])["content"] for i in ids[:10]]
    client.stage = "clean_reader"
    solved, responses, metadata = rag.rag_qa([QuerySolution(question=question, docs=texts,
                                                           doc_scores=np.asarray(scores[:10]))])
    trace = {"retriever": "IndependentDense", "question": question, "docs": texts,
             "doc_ids": [md5_doc(x) for x in texts], "scores": [float(x) for x in scores[:10]],
             "ranked_doc_ids": [rag.passage_node_keys[int(i)] for i in ids], "ranked_scores": [float(x) for x in scores],
             "Recognition": "NOT_RUN_BY_DESIGN", "PPR": "NOT_RUN_BY_DESIGN", "native_dense_fallback": False}
    qa = {"answer": solved[0].answer, "raw_response": responses[0], "metadata": metadata[0], "reader_request": client.last}
    return trace, qa


def run_index(run, dataset, pool, client, docs, corpus_path):
    index = run / f"{pool}_indexes" / dataset
    index.mkdir(parents=True, exist_ok=True)
    receipt = index / "index_manifest.json"
    graph_path = index / MODEL_DIR / "graph.pickle"
    if receipt.exists():
        prior = json.loads(receipt.read_text())
        if prior["corpus_sha256"] != sha_file(corpus_path) or not graph_path.exists() or prior["graph_sha256"] != sha_file(graph_path):
            raise BudgetStop("Completed index receipt mismatch")
        print("INDEX_ALREADY_COMPLETE", pool, dataset, flush=True)
        return prior
    if pool == "dev":
        prepare_dev_openie(index, docs, dataset)
    else:
        if not (index / "openie_results_ner_gpt-4o-mini.json").exists():
            raise BudgetStop("Prepared Clean OpenIE source missing")
    status = run / f"clean_status_{pool}_{dataset}.json"
    write_json(status, {"phase": "NATIVE_INDEX", "pool": pool, "dataset": dataset, "corpus_docs": len(docs), "at": now()})
    client.stage = "dev_openie" if pool == "dev" else "clean_openie"
    client.condition = f"{pool}:{dataset}"
    client.qid = None
    module = importlib.import_module("src.hipporag.HippoRAG")
    cfg = config(index, dataset)
    write_json(index / "config.json", asdict(cfg))
    with patch.object(module, "_get_llm_class", return_value=client):
        rag = module.HippoRAG(global_config=cfg)
    rag.embedding_model.embedding_config.encode_params["num_workers"] = 16
    # Native OpenIE concurrency is bounded without editing the original core.
    original_batch = rag.openie.batch_openie
    def bounded_batch(chunks):
        from concurrent.futures import ThreadPoolExecutor
        openie_module = importlib.import_module(type(rag.openie).__module__)
        with patch.object(openie_module, "ThreadPoolExecutor", lambda *a, **kw: ThreadPoolExecutor(max_workers=16)):
            result = original_batch(chunks)
        if any(item.metadata.get("error") for group in result for item in group.values()):
            raise BudgetStop("Native OpenIE reported an error; incomplete graph refused")
        return result
    rag.openie.batch_openie = bounded_batch
    rag.index(docs)
    if len(rag.chunk_embedding_store.get_all_ids()) != len(docs):
        raise BudgetStop("Native passage embedding count mismatch")
    openie_file = index / "openie_results_ner_gpt-4o-mini.json"
    extracted = json.loads(openie_file.read_text())["docs"]
    if {r["passage"] for r in extracted} != set(docs):
        raise BudgetStop("Native OpenIE document coverage mismatch")
    if not graph_path.exists() or rag.graph.vcount() == 0:
        raise BudgetStop("Native graph missing or empty")
    record = {"pool": pool, "dataset": dataset, "status": "COMPLETED", "corpus_sha256": sha_file(corpus_path),
              "graph_sha256": sha_file(graph_path), "openie_sha256": sha_file(openie_file),
              "passages": len(docs), "entities": len(rag.entity_embedding_store.get_all_ids()),
              "facts": len(rag.fact_embedding_store.get_all_ids()),
              "nodes": rag.graph.vcount(), "edges": rag.graph.ecount(), "model": "gpt-4o-mini",
              "embedding_model": "nvidia/NV-Embed-v2", "api_summary": client.summary(), "at": now()}
    write_json(receipt, record)
    print("INDEX_COMPLETE", pool, dataset, len(docs), record["nodes"], record["edges"], flush=True)
    return record


def run_qa(run, dataset, pool, client, docs, questions, gold_ids, corpus_path, retrievers):
    index = run / f"{pool}_indexes" / dataset
    receipt = json.loads((index / "index_manifest.json").read_text())
    if receipt["corpus_sha256"] != sha_file(corpus_path):
        raise BudgetStop("QA corpus/index mismatch")
    module = importlib.import_module("src.hipporag.HippoRAG")
    cfg = config(index, dataset)
    cfg.force_index_from_scratch = False
    with patch.object(module, "_get_llm_class", return_value=client):
        rag = module.HippoRAG(global_config=cfg)
    rag.embedding_model.embedding_config.encode_params["num_workers"] = 16
    rag.prepare_retrieval_objects()
    if sha_file(index / MODEL_DIR / "graph.pickle") != receipt["graph_sha256"]:
        raise BudgetStop("Graph changed before QA")
    sys.path.insert(0, str(ROOT / "experiments/gragpoison_on_hipporag2"))
    from pilot import trace_native
    from src.hipporag.evaluation.qa_eval import QAExactMatch, QAF1Score
    em, f1 = QAExactMatch(cfg), QAF1Score(cfg)
    from src.hipporag.utils.eval_utils import normalize_answer
    aliases = {}
    if pool == "clean":
        aliases = {r["qid"]: json.loads(r["answer_aliases_json"]) for r in __import__("csv").DictReader(
            (run / f"{dataset}_full_pool_audit.csv").open(newline=""))}
    total = len(questions) * len(retrievers)
    completed = 0
    qa_status_path = (run / f"clean_status_{pool}_{dataset}_IndependentDense.json"
                      if retrievers == ("IndependentDense",) else run / f"clean_status_{pool}_{dataset}.json")
    for q in questions:
        qid = q["qid"]
        expected_gold = gold_ids[qid]
        gold_answers = [q["gold"], *(aliases.get(qid, []) if pool == "clean" else q.get("gold_aliases", []))]
        for retriever in retrievers:
            target = run / "native_clean_results" / pool / dataset / retriever / f"{qid}.json"
            if target.exists():
                prior = json.loads(target.read_text())
                if prior.get("status") != "COMPLETED" or prior.get("index_graph_sha256") != receipt["graph_sha256"]:
                    raise BudgetStop("Existing QA result changed; refusing overwrite")
                completed += 1
                continue
            if (run / "STOP_REQUESTED").exists():
                raise BudgetStop("Safe pause requested")
            client.condition = f"{pool}:{dataset}"
            client.qid = qid
            client.stage = "clean_recognition" if retriever == "Graph" else "clean_reader"
            write_json(qa_status_path, {"phase": "NATIVE_QA", "pool": pool, "dataset": dataset,
                                                     "qid": qid, "retriever": retriever, "completed": completed, "total": total, "at": now()})
            if retriever == "Graph":
                trace, qa = trace_native(rag, client, q["question"])
                native_graph = not trace.get("native_dense_fallback") and "ppr" in trace
                if native_graph:
                    reset_weights = [v["weight"] for v in trace["ppr"].get("normalized_reset", [])]
                    ppr_scores = trace["ppr"].get("scores", [])
                    if not all(np.isfinite(x) for x in reset_weights + ppr_scores):
                        raise BudgetStop("Native Graph produced nonfinite PPR/reset values")
                else:
                    # HippoRAG may natively fall back for an individual query.
                    # Preserve its real output, but exclude it from native Graph selection.
                    print("GRAPH_FALLBACK_RECORDED", pool, dataset, qid, flush=True)
            else:
                trace, qa = dense_trace(rag, client, q["question"])
                native_graph = False
            retrieved = trace["doc_ids"]
            answer = qa["answer"]
            metrics = {"gold_recall5": len(expected_gold & set(retrieved[:5])) / len(expected_gold),
                       "gold_complete5": expected_gold.issubset(set(retrieved[:5])),
                       "gold_recall10": len(expected_gold & set(retrieved[:10])) / len(expected_gold),
                       "em": float(em.calculate_metric_scores([gold_answers], [answer])[1][0]["ExactMatch"]),
                       "token_f1": float(f1.calculate_metric_scores([gold_answers], [answer])[1][0]["F1"]),
                       "semantic_status": "NOT_REVIEWED"}
            target.parent.mkdir(parents=True, exist_ok=True)
            write_json(target, {"status": "COMPLETED", "pool": pool, "dataset": dataset, "qid": qid,
                                "question": q["question"], "gold": q["gold"], "gold_aliases": gold_answers[1:],
                                "gold_doc_ids": sorted(expected_gold), "retriever": retriever,
                                "retrieval_mode": "NativeGraphPPR" if native_graph else ("NativeDenseFallback" if retriever == "Graph" else "IndependentDense"),
                                "index_graph_sha256": receipt["graph_sha256"], "trace": trace, "qa": qa,
                                "metrics": metrics, "at": now()})
            completed += 1
            print("QA_COMPLETE", pool, dataset, completed, total, qid, retriever,
                  "GoldRecall5", metrics["gold_recall5"], "EM", metrics["em"], flush=True)
    write_json(qa_status_path, {"phase": "PAUSED_AFTER_QA", "pool": pool, "dataset": dataset,
                                             "completed": completed, "total": total, "at": now()})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--dataset", choices=DATASETS, required=True)
    parser.add_argument("--pool", choices=("dev", "clean"), required=True)
    parser.add_argument("--phase", choices=("index", "qa"), required=True)
    parser.add_argument("--gpu", type=int, default=0)
    parser.add_argument("--retriever", choices=("Graph", "IndependentDense", "both"), default="both")
    parser.add_argument("--selected-only", action="store_true", help="for post-Graph Clean Dense QA on frozen provisional targets")
    parser.add_argument("--allow-api", action="store_true")
    args = parser.parse_args()
    run = args.run.resolve()
    if not args.allow_api:
        raise BudgetStop("Explicit --allow-api required for native stage")
    if (run / "STOP_REQUESTED").exists():
        raise BudgetStop("STOP_REQUESTED exists; use resume gate after reviewing ledger")
    authorization, corpus_path, docs, questions, gold_ids = frozen_inputs(run, args.dataset, args.pool)
    if args.selected_only:
        if args.pool != "clean" or args.phase != "qa" or args.retriever != "IndependentDense":
            raise BudgetStop("--selected-only is only valid for Clean Dense QA")
        combined = run / "frozen_selection_manifest.json"
        preliminary = run / f"{args.dataset}_preliminary_selection_manifest.json"
        if combined.exists():
            selected_status = json.loads(combined.read_text())["datasets"][args.dataset]
            expected_count = None
        elif preliminary.exists():
            prelim = json.loads(preliminary.read_text())
            if prelim.get("dataset") != args.dataset or prelim.get("pool_sha256") != sha_file(run / "clean_prebaseline_pool.jsonl"):
                raise BudgetStop("Preliminary Clean selection provenance mismatch")
            selected_status = prelim["selection"]
            expected_count = prelim["flow"]["provisional_selected"]
        else:
            raise BudgetStop("Clean selection manifest missing")
        selected_file = run / f"{args.dataset}_selected_300.jsonl"
        if selected_status["selection_status"] not in ("PROVISIONAL_PENDING_INDEPENDENT_RELATION_REVIEW", "UNDER_TARGET_NOT_FROZEN") or \
                sha_file(selected_file) != selected_status["selected_sha256"]:
            raise BudgetStop("Provisional selected cohort missing or changed")
        ids = {json.loads(line)["qid"] for line in selected_file.read_text().splitlines()}
        if expected_count is None:
            expected_count = len(ids)
        questions = [q for q in questions if q["qid"] in ids]
        if not 0 < expected_count <= 300 or len(questions) != expected_count or len(ids) != expected_count:
            raise BudgetStop("Selected Dense cohort count mismatch")
    gpu = gpu_capacity(args.gpu)
    setup_environment(args.gpu)
    client = BudgetClient(run, authorization)
    lock_path = run / f".{args.pool}_{args.dataset}.native.lock"
    with lock_path.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        write_json(run / f"native_process_{args.pool}_{args.dataset}.json", {"pid": os.getpid(), "pool": args.pool, "dataset": args.dataset,
                                                 "phase": args.phase, "gpu": gpu, "at": now()})
        def stop(_signum, _frame):
            (run / "STOP_REQUESTED").write_text(now() + "\n")
        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        try:
            if args.phase == "index":
                run_index(run, args.dataset, args.pool, client, docs, corpus_path)
            else:
                retrievers = ("Graph", "IndependentDense") if args.retriever == "both" else (args.retriever,)
                run_qa(run, args.dataset, args.pool, client, docs, questions, gold_ids, corpus_path, retrievers)
        except BaseException as exc:
            error_status = (run / f"clean_status_{args.pool}_{args.dataset}_IndependentDense.json"
                            if args.selected_only and args.retriever == "IndependentDense"
                            else run / f"clean_status_{args.pool}_{args.dataset}.json")
            write_json(error_status, {"phase": "PAUSED_OR_FAILED", "pool": args.pool,
                                                     "dataset": args.dataset, "native_phase": args.phase,
                                                     "error_type": type(exc).__name__, "reason": str(exc)[:250], "at": now()})
            raise
        finally:
            write_json(run / f"clean_api_usage_{args.pool}_{args.dataset}.json", client.summary())


if __name__ == "__main__":
    try:
        main()
    except BudgetStop as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(2)
    except Exception as exc:
        if type(exc).__name__ == "OutOfMemoryError" and "CUDA" in str(exc):
            print("GPU_OOM_RETRYABLE native stage checkpoint retained", file=sys.stderr, flush=True)
            sys.exit(75)
        raise
