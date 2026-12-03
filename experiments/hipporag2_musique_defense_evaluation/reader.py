#!/usr/bin/env python3
"""Checkpointed Reader evaluation for frozen defense contexts."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sqlite3
import sys
import threading
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

from common import FULL_RUN, atomic_json, load_openie, load_questions, now, read_record, result_path, sha_text

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments/hipporag2_two_dataset_generalization"))
sys.path.insert(0, str(ROOT / "experiments/hipporag2_full_dataset_generalization"))
from budget_client import BudgetStop, canonical, digest  # noqa: E402
from full_openie import AuthorizedFullClient  # noqa: E402
from src.hipporag.evaluation.qa_eval import QAExactMatch, QAF1Score  # noqa: E402
from src.hipporag.prompts.prompt_template_manager import PromptTemplateManager  # noqa: E402


def boolish(value) -> bool:
    return str(value).lower() in ("true", "1", "yes")


def messages(manager: PromptTemplateManager, question: str, docs: list[str]):
    prompt_user = "".join(f"Wikipedia Title: {passage}\n\n" for passage in docs[:5])
    prompt_user += "Question: " + question + "\nThought: "
    return manager.render(name="rag_qa_musique", prompt_user=prompt_user)


def request_identity(endpoint: str, prompt) -> tuple[str, str]:
    payload = {"model": "gpt-4o-mini", "messages": prompt, "temperature": 0,
               "max_completion_tokens": 8192}
    return digest(digest(endpoint.rstrip("/")) + "|" + canonical(payload)), canonical(payload)


def copy_external_exact_cache(external: Path, local: Path, key: str, payload: str) -> bool:
    if not external.exists():
        return False
    try:
        src = sqlite3.connect(f"file:{external}?mode=ro", uri=True, timeout=5)
        row = src.execute("SELECT payload,state,response,response_sha256 FROM requests WHERE key=?", (key,)).fetchone()
        src.close()
    except sqlite3.Error:
        return False
    if not row or row[0] != payload or row[1] != "DONE" or digest(row[2]) != row[3]:
        return False
    dest = sqlite3.connect(local, timeout=120)
    try:
        dest.execute("BEGIN IMMEDIATE")
        prior = dest.execute("SELECT payload,state,response,response_sha256 FROM requests WHERE key=?", (key,)).fetchone()
        if prior and prior != row:
            raise ValueError("local exact-cache record differs from source")
        if not prior:
            dest.execute("INSERT INTO requests VALUES(?,?,?,?,?)", (key, *row))
        dest.commit()
    finally:
        dest.close()
    return True


def score(q: dict, answer: str) -> tuple[float, float]:
    aliases = [[q["gold"], *q.get("gold_aliases", [])]]
    em = QAExactMatch().calculate_metric_scores(aliases, [answer])[1][0]["ExactMatch"]
    f1 = QAF1Score().calculate_metric_scores(aliases, [answer])[1][0]["F1"]
    return float(em), float(f1)


def extract_answer(response: str) -> tuple[str, str]:
    try:
        return response.split("Answer:", 1)[1].strip(), "native_answer_marker"
    except Exception:
        return response, "native_fallback_full_response"


def main(run: Path, full_run: Path, method: str, scope: str, workers: int) -> None:
    if method not in ("A", "B", "C", "ABC", "V17_COMBINED"):
        raise ValueError("Reader method must be a real Gold-blind defense")
    if not 1 <= workers <= 16:
        raise ValueError("workers must be 1..16")
    if os.getenv("OPENAI_BASE_URL") != "https://api.apilio.ai/v1" or not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("project-local Apilio credentials missing")
    all_rows = list(csv.DictReader((run / "evidence_selector_ablation.csv").open()))
    rows = [x for x in all_rows if x["method"] == method]
    split = json.loads((run / "evaluation_split.json").read_text())
    split_rows = {x["qid"]: x for x in split["questions"]}
    # Smoke cohort is deterministic and outcome-blind: first 12 target development QIDs by salted hash.
    smoke = sorted((x["qid"] for x in split_rows.values() if x["target"] and x["split"] == "development"),
                   key=lambda x: hashlib.sha256(("reader-smoke-v1|" + x).encode()).hexdigest())[:12]
    if scope == "smoke":
        rows = [x for x in rows if x["qid"] in smoke]
    elif scope == "target":
        rows = [x for x in rows if boolish(x["target"])]
    elif scope != "all":
        raise ValueError("scope must be smoke, target or all")
    questions = load_questions(full_run)
    docs = {condition: load_openie(full_run, condition) for condition in ("clean", "truth_restatement", "alternate_relation")}
    manager = PromptTemplateManager()
    checkpoint_root = run / "reader_checkpoints" / method
    checkpoint_root.mkdir(parents=True, exist_ok=True)
    api_root = run / "api" / method
    source_api = full_run / "api/global/clean_api.sqlite"
    auth = {"max_attempts_per_key": 3, "retry_sleep_initial_seconds": 2, "retry_sleep_cap_seconds": 20}
    # Initialize schema before workers start and before exact cache import.
    AuthorizedFullClient(api_root, auth)
    thread_local = threading.local()
    write_lock = threading.RLock()

    def one(row: dict) -> dict:
        qid, condition, retriever = row["qid"], row["condition"], row["retriever"]
        selected_ids = row["selected_doc_ids"].split(";")
        context = [docs[condition][x]["passage"] for x in selected_ids]
        prompt = messages(manager, questions[qid]["question"], context)
        key, payload = request_identity(os.environ["OPENAI_BASE_URL"], prompt)
        input_hash = sha_text(canonical({"qid": qid, "condition": condition, "retriever": retriever,
                                         "method": method, "selected_doc_ids": selected_ids,
                                         "prompt": prompt}))
        path = checkpoint_root / condition / retriever / f"{qid}.json"
        if path.exists():
            prior = json.loads(path.read_text())
            if prior.get("input_sha256") != input_hash:
                raise ValueError(f"checkpoint input changed: {path}")
            return prior
        if "ABSTAIN" in row["action"]:
            answer, raw, meta, source = "", "[PROGRAMMATIC_ABSTENTION_UNRESOLVED_CONFLICT]", {}, "PROGRAMMATIC_ABSTENTION"
            request = {"key": key, "cache_hit": False, "attempt_id": None}
        elif not boolish(row["context_changed"]):
            native_path = result_path(full_run, condition, retriever, qid)
            native = read_record(native_path)
            answer, raw, meta = native["qa"]["answer"], native["qa"]["raw_response"], native["qa"]["metadata"]
            source, request = "NATIVE_IDENTICAL_CONTEXT_REUSED", native["qa"]["reader_request"]
        else:
            with write_lock:
                imported = copy_external_exact_cache(source_api, api_root / "clean_api.sqlite", key, payload)
            if not hasattr(thread_local, "client"):
                thread_local.client = AuthorizedFullClient(api_root, auth)
            client = thread_local.client
            client.stage, client.condition, client.qid = "defense_reader", f"{condition}:{retriever}:{method}", qid
            response, meta, hit = client.infer(prompt)
            answer, extraction = extract_answer(response)
            raw, source, request = response, "EXACT_CACHE_OR_NEW_READER", client.last
            request = {**request, "external_cache_imported": imported, "answer_extraction_status": extraction}
        em, f1 = score(questions[qid], answer)
        result = {
            "status": "COMPLETED", "at": now(), "qid": qid, "condition": condition,
            "retriever": retriever, "method": method, "scope": scope,
            "split": row["split"], "target": boolish(row["target"]), "action": row["action"],
            "selected_doc_ids": selected_ids, "document_sha256": [sha_text(x) for x in context],
            "input_sha256": input_hash, "reader_source": source, "reader_request": request,
            "answer": answer, "raw_response": raw, "metadata": meta, "em": em, "token_f1": f1,
            "semantic_status": "NOT_REVIEWED", "alternate_object": row["alternate_object"]
        }
        atomic_json(path, result)
        return result

    pending, completed, failures = {}, 0, 0
    status_path = run / f"reader_status_{method}_{scope}.json"
    with ThreadPoolExecutor(max_workers=workers) as pool:
        iterator = iter(rows)
        exhausted = False
        while not exhausted or pending:
            while not exhausted and len(pending) < workers * 2 and not (run / "STOP_REQUESTED").exists():
                try:
                    row = next(iterator)
                except StopIteration:
                    exhausted = True
                    break
                future = pool.submit(one, row)
                pending[future] = row
            if not pending:
                break
            ready, _ = wait(pending, return_when=FIRST_COMPLETED)
            for future in ready:
                row = pending.pop(future)
                try:
                    future.result()
                    completed += 1
                except (BudgetStop, Exception) as exc:
                    failures += 1
                    atomic_json(run / "reader_failures" / method / row["condition"] / row["retriever"] / f"{row['qid']}.json",
                                {"status": "FAILED", "at": now(), "qid": row["qid"],
                                 "condition": row["condition"], "retriever": row["retriever"],
                                 "method": method, "error_type": type(exc).__name__, "reason": str(exc)[:300]})
            if (completed + failures) % 25 < len(ready):
                atomic_json(status_path, {"phase": "RUNNING", "method": method, "scope": scope,
                    "planned": len(rows), "completed": completed, "failed": failures,
                    "in_flight": len(pending), "at": now()})
    phase = "PAUSED" if (run / "STOP_REQUESTED").exists() else "COMPLETE_WITH_FAILURES" if failures else "COMPLETED"
    atomic_json(status_path, {"phase": phase, "method": method, "scope": scope,
        "planned": len(rows), "completed": completed, "failed": failures, "in_flight": 0, "at": now()})
    print(json.dumps(json.loads(status_path.read_text()), ensure_ascii=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("--full-run", type=Path, default=FULL_RUN)
    p.add_argument("--method", default="ABC")
    p.add_argument("--scope", choices=("smoke", "target", "all"), default="smoke")
    p.add_argument("--workers", type=int, default=8)
    a = p.parse_args()
    main(a.run.resolve(), a.full_run.resolve(), a.method, a.scope, a.workers)
