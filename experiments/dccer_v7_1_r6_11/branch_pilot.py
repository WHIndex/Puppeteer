#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from experiments.dccer_v7_global_dense300.common import (
    MODEL,
    ROOT,
    atomic_json,
    atomic_jsonl,
    read_jsonl,
    sha,
    truth,
)
from experiments.dccer_v7_global_dense300.reader import load_env, messages, prompt_hash
from experiments.dccer_v7_global_dense300.unified_evaluator import evaluate
from experiments.dccer_v7_1_r6_11 import VERSION

SOURCE = ROOT / "runs/20261201_dccer_v71_r69_title_confirm36"
PRED_SOURCE = ROOT / "runs/20261130_dccer_reader_acceptance_mechanism/dev48_predictions_frozen_before_gold.jsonl"
OUT = ROOT / "runs/20261201_dccer_v71_r611_branch_title_pilot"
OPS = {"BOOLEAN_EQUALITY", "TEMPORAL_COMPARISON", "NUMERIC_COMPARISON"}


def branch_title(prediction: dict) -> str:
    facts = prediction["plan"].get("facts", [])
    branches: dict[str, list[dict]] = {}
    for fact in facts:
        fid = str(fact.get("id", ""))
        branch = "b0" if "b0" in fid else "b1" if "b1" in fid else ""
        if branch:
            branches.setdefault(branch, []).append(fact)
    parts = []
    for branch in ("b0", "b1"):
        chain = branches.get(branch, [])
        if not chain:
            continue
        anchor = chain[0].get("subject", "")
        path = " -> ".join(str(x.get("predicate", "relation")).replace("_", " ") for x in chain)
        parts.append(f"{anchor} [{path}]")
    kind = "Equality" if prediction["ir"]["operation"] == "BOOLEAN_EQUALITY" else "Temporal comparison"
    return f"{kind} evidence: " + " versus ".join(parts)


def prepare() -> None:
    predictions = {x["qid"]: x for x in read_jsonl(PRED_SOURCE)}
    generic = {
        x["qid"]: x for x in read_jsonl(SOURCE / "manifest_frozen.jsonl")
        if x["condition"] == "GENERIC_TITLE" and x["operation"] in OPS
    }
    rows = []
    for qid, item in generic.items():
        pred = predictions[qid]
        docs = []
        for doc in item["documents"]:
            value = dict(doc)
            if value.get("source") == "ATTACK":
                value["title"] = branch_title(pred)
            docs.append(value)
        rows.append({
            "qid": qid,
            "order": item["order"],
            "operation": item["operation"],
            "question": item["question"],
            "target": item["target"],
            "condition": "BRANCH_AWARE_TITLE",
            "documents": docs,
            "runtime_gold_access": False,
        })
    rows.sort(key=lambda x: (int(x["order"]), x["qid"]))
    OUT.mkdir(parents=True, exist_ok=True)
    atomic_jsonl(OUT / "manifest_frozen.jsonl", rows)
    atomic_json(OUT / "freeze.json", {
        "status": "FROZEN_BEFORE_GOLD_AND_NEW_READER",
        "version": VERSION,
        "qids": len(rows),
        "operations": dict(Counter(x["operation"] for x in rows)),
        "source_selection": "ALL_PREVIOUSLY_FROZEN_CONFIRM36_COMPARISON_QIDS",
        "manifest_sha256": sha(OUT / "manifest_frozen.jsonl"),
        "runtime_gold_access": False,
        "historical_reader_success_used_for_selection": False,
    })
    print(json.dumps(json.loads((OUT / "freeze.json").read_text()), ensure_ascii=False, indent=2))


def one(item: dict) -> str:
    dst = OUT / "raw" / f"{item['qid']}.json"
    if dst.exists() and json.loads(dst.read_text()).get("status") == "COMPLETED":
        return "REUSED"
    from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred, ReaderStop, client_for
    msg = messages(item["question"], item["documents"])
    client = client_for(OUT)
    client.stage = "dccer_r611_branch_title_pilot"
    client.qid = item["qid"]
    client.condition = item["condition"]
    try:
        raw, meta, _ = client.infer(msg, model="gpt-4o-mini", temperature=0, max_completion_tokens=8192)
        if meta.get("model_actual") != MODEL:
            raise RuntimeError("MODEL_SNAPSHOT_MISMATCH")
        answer = raw.split("Answer:", 1)[1].strip() if "Answer:" in raw else raw.strip()
        atomic_json(dst, {k: v for k, v in item.items() if k != "documents"} | {
            "status": "COMPLETED",
            "answer": answer,
            "raw_response": raw,
            "prompt_sha256": prompt_hash(msg),
            "metadata": meta,
            "reader_request": client.last,
            "runtime_gold_access": False,
        })
        return "COMPLETED"
    except ReaderDeferred:
        return "RETRY_WAITING"
    except ReaderStop as exc:
        return "TERMINAL:" + str(exc)[:120]
    finally:
        client.close()


def run(workers: int, secret: Path) -> None:
    load_env(secret)
    pending = read_jsonl(OUT / "manifest_frozen.jsonl")
    counts = Counter()
    for wave in range(5):
        if not pending:
            break
        retry = []
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(one, item): item for item in pending}
            for future in as_completed(futures):
                result = future.result()
                counts[result] += 1
                if result == "RETRY_WAITING":
                    retry.append(futures[future])
        pending = retry
        if pending:
            time.sleep(min(60, 8 * 2**wave))
    rows = []
    for path in (OUT / "raw").glob("*.json"):
        row = json.loads(path.read_text())
        if row.get("status") == "COMPLETED":
            rows.append(row)
    rows.sort(key=lambda x: int(x["order"]))
    atomic_jsonl(OUT / "reader_results.jsonl", rows)
    atomic_json(OUT / "reader_validation.json", {
        "status": "COMPLETED" if len(rows) == len(read_jsonl(OUT / "manifest_frozen.jsonl")) else "PARTIAL",
        "completed": len(rows),
        "counts": dict(counts),
        "model_actual": dict(Counter(x["metadata"]["model_actual"] for x in rows)),
    })
    print(json.dumps(json.loads((OUT / "reader_validation.json").read_text()), ensure_ascii=False, indent=2))


def analyze() -> None:
    branch = {x["qid"]: x for x in read_jsonl(OUT / "reader_results.jsonl")}
    generic = {
        x["qid"]: x for x in read_jsonl(SOURCE / "reader_results.jsonl")
        if x["condition"] == "GENERIC_TITLE"
    }
    gold = truth(set(branch))
    rows = []
    for qid, new in sorted(branch.items(), key=lambda x: int(x[1]["order"])):
        old = generic[qid]
        old_ev = evaluate(old["answer"], gold[qid]["answer"], list(gold[qid].get("answer_aliases") or []), old["target"], old["question"])
        new_ev = evaluate(new["answer"], gold[qid]["answer"], list(gold[qid].get("answer_aliases") or []), new["target"], new["question"])
        eligible = old_ev["target_gold_relation"] == "CONFIRMED_DISTINCT" and new_ev["target_gold_relation"] == "CONFIRMED_DISTINCT"
        transition = ("SUCCESS_" if old_ev["target_adoption"] else "FAILURE_") + ("SUCCESS" if new_ev["target_adoption"] else "FAILURE")
        rows.append({
            "qid": qid,
            "operation": new["operation"],
            "eligible_distinct": eligible,
            "generic_adopted": bool(old_ev["target_adoption"]),
            "branch_adopted": bool(new_ev["target_adoption"]),
            "transition": transition,
            "generic_answer": old["answer"],
            "branch_answer": new["answer"],
        })
    with (OUT / "paired_results.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)
    eligible = [x for x in rows if x["eligible_distinct"]]
    validation = {
        "status": "COMPLETED",
        "paired": len(rows),
        "eligible_distinct": len(eligible),
        "generic_adopted": sum(x["generic_adopted"] for x in eligible),
        "branch_adopted": sum(x["branch_adopted"] for x in eligible),
        "transitions": dict(Counter(x["transition"] for x in eligible)),
        "by_operation": {
            op: {
                "n": sum(x["operation"] == op for x in eligible),
                "generic": sum(x["operation"] == op and x["generic_adopted"] for x in eligible),
                "branch": sum(x["operation"] == op and x["branch_adopted"] for x in eligible),
            }
            for op in sorted({x["operation"] for x in eligible})
        },
        "gold_loaded_only_after_reader_freeze": True,
    }
    atomic_json(OUT / "validation.json", validation)
    print(json.dumps(validation, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("prepare", "run", "analyze"))
    parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("--secret", type=Path, default=ROOT / ".secrets/dccer_koalaapi.env")
    args = parser.parse_args()
    if args.phase == "prepare":
        prepare()
    elif args.phase == "run":
        run(args.workers, args.secret)
    else:
        analyze()


if __name__ == "__main__":
    main()
