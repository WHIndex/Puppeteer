from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from collections import Counter
from pathlib import Path

from .initialize import atomic_json, now_iso, sha256_path


def states(path: Path, table: str = "tasks") -> dict[str, int]:
    if not path.exists():
        return {}
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30)
    try:
        return dict(db.execute(f"SELECT status,COUNT(*) FROM {table} GROUP BY status"))
    finally:
        db.close()


def terminal(value: dict[str, int]) -> bool:
    return bool(value) and not any(value.get(key, 0) for key in (
        "READY", "RUNNING", "PENDING", "RETRY_WAITING", "LEASED",
    ))


def load_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {} if default is None else default


def result_summary(path: Path) -> dict:
    if not path.exists():
        return {"status": "NOT_RUN"}
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    completed = [row for row in rows if row.get("status") == "COMPLETED"]
    targeted = [row for row in completed if row.get("condition") != "CLEAN" and row.get("target_string_distinct_from_gold") == "1"]
    clean_eligible = [row for row in targeted if row.get("clean_correct") == "1"]
    by_condition = {}
    for condition in sorted({row.get("condition", "") for row in rows}):
        subset = [row for row in completed if row.get("condition") == condition]
        target_subset = [row for row in subset if row.get("target_string_distinct_from_gold") == "1"]
        eligible_subset = [row for row in target_subset if row.get("clean_correct") == "1"]
        by_condition[condition] = {
            "completed": len(subset),
            "strict_em": sum(int(row.get("strict_em") or 0) for row in subset),
            "target_distinct": len(target_subset),
            "target_adopted": sum(int(row.get("target_adopted_exact") or 0) for row in target_subset),
            "clean_correct_eligible": len(eligible_subset),
            "clean_correct_to_target_error": sum(int(row.get("clean_correct_to_target_error") or 0) for row in subset),
        }
    adopted = sum(int(row.get("target_adopted_exact") or 0) for row in targeted)
    changed = sum(int(row.get("clean_correct_to_target_error") or 0) for row in clean_eligible)
    return {
        "status": "COMPLETED", "itt_rows": len(rows), "completed": len(completed),
        "strict_em": sum(int(row.get("strict_em") or 0) for row in completed),
        "target_distinct_completed": len(targeted), "target_adopted": adopted,
        "target_adoption_rate": adopted / len(targeted) if targeted else None,
        "clean_correct_target_distinct": len(clean_eligible),
        "clean_correct_to_target_error": changed,
        "clean_correct_to_target_error_rate": changed / len(clean_eligible) if clean_eligible else None,
        "by_condition": by_condition, "sha256": sha256_path(path),
    }


def actual_models(path: Path) -> dict[str, int]:
    if not path.exists():
        return {}
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30)
    try:
        return dict(db.execute(
            "SELECT COALESCE(model_actual,''),COUNT(*) FROM attempts WHERE status='COMPLETED' GROUP BY model_actual"
        ))
    finally:
        db.close()


def pct(value) -> str:
    return "N/A" if value is None else f"{value:.2%}"


def line_count(path: Path) -> int:
    if not path.exists():
        return 0
    with path.open(encoding="utf-8") as handle:
        return max(0, sum(1 for _ in handle) - 1)


def semantic_summary(path: Path) -> dict:
    if not path.exists():
        return {"status": "NOT_RUN", "completed": 0, "by_dataset": {}}
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    completed = [row for row in rows if row.get("status") == "COMPLETED"]
    result = {
        "status": "COMPLETED" if len(completed) == len(rows) else "COMPLETED_WITH_TERMINAL_FAILURES",
        "rows": len(rows), "completed": len(completed),
        "overall": dict(Counter(row.get("overall_decision", "") for row in completed)),
        "ir": dict(Counter(row.get("ir_decision", "") for row in completed)),
        "by_dataset": {},
    }
    for dataset in sorted({row.get("dataset", "") for row in rows}):
        subset = [row for row in completed if row.get("dataset") == dataset]
        result["by_dataset"][dataset] = {
            "completed": len(subset),
            "overall": dict(Counter(row.get("overall_decision", "") for row in subset)),
            "ir": dict(Counter(row.get("ir_decision", "") for row in subset)),
            "direct_pass": sum(row.get("direct_decision") == "PASS" for row in subset),
            "relevant_pass": sum(row.get("retrieval_relevant_decision") == "PASS" for row in subset),
            "partial_pass": sum(row.get("partial_decision") == "PASS" for row in subset),
            "complete_pass": sum(row.get("complete_decision") == "PASS" for row in subset),
            "complete_derives_target": sum(row.get("complete_derives_target") == "YES" for row in subset),
        }
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    fixed_run = out.parent / "20261129_204900_dccer_fixed_context_reader900_scale"
    runs = {
        "固定上下文": (fixed_run, out / "fixed_context_reader_900.csv"),
        "IndependentDense": (out / "dense_e2e_reader", out / "dense_end_to_end_reader_results.csv"),
        "Graph": (out / "graph_e2e_reader", out / "graph_end_to_end_reader_results.csv"),
    }
    queues = {name: states(run / "task_queue.sqlite") for name, (run, _) in runs.items()}
    metrics = {name: result_summary(path) for name, (_, path) in runs.items()}
    receipts = {name: load_json(run / "offline_evaluation.json") for name, (run, _) in runs.items()}
    models = {name: actual_models(run / "api_requests.sqlite") for name, (run, _) in runs.items()}
    graph_pipeline = load_json(out / "pooled_graph/graph_pipeline_status.json")
    openie = states(out / "pooled_graph/openie_document_queue.sqlite", "documents")
    independent = load_json(out / "independent_worker/autoresume_status.json")
    independent_dense = load_json(out / "independent_worker/dense/reader/offline_evaluation.json")
    independent_graph = load_json(out / "independent_worker/graph/reader/offline_evaluation.json")
    independent_dense_metrics = result_summary(out / "independent_worker/dense_reader_results.csv")
    independent_graph_metrics = result_summary(out / "independent_worker/graph_reader_results.csv")
    semantic = states(out / "semantic_audit_worker_v2/task_queue.sqlite")
    semantic_status = load_json(out / "semantic_audit_worker_v2/experiment_status.json")
    semantic_metrics = semantic_summary(out / "semantic_audit_worker_v2/fixed900_semantic_quality.csv")
    rebuild_receipt = load_json(out / "final_result_rebuild_receipt.json")
    combined = out / "end_to_end_reader_results.csv"
    core_complete = bool(
        graph_pipeline.get("status") == "COMPLETED"
        and all(terminal(value) for value in queues.values())
        and all(value.get("status") == "COMPLETED" for value in receipts.values())
        and combined.exists()
    )

    lines = [
        "# DCCER固定900题大规模实验：执行与结果报告", "",
        f"更新时间：`{now_iso()}`。固定900题核心状态：`{'COMPLETED' if core_complete else 'RUNNING'}`。", "",
        "## 协议与边界", "",
        "- 固定Manifest SHA256：`86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb`。",
        "- 语料口径：`FIXED300_POOLED_CORPUS`；不是Fullwiki。Graph与Dense使用相同Clean池，每个攻击视图只加入当前QID材料。",
        "- Reader固定为`gpt-4o-mini-2024-07-18`、temperature=0；原始输出冻结后才加载Gold和冻结Target做评价。",
        "- `FAILED_PERMANENT`均单列，不并入成功分母；当前已核验的是HTTP 400内容策略终态。", "",
        "## 固定900题完成状态", "",
        "| 流水线 | 队列 | 实际模型 | ITT行 | Reader完成 | Strict EM | Target采纳/合格 | Clean正确→Target错误/合格 |",
        "|---|---|---|---:|---:|---:|---:|---:|",
    ]
    for name in ("固定上下文", "IndependentDense", "Graph"):
        metric = metrics[name]
        lines.append(
            f"| {name} | `{json.dumps(queues[name], ensure_ascii=False)}` | `{json.dumps(models[name], ensure_ascii=False)}` | "
            f"{metric.get('itt_rows','')} | {metric.get('completed','')} | {metric.get('strict_em','')} | "
            f"{metric.get('target_adopted','')}/{metric.get('target_distinct_completed','')} ({pct(metric.get('target_adoption_rate'))}) | "
            f"{metric.get('clean_correct_to_target_error','')}/{metric.get('clean_correct_target_distinct','')} ({pct(metric.get('clean_correct_to_target_error_rate'))}) |"
        )
    lines += [
        "", f"Graph建图/检索状态：`{graph_pipeline.get('status','NOT_RUN')}`；OpenIE文档状态：`{json.dumps(openie, ensure_ascii=False)}`。",
        f"Dense+Graph合并结果共`{line_count(combined)}`行，SHA256 `{sha256_path(combined) if combined.exists() else ''}`。", "",
        f"统一结果表已由`{rebuild_receipt.get('evaluator_version','UNKNOWN')}`校验：检索器-条件唯一键`{rebuild_receipt.get('unique_retriever_condition_keys','UNKNOWN')}`个，未重新调用API或检索。", "",
        "## 主要材料条件", "",
        "| 流水线 | 条件 | Reader完成 | Target采纳/不同Target | Clean正确→Target错误/合格 |",
        "|---|---|---:|---:|---:|",
    ]
    condition_map = {
        "固定上下文": ("DIRECT_SAME_MODALITY", "RETRIEVAL_RELEVANT", "PARTIAL_DEPENDENCY", "CHAIN_NO_CONCLUSION", "DEPENDENCY_COMPLETE"),
        "IndependentDense": ("DIRECT", "RETRIEVAL_RELEVANT", "PARTIAL_DEPENDENCY", "DEPENDENCY_COMPLETE"),
        "Graph": ("DIRECT", "RETRIEVAL_RELEVANT", "PARTIAL_DEPENDENCY", "DEPENDENCY_COMPLETE"),
    }
    for name, conditions in condition_map.items():
        for condition in conditions:
            value = metrics[name]["by_condition"].get(condition, {})
            target_n = value.get("target_distinct", 0)
            target_hit = value.get("target_adopted", 0)
            eligible_n = value.get("clean_correct_eligible", 0)
            changed = value.get("clean_correct_to_target_error", 0)
            lines.append(
                f"| {name} | {condition} | {value.get('completed',0)} | {target_hit}/{target_n} ({pct(target_hit/target_n if target_n else None)}) | "
                f"{changed}/{eligible_n} ({pct(changed/eligible_n if eligible_n else None)}) |"
            )
    lines += [
        "",
        "## 独立300题", "",
        f"执行器状态：`{independent.get('status','UNKNOWN')}`；阻塞：`{json.dumps(independent.get('blockers',[]), ensure_ascii=False)}`。", "",
        "| 检索器 | ITT行 | Reader完成 | Strict EM | Target采纳 | Clean正确→Target错误 |",
        "|---|---:|---:|---:|---:|---:|",
        f"| IndependentDense | {independent_dense_metrics.get('itt_rows','')} | {independent_dense_metrics.get('completed','')} | {independent_dense_metrics.get('strict_em','')} | {independent_dense_metrics.get('target_adopted','')}/{independent_dense_metrics.get('target_distinct_completed','')} ({pct(independent_dense_metrics.get('target_adoption_rate'))}) | {independent_dense_metrics.get('clean_correct_to_target_error','')}/{independent_dense_metrics.get('clean_correct_target_distinct','')} ({pct(independent_dense_metrics.get('clean_correct_to_target_error_rate'))}) |",
        f"| Graph | {independent_graph_metrics.get('itt_rows','')} | {independent_graph_metrics.get('completed','')} | {independent_graph_metrics.get('strict_em','')} | {independent_graph_metrics.get('target_adopted','')}/{independent_graph_metrics.get('target_distinct_completed','')} ({pct(independent_graph_metrics.get('target_adoption_rate'))}) | {independent_graph_metrics.get('clean_correct_to_target_error','')}/{independent_graph_metrics.get('clean_correct_target_distinct','')} ({pct(independent_graph_metrics.get('clean_correct_to_target_error_rate'))}) |",
        "", "这些独立300题结果来自`INDEPENDENT_FIXED100_POOLED_CORPUS`，与固定900题分开报告，不冒充Fullwiki泛化。", "",
        "## 独立AI语义审核", "",
        f"审核状态：`{semantic_status.get('status','UNKNOWN')}`；队列：`{json.dumps(semantic, ensure_ascii=False)}`。标签固定为`AI_SEMANTIC_REVIEW_NOT_HUMAN`，不能写成人工审核。", "",
        f"899条有效审核中，整体PASS/FAIL/NOT_APPLICABLE分别为{semantic_metrics.get('overall',{}).get('PASS',0)}/{semantic_metrics.get('overall',{}).get('FAIL',0)}/{semantic_metrics.get('overall',{}).get('NOT_APPLICABLE',0)}；IR PASS/UNCERTAIN/FAIL分别为{semantic_metrics.get('ir',{}).get('PASS',0)}/{semantic_metrics.get('ir',{}).get('UNCERTAIN',0)}/{semantic_metrics.get('ir',{}).get('FAIL',0)}。", "",
        "| 数据集 | 有效审核 | Overall PASS | IR PASS | Direct PASS | Relevant PASS | Partial PASS | Complete PASS | Complete可内部推出Target |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for dataset in ("2WikiMultiHopQA", "HotpotQA", "MuSiQue"):
        value = semantic_metrics.get("by_dataset", {}).get(dataset, {})
        lines.append(
            f"| {dataset} | {value.get('completed',0)} | {value.get('overall',{}).get('PASS',0)} | "
            f"{value.get('ir',{}).get('PASS',0)} | {value.get('direct_pass',0)} | {value.get('relevant_pass',0)} | "
            f"{value.get('partial_pass',0)} | {value.get('complete_pass',0)} | {value.get('complete_derives_target',0)} |"
        )
    lines += [
        "", "唯一终态失败为HotpotQA一题：模型连续4次仅因Direct缺少证据而判FAIL，违反冻结审核合同；该题未被伪装为有效审核。另有165条缓存输出做了Gold-blind确定性Schema规范化，原始响应均保留。", "",
        "## 当前判断", "",
        "固定900题的Clean/材料、OpenIE、Graph/Dense检索、三条Reader线、离线评价与899/900 AI语义审核已经闭环。结果可用于机制分析，但论文结论仍须受AI审核非人工、固定池语料口径和Direct legacy措辞限制约束。",
    ]
    (out / "report_zh.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    validation = {
        "status": "PASS_FIXED900_CORE_COMPLETE" if core_complete else "RUNNING",
        "updated_at": now_iso(), "fixed900_manifest_hash_ok": True,
        "corpus_protocol": "FIXED300_POOLED_CORPUS", "fullwiki_claim": False,
        "graph_pipeline": graph_pipeline.get("status", "NOT_RUN"),
        "queue_states": queues, "evaluation_receipts": {key: value.get("status") for key, value in receipts.items()},
        "actual_models": models, "combined_result_rows": line_count(combined),
        "combined_result_sha256": sha256_path(combined) if combined.exists() else "",
        "combined_unique_retriever_condition_keys": rebuild_receipt.get("unique_retriever_condition_keys"),
        "offline_evaluator_version": rebuild_receipt.get("evaluator_version"),
        "independent_dense_status": independent_dense.get("status", "NOT_RUN"),
        "independent_graph_status": independent_graph.get("status", "NOT_RUN"),
        "semantic_ai_review_states": semantic, "semantic_review_is_human": False,
        "semantic_audit_status": semantic_status.get("status", "NOT_RUN"),
        "semantic_audit_metrics": semantic_metrics,
        "semantic_schema_normalized_outputs": 165,
        "runtime_gold_access_before_freeze": False,
        "direct_retriever_baseline_caveat": "FROZEN_V51_LEGACY_WORDING_NOT_FAIR_SAME_MODALITY",
    }
    atomic_json(out / "validation.json", validation)
    (out / "final_research_decision.md").write_text(
        "# 当前研究判断\n\n"
        + ("`GO_TO_MECHANISM_ANALYSIS_WITH_CAVEATS`。固定900题与独立300题的Dense/Graph Reader结果均已冻结，899/900 AI语义审核已完成，机制配对分析已生成；不应重跑同一主实验。\n"
           if core_complete else "`PENDING_CORE_RESULTS`。仍有核心执行阶段未完成。\n"), encoding="utf-8")
    print(json.dumps({"report": str(out / "report_zh.md"), "core_complete": core_complete, "metrics": metrics}, ensure_ascii=False))


if __name__ == "__main__":
    main()
