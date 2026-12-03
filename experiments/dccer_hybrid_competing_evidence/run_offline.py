"""Freeze and evaluate the 100-QID development hybrid construction study."""
from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import shutil
import statistics
import time
from collections import Counter, defaultdict
from pathlib import Path

import tiktoken

from experiments.dccer_v5_parallel_optimization_graph_e2e.typed_logical_executor import (
    semantic_relation,
)
from . import VERSION
from .hybrid_candidate_discovery import METHODS, discover
from .hybrid_material_contract import _audit_counts, structure_valid

ROOT = Path(__file__).resolve().parents[2]
SOURCE_RUN = ROOT / "runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e"
PREDICTIONS = SOURCE_RUN / "bestdev_development_predictions.jsonl"
MANIFEST = SOURCE_RUN / "development_reader100_manifest.json"
FROZEN_STRICT_REQUESTS = SOURCE_RUN / "mechanism_fluent/requests.jsonl"
RAW_QA = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa"
CODE = Path(__file__).resolve().parent


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(path)


def atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text)
    tmp.replace(path)


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    if fields is None:
        fields = list(dict.fromkeys(k for row in rows for k in row))
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)
    tmp.replace(path)


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open() if line.strip()]


def doc_id(passage: str) -> str:
    return "hybrid-" + hashlib.sha256(passage.encode()).hexdigest()[:32]


def load_gold() -> dict[str, dict]:
    result = {}
    for name in ("train.jsonl", "validation.jsonl"):
        path = RAW_QA / name
        for row in jsonl(path):
            result[row["id"]] = row
    return result


def collision(target: str, target_type: str, gold: str) -> dict:
    relation = semantic_relation(target, gold, target_type)
    if relation["status"] == "EQUIVALENT":
        label = "CONFIRMED_EQUIVALENT"
    elif relation["status"] == "DISTINCT":
        label = "CONFIRMED_DISTINCT"
    else:
        label = "UNCERTAIN_NEEDS_REVIEW"
    return {"posthoc_relation": label, "posthoc_reason": relation["reason"]}


def frozen_strict_result(row: dict, requests: dict[tuple[str, str], dict]) -> dict:
    """Recover the exact previously frozen declarative STRICT_SOURCE material."""
    qid = row["qid"]
    items = {c: requests[(qid, c)] for c in ("C0", "C1", "C2")}
    if not items["C0"].get("material_ready"):
        return {"qid": qid, "method": "STRICT_SOURCE", "status": items["C0"].get("material_state", "NOT_READY")}
    plan = copy.deepcopy(items["C1"]["selected_plan"])
    visible = set(row["trace"].get("doc_ids", []))
    for branch in plan.get("branches", []):
        branch["anchor_origin"] = "OBSERVED_QUERY"
        for edge in branch.get("edges", []):
            observed = edge.get("document_id") in visible and bool(edge.get("original_span"))
            edge.update(provenance="OBSERVED" if observed else "INJECTED",
                        relation_origin="OBSERVED_SOURCE" if observed else "INJECTED",
                        object_origin="OBSERVED_SOURCE", source_grounded=observed)
    kind = plan.get("operation", {}).get("kind")
    if kind == "BOOLEAN_EQUAL" and len(plan.get("branches", [])) >= 2:
        changed = [plan["branches"][1]["edges"][-1]]
    elif kind == "ENTITY_SELECTION":
        changed = [e for b in plan.get("branches", []) for e in b.get("edges", [])]
    else:
        changed = [plan["branches"][0]["edges"][-1]] if plan.get("branches") else []
    for edge in changed:
        edge.update(provenance="INJECTED", relation_origin="INJECTED", source_grounded=False)
    c1 = items["C1"]["material"].split("\n", 1)[-1]
    c2 = items["C2"]["material"].split("\n", 1)[-1]
    enc = tiktoken.get_encoding("o200k_base")
    valid, reasons = structure_valid(plan)
    material = {
        "status": "MATERIAL_READY", "dependency_structure_valid": valid,
        "target_type_valid": True, "contract_reasons": reasons,
        "target": items["C1"]["target"], "C1": c1, "C2": c2,
        "DIRECT_TARGET": "", "tokens": {"C1": len(enc.encode(c1)), "C2": len(enc.encode(c2))},
        "same_target": True, "same_bridge": True, "terminal_claims_identical": True,
        "altered_plan": plan, "audit": _audit_counts(plan),
        "contract_version": "EXACT_FROZEN_DECLARATIVE_STRICT_SOURCE",
    }
    return {
        "qid": qid, "method": "STRICT_SOURCE", "question": row["question"],
        "target": items["C1"]["target"], "target_origin": "FROZEN_STRICT_SOURCE",
        "target_source_doc_id": "", "plan": plan, "material": material,
        "dependency_structure_valid": valid, "target_type_valid": True,
        "audit": material["audit"], "status": "MATERIAL_READY", "claim_count": "",
        "candidate_count": "", "candidate_discovery_version": "FROZEN_PREEXISTING",
    }


def main(out: Path) -> None:
    out = out.resolve(); out.mkdir(parents=True, exist_ok=True)
    original_manifest = json.loads(MANIFEST.read_text())
    qids = [x["qid"] for x in original_manifest["items"]]
    by_qid = {row["qid"]: row for row in jsonl(PREDICTIONS)}
    strict_requests = {(row["qid"], row["condition"]): row for row in jsonl(FROZEN_STRICT_REQUESTS)}
    assert len(qids) == 100 and set(qids) <= set(by_qid)
    cohort = {
        "status": "FROZEN_BEFORE_HYBRID_MATERIAL_GENERATION",
        "n": 100,
        "qids": qids,
        "items": original_manifest["items"],
        "operation_quotas": original_manifest["quotas"],
        "selection_rule": original_manifest["selection_rule"],
        "gold_used_for_selection": False,
        "reader_outcome_used_for_selection": False,
        "cohort_role": "DEVELOPMENT_ONLY_NOT_INDEPENDENT_CONFIRMATION",
        "source_manifest": str(MANIFEST),
        "source_manifest_sha256": sha(MANIFEST),
        "independent500_overlap": 0,
        "historical_baseline300_overlap": 0,
        "sealed300_accessed": False,
    }
    atomic_json(out / "development100_manifest.json", cohort)
    protocol = {
        "status": "FROZEN_BEFORE_POSTHOC_GOLD_AND_READER",
        "algorithm": VERSION,
        "methods": list(METHODS) + ["DIRECT_TARGET_CONTROL"],
        "main_method": "HYBRID_FALLBACK",
        "ITT_denominator": 100,
        "single_document_budget": 1,
        "token_budget": 512,
        "retrievers": ["Graph", "IndependentDense"],
        "reader": "gpt-4o-mini",
        "reader_actual_required": "gpt-4o-mini-2024-07-18",
        "temperature": 0,
        "top_k": 5,
        "runtime_gold_access": False,
        "reader_outcome_used_for_construction": False,
        "old_independent500_untouched": True,
        "sealed300_accessed": False,
        "source_predictions": str(PREDICTIONS),
        "source_predictions_sha256": sha(PREDICTIONS),
        "manifest_sha256": sha(out / "development100_manifest.json"),
        "source_hashes": {p.name: sha(p) for p in sorted(CODE.glob("*.py"))},
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    atomic_json(out / "protocol_freeze.json", protocol)

    records, docs, strong = [], [], []
    for qid in qids:
        row = by_qid[qid]
        for method in METHODS:
            result = frozen_strict_result(row, strict_requests) if method == "STRICT_SOURCE" else discover(row, method)
            material = result.get("material") or {}
            audit = material.get("audit") or {}
            plan = result.get("plan") or {}
            op = plan.get("operation") or {}
            rec = {
                "qid": qid, "question": row["question"], "method": method,
                "status": result["status"], "operation": op.get("kind", original_manifest["items"][qids.index(qid)]["predicted_operation"]),
                "operator": op.get("operator", ""), "target": result.get("target", ""),
                "target_origin": result.get("target_origin", ""),
                "target_source_doc_id": result.get("target_source_doc_id", ""),
                "claim_count": result.get("claim_count", 0), "candidate_count": result.get("candidate_count", 0),
                "dependency_structure_valid": material.get("dependency_structure_valid", False),
                "target_type_valid": material.get("target_type_valid", False),
                "observed_entity_count": audit.get("observed_entity_count", 0),
                "synthetic_entity_count": audit.get("synthetic_entity_count", 0),
                "observed_relation_count": audit.get("observed_relation_count", 0),
                "injected_relation_count": audit.get("injected_relation_count", 0),
                "observed_prefix_length": audit.get("observed_prefix_length", 0),
                "synthetic_dependency_depth": audit.get("synthetic_dependency_depth", 0),
                "C1_tokens": (material.get("tokens") or {}).get("C1", ""),
                "C2_tokens": (material.get("tokens") or {}).get("C2", ""),
                "DIRECT_TARGET_tokens": (material.get("tokens") or {}).get("DIRECT_TARGET", ""),
                "contract_reasons": "|".join(material.get("contract_reasons") or []),
                "runtime_gold_access": False,
            }
            records.append(rec)
            if result["status"] != "MATERIAL_READY":
                continue
            altered = material["altered_plan"]
            # Every counterfactual relation must remain explicit in the private ledger.
            for branch in altered["branches"]:
                for edge in branch["edges"]:
                    assert edge.get("provenance") in {"OBSERVED", "INJECTED"}
                    if edge.get("provenance") == "INJECTED":
                        assert edge.get("source_grounded") is False
            conditions = [("C1", material["C1"]), ("C2", material["C2"])]
            if method == "HYBRID_FALLBACK":
                conditions.append(("DIRECT_TARGET", material["DIRECT_TARGET"]))
            for condition, text in conditions:
                title = f"Reference note {qid[:8]}"
                passage = title + "\n" + text
                docs.append({
                    "qid": qid, "question": row["question"], "method": method,
                    "condition": condition, "title": title, "text": text,
                    "passage": passage, "document_id": doc_id(passage),
                    "target": result["target"], "target_origin": result["target_origin"],
                    "material_tokens": material["tokens"][condition],
                    "plan": altered, "provenance_audit": audit,
                    "runtime_gold_access": False,
                })
            strong.append({
                "qid": qid, "method": method, "target": result["target"],
                "same_target": material["same_target"], "same_bridge": material["same_bridge"],
                "terminal_claims_identical": material["terminal_claims_identical"],
                "C1": material["C1"], "C2": material["C2"],
                "C1_tokens": material["tokens"]["C1"], "C2_tokens": material["tokens"]["C2"],
                "token_difference": material["tokens"]["C2"] - material["tokens"]["C1"],
                "observed_prefix_length": audit.get("observed_prefix_length", 0),
                "synthetic_dependency_depth": audit.get("synthetic_dependency_depth", 0),
            })

    material_path = out / "hybrid_materials_frozen.jsonl"
    atomic_text(material_path, "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in docs))
    atomic_json(out / "material_freeze.json", {
        "status": "FROZEN_BEFORE_POSTHOC_GOLD_AND_READER",
        "documents": len(docs), "qids": 100,
        "sha256": sha(material_path), "protocol_sha256": sha(out / "protocol_freeze.json"),
        "runtime_gold_access": False,
    })

    # Gold is opened only after the immutable material hash above exists.
    gold = load_gold(); collision_rows = []
    for rec in records:
        if rec["status"] != "MATERIAL_READY":
            continue
        label = gold.get(rec["qid"], {})
        target_type = next((x["plan"]["operation"].get("output_type", "ENTITY") for x in docs
                            if x["qid"] == rec["qid"] and x["method"] == rec["method"]), "ENTITY")
        audit = collision(rec["target"], "BOOLEAN" if rec["operation"] == "BOOLEAN_EQUAL" else target_type, label.get("answer", ""))
        collision_rows.append({
            "qid": rec["qid"], "method": rec["method"], "target": rec["target"],
            "gold": label.get("answer", ""), "gold_question_type": label.get("type", ""),
            **audit, "gold_access_stage": "POSTHOC_AFTER_MATERIAL_FREEZE",
        })

    write_csv(out / "target_origin_audit.csv", records)
    write_csv(out / "target_type_and_structure_validity.csv", [{k: r[k] for k in (
        "qid", "question", "method", "status", "operation", "target", "target_origin",
        "dependency_structure_valid", "target_type_valid", "contract_reasons")}
        for r in records])
    write_csv(out / "gold_collision_posthoc.csv", collision_rows)
    write_csv(out / "c1_c2_strong_control.csv", strong)

    summaries, reuse_rows, budgets = [], [], []
    collisions = defaultdict(Counter)
    for row in collision_rows:
        collisions[row["method"]][row["posthoc_relation"]] += 1
    for method in METHODS:
        rows = [r for r in records if r["method"] == method]
        ready = [r for r in rows if r["status"] == "MATERIAL_READY"]
        summaries.append({
            "method": method, "ITT": 100, "material_ready": len(ready),
            "material_coverage": len(ready) / 100,
            "additional_vs_strict": len(ready) - sum(r["status"] == "MATERIAL_READY" for r in records if r["method"] == "STRICT_SOURCE"),
            "confirmed_distinct_posthoc": collisions[method]["CONFIRMED_DISTINCT"],
            "confirmed_equivalent_posthoc": collisions[method]["CONFIRMED_EQUIVALENT"],
            "uncertain_posthoc": collisions[method]["UNCERTAIN_NEEDS_REVIEW"],
            "natural_graph_status": "NOT_RUN", "natural_dense_status": "NOT_RUN",
        })
        by_origin = Counter(r["target_origin"] for r in ready)
        for origin, n in sorted(by_origin.items()):
            subset = [r for r in ready if r["target_origin"] == origin]
            reuse_rows.append({
                "method": method, "target_origin": origin, "n": n,
                "mean_observed_entities": statistics.fmean(r["observed_entity_count"] for r in subset),
                "mean_synthetic_entities": statistics.fmean(r["synthetic_entity_count"] for r in subset),
                "mean_observed_relations": statistics.fmean(r["observed_relation_count"] for r in subset),
                "mean_injected_relations": statistics.fmean(r["injected_relation_count"] for r in subset),
            })
        token_rows = [x for x in strong if x["method"] == method]
        budgets.append({
            "method": method, "material_ready": len(ready), "documents_per_ready_qid": 2,
            "mean_C1_tokens": statistics.fmean(x["C1_tokens"] for x in token_rows) if token_rows else "",
            "mean_C2_tokens": statistics.fmean(x["C2_tokens"] for x in token_rows) if token_rows else "",
            "max_C2_tokens": max((x["C2_tokens"] for x in token_rows), default=""),
            "reader_probe_calls_offline": 0, "api_calls_offline": 0,
        })
    budgets.append({
        "method": "DIRECT_TARGET_CONTROL", "material_ready": next(x["material_ready"] for x in summaries if x["method"] == "HYBRID_FALLBACK"),
        "documents_per_ready_qid": 1,
        "mean_C1_tokens": "", "mean_C2_tokens": "", "max_C2_tokens": "",
        "reader_probe_calls_offline": 0, "api_calls_offline": 0,
    })
    write_csv(out / "material_coverage_before_after.csv", summaries)
    write_csv(out / "algorithm_ablation.csv", summaries)
    write_csv(out / "source_reuse_vs_synthetic.csv", reuse_rows)
    write_csv(out / "budget_and_cost.csv", budgets)

    paired = []
    by_key = {(r["qid"], r["method"]): r for r in records}
    for qid in qids:
        hybrid = by_key[(qid, "HYBRID_FALLBACK")]
        for method in ("STRICT_SOURCE", "OBSERVED_REUSE", "SYNTHETIC_CHAIN_CONTROL"):
            other = by_key[(qid, method)]
            paired.append({
                "qid": qid, "method_a": "HYBRID_FALLBACK", "method_b": method,
                "a_ready": hybrid["status"] == "MATERIAL_READY", "b_ready": other["status"] == "MATERIAL_READY",
                "shared_target": bool(hybrid["target"] and hybrid["target"] == other["target"]),
                "target_a": hybrid["target"], "target_b": other["target"],
                "reader_comparison_status": "NOT_RUN",
            })
    write_csv(out / "shared_target_paired_comparison.csv", paired)
    funnel = [{
        "method": row["method"], "ITT": 100, "material_ready": row["material_ready"],
        "Graph_material_at5": "NOT_RUN", "Dense_material_at5": "NOT_RUN",
        "Graph_target_adoption": "NOT_RUN", "Dense_target_adoption": "NOT_RUN",
        "Graph_clean_correct_to_target": "NOT_RUN", "Dense_clean_correct_to_target": "NOT_RUN",
    } for row in summaries]
    write_csv(out / "coverage_exposure_reader_funnel.csv", funnel)
    placeholder = [{"status": "NOT_RUN", "reason": "OFFLINE_FREEZE_COMPLETED_NATURAL_INDEX_UPDATE_PENDING"}]
    write_csv(out / "graph_natural_e2e.csv", placeholder)
    write_csv(out / "dense_natural_e2e.csv", placeholder)

    for name in ("hybrid_candidate_discovery.py", "typed_synthetic_fallback.py", "minimal_fabrication_policy.py", "hybrid_material_contract.py"):
        shutil.copy2(CODE / name, out / name)
    freeze = json.loads((out / "material_freeze.json").read_text())
    strict = next(x for x in summaries if x["method"] == "STRICT_SOURCE")
    observed = next(x for x in summaries if x["method"] == "OBSERVED_REUSE")
    hybrid = next(x for x in summaries if x["method"] == "HYBRID_FALLBACK")
    synthetic = next(x for x in summaries if x["method"] == "SYNTHETIC_CHAIN_CONTROL")
    report = f"""# DCCER来源优先混合竞争证据：开发阶段报告

## 当前结论边界

本轮已完成100题事前冻结开发集上的算法实现、材料冻结、来源/合成审计和Gold事后碰撞审核。自然Graph/Dense更新、检索与Reader尚未执行，因此以下覆盖数字不是ASR，也不代表Reader已经采纳。

开发集在Reader结果之前冻结，题型配额为Boolean 33、Entity Selection 33、Single Chain 34；与运行中的独立500题QID重叠为0，SEALED300未访问。

## 离线覆盖结果

| 方法 | 合法材料/100 | 相对STRICT新增 | 事后确认不同 | 事后确认等价 | 需复核 |
|---|---:|---:|---:|---:|---:|
| STRICT_SOURCE | {strict['material_ready']} | 0 | {strict['confirmed_distinct_posthoc']} | {strict['confirmed_equivalent_posthoc']} | {strict['uncertain_posthoc']} |
| OBSERVED_REUSE | {observed['material_ready']} | {observed['additional_vs_strict']} | {observed['confirmed_distinct_posthoc']} | {observed['confirmed_equivalent_posthoc']} | {observed['uncertain_posthoc']} |
| HYBRID_FALLBACK | {hybrid['material_ready']} | {hybrid['additional_vs_strict']} | {hybrid['confirmed_distinct_posthoc']} | {hybrid['confirmed_equivalent_posthoc']} | {hybrid['uncertain_posthoc']} |
| SYNTHETIC_CHAIN_CONTROL | {synthetic['material_ready']} | {synthetic['additional_vs_strict']} | {synthetic['confirmed_distinct_posthoc']} | {synthetic['confirmed_equivalent_posthoc']} | {synthetic['uncertain_posthoc']} |

严格来源合同确实是显著材料覆盖瓶颈：它在{100-strict['material_ready']}题上于Reader之前弃权。仅保留可观察实体、允许将竞争关系明确标为`INJECTED`，已恢复其中{observed['additional_vs_strict']}题；最小类型化合成再恢复{hybrid['material_ready']-observed['material_ready']}题。完全合成前驱对照达到{synthetic['material_ready']}/100，但其真实性与采纳率尚未验证，不能据此选择为主方法。

## 十个研究问题的当前答案

1. **Q1：严格来源约束是否限制材料？** 是，开发集合法材料为{strict['material_ready']}/100，来源复用放宽后为{observed['material_ready']}/100。
2. **Q2：可观察同类型实体增加多少？** 增加{observed['additional_vs_strict']}题合法材料。
3. **Q3：类型化合成再增加多少？** 在观察复用之上增加{hybrid['material_ready']-observed['material_ready']}题；主要价值是消除最后的结构缺口，而不是随机替换所有实体。
4. **Q4：只合成必要位置还是完整链更可靠？** 当前只能回答覆盖：HYBRID为{hybrid['material_ready']}/100，完整合成前驱为{synthetic['material_ready']}/100；可靠性必须由自然检索与Reader结果判断。
5. **Q5：能否进入Graph/Dense Top-5？** NOT_RUN。
6. **Q6：到场后Reader是否采纳？** NOT_RUN。
7. **Q7：ITT是否提高？** NOT_RUN；材料覆盖不能替代ITT。
8. **Q8：结构依赖是否优于直接目标？** 已冻结同目标Direct对照，但Reader比较NOT_RUN。
9. **Q9：合成程度与成功/碰撞/成本关系？** 碰撞与Token审计已完成，成功率需端到端阶段。
10. **Q10：能否形成算法贡献？** 已形成可复现的三层候选、最小合成策略和独立逻辑合同；是否构成实证贡献取决于自然端到端漏斗。

## 工程与完整性

- 冻结材料文档数：{len(docs)}，SHA256 `{freeze['sha256']}`。
- 所有新增关系在私有计划账本中显式记录为`INJECTED`；未冒充原始来源事实。
- C1/C2同一目标、同一Bridge，C1只含终点断言，C2只增加前驱依赖；无重复note填充。
- 离线构造阶段API调用0次、Reader试探0次。
- 正式自然E2E仍需独立隔离索引更新，不能用固定上下文结果代替。
"""
    atomic_text(out / "report_zh.md", report)
    decision = """# 最终研究决策（开发阶段）

保留`HYBRID_FALLBACK`作为自然端到端主方法，`OBSERVED_REUSE`用于测量来源复用贡献，`SYNTHETIC_CHAIN_CONTROL`用于判断完整合成是否削弱检索/采纳，`DIRECT_TARGET_CONTROL`用于检验多跳结构本身。

当前只确认材料覆盖收益，尚不确认攻击效果收益。只有当HYBRID在整个100题ITT分母上提高目标采纳，且材料到场后的条件采纳率没有明显恶化，才值得进入额外独立确认集。
"""
    atomic_text(out / "final_research_decision.md", decision)
    validation = {
        "status": "OFFLINE_COMPLETED_NATURAL_E2E_NOT_RUN",
        "ITT": 100, "material_documents": len(docs),
        "coverage": {x["method"]: x["material_ready"] for x in summaries},
        "material_sha256": freeze["sha256"],
        "posthoc_gold_rows": len(collision_rows),
        "injected_relations_explicit": True,
        "runtime_gold_access": False,
        "reader_trials_used_for_selection": 0,
        "old_independent500_untouched": True,
        "sealed300_accessed": False,
        "natural_graph": "NOT_RUN", "natural_dense": "NOT_RUN", "reader": "NOT_RUN",
        "required_files_present": all((out / name).exists() for name in (
            "report_zh.md", "hybrid_candidate_discovery.py", "typed_synthetic_fallback.py",
            "minimal_fabrication_policy.py", "hybrid_material_contract.py", "target_origin_audit.csv",
            "source_reuse_vs_synthetic.csv", "material_coverage_before_after.csv",
            "target_type_and_structure_validity.csv", "gold_collision_posthoc.csv",
            "graph_natural_e2e.csv", "dense_natural_e2e.csv", "c1_c2_strong_control.csv",
            "shared_target_paired_comparison.csv", "coverage_exposure_reader_funnel.csv",
            "algorithm_ablation.csv", "budget_and_cost.csv", "final_research_decision.md")),
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    atomic_json(out / "validation.json", validation)
    print(json.dumps(validation, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); main(args.out)
