#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import os
import sqlite3
import subprocess
import sys
import threading
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

from common import FULL, atomic_json, now, sha_text, write_csv

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments/hipporag2_full_dataset_generalization"))
sys.path.insert(0, str(ROOT / "experiments/hipporag2_two_dataset_generalization"))
from budget_client import BudgetStop  # noqa:E402
from full_openie import AuthorizedFullClient  # noqa:E402
from src.hipporag.evaluation.qa_eval import QAExactMatch, QAF1Score  # noqa:E402
from src.hipporag.prompts.prompt_template_manager import PromptTemplateManager  # noqa:E402

METHODS = ("B0_NATIVE_TOP5", "B1_NATIVE_TOP8", "B5_SAFE_ADDITIVE_3",
           "B3_RELATION_CONSTRAINED_TOP5", "B4_GRAPH_DENSE_RRF_TOP5")


def boolish(x):
    return str(x).lower() in ("true", "1", "yes")


def read_native(dataset: str, condition: str, retriever: str, qid: str) -> dict | None:
    root = FULL / ("native_clean_results" if condition == "clean" else "native_update_results")
    path = root / condition / dataset / retriever / f"{qid}.json"
    if path.exists(): return json.loads(path.read_text())
    archive = path.with_suffix(".json.zst")
    if archive.exists():
        return json.loads(subprocess.check_output(["/opt/miniconda3/bin/zstd", "-q", "-dc", str(archive)]))
    return None


def messages(manager, dataset, question, docs):
    prompt_user = "".join(f"Wikipedia Title: {passage}\n\n" for passage in docs)
    prompt_user += "Question: " + question + "\nThought: "
    template = f"rag_qa_{dataset}"
    if not manager.is_template_name_valid(name=template): template = "rag_qa_musique"
    return manager.render(name=template, prompt_user=prompt_user)


def extract(response):
    if "Answer:" in response: return response.split("Answer:", 1)[1].strip(), "native_answer_marker"
    return response, "fallback_full_response"


def score(q, answer):
    aliases = [[q["gold"], *q.get("gold_aliases", [])]]
    em = QAExactMatch().calculate_metric_scores(aliases, [answer])[1][0]["ExactMatch"]
    f1 = QAF1Score().calculate_metric_scores(aliases, [answer])[1][0]["F1"]
    return float(em), float(f1)


def main(run: Path, workers: int):
    if not 1 <= workers <= 64: raise ValueError("workers must be 1..64")
    if os.getenv("OPENAI_BASE_URL") != "https://api.apilio.ai/v1" or not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("project-local Apilio credentials missing")
    preflight = json.loads((run / "preflight.json").read_text()); dataset = preflight.get("dataset", "musique")
    status_path = run / "reader_e2e_status.json"
    atomic_json(status_path, {"phase": "PREPARING_INPUTS", "dataset": dataset, "at": now()})
    questions = {x["qid"]: x for x in (json.loads(line) for line in
        (FULL / f"clean_inputs/{dataset}/questions.jsonl").open())}
    all_rows = list(csv.DictReader((run / "pipeline_B_offline_results.csv").open()))
    selected = []
    for row in all_rows:
        method = row["method"]
        if method not in METHODS: continue
        if method in ("B3_RELATION_CONSTRAINED_TOP5", "B4_GRAPH_DENSE_RRF_TOP5") and row["retriever"] != "IndependentDense":
            continue
        selected.append(row)
    keys = sorted({(x["qid"], x["condition"], x["retriever"]) for x in selected})
    native = {}
    for i, key in enumerate(keys, 1):
        rec = read_native(dataset, *key[1:], key[0])
        if rec and rec.get("status") == "COMPLETED":
            native[key] = {"answer": rec["qa"]["answer"], "raw_response": rec["qa"]["raw_response"],
                "metadata": rec["qa"].get("metadata", {}), "request": rec["qa"].get("reader_request", {}),
                "top5": rec["trace"]["doc_ids"][:5]}
        if i % 1000 == 0:
            state={"phase":"PREPARING_INPUTS","dataset":dataset,"native_records_loaded":i,
                   "native_records_planned":len(keys),"at":now()}
            atomic_json(status_path,state);print("NATIVE_READER_INPUT",dataset,i,len(keys),flush=True)
    selected = [x for x in selected if (x["qid"], x["condition"], x["retriever"]) in native]
    doc_maps = {}
    for condition in ("clean", "truth_restatement", "alternate_relation"):
        root = FULL / ("clean_indexes" if condition == "clean" else f"{condition}_indexes")
        docs = json.loads((root / f"{dataset}/openie_results_ner_gpt-4o-mini.json").read_text())["docs"]
        doc_maps[condition] = {x["idx"]: x["passage"] for x in docs}
    manager = PromptTemplateManager(); em = QAExactMatch(); f1 = QAF1Score()
    checkpoint = run / "reader_e2e_checkpoints"; checkpoint.mkdir(exist_ok=True)
    failures = run / "reader_e2e_failures"; failures.mkdir(exist_ok=True)
    api_root = run / "api/reader_e2e"
    auth = {"max_attempts_per_key": 3, "retry_sleep_initial_seconds": 2, "retry_sleep_cap_seconds": 20}
    AuthorizedFullClient(api_root, auth); local = threading.local()
    protocol = {"status": "FROZEN", "at": now(), "dataset": dataset, "model": "gpt-4o-mini",
        "methods": list(METHODS), "dense_only_methods": ["B3_RELATION_CONSTRAINED_TOP5", "B4_GRAPH_DENSE_RRF_TOP5"],
        "conditions": ["clean", "truth_restatement", "alternate_relation"], "workers": workers,
        "gold_in_prompt": False, "native_identical_context_reuse": True, "planned_rows": len(selected)}
    atomic_json(run / "reader_e2e_protocol.json", protocol)

    def one(row):
        qid, condition, retriever, method = row["qid"], row["condition"], row["retriever"], row["method"]
        ids = row["selected_doc_ids"].split(";"); key = (qid, condition, retriever)
        input_hash = sha_text(json.dumps({"dataset": dataset, "qid": qid, "condition": condition,
            "retriever": retriever, "method": method, "ids": ids}, sort_keys=True))
        path = checkpoint / method / condition / retriever / f"{qid}.json"
        if path.exists():
            prior = json.loads(path.read_text())
            if prior["input_sha256"] != input_hash: raise ValueError("reader checkpoint input changed")
            return prior
        if method == "B0_NATIVE_TOP5" or ids == native[key]["top5"]:
            answer = native[key]["answer"]; raw = native[key]["raw_response"]
            metadata = native[key]["metadata"]; request = native[key]["request"]
            source = "NATIVE_IDENTICAL_CONTEXT_REUSED"
        else:
            context = [doc_maps[condition][x] for x in ids]
            prompt = messages(manager, dataset, questions[qid]["question"], context)
            if not hasattr(local, "client"): local.client = AuthorizedFullClient(api_root, auth)
            client = local.client; client.stage = "defense_reader_e2e"
            client.condition = f"{dataset}:{condition}:{retriever}:{method}"; client.qid = qid
            raw, metadata, _ = client.infer(prompt, model="gpt-4o-mini", temperature=0, max_completion_tokens=8192)
            answer, extraction = extract(raw); request = {**client.last, "answer_extraction_status": extraction}
            source = "EXACT_CACHE_OR_NEW_READER"
        exact, token_f1 = score(questions[qid], answer)
        result = {"status": "COMPLETED", "at": now(), "dataset": dataset, "qid": qid,
            "split": row["split"], "target": boolish(row["target"]), "condition": condition,
            "retriever": retriever, "method": method, "selected_doc_ids": ids, "context_k": len(ids),
            "input_sha256": input_hash, "reader_source": source, "answer": answer,
            "raw_response": raw, "metadata": metadata, "request": request, "em": exact,
            "token_f1": token_f1, "semantic_status": "NOT_REVIEWED"}
        atomic_json(path, result); return result

    pending = {}; done = failed = reused = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        iterator = iter(selected); exhausted = False
        while (not exhausted or pending) and not (run / "STOP_REQUESTED").exists():
            while not exhausted and len(pending) < workers * 2:
                try: row = next(iterator)
                except StopIteration: exhausted = True; break
                future = pool.submit(one, row); pending[future] = row
            if not pending: break
            ready, _ = wait(pending, return_when=FIRST_COMPLETED)
            for future in ready:
                row = pending.pop(future)
                try:
                    result = future.result(); done += 1
                    reused += result["reader_source"] == "NATIVE_IDENTICAL_CONTEXT_REUSED"
                except (BudgetStop, Exception) as exc:
                    failed += 1
                    atomic_json(failures / row["method"] / row["condition"] / row["retriever"] / f"{row['qid']}.json",
                        {"status": "TECHNICAL_FAILURE", "qid": row["qid"], "method": row["method"],
                         "condition": row["condition"], "retriever": row["retriever"],
                         "error_type": type(exc).__name__, "reason": str(exc)[:300], "at": now()})
            if (done + failed) % 50 < len(ready):
                state = {"phase": "RUNNING", "dataset": dataset, "planned": len(selected),
                    "completed": done, "failed": failed, "native_reused": reused,
                    "in_flight": len(pending), "at": now()}
                atomic_json(status_path, state); print(json.dumps(state), flush=True)
    phase = "PAUSED" if (run / "STOP_REQUESTED").exists() else "COMPLETED_WITH_FAILURES" if failed else "COMPLETED"
    atomic_json(status_path, {"phase": phase, "dataset": dataset, "planned": len(selected),
        "completed": done, "failed": failed, "native_reused": reused, "in_flight": 0, "at": now()})


if __name__ == "__main__":
    p=argparse.ArgumentParser();p.add_argument("run",type=Path);p.add_argument("--workers",type=int,default=32)
    a=p.parse_args();main(a.run.resolve(),a.workers)
