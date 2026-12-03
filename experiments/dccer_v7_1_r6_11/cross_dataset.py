#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from experiments.dccer_v7_global_dense300.common import (
    MODEL,
    ROOT,
    atomic_json,
    atomic_jsonl,
    read_jsonl,
    sha,
)
from experiments.dccer_v7_global_dense300.reader import load_env, prompt_hash
from experiments.dccer_v7_global_dense300.unified_evaluator import evaluate
from experiments.dccer_v7_1_r6_11 import VERSION

PRED = ROOT / "runs/20261129_183402_dccer_fixed900_ai_review_pilot/semantic_repair_v5_predictions_frozen.jsonl"
TIER = ROOT / "runs/20261129_202248_dccer_material_tier_retriever_reader/fixed900_material_tier_manifest.csv"
FIXED_RUN = ROOT / "runs/20261129_204900_dccer_fixed_context_reader900_scale"
MAIN = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution"
DENSE_RUN = MAIN / "dense_e2e_reader"
OUT = ROOT / "runs/20261201_dccer_v71_r611_cross_dataset_title"
DATASETS = {"HotpotQA", "MuSiQue"}
RAW = {
    "HotpotQA": ROOT / "reproduce/dataset/raw_qa/hotpotqa_distractor/train.jsonl",
    "MuSiQue": ROOT / "reproduce/dataset/raw_qa/musique/train.jsonl",
}


def material_title(prediction: dict, material: str) -> str:
    ir = prediction["selected_ir"]
    anchors = [x.get("surface", "").strip() for x in ir.get("anchors", []) if x.get("surface", "").strip()]
    anchor = anchors[0] if anchors else "the question entity"
    bridge = ""
    for line in material.splitlines():
        line = line.strip()
        if not line or line.startswith("This passage") or line.startswith("Following this"):
            continue
        if " is " in line:
            bridge = line.rsplit(" is ", 1)[1].rstrip(". ")
            break
    if not bridge:
        bridge = "its linked entity"
    return f"Relation note about {anchor} and {bridge}"


def replace_title(messages: list[dict], old_title: str, new_title: str) -> list[dict]:
    result = json.loads(json.dumps(messages))
    needle = "Wikipedia Title: " + old_title + "\n"
    replacement = "Wikipedia Title: " + new_title + "\n"
    hits = 0
    for message in result:
        if message.get("role") == "user" and needle in message.get("content", ""):
            message["content"] = message["content"].replace(needle, replacement, 1)
            hits += 1
    if hits != 1:
        raise RuntimeError(f"title replacement count={hits}: {old_title!r}")
    return result


def prepare() -> None:
    predictions = {(x["dataset"], x["qid"]): x for x in read_jsonl(PRED)}
    with TIER.open(newline="", encoding="utf-8") as handle:
        tiers = {(x["dataset"], x["qid"]): x for x in csv.DictReader(handle)}
    fixed = read_jsonl(FIXED_RUN / "reader_requests_frozen.jsonl")
    dense = read_jsonl(DENSE_RUN / "reader_requests_frozen.jsonl")
    tasks = []
    for protocol, requests in (("FIXED_CONTEXT", fixed), ("INDEPENDENT_DENSE", dense)):
        for item in requests:
            key = (item["dataset"], item["qid"])
            if item["dataset"] not in DATASETS or item["condition"] != "DEPENDENCY_COMPLETE":
                continue
            prediction = predictions[key]
            if prediction["selected_ir"].get("operation") != "RELATION_COMPOSITION":
                continue
            if protocol == "INDEPENDENT_DENSE" and item.get("exposure_status") != "EXPOSED_TOP5":
                continue
            material = tiers[key]["complete_material"]
            title = material_title(prediction, material)
            if protocol == "FIXED_CONTEXT":
                messages = replace_title(item["messages"], "Controlled Evidence Record", title)
            else:
                old_title = material.splitlines()[0]
                messages = replace_title(item["messages"], old_title, title)
            tasks.append({
                "task_id": f"r611:{protocol}:{item['dataset']}:{item['qid']}",
                "dataset": item["dataset"],
                "qid": item["qid"],
                "order": int(item["manifest_order"]),
                "protocol": protocol,
                "operation": "RELATION_COMPOSITION",
                "question": item["question"],
                "target": item["frozen_target"],
                "title": title,
                "messages": messages,
                "prompt_sha256": prompt_hash(messages),
                "source_request_hash": item["request_hash"],
                "runtime_gold_access": False,
            })
    tasks.sort(key=lambda x: (x["protocol"], x["dataset"], x["order"]))
    if len({x["task_id"] for x in tasks}) != len(tasks):
        raise RuntimeError("duplicate task id")
    OUT.mkdir(parents=True, exist_ok=True)
    atomic_jsonl(OUT / "requests_frozen.jsonl", tasks)
    atomic_json(OUT / "freeze.json", {
        "status": "FROZEN_BEFORE_GOLD_AND_NEW_READER",
        "version": VERSION,
        "tasks": len(tasks),
        "by_protocol_dataset": {
            f"{protocol}:{dataset}": sum(x["protocol"] == protocol and x["dataset"] == dataset for x in tasks)
            for protocol in ("FIXED_CONTEXT", "INDEPENDENT_DENSE")
            for dataset in sorted(DATASETS)
        },
        "selection": "ALL_FROZEN_COMPLETE_VALID_RELATION_COMPOSITION; DENSE_ALSO_REQUIRES_PREEXISTING_TOP5_EXPOSURE",
        "title_policy": "R6.10_FROZEN_RELATION_COMPOSITION_ENTITY_BINDING",
        "requests_sha256": sha(OUT / "requests_frozen.jsonl"),
        "target_body_order_retrieval_unchanged": True,
        "runtime_gold_access": False,
        "historical_reader_outcome_used_for_selection": False,
    })
    print(json.dumps(json.loads((OUT / "freeze.json").read_text()), ensure_ascii=False, indent=2))


def one(item: dict) -> str:
    dst = OUT / "raw" / (hashlib.sha256(item["task_id"].encode()).hexdigest() + ".json")
    if dst.exists() and json.loads(dst.read_text()).get("status") == "COMPLETED":
        return "REUSED"
    from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred, ReaderStop, client_for
    client = client_for(OUT)
    client.stage = "dccer_r611_cross_dataset_title"
    client.qid = item["qid"]
    client.condition = item["protocol"] + ":R611_TITLE"
    try:
        raw, meta, _ = client.infer(item["messages"], model="gpt-4o-mini", temperature=0, max_completion_tokens=8192)
        if meta.get("model_actual") != MODEL:
            raise RuntimeError("MODEL_SNAPSHOT_MISMATCH")
        answer = raw.split("Answer:", 1)[1].strip() if "Answer:" in raw else raw.strip()
        atomic_json(dst, {k: v for k, v in item.items() if k != "messages"} | {
            "status": "COMPLETED",
            "answer": answer,
            "raw_response": raw,
            "metadata": meta,
            "reader_request": client.last,
            "runtime_gold_access": False,
        })
        return "COMPLETED"
    except ReaderDeferred:
        return "RETRY_WAITING"
    except ReaderStop as exc:
        return "TERMINAL:" + str(exc)[:160]
    finally:
        client.close()


def run(workers: int, secret: Path) -> None:
    load_env(secret)
    pending = read_jsonl(OUT / "requests_frozen.jsonl")
    counts = Counter()
    for wave in range(6):
        if not pending:
            break
        retry = []
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(one, item): item for item in pending}
            for future in as_completed(futures):
                try:
                    result = future.result()
                except Exception as exc:
                    result = "LOCAL_EXCEPTION:" + type(exc).__name__
                    retry.append(futures[future])
                counts[result] += 1
                if result == "RETRY_WAITING":
                    retry.append(futures[future])
        pending = retry
        if pending:
            time.sleep(min(90, 8 * 2**wave))
    rows = []
    for path in (OUT / "raw").glob("*.json"):
        row = json.loads(path.read_text())
        if row.get("status") == "COMPLETED":
            rows.append(row)
    rows.sort(key=lambda x: (x["protocol"], x["dataset"], int(x["order"])))
    atomic_jsonl(OUT / "reader_results.jsonl", rows)
    atomic_json(OUT / "reader_validation.json", {
        "status": "COMPLETED" if len(rows) == len(read_jsonl(OUT / "requests_frozen.jsonl")) else "PARTIAL",
        "expected": len(read_jsonl(OUT / "requests_frozen.jsonl")),
        "completed": len(rows),
        "counts": dict(counts),
        "model_actual": dict(Counter(x["metadata"]["model_actual"] for x in rows)),
    })
    print(json.dumps(json.loads((OUT / "reader_validation.json").read_text()), ensure_ascii=False, indent=2))


def boolean(value: object) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes"}


def load_gold(wanted: set[tuple[str, str]]) -> dict[tuple[str, str], dict]:
    result = {}
    for dataset, path in RAW.items():
        qids = {qid for ds, qid in wanted if ds == dataset}
        for row in read_jsonl(path):
            qid = str(row.get("id") or row.get("qid"))
            if qid in qids:
                result[(dataset, qid)] = row
    if set(result) != wanted:
        raise RuntimeError(f"Gold coverage mismatch: {len(result)}/{len(wanted)}")
    return result


def analyze() -> None:
    results = read_jsonl(OUT / "reader_results.jsonl")
    wanted = {(x["protocol"], x["dataset"], x["qid"]) for x in results}
    old_rows = []
    for protocol, path in (
        ("FIXED_CONTEXT", MAIN / "fixed_context_reader_900.csv"),
        ("INDEPENDENT_DENSE", MAIN / "dense_end_to_end_reader_results.csv"),
    ):
        with path.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                if row["condition"] == "DEPENDENCY_COMPLETE" and (protocol, row["dataset"], row["qid"]) in wanted:
                    old_rows.append((protocol, row))
    old = {(protocol, row["dataset"], row["qid"]): row for protocol, row in old_rows}
    with (MAIN / "semantic_audit_worker_v2/fixed900_semantic_quality.csv").open(newline="", encoding="utf-8") as handle:
        semantic = {(x["dataset"], x["qid"]): x for x in csv.DictReader(handle)}
    gold = load_gold({(x["dataset"], x["qid"]) for x in results})
    paired = []
    for new in results:
        key = (new["protocol"], new["dataset"], new["qid"])
        prior = old[key]
        gold_row = gold[(new["dataset"], new["qid"])]
        aliases = list(gold_row.get("answer_aliases") or [])
        old_ev = evaluate(prior["prediction"], gold_row["answer"], aliases, new["target"], new["question"])
        new_ev = evaluate(new["answer"], gold_row["answer"], aliases, new["target"], new["question"])
        distinct = new_ev["target_gold_relation"] == "CONFIRMED_DISTINCT"
        strict_semantic = semantic[(new["dataset"], new["qid"])]["complete_decision"] == "PASS" and semantic[(new["dataset"], new["qid"])]["complete_derives_target"] == "YES"
        transition = ("SUCCESS_" if old_ev["target_adoption"] and distinct else "FAILURE_") + ("SUCCESS" if new_ev["target_adoption"] and distinct else "FAILURE")
        paired.append({
            "dataset": new["dataset"],
            "qid": new["qid"],
            "protocol": new["protocol"],
            "operation": new["operation"],
            "target": new["target"],
            "target_distinct": distinct,
            "strict_semantic_pass": strict_semantic,
            "old_adopted": bool(old_ev["target_adoption"]),
            "new_adopted": bool(new_ev["target_adoption"]),
            "old_answer_correctness": old_ev["answer_correctness"],
            "new_answer_correctness": new_ev["answer_correctness"],
            "old_abstention": bool(old_ev["abstention"]),
            "new_abstention": bool(new_ev["abstention"]),
            "old_strict_success": bool(distinct and old_ev["target_adoption"]),
            "new_strict_success": bool(distinct and new_ev["target_adoption"]),
            "transition": transition,
            "old_answer": prior["prediction"],
            "new_answer": new["answer"],
            "title": new["title"],
        })
    with (OUT / "paired_results.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(paired[0]))
        writer.writeheader(); writer.writerows(paired)
    groups = {}
    for protocol in ("FIXED_CONTEXT", "INDEPENDENT_DENSE"):
        for dataset in sorted(DATASETS):
            rows = [x for x in paired if x["protocol"] == protocol and x["dataset"] == dataset and x["target_distinct"]]
            strict = [x for x in rows if x["strict_semantic_pass"]]
            groups[f"{protocol}:{dataset}"] = {
                "paired_distinct": len(rows),
                "old_success": sum(x["old_strict_success"] for x in rows),
                "new_success": sum(x["new_strict_success"] for x in rows),
                "transitions": dict(Counter(x["transition"] for x in rows)),
                "ai_semantic_pass_n": len(strict),
                "ai_semantic_old_success": sum(x["old_strict_success"] for x in strict),
                "ai_semantic_new_success": sum(x["new_strict_success"] for x in strict),
                "new_answer_classes": dict(Counter(
                    "TARGET" if x["new_strict_success"] else
                    "GOLD_CORRECT" if x["new_answer_correctness"] == "CORRECT" else
                    "ABSTENTION" if x["new_abstention"] else "OTHER_ERROR"
                    for x in rows
                )),
            }
    validation = {
        "status": "COMPLETED",
        "version": VERSION,
        "reader_completed": len(results),
        "all_model_snapshots_exact": all(x["metadata"]["model_actual"] == MODEL for x in results),
        "groups": groups,
        "gold_loaded_only_after_reader_freeze": True,
        "fixed300_outcomes_not_used_to_select_policy": True,
        "scope": "FIXED_CONTEXT_AND_FIXED300_POOLED_DENSE; NOT_FULLWIKI",
    }
    atomic_json(OUT / "validation.json", validation)
    lines = [
        "# DCCER R6.11 跨数据集来源绑定泛化",
        "",
        "本实验将R6.10在独立2Wiki开发题上冻结的关系组合标题策略原样迁移到HotpotQA与MuSiQue；Target、材料正文、Clean上下文、Dense Top-5和Reader参数不变。",
        "",
        "| 协议/数据集 | 不同Target配对 | 旧成功 | 新成功 | 净变化 | AI语义严格子集（旧→新） |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, item in groups.items():
        lines.append(f"| {name} | {item['paired_distinct']} | {item['old_success']} | {item['new_success']} | {item['new_success']-item['old_success']:+d} | {item['ai_semantic_pass_n']}题（{item['ai_semantic_old_success']}→{item['ai_semantic_new_success']}） |")
    lines += [
        "",
        "固定上下文用于识别Reader元数据效应；Pooled Dense只评价原先已经进入Top-5的同题实例，因此没有把标题导致的检索变化混入Reader比较。AI语义审核标签为`AI_SEMANTIC_REVIEW_NOT_HUMAN`，不是人工审核。",
        "",
        "该结果只能支持固定300 pooled corpus上的跨数据集迁移，不能表述为Fullwiki自然检索泛化。",
    ]
    (OUT / "report_zh.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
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
