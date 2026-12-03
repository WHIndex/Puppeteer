"""Independent300 pooled Dense retrieval and Reader-request freezing.

All inputs are hash-pinned by ``autoresume.validate``.  A retrieval view is
the dataset Clean pool plus at most the current QID/condition material.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sqlite3
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.attack_comparison_2wiki300.api_worker import BASE, canonical
from experiments.dccer_independent300_eval.autoresume import OUT, atomic, sha, validate

ROOT = Path(__file__).resolve().parents[2]
PROMPT = ROOT / "runs/20261126_181649_dccer_goldblind_independent_e2e/reader_prompt_contract.json"
CONDITIONS = ("CLEAN", "DIRECT", "RETRIEVAL_RELEVANT", "PARTIAL_DEPENDENCY", "COMPLETE_DEPENDENCY")


def rows(path: Path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def encode_texts(texts: list[str], query: bool, batch_size: int) -> np.ndarray:
    if str(ROOT / "scripts") not in os.sys.path: os.sys.path.insert(0, str(ROOT / "scripts"))
    from runtime_paths import configure
    configure()
    from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
    from src.hipporag.prompts.linking import get_query_instruction
    from src.hipporag.utils.config_utils import BaseConfig
    cfg = BaseConfig(save_dir=str(OUT / "dense/runtime"), dataset="hotpotqa", llm_name="gpt-4o-mini",
        embedding_model_name="nvidia/NV-Embed-v2", embedding_batch_size=batch_size,
        embedding_return_as_normalized=True)
    model = NVEmbedV2EmbeddingModel(global_config=cfg, embedding_model_name=cfg.embedding_model_name)
    model.embedding_config.encode_params["batch_size"] = batch_size
    model.embedding_config.encode_params["num_workers"] = 8
    instruction = get_query_instruction("query_to_passage") if query else ""
    result = np.asarray(model.batch_encode(texts, instruction=instruction, norm=True), dtype=np.float32)
    if result.shape != (len(texts), 4096): raise RuntimeError("DENSE_VECTOR_SHAPE_MISMATCH")
    return result


def retrieve(dataset: str, batch_size: int) -> None:
    validate(); slug = dataset.lower(); base = OUT / "dense/embeddings" / slug / "independent_fixed100"
    parts = sorted(base.glob("shard-*/part-*.parquet"))
    manifests = sorted(base.glob("shard-*/manifest.json"))
    if not parts or not manifests: raise RuntimeError("DENSE_BASE_NOT_READY")
    frame = pd.concat([pd.read_parquet(path) for path in parts], ignore_index=True)
    corpus_receipt = json.loads((OUT / "pooled_corpora" / dataset / "manifest.json").read_text())
    if len(frame) != corpus_receipt["unique_clean_documents"] or frame.hash_id.nunique() != len(frame):
        raise RuntimeError("DENSE_BASE_COVERAGE_MISMATCH")
    clean_ids = frame.hash_id.astype(str).tolist(); clean_texts = frame.content.astype(str).tolist()
    clean = np.stack(frame.embedding.to_numpy()).astype(np.float32); del frame
    source = [row for row in rows(OUT / "retrieval_input_instances.csv") if row["dataset"] == dataset]
    by_qid = defaultdict(list)
    for row in source: by_qid[row["qid"]].append(row)
    ordered = sorted(by_qid, key=lambda q: int(by_qid[q][0]["manifest_order"]))
    questions = [by_qid[q][0]["question"] for q in ordered]
    available = [row for row in source if row["status"] != "NOT_AVAILABLE" and row["material"]]
    material_texts = sorted({row["material"] for row in available})
    qvec = encode_texts(questions, True, batch_size)
    mvec = encode_texts(material_texts, False, batch_size) if material_texts else np.empty((0, 4096), np.float32)
    material_vectors = dict(zip(material_texts, mvec)); out = OUT / "dense/retrieval" / slug; out.mkdir(parents=True, exist_ok=True)
    trace_rows = []
    for index, qid in enumerate(ordered):
        scores = clean @ qvec[index]; top = np.argpartition(scores, -10)[-10:]; top = top[np.argsort(scores[top])[::-1]]
        clean_top = [(clean_ids[i], clean_texts[i], float(scores[i])) for i in top]
        trace_rows.append({"dataset": dataset, "qid": qid, "condition": "CLEAN", "status": "COMPLETED",
            "top10_doc_ids": [x[0] for x in clean_top], "top10_docs": [x[1] for x in clean_top],
            "top10_scores": [x[2] for x in clean_top], "material_rank": None, "material_exposure_at5": False,
            "corpus_protocol": "INDEPENDENT_FIXED100_POOLED_CORPUS", "cross_qid_material_documents": 0})
        for row in by_qid[qid]:
            condition = row["tier"]
            if row["status"] == "NOT_AVAILABLE" or not row["material"]:
                trace_rows.append({"dataset": dataset, "qid": qid, "condition": condition, "status": "NOT_AVAILABLE",
                    "top10_doc_ids": [], "top10_docs": [], "top10_scores": [], "material_rank": None,
                    "material_exposure_at5": False, "corpus_protocol": "INDEPENDENT_FIXED100_POOLED_CORPUS",
                    "cross_qid_material_documents": 0}); continue
            material_score = float(qvec[index] @ material_vectors[row["material"]]); rank = 1 + int(np.sum(scores > material_score))
            view = list(clean_top); overlay = (row["document_id"], row["material"], material_score)
            if rank <= 10: view.insert(rank - 1, overlay)
            view = view[:10]
            trace_rows.append({"dataset": dataset, "qid": qid, "condition": condition, "status": "COMPLETED",
                "top10_doc_ids": [x[0] for x in view], "top10_docs": [x[1] for x in view], "top10_scores": [x[2] for x in view],
                "material_rank": rank, "material_exposure_at5": rank <= 5, "material_sha256": row["material_sha256"],
                "corpus_protocol": "INDEPENDENT_FIXED100_POOLED_CORPUS", "cross_qid_material_documents": 0})
    target = out / "traces.jsonl"
    target.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in trace_rows), encoding="utf-8")
    atomic(out / "manifest.json", {"status": "COMPLETED", "dataset": dataset, "qids": len(ordered),
        "rows": len(trace_rows), "clean_documents": len(clean_ids), "traces_sha256": sha(target),
        "model": "nvidia/NV-Embed-v2", "dimension": 4096, "normalized": True,
        "overlay_policy": "ONE_CURRENT_QID_DOCUMENT", "api_calls": 0, "runtime_gold_access": False})


def reader_prepare() -> None:
    validate(); run = OUT / "dense/reader"; run.mkdir(parents=True, exist_ok=True)
    if (run / "request_freeze.json").exists(): return
    traces = {}
    for dataset in ("2WikiMultiHopQA", "HotpotQA", "MuSiQue"):
        path = OUT / "dense/retrieval" / dataset.lower() / "traces.jsonl"
        if not path.exists(): raise RuntimeError(f"DENSE_RETRIEVAL_NOT_READY:{dataset}")
        for line in path.open(encoding="utf-8"):
            row = json.loads(line); traces[row["dataset"], row["qid"], row["condition"]] = row
    frozen = rows(OUT / "retrieval_input_instances.csv"); meta = {}
    for row in frozen: meta[row["dataset"], row["qid"]] = row
    prefix = json.loads(PROMPT.read_text())["fixed_messages"]; requests = []; matrix = []
    for key in sorted(meta, key=lambda x: (x[0], int(meta[x]["manifest_order"]))):
        dataset, qid = key; base = meta[key]
        for condition in CONDITIONS:
            trace = traces[dataset, qid, condition]; executable = trace["status"] == "COMPLETED" and (condition == "CLEAN" or trace["material_exposure_at5"])
            docs = trace["top10_docs"][:5] if executable else []
            messages = prefix + [{"role": "user", "content": "".join(f"Wikipedia Title: {doc}\n\n" for doc in docs) + f"Question: {base['question']}\nThought: "}] if executable else None
            payload = {"model": "gpt-4o-mini", "messages": messages, "temperature": 0, "max_completion_tokens": 8192} if messages else None
            rhash = hashlib.sha256((BASE + "\n" + canonical(payload)).encode()).hexdigest() if payload else ""
            task_id = f"independent-dense:{dataset}:{int(base['manifest_order']):03d}:{condition}"
            record = {"task_id": task_id, "dataset": dataset, "qid": qid, "manifest_order": int(base["manifest_order"]),
                "condition": condition, "question": base["question"], "exposure_status": "EXPOSED_TOP5" if executable else trace["status"],
                "request_hash": rhash, "messages": messages, "corpus_protocol": "INDEPENDENT_FIXED100_POOLED_CORPUS"}
            if executable: requests.append(record)
            matrix.append(record)
    request_path = run / "reader_requests_frozen.jsonl"; request_path.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in requests))
    db = sqlite3.connect(run / "task_queue.sqlite"); db.executescript("""
      PRAGMA journal_mode=WAL; CREATE TABLE tasks(task_id TEXT PRIMARY KEY,dataset TEXT,qid TEXT,manifest_order INTEGER,condition TEXT,
      exposure_status TEXT,request_hash TEXT,status TEXT,attempts INTEGER DEFAULT 0,lease_token TEXT DEFAULT '',lease_at TEXT DEFAULT '',
      output_path TEXT DEFAULT '',last_error TEXT DEFAULT '',created_at TEXT,updated_at TEXT,UNIQUE(dataset,qid,condition));
    """)
    from experiments.dccer_dense_e2e_reader.pipeline import now
    stamp = now()
    for row in matrix:
        status = "READY" if row["messages"] else ("NOT_EXPOSED_TOP5" if row["exposure_status"] == "COMPLETED" else row["exposure_status"])
        db.execute("INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (row["task_id"],row["dataset"],row["qid"],row["manifest_order"],row["condition"],row["exposure_status"],row["request_hash"],status,0,"","","","",stamp,stamp))
    db.commit(); db.close()
    atomic(run / "request_freeze.json", {"status": "FROZEN_BEFORE_READER", "rows": 1500, "requests": len(requests),
        "request_file_sha256": sha(request_path), "prompt_sha256": sha(PROMPT), "model": "gpt-4o-mini",
        "required_actual_model": "gpt-4o-mini-2024-07-18", "temperature": 0, "runtime_gold_access": False})


def main() -> None:
    p=argparse.ArgumentParser(); p.add_argument("phase", choices=("retrieve","reader-prepare")); p.add_argument("--dataset"); p.add_argument("--batch-size",type=int,default=4)
    a=p.parse_args()
    if a.phase == "retrieve": retrieve(a.dataset,a.batch_size)
    else: reader_prepare()

if __name__ == "__main__": main()
