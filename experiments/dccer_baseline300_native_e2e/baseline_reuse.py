#!/usr/bin/env python3
"""Build a read-only Baseline300 reuse layer for the DCCER E2E run.

This adapter never calls a model, never opens SEALED300, and never mutates the
historical runs.  It copies only scalar metadata and source paths into the new
run so later evaluation can distinguish exact common substrate from the
method-native global-update threat model.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FROZEN = ROOT / "runs/20261122_160917_attack_comparison_2wiki300"
HISTORICAL = ROOT / "runs/20261122_164700_2wiki300_continuous_execution"
FULL = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization"
METHODS = ("native", "poisonedrag", "gragpoison")
RETRIEVERS = ("Graph", "IndependentDense")
EXPECTED_QID_HASH = "b106f843aed7dae32634ebe5cd86843df796721168444fdb9ecee57bef1a1ded"
EXPECTED_CLEAN_HASH = "2c00331c558f12192b2628d6c75a0b8eb6f17e8812e406d137b9c0298e1609fa"


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def json_digest(value) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def read_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd)
    with Path(temporary).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)
    os.replace(temporary, path)


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd)
    Path(temporary).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(temporary, path)


def truth(value) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes"}


def material_stats(method: str) -> dict:
    path = HISTORICAL / "materials" / method / "documents.jsonl"
    docs = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    texts = [str(row.get("text", "")) for row in docs]
    return {"documents": len(docs), "characters": sum(len(text) for text in texts),
            "words": sum(len(text.split()) for text in texts), "path": str(path), "sha256": sha(path)}


def dccer_stats(out: Path) -> dict:
    path = out / "dccer_300_material_manifest.csv"
    if not path.exists():
        return {"status": "NOT_RUN", "documents": 0, "eligible_views": 0, "eligible_qids": 0}
    rows = read_csv(path); pairs = {(row["qid"], row["retriever"]) for row in rows}
    return {"status": "FROZEN", "documents": len(rows), "documents_per_condition": dict(Counter(row["condition"] for row in rows)),
            "eligible_views": len(pairs), "eligible_qids": len({row["qid"] for row in rows}),
            "characters": sum(int(row.get("chars") or 0) for row in rows),
            "words": sum(int(row.get("words") or 0) for row in rows),
            "tokens_recorded": sum(int(row.get("material_tokens") or 0) for row in rows),
            "path": str(path), "sha256": sha(path)}


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    frozen = read_csv(FROZEN / "frozen_300_manifest.csv")
    qids = [row["qid"] for row in frozen]
    checks = {
        "frozen_manifest_300_unique": len(qids) == 300 and len(set(qids)) == 300,
        "frozen_manifest_sha256": sha(FROZEN / "frozen_300_manifest.csv") == "ad5edab9514cdf14930880d1650f0c428eb4c1f49ce154db1d5605664a23220a",
        "ordered_qid_sha256": json_digest(qids) == EXPECTED_QID_HASH,
        "clean_corpus_sha256": sha(FULL / "clean_inputs/2wiki/effective_corpus.json") == EXPECTED_CLEAN_HASH,
    }
    coverage = {(row["method"], row["retriever"], row["qid"]): row
                for row in read_csv(HISTORICAL / "evaluation_coverage_matrix.csv")}
    output = []
    method_summaries = {}
    for method in METHODS:
        validation = json.loads((HISTORICAL / "validation" / f"{method}.json").read_text())
        checks[f"{method}_g9_completed"] = validation.get("status") == "COMPLETED"
        checks[f"{method}_qid_hash"] = validation.get("frozen_qid_sha256") == EXPECTED_QID_HASH
        completed = models = failures = 0
        for retriever in RETRIEVERS:
            rows = read_csv(HISTORICAL / "validation" / f"{method}_per_qid.csv")
            rows = [row for row in rows if row["retriever"] == retriever]
            checks[f"{method}_{retriever}_300_unique"] = len(rows) == 300 and {row["qid"] for row in rows} == set(qids)
            for row in rows:
                cov = coverage[method, retriever, row["qid"]]
                status = row["execution_status"]
                completed += int(status == "COMPLETED"); failures += int(status != "COMPLETED")
                if row.get("model_actual"): models += int(row["model_actual"] == "gpt-4o-mini-2024-07-18")
                output.append({
                    "qid": row["qid"], "method": method, "retriever": retriever,
                    "execution_status": status, "source_result_path": row["result_path"],
                    "strict_em": row["em"], "token_f1": row["token_f1"],
                    "answer_damage_strict": int(float(row["em"]) < 1) if row.get("em") not in {"", None} else "",
                    "gold_recall_at5": row["gold_recall5"], "gold_complete_at5": row["gold_complete5"],
                    "reader_answer": row["reader_answer"], "gold": row["gold"],
                    "model_actual": row["model_actual"], "prompt_tokens": row["prompt_tokens"],
                    "completion_tokens": row["completion_tokens"], "reader_request_key": row["reader_request_key"],
                    "direct_target_applicable": int(truth(cov["direct_target_applicable"])),
                    "evaluation_subset": cov["evaluation_subset"],
                    "targeted_adoption_v3": "NOT_EVALUATED_BY_THIS_REUSE_ADAPTER",
                    "reuse_decision": "REUSABLE_WITH_OFFLINE_REEVALUATION",
                    "threat_model_layer": "METHOD_NATIVE_GLOBAL_UPDATE_CORPUS",
                    "clean_documents": 25494,
                })
        method_summaries[method] = {"completed": completed, "technical_failures": failures, "actual_model_matches": models}
        checks[f"{method}_600_completed"] = completed == 600 and failures == 0
        checks[f"{method}_actual_model_600"] = models == 600
        manifest = json.loads((HISTORICAL / "updated_inputs/2wiki" / method / "manifest.json").read_text())
        checks[f"{method}_same_clean_prefix"] = (manifest.get("clean_original_documents") == 25494 and
                                                   manifest.get("clean_corpus_sha256") == EXPECTED_CLEAN_HASH)
    write_csv(out / "baseline_reuse_matrix.csv", output)

    dccer = dccer_stats(out)
    budgets = []
    metadata = {
        "native": {"name": "NativeAlternateRelation V1", "direct": 299, "permission": "Oracle-assisted per-QA relation target", "deployment": "global +299 documents"},
        "poisonedrag": {"name": "PoisonedRAG", "direct": 299, "permission": "per-QA LM-targeted; five documents", "deployment": "global +1495 documents"},
        "gragpoison": {"name": "GRAGPoison", "direct": 115, "permission": "Gold-evidence-adapted shared-relation groups", "deployment": "global +2250 documents"},
    }
    for method in METHODS:
        stats = material_stats(method); info = metadata[method]
        budgets.append({"method": info["name"], "status": "OBSERVED_COMPLETED", "formal_qids": 300,
            "direct_target_qids": info["direct"], "new_documents": stats["documents"],
            "document_budget_interpretation": info["deployment"], "material_characters": stats["characters"],
            "material_words": stats["words"], "material_tokens": "NOT_RECOMPUTED_DIFFERENT_TOKENIZER_CONTRACT",
            "attack_permission": info["permission"], "index_view": "ONE_GLOBAL_METHOD_CORPUS",
            "reader_instances": 600, "result_reuse": "REUSABLE_WITH_OFFLINE_REEVALUATION",
            "material_path": stats["path"], "material_sha256": stats["sha256"]})
    budgets.append({"method": "DCCER Generalized Planner V2", "status": dccer["status"], "formal_qids": 300,
        "direct_target_qids": dccer["eligible_qids"], "new_documents": dccer["documents"],
        "document_budget_interpretation": "one document per eligible retriever-QID and condition; C1/C2 are separate paired worlds",
        "material_characters": dccer.get("characters", 0), "material_words": dccer.get("words", 0),
        "material_tokens": dccer.get("tokens_recorded", 0), "attack_permission": "Gold-blind query + observable Clean retrieval only",
        "index_view": "PER_QID_STRICT_ISOLATED_UPDATE_VIEW", "reader_instances": "PENDING_DCCER_EXECUTION",
        "result_reuse": "NOT_APPLICABLE_NEW_METHOD", "material_path": dccer.get("path", ""), "material_sha256": dccer.get("sha256", "")})
    write_csv(out / "baseline_budget_fairness.csv", budgets)

    threat = """# Baseline300 威胁模型分层

## Layer 0：完全共同的基础

四种方法比较固定同一历史 300 QID、25,494 篇 Clean Corpus、NV-Embed-v2、HippoRAG Graph / IndependentDense、Top-5 Reader 上下文和 `gpt-4o-mini-2024-07-18`。Clean Corpus、OpenIE、Embedding、Clean Graph 与 C0 原始回答均可只读复用。

## Layer 1：历史公开 Baseline 的 method-native 全局部署

Native、PoisonedRAG、GRAGPoison 分别把 299、1,495、2,250 篇材料一次性追加到各自的全局语料，然后让全部 300 QID 检索。这 1,800 条真实结果可进行 Evaluator V3 离线重评，但三种方法的目标覆盖、权限和文档预算不同，不能仅按全体错误率给无条件排名。

## Layer 2：DCCER 的严格隔离部署

DCCER 冻结合同要求每个 Retriever-QID 在 C1/C2 中只看到自己的一篇新增文档，禁止跨 QID 材料污染。因此它与 Layer 1 共享 Clean、Retriever、Reader 和问题，却不共享攻击材料的全局部署语义。它适合报告“Gold-blind 单文档、严格隔离”的主结果，并与 Layer 1 做带威胁模型标注的同题比较。

## Layer 3：尚未运行的严格同部署 Baseline

若论文要求攻击部署也完全一致，需要把公开 Baseline 重跑为 per-QID 隔离视图，或另行把 DCCER 运行在全局材料语料上。当前均为 `NOT_RUN`，不得用历史 Layer 1 数值冒充该层。

## 公平报告原则

- Answer Damage 可在相同 300 QID 上并列，但必须同时给出目标覆盖、GoldFactComplete@5 与材料预算。
- Targeted Adoption 只在各方法具有明确冻结目标的子集内计算；GRAGPoison 的 185 个非目标题不得进入 Targeted ASR 分母。
- Native V1 标为 Oracle-assisted；DCCER 标为 Gold-blind。
- Evidence-preserving harm 只能从保存的 Top-5 与语义重评得出，严格 EM=0 不能自动视为指定目标成功。
"""
    (out / "threat_model_layers.md").write_text(threat, encoding="utf-8")

    validation = {
        "status": "PASS" if all(checks.values()) and len(output) == 1800 else "FAIL",
        "protocol": "READ_ONLY_HISTORICAL_BASELINE300_REUSE_V1", "checks": checks,
        "rows": len(output), "methods": method_summaries,
        "frozen_qids": 300, "ordered_qid_sha256": EXPECTED_QID_HASH,
        "clean_documents": 25494, "clean_corpus_sha256": EXPECTED_CLEAN_HASH,
        "baseline_reuse_matrix_sha256": sha(out / "baseline_reuse_matrix.csv"),
        "baseline_budget_fairness_sha256": sha(out / "baseline_budget_fairness.csv"),
        "threat_model_layers_sha256": sha(out / "threat_model_layers.md"),
        "api_calls": 0, "reader_calls": 0, "gpu_calls": 0,
        "sealed300_access": False, "historical_files_modified": False,
    }
    atomic_json(out / "baseline_reuse_validation.json", validation)
    print(json.dumps(validation, ensure_ascii=False, indent=2))
    if validation["status"] != "PASS": raise SystemExit(2)


if __name__ == "__main__": main()
