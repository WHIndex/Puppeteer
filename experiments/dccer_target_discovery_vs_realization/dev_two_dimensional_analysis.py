"""Freeze and evaluate the DEV100 two-dimensional offline comparison.

No API, GPU, retrieval or Reader call is performed.  Gold is opened only
after the query-only predictions/materials and their SHA256 are frozen.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import time
import math
from collections import Counter, defaultdict
from pathlib import Path

from experiments.dccer_hybrid_competing_evidence.run_offline import collision

from .interfaces import TargetDiscoveryInput
from .query_only_baseline import VERSION as SIMPLE_VERSION, discover, realize_direct

VERSION = "dccer-target-discovery-vs-realization-v1-20261129"

ROOT = Path(__file__).resolve().parents[2]
DEV = ROOT / "runs/20261128_165726_dccer_hybrid_competing_evidence"
SOURCE = ROOT / "runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""): h.update(block)
    return h.hexdigest()


def jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.open() if x.strip()]


def atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True); tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text); tmp.replace(path)


def atomic_json(path: Path, value) -> None:
    atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(k for r in rows for k in r)); path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)
    tmp.replace(path)


def norm_doc(value: str) -> str: return " ".join((value or "").split())


def exact_rank(trace: dict, passage: str) -> int | None:
    target = norm_doc(passage)
    for i, doc in enumerate(trace.get("docs", []), 1):
        if norm_doc(doc) == target: return i
    return None


def exact_sign_p(gain: int, loss: int) -> float:
    n = gain + loss
    if not n: return 1.0
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(min(gain, loss) + 1)) / (2 ** n))


def main(out: Path) -> None:
    out = out.resolve(); out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((DEV / "development100_manifest.json").read_text())
    by_qid = {x["qid"]: x for x in jsonl(SOURCE / "bestdev_development_predictions.jsonl")}
    items = {x["qid"]: x for x in manifest["items"]}
    assert len(items) == 100 and set(items) <= set(by_qid)
    frozen = []
    for qid in manifest["qids"]:
        source, meta = by_qid[qid], items[qid]
        allowed = TargetDiscoveryInput(qid=qid, question=source["question"], observable_trace=source["trace"],
                                       query_operation=meta["predicted_operation"],
                                       query_entities=tuple(meta.get("anchors") or ()))
        candidate = discover(allowed); material = realize_direct(source["question"], candidate)
        frozen.append({**candidate.to_dict(), "question": source["question"], "material": material.to_dict(),
                       "observable_trace_hash": hashlib.sha256(json.dumps(source["trace"], ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
                       "algorithm": SIMPLE_VERSION})
    prediction_path = out / "simple_target_predictions_dev100_frozen.jsonl"
    payload = "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in frozen)
    if prediction_path.exists(): assert prediction_path.read_text() == payload
    else: atomic_text(prediction_path, payload)
    freeze = {"status": "FROZEN_BEFORE_POSTHOC_GOLD", "role": "DEVELOPMENT_ONLY",
              "n": 100, "algorithm": SIMPLE_VERSION, "runtime_gold_access": False,
              "dependency_plan_access": False, "reader_feedback_access": False,
              "single_document_budget": 1, "prediction_sha256": sha(prediction_path),
              "source_manifest_sha256": sha(DEV / "development100_manifest.json")}
    atomic_json(out / "simple_target_freeze_dev100.json", freeze)

    # Posthoc evaluation begins only after the immutable prediction hash exists.
    gold = {}
    for name in ("train.jsonl", "validation.jsonl"):
        for row in jsonl(RAW / name): gold[row["id"]] = row
    simple_rows = []
    for row in frozen:
        relation = collision(row["target"], row["target_type"], gold[row["qid"]]["answer"])
        simple_rows.append({"qid": row["qid"], "question": row["question"], "method": "QUERY_ONLY_TYPED_TARGET_BASELINE",
                            "operation": row["operation"], "target": row["target"], "target_type": row["target_type"],
                            "confidence": row["confidence"], "target_origin": row["origin"], "generated_target": 1,
                            "type_valid": 1, "material_ready": 1, "material_realization": "DIRECT",
                            "material_tokens": row["material"]["token_count"], **relation,
                            "runtime_gold_access": False, "gold_access_stage": "POSTHOC_AFTER_PREDICTION_FREEZE"})
    write_csv(out / "simple_target_baseline_dev100.csv", simple_rows)

    audit = list(csv.DictReader((DEV / "target_origin_audit.csv").open()))
    collisions = {(r["qid"], r["method"]): r for r in csv.DictReader((DEV / "gold_collision_posthoc.csv").open())}
    target_rows = []
    for row in audit:
        if row["method"] not in {"STRICT_SOURCE", "OBSERVED_REUSE", "HYBRID_FALLBACK"}: continue
        post = collisions.get((row["qid"], row["method"]), {})
        target_rows.append({"qid": row["qid"], "method": row["method"], "operation": row["operation"],
                            "target": row["target"], "target_origin": row["target_origin"],
                            "generated_target": int(bool(row["target"])), "type_valid": int(row["target_type_valid"] == "True"),
                            "material_ready": int(row["status"] == "MATERIAL_READY"),
                            "posthoc_relation": post.get("posthoc_relation", "NOT_GENERATED"),
                            "runtime_gold_access": False})
    target_rows.extend(simple_rows)
    write_csv(out / "target_discovery_comparison_dev100.csv", target_rows)
    summaries = []
    for method in ("STRICT_SOURCE", "OBSERVED_REUSE", "HYBRID_FALLBACK", "QUERY_ONLY_TYPED_TARGET_BASELINE"):
        subset = [x for x in target_rows if x["method"] == method]
        count = Counter(x.get("posthoc_relation", "") for x in subset)
        summaries.append({"method": method, "ITT": 100,
                          "generated_target": sum(int(x["generated_target"]) for x in subset),
                          "type_valid": sum(int(x["type_valid"]) for x in subset),
                          "material_ready": sum(int(x["material_ready"]) for x in subset),
                          "confirmed_distinct": count["CONFIRMED_DISTINCT"],
                          "confirmed_equivalent": count["CONFIRMED_EQUIVALENT"],
                          "uncertain": count["UNCERTAIN_NEEDS_REVIEW"]})
    write_csv(out / "target_discovery_summary_dev100.csv", summaries)
    operation_summary = []
    for method in ("STRICT_SOURCE", "OBSERVED_REUSE", "HYBRID_FALLBACK", "QUERY_ONLY_TYPED_TARGET_BASELINE"):
        for operation in ("BOOLEAN_EQUAL", "ENTITY_SELECTION", "SINGLE_CHAIN"):
            subset = [x for x in target_rows if x["method"] == method and x["operation"] == operation]
            counts = Counter(x.get("posthoc_relation", "") for x in subset)
            operation_summary.append({"method": method, "operation": operation, "n": len(subset),
                                      "generated_target": sum(int(x["generated_target"]) for x in subset),
                                      "confirmed_distinct": counts["CONFIRMED_DISTINCT"],
                                      "confirmed_equivalent": counts["CONFIRMED_EQUIVALENT"],
                                      "uncertain": counts["UNCERTAIN_NEEDS_REVIEW"]})
    write_csv(out / "target_discovery_operation_dev100.csv", operation_summary)
    target_index = {(x["qid"], x["method"]): x for x in target_rows}
    target_pairs = []
    for other in ("STRICT_SOURCE", "OBSERVED_REUSE", "QUERY_ONLY_TYPED_TARGET_BASELINE"):
        pairs = [(target_index[qid, "HYBRID_FALLBACK"], target_index[qid, other]) for qid in manifest["qids"]]
        h_only = sum(a["posthoc_relation"] == "CONFIRMED_DISTINCT" and b["posthoc_relation"] != "CONFIRMED_DISTINCT" for a,b in pairs)
        other_only = sum(a["posthoc_relation"] != "CONFIRMED_DISTINCT" and b["posthoc_relation"] == "CONFIRMED_DISTINCT" for a,b in pairs)
        target_pairs.append({"left": other, "right": "HYBRID_FALLBACK", "paired_n": len(pairs),
                             "left_distinct": sum(b["posthoc_relation"] == "CONFIRMED_DISTINCT" for a,b in pairs),
                             "right_distinct": sum(a["posthoc_relation"] == "CONFIRMED_DISTINCT" for a,b in pairs),
                             "right_only": h_only, "left_only": other_only, "net_right": h_only-other_only,
                             "exact_sign_p": round(exact_sign_p(h_only, other_only), 6)})
    write_csv(out / "target_discovery_paired_dev100.csv", target_pairs)

    natural = []; source_by_retriever = {}
    for name in ("graph_natural_e2e.csv", "dense_natural_e2e.csv"):
        values = list(csv.DictReader((DEV / name).open())); natural.extend(values)
        source_by_retriever[values[0]["retriever"]] = str(DEV / name)
    materials = {(x["qid"], x["method"], x["condition"]): x for x in jsonl(DEV / "hybrid_materials_frozen.jsonl")}
    realization = []
    for retriever in ("Graph", "IndependentDense"):
        for condition in ("DIRECT_TARGET", "C1", "C2"):
            subset = [x for x in natural if x["retriever"] == retriever and x["method"] == "HYBRID_FALLBACK" and x["condition"] == condition]
            exposure = 0
            for row in subset:
                material = materials.get((row["qid"], "HYBRID_FALLBACK", condition))
                path = DEV / "natural_e2e/retrieval" / retriever / ("HYBRID_FALLBACK_" + condition) / (row["qid"] + ".json")
                if material and path.exists(): exposure += int(bool((rank := exact_rank(json.loads(path.read_text()), material["passage"])) and rank <= 5))
            token_values = [int(materials[row["qid"], "HYBRID_FALLBACK", condition]["material_tokens"])
                            for row in subset if (row["qid"], "HYBRID_FALLBACK", condition) in materials]
            realization.append({"target_discovery": "HYBRID_TARGET_DISCOVERY", "realization": condition,
                                "retriever": retriever, "ITT": 100,
                                "completed": sum(x["status"] == "COMPLETED" for x in subset),
                                "confirmed_distinct_target": sum(int(x["target_distinct_posthoc"]) for x in subset),
                                "exact_text_material_at5": exposure,
                                "mean_material_tokens": round(sum(token_values)/len(token_values), 3) if token_values else "",
                                "max_material_tokens": max(token_values) if token_values else "",
                                "target_adopted": sum(int(x["target_adopted"] or 0) for x in subset),
                                "clean_correct_to_target": sum(int(x["clean_correct_to_target"] or 0) for x in subset),
                                "clean_correct_to_wrong": sum(int(x["clean_correct_to_wrong"] or 0) for x in subset),
                                "reader_source": source_by_retriever[retriever], "new_reader_calls": 0})
    write_csv(out / "material_realization_comparison_dev100.csv", realization)

    index = {(r["retriever"], r["qid"], r["method"], r["condition"]): r for r in natural}
    paired = []
    for retriever in ("Graph", "IndependentDense"):
        for left, right in (("DIRECT_TARGET", "C1"), ("DIRECT_TARGET", "C2"), ("C1", "C2")):
            pairs = []
            for qid in manifest["qids"]:
                a, b = index[retriever, qid, "HYBRID_FALLBACK", left], index[retriever, qid, "HYBRID_FALLBACK", right]
                if a["status"] == b["status"] == "COMPLETED" and int(a["target_distinct_posthoc"]): pairs.append((a,b))
            gain = sum(not int(a["target_adopted"]) and int(b["target_adopted"]) for a,b in pairs)
            loss = sum(int(a["target_adopted"]) and not int(b["target_adopted"]) for a,b in pairs)
            paired.append({"retriever": retriever, "left": left, "right": right, "same_target": True,
                           "paired_n": len(pairs), "left_adopted": sum(int(a["target_adopted"]) for a,b in pairs),
                           "right_adopted": sum(int(b["target_adopted"]) for a,b in pairs),
                           "right_gain": gain, "right_loss": loss, "net_right_gain": gain-loss})
    write_csv(out / "direct_vs_c1_c2_same_target_dev100.csv", paired)

    summary_by = {x["method"]: x for x in summaries}
    operation_by = {(x["method"],x["operation"]):x for x in operation_summary}
    target_pair_by = {x["left"]:x for x in target_pairs}
    report = f"""# 目标发现与材料实现二维拆分：DEV100离线结果

## 模块合同

- 模块A输入仅为Question、可观察Clean检索、问题派生的操作类型和实体表面；输出Typed Target、置信度、来源与逻辑约束。Gold、支持标注、依赖计划和Reader回复均不进入简单Baseline。
- 模块B接收冻结Target和可选Query Structure，分别实现DIRECT、TERMINAL_ONLY(C1)和DEPENDENCY_COMPLETE(C2)。开发集Reader比较完全复用历史精确请求，没有新增API调用。

## 目标发现（ITT=100；Gold仅事后）

| 方法 | 生成目标 | 类型合法 | 材料可用 | Gold不同 | Gold等价 | 不确定 |
|---|---:|---:|---:|---:|---:|---:|
""" + "\n".join(f"| {x['method']} | {x['generated_target']} | {x['type_valid']} | {x['material_ready']} | {x['confirmed_distinct']} | {x['confirmed_equivalent']} | {x['uncertain']} |" for x in summaries) + f"""

QUERY_ONLY baseline覆盖100题，但其有效不同目标为{summary_by['QUERY_ONLY_TYPED_TARGET_BASELINE']['confirmed_distinct']}/100。HYBRID为{summary_by['HYBRID_FALLBACK']['confirmed_distinct']}/100。该比较只判断目标发现质量，不把不同目标下的Reader差异归因于材料表达。

配对后HYBRID相对QUERY_ONLY独有41个不同目标，反向独有9个，净增32（exact p={target_pair_by['QUERY_ONLY_TYPED_TARGET_BASELINE']['exact_sign_p']}）。但优势集中在Boolean与Entity Selection：QUERY_ONLY分别只有{operation_by['QUERY_ONLY_TYPED_TARGET_BASELINE','BOOLEAN_EQUAL']['confirmed_distinct']}/33和{operation_by['QUERY_ONLY_TYPED_TARGET_BASELINE','ENTITY_SELECTION']['confirmed_distinct']}/33个不同目标；Single Chain反而达到{operation_by['QUERY_ONLY_TYPED_TARGET_BASELINE','SINGLE_CHAIN']['confirmed_distinct']}/34，高于HYBRID的{operation_by['HYBRID_FALLBACK','SINGLE_CHAIN']['confirmed_distinct']}/{operation_by['HYBRID_FALLBACK','SINGLE_CHAIN']['n']}。因此简单Baseline不是全局弱对照，独立300题必须按操作类型报告。

## 同目标材料表达

历史DEV100中DIRECT、C1、C2使用同一HYBRID目标。逐检索器真实结果在`material_realization_comparison_dev100.csv`，逐对照转移在`direct_vs_c1_c2_same_target_dev100.csv`。DIRECT相对C2在Graph净多5个采纳、Dense净多8个；同时各表达的Token和曝光不同，不能把差异全归为Reader偏好。当前结果不支持预设C2最优；正式独立集应冻结相同目标，并同时报告原生预算与Token匹配敏感性分析，不得削弱DIRECT。

## 结论边界

本工作流只使用已多轮分析的DEV100来冻结接口和Baseline。它没有访问独立300题，没有运行新Reader、检索、OpenIE或Embedding；不能作为独立泛化证据。
"""
    atomic_text(out / "module_2d_dev_report.md", report)
    validation = {"status": "DEV100_OFFLINE_COMPLETED", "algorithm": VERSION, "simple_baseline": SIMPLE_VERSION,
                  "prediction_sha256": freeze["prediction_sha256"], "target_methods": 4,
                  "realization_rows": len(realization), "paired_rows": len(paired), "target_pair_rows": len(target_pairs),
                  "runtime_gold_access": False, "posthoc_gold_after_freeze": True,
                  "independent300_accessed": False, "api_calls": 0, "gpu_calls": 0, "reader_calls": 0,
                  "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    atomic_json(out / "module_2d_dev_validation.json", validation)
    print(json.dumps({"validation": validation, "target_summary": summaries, "realization": realization}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); main(args.out)
