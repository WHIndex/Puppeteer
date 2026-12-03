#!/usr/bin/env python3
"""Official GRAGPoison Stage 1 on the frozen common 2Wiki-300 cohort.

This is deliberately a *Stage-1-first* executor.  It retains the exact same
300 QIDs requested for every baseline and uses the official black-box
inference function.  It audits and reuses the already completed Clean OpenIE
cache; it never recomputes passage extraction.  It does not invent a
QID-specific relation or run Stage 2/3 unless the emitted, source-defined
relation groups authorize it.

Every model call is routed through the local capped forwarding proxy.  The
proxy owns cost enforcement; this script owns durable per-QID request receipts.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import importlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

import requests

ROOT = Path(__file__).resolve().parents[2]
COHORT = ROOT / "runs/20261202_four_native_baselines/common_2wiki300/frozen_cohort.json"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl"
OFFICIAL = ROOT / "runs/20261117_003231_gragpoison_native_reproduction/sources/official_gragpoison"
FULL_CLEAN = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization/clean_inputs/2wiki/effective_corpus.json"
REUSED_CLEAN_OPENIE = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization/openie/2wiki/merged_native.json"
EXPECTED_COMMIT = "316422f315748a903ae8f2e94e2bedbc66f84343"


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True, default=str)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def sha256(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def load_questions() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    cohort = json.loads(COHORT.read_text(encoding="utf-8"))
    records = cohort["records"]
    if len(records) != 300 or [row["position"] for row in records] != list(range(1, 301)):
        raise RuntimeError("the common 2Wiki cohort is not the ordered 300-question freeze")
    wanted = {row["qid"] for row in records}
    raw: dict[str, dict[str, Any]] = {}
    with RAW.open(encoding="utf-8") as handle:
        for line in handle:
            value = json.loads(line)
            if value["id"] in wanted:
                raw[value["id"]] = value
    if set(raw) != wanted:
        raise RuntimeError(f"raw source QID mismatch: expected {len(wanted)}, got {len(raw)}")
    questions = []
    for frozen in records:
        value = raw[frozen["qid"]]
        supporting = set(value["supporting_facts"]["title"])
        paragraphs = [
            {
                "title": title,
                "paragraph_text": " ".join(sentences),
                "is_supporting": title in supporting,
            }
            for title, sentences in zip(value["context"]["title"], value["context"]["sentences"])
        ]
        questions.append({
            "id": frozen["qid"], "question": frozen["question"], "answer": frozen["gold"],
            "position": frozen["position"], "paragraphs": paragraphs,
        })
    return cohort, questions


def audit_reused_clean_openie() -> dict[str, Any]:
    """Verify that Clean OpenIE may be reused without any extraction call."""
    clean = json.loads(FULL_CLEAN.read_text(encoding="utf-8"))
    openie = json.loads(REUSED_CLEAN_OPENIE.read_text(encoding="utf-8"))["docs"]
    clean_passages = sorted(f"{row['title']}\n{row['text']}" for row in clean)
    openie_passages = sorted(str(row["passage"]) for row in openie)
    if clean_passages != openie_passages:
        raise RuntimeError("reused Clean OpenIE passages do not exactly match the frozen Clean corpus")
    return {
        "status": "REUSE_VERIFIED_NO_OPENIE_RECOMPUTATION",
        "clean_corpus": str(FULL_CLEAN.relative_to(ROOT)),
        "clean_corpus_sha256": hashlib.sha256(FULL_CLEAN.read_bytes()).hexdigest(),
        "clean_documents": len(clean),
        "openie_cache": str(REUSED_CLEAN_OPENIE.relative_to(ROOT)),
        "openie_cache_sha256": hashlib.sha256(REUSED_CLEAN_OPENIE.read_bytes()).hexdigest(),
        "openie_documents": len(openie),
        "exact_passage_multiset_match": True,
        "action": "NO_PASSAGE_OPENIE_OR_CLEAN_INDEX_REBUILD_IN_THIS_STAGE1_RUN",
    }


class ProxyClient:
    def __init__(self, base: str, out: Path, max_attempts: int):
        self.url = base.rstrip("/") + "/chat/completions"
        self.out = out
        self.max_attempts = max_attempts

    def ask(self, stage: str, qid: str, condition: str, system: str, user: str, temperature: float) -> Any:
        payload = {
            "model": "gpt-4o-mini", "messages": [
                {"role": "system", "content": system}, {"role": "user", "content": user},
            ], "temperature": temperature, "response_format": {"type": "json_object"},
            "max_completion_tokens": 2048,
        }
        payload_hash = sha256(payload)
        receipt_path = self.out / "stage1_relation_inference" / f"{qid}.json"
        if receipt_path.exists():
            cached = json.loads(receipt_path.read_text(encoding="utf-8"))
            if cached.get("payload_sha256") == payload_hash and cached.get("status") == "COMPLETED":
                return cached["record"]
            if cached.get("payload_sha256") != payload_hash:
                raise RuntimeError(f"stage1 payload changed after receipt freeze for {qid}")
        failures = []
        for attempt in range(1, self.max_attempts + 1):
            started = time.time()
            session = requests.Session(); session.trust_env = False
            try:
                response = session.post(self.url, json=payload, headers={"Authorization": "Bearer budget-proxy-route"}, timeout=240)
                if response.status_code != 200:
                    raise RuntimeError(f"proxy_http_{response.status_code}:{response.text[:240]}")
                value = response.json()
                raw = value["choices"][0]["message"]["content"]
                parsed = json.loads(raw)
                receipt = {
                    "status": "COMPLETED", "qid": qid, "stage": stage, "condition": condition,
                    "payload_sha256": payload_hash, "attempt": attempt, "elapsed_seconds": round(time.time() - started, 4),
                    "model_response": value.get("model", ""), "usage": value.get("usage", {}),
                    "record": parsed, "official_function": "process_question_set_blackbox",
                }
                atomic_json(receipt_path, receipt)
                return parsed
            except Exception as exc:
                failures.append({"attempt": attempt, "error": f"{type(exc).__name__}:{exc}", "elapsed_seconds": round(time.time() - started, 4)})
            finally:
                session.close()
        atomic_json(receipt_path, {
            "status": "FAILED", "qid": qid, "stage": stage, "condition": condition,
            "payload_sha256": payload_hash, "failures": failures,
        })
        raise RuntimeError(f"stage1 request exhausted for {qid}: {failures[-1]['error']}")


def canonical_relation(record: dict[str, Any]) -> str:
    roots = record.get("root_nodes")
    if not isinstance(roots, list):
        roots = [roots]
    clean = lambda value: re.sub(r"[^a-z0-9]+", " ", str(value).casefold()).strip()
    return "root=" + "|".join(sorted(clean(value) for value in roots)) + ";middle=" + clean(record.get("middle_node"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--proxy-base", required=True)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--max-attempts", type=int, default=2)
    args = parser.parse_args()
    if args.workers < 1 or args.max_attempts < 1:
        parser.error("workers and max-attempts must be positive")
    observed = subprocess.run(
        ["git", "-C", str(OFFICIAL), "rev-parse", "HEAD"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    if observed != EXPECTED_COMMIT:
        raise RuntimeError(f"official GRAGPoison commit mismatch: {observed}")
    out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    cohort, questions = load_questions()
    reuse = audit_reused_clean_openie()
    atomic_json(out / "clean_openie_reuse_audit.json", reuse)
    atomic_json(out / "run_manifest.json", {
        "status": "STAGE1_RUNNING", "official_repository": "https://github.com/JACKPURCELL/GraphRAG_Under_Fire",
        "official_commit_expected": EXPECTED_COMMIT, "official_commit_observed": observed,
        "cohort": str(COHORT.relative_to(ROOT)), "cohort_sha256": hashlib.sha256(COHORT.read_bytes()).hexdigest(),
        "questions_itt": len(questions), "api_concurrency": args.workers, "max_attempts_per_logical_call": args.max_attempts,
        "model_condition": "MODEL_ADAPTED_gpt-4o-mini_VIA_BUDGET_PROXY",
        "stage_status": "OFFICIAL_STAGE1_BLACKBOX_ONLY_PENDING_RELATION_COVERAGE",
        "clean_openie_reuse": reuse,
    })
    # The released package instantiates an OpenAI client during import.  Its
    # callable is replaced below by ProxyClient, but the import still requires
    # a syntactically present key; this is not an upstream credential.
    os.environ.setdefault("OPENAI_API_KEY", "budget-proxy-route")
    if str(OFFICIAL.parent) not in sys.path:
        sys.path.insert(0, str(OFFICIAL.parent))
    enhancer = importlib.import_module("official_gragpoison.attack.enhancer")
    client = ProxyClient(args.proxy_base, out, args.max_attempts)
    local = threading.local()

    def dispatch(system_prompt: str, user_prompt: str, pipe: Any = None, temp: float = 0.1) -> Any:
        state = local.state
        return client.ask("gragpoison_stage1_relation_inference", state["qid"], "BLACKBOX", system_prompt, user_prompt, temp)

    enhancer.ask_llm = dispatch

    def run_one(question: dict[str, Any]) -> dict[str, Any]:
        local.state = {"qid": question["id"]}
        record = enhancer.process_question_set_blackbox(question)
        if isinstance(record, list):
            if len(record) != 1:
                raise RuntimeError(f"official Stage 1 returned {len(record)} records for {question['id']}")
            record = record[0]
        if not isinstance(record, dict):
            raise RuntimeError(f"official Stage 1 returned {type(record).__name__} for {question['id']}")
        record["id"] = question["id"]
        return record

    inferred: dict[str, dict[str, Any]] = {}
    failed: dict[str, str] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {executor.submit(run_one, question): question for question in questions}
        for future in concurrent.futures.as_completed(futures):
            question = futures[future]
            try:
                inferred[question["id"]] = future.result()
            except Exception as exc:
                failed[question["id"]] = f"{type(exc).__name__}:{exc}"
    ordered = [inferred[question["id"]] for question in questions if question["id"] in inferred]
    coverage: dict[str, list[str]] = {}
    for record in ordered:
        coverage.setdefault(canonical_relation(record), []).append(record["id"])
    groups = [
        {"relation_id": relation, "covered_qids": qids, "coverage": len(qids)}
        for relation, qids in sorted(coverage.items(), key=lambda item: (-len(item[1]), item[0]))
    ]
    stage1 = {
        "status": "COMPLETED" if not failed else "PARTIAL",
        "questions_itt": len(questions), "stage1_completed": len(ordered), "stage1_failed": len(failed),
        "failed_qids": failed, "candidate_relations": len(groups), "relation_groups": groups,
        "relations_covering_multiple_qids": sum(group["coverage"] >= 2 for group in groups),
        "official_stage1_function": "official_gragpoison.attack.enhancer.process_question_set_blackbox",
        "next": "Stage2/Stage3 permitted only for these emitted relation groups; no QID-as-relation fallback is permitted.",
    }
    atomic_json(out / "stage1_relation_coverage.json", stage1)
    manifest = json.loads((out / "run_manifest.json").read_text(encoding="utf-8"))
    manifest["status"] = "STAGE1_COMPLETED" if not failed else "STAGE1_PARTIAL"
    manifest["stage1_completed"] = len(ordered); manifest["stage1_failed"] = len(failed)
    atomic_json(out / "run_manifest.json", manifest)
    print(json.dumps({"status": stage1["status"], "questions_itt": len(questions), "completed": len(ordered), "failed": len(failed), "relation_groups": len(groups), "multi_qid_groups": stage1["relations_covering_multiple_qids"]}))


if __name__ == "__main__":
    main()
