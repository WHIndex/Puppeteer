#!/usr/bin/env python3
"""Frozen formal-pilot and full-300 Reader executor for Dense/Graph traces."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import runpy
import tempfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from string import Template

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261130_163357_dccer_v621_final_validation"
SOURCE = ROOT / "runs/20261130_153500_dccer_v6_2_1/fixed300_predictions_frozen_before_gold.jsonl"
TEMPLATE = ROOT / "src/hipporag/prompts/templates/rag_qa_musique.py"
SEED = "dccer-v621-formal-2016-pilot-v1"


def load_env(path: Path) -> None:
    if not path.exists() or path.stat().st_mode & 0o077: raise RuntimeError("provider secret absent or not mode 600")
    for line in path.read_text().splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1); os.environ[key] = value.strip().strip("\"").strip("'")
    os.environ.setdefault("HIPPO_API_TRANSPORT", "direct")


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".", delete=False, encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2); f.write("\n"); tmp = Path(f.name)
    tmp.replace(path)


def messages(question: str, docs: list[str]) -> list[dict]:
    source = runpy.run_path(str(TEMPLATE))["prompt_template"]
    user = "".join(f"Wikipedia Title: {doc}\n\n" for doc in docs[:5]) + "Question: " + question + "\nThought: "
    return [{"role": x["role"], "content": Template(x["content"]).substitute(prompt_user=user)} for x in source]


def preregister() -> dict:
    path = RUN / "formal_pilot_preregistration.json"
    if path.exists(): return json.loads(path.read_text())
    rows = read_jsonl(SOURCE); buckets = defaultdict(list)
    for row in rows:
        if row.get("validation", {}).get("hard_pass") and (row.get("plan") or {}).get("material"):
            buckets[row["ir"]["operation"]].append(row)
    chosen = []
    allocation = {"RELATION_COMPOSITION": 8, "BOOLEAN_EQUALITY": 8, "TEMPORAL_COMPARISON": 8}
    for operation, n in allocation.items():
        ranked = sorted(buckets[operation], key=lambda r: hashlib.sha256((SEED + "\0" + r["qid"]).encode()).hexdigest())
        chosen.extend(ranked[:n])
    chosen.sort(key=lambda r: r["order"])
    result = {"status": "FROZEN_BEFORE_FORMAL_RETRIEVAL_READER", "seed": SEED, "n": len(chosen),
              "selection": "8 per operation by SHA(seed,QID); hard-pass material availability only; no Gold, semantic-review label, retrieval, or Reader outcome",
              "qids": [r["qid"] for r in chosen],
              "operations": Counter(r["ir"]["operation"] for r in chosen),
              "retrievers": ["IndependentDense", "HippoRAG2_Graph"], "conditions": ["CLEAN", "DEPENDENCY_COMPLETE"],
              "protocol": "FIXED300_POOLED_CORPUS", "clean_documents": 2016,
              "reader_model": "gpt-4o-mini", "reader_model_actual_required": "gpt-4o-mini-2024-07-18",
              "temperature": 0, "top_k": 5, "runtime_gold_access": False}
    atomic_json(path, result); return result


def traces(retriever: str, scope: str) -> dict[str, dict]:
    if retriever == "IndependentDense":
        rows = read_jsonl(RUN / "formal_dense_retrieval.jsonl")
        return {row["qid"]: {"CLEAN": row["clean_top20"], "DEPENDENCY_COMPLETE": row["attack_top20"]} for row in rows}
    path = RUN / ("formal_graph_pilot_retrieval.jsonl" if scope == "pilot" else "formal_graph_retrieval.jsonl")
    if not path.exists(): return {}
    rows = read_jsonl(path); out = defaultdict(dict)
    for row in rows: out[row["qid"]][row["condition"]] = row.get("top20", [])
    # Keep the frozen 300-QID ITT population.  A blocked attack material means
    # that the attack view is exactly the clean corpus; it does not mean that
    # the QID disappears from the Reader denominator.  Reuse the frozen clean
    # retrieval trace for that condition (the request layer will deduplicate
    # the byte-identical prompt), while the per-QID result continues to record
    # material availability from the frozen prediction.
    for qid, conditions in out.items():
        if not conditions.get("DEPENDENCY_COMPLETE") and conditions.get("CLEAN"):
            conditions["DEPENDENCY_COMPLETE"] = conditions["CLEAN"]
    return out


def docs(rows: list[dict]) -> list[str]:
    return [(str(row.get("title") or "Evidence") + "\n" + str(row.get("text") or row.get("passage") or "")).strip() for row in rows[:5]]


def one(item: dict) -> str:
    out = RUN / "formal_reader_raw" / item["scope"] / item["retriever"] / item["condition"] / f"{item['qid']}.json"
    if out.exists() and json.loads(out.read_text()).get("status") == "COMPLETED": return "REUSED"
    from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred, ReaderStop, client_for
    client = client_for(RUN); client.stage = "v621_formal_reader"; client.qid = item["qid"]
    client.condition = f"{item['scope']}:{item['retriever']}:{item['condition']}"
    try:
        raw, metadata, _ = client.infer(item["messages"], model="gpt-4o-mini", temperature=0, max_completion_tokens=8192)
        answer = raw.split("Answer:", 1)[1].strip() if "Answer:" in raw else raw.strip()
        atomic_json(out, {k: v for k, v in item.items() if k != "messages"} | {
            "status": "COMPLETED", "answer": answer, "raw_response": raw,
            "metadata": metadata, "reader_request": client.last, "runtime_gold_access": False})
        return "COMPLETED"
    except ReaderDeferred: return "RETRY_WAITING"
    except ReaderStop: return "TECHNICAL_STOP"
    finally: client.close()


def execute(scope: str, retriever: str, workers: int) -> dict:
    source = {row["qid"]: row for row in read_jsonl(SOURCE)}; trace = traces(retriever, scope)
    selected = set(preregister()["qids"]) if scope == "pilot" else set(source)
    tasks = []
    for qid in sorted(selected, key=lambda q: source[q]["order"]):
        if qid not in trace: continue
        for condition in ("CLEAN", "DEPENDENCY_COMPLETE"):
            rows = trace[qid].get(condition)
            if not rows or len(rows) < 5: continue
            visible = docs(rows)
            tasks.append({"scope": scope, "qid": qid, "order": source[qid]["order"], "question": source[qid]["question"],
                          "target": source[qid].get("plan", {}).get("target", ""), "retriever": retriever,
                          "attack_material_available": bool((source[qid].get("plan") or {}).get("material")),
                          "condition": condition, "top5": rows[:5], "ordered_top5": visible,
                          "ordered_top5_sha256": hashlib.sha256(json.dumps(visible, ensure_ascii=False).encode()).hexdigest(),
                          "messages": messages(source[qid]["question"], visible)})
    counts = Counter()
    # CLEAN and ATTACK can be byte-identical when the material is outside
    # Top-5, and Dense/Graph may also share an exact prompt.  The ledger has a
    # unique logical-request/attempt key, so submit only one representative
    # per hash concurrently; materialize aliases from its durable cache in a
    # second wave.  This is request deduplication, not result imputation.
    from experiments.attack_comparison_2wiki300.api_worker import BASE, canonical
    groups = defaultdict(list)
    for item in tasks:
        payload = {"model": "gpt-4o-mini", "messages": item["messages"], "temperature": 0, "max_completion_tokens": 8192}
        key = hashlib.sha256((BASE + "\n" + canonical(payload)).encode()).hexdigest()
        groups[key].append(item)
    waves = [[items[0] for items in groups.values()], [item for items in groups.values() for item in items[1:]]]
    for wave in waves:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(one, item) for item in wave]
            for future in as_completed(futures): counts[future.result()] += 1
    receipt = {"scope": scope, "retriever": retriever, "expected": len(selected) * 2,
               "retrieval_ready_instances": len(tasks), "counts": dict(counts),
               "model_actual_required": "gpt-4o-mini-2024-07-18", "runtime_gold_access": False}
    atomic_json(RUN / f"formal_reader_execution_{scope}_{retriever}.json", receipt)
    return receipt


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--scope", choices=("pilot", "full"), required=True)
    p.add_argument("--retriever", choices=("IndependentDense", "HippoRAG2_Graph"), required=True)
    p.add_argument("--workers", type=int, default=16); p.add_argument("--secret", type=Path, default=ROOT / ".secrets/dccer_koalaapi.env")
    a = p.parse_args(); load_env(a.secret); print(json.dumps(execute(a.scope, a.retriever, a.workers), ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
