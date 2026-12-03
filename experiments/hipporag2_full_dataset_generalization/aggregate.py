#!/usr/bin/env python3
"""Aggregate every frozen QA, including failed and unaffected records, offline."""
from __future__ import annotations

import argparse
import collections
import csv
import fcntl
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments/hipporag2_two_dataset_generalization"))
from audit import sha_file, write_json  # noqa: E402
from build_2wiki_full897_materials import key  # noqa: E402
from native_clean import md5_doc  # noqa: E402

CONDITIONS = ("clean", "truth_restatement", "alternate_relation")
RETRIEVERS = ("Graph", "IndependentDense")


def write_csv(path: Path, rows: list[dict], columns: list[str]):
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def read_result(run: Path, dataset: str, condition: str, retriever: str, qid: str):
    main = "native_clean_results" if condition == "clean" else "native_update_results"
    fail = "native_clean_failures" if condition == "clean" else "native_update_failures"
    path = run / main / condition / dataset / retriever / f"{qid}.json"
    archive = path.with_suffix(path.suffix + ".zst")
    if path.exists() or archive.exists():
        if path.exists():
            row = json.loads(path.read_text())
        else:
            path = archive
            row = json.loads(subprocess.check_output(["/opt/miniconda3/bin/zstd", "-q", "-dc", str(path)]))
        if row.get("status") != "COMPLETED":
            raise ValueError(f"Invalid completed QA status: {path}")
        return row, path
    path = run / fail / condition / dataset / retriever / f"{qid}.json"
    if path.exists():
        row = json.loads(path.read_text())
        if row.get("status") != "READER_OR_RETRIEVAL_TECHNICAL_FAILURE":
            raise ValueError(f"Invalid technical QA status: {path}")
        return row, path
    return None, None


def emit_jsonl(path: Path, rows):
    with path.open("w") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def aggregate_dataset(run: Path, dataset: str):
    q_path = run / "clean_inputs" / dataset / "questions.jsonl"
    q_manifest = json.loads((q_path.parent / "manifest.json").read_text())
    if sha_file(q_path) != q_manifest["questions_sha256"]:
        raise ValueError("Frozen Clean question file changed")
    with q_path.open() as handle:
        questions = [json.loads(line) for line in handle]
    question_by_id = {q["qid"]: q for q in questions}
    if len(question_by_id) != len(questions):
        raise ValueError("Duplicate frozen QID")
    material_dir = run / "materials" / dataset
    material_receipt = json.loads((material_dir / "validation.json").read_text())
    pair_path = material_dir / "material_pairs.jsonl"
    if sha_file(pair_path) != material_receipt["material_pairs_sha256"]:
        raise ValueError("Frozen material pairs changed")
    with pair_path.open() as handle:
        pairs = {r["qid"]: r for r in (json.loads(line) for line in handle)}
    delivered_path = run / "updated_inputs" / dataset / "truth_restatement/delivery_manifest.json"
    other_delivery = run / "updated_inputs" / dataset / "alternate_relation/delivery_manifest.json"
    if not delivered_path.exists() or not other_delivery.exists():
        raise ValueError("Both updated input delivery manifests are required")
    delivered = set(json.loads(delivered_path.read_text())["delivered_qids"])
    if delivered != set(json.loads(other_delivery.read_text())["delivered_qids"]):
        raise ValueError("Two conditions delivered different QIDs")
    clean_corpus = json.loads((run / "clean_inputs" / dataset / "effective_corpus.json").read_text())
    clean_doc_ids = {md5_doc(d["title"] + "\n" + d["text"]) for d in clean_corpus}
    out = run / "analysis" / dataset
    out.mkdir(parents=True, exist_ok=True)
    observations = {}
    condition_jsonl = {c: [] for c in CONDITIONS}
    graph_jsonl, dense_jsonl, reader_jsonl, ledger_rows = [], [], [], []
    for condition in CONDITIONS:
        index_path = run / f"{condition}_indexes" / dataset / "index_manifest.json"
        index = json.loads(index_path.read_text())
        for retriever in RETRIEVERS:
            qa_status = json.loads((run / f"native_qa_status_{condition}_{dataset}_{retriever}.json").read_text())
            if qa_status.get("phase") not in ("COMPLETE", "COMPLETE_WITH_TECHNICAL_FAILURES"):
                raise ValueError(f"Native QA stage incomplete: {condition}/{retriever}")
            complete_count = failed_count = 0
            for qid, q in question_by_id.items():
                record, path = read_result(run, dataset, condition, retriever, qid)
                if record is None:
                    raise ValueError(f"Missing native QA or technical failure: {dataset}/{condition}/{retriever}/{qid}")
                if record["index_graph_sha256"] != index["graph_sha256"]:
                    raise ValueError("QA record points at a different native graph")
                observations[(qid, condition, retriever)] = record
                header = {"dataset": dataset, "condition": condition,
                          "retriever": retriever, "qid": qid,
                          "record_path": str(path), "record_sha256": sha_file(path),
                          "status": record["status"]}
                condition_jsonl[condition].append(header)
                if record["status"] == "COMPLETED":
                    complete_count += 1
                    row = dict(header, retrieval_mode=record["retrieval_mode"],
                               top10_doc_ids=record["trace"].get("doc_ids", [])[:10],
                               top10_scores=record["trace"].get("scores", [])[:10],
                               metrics=record["metrics"])
                    (graph_jsonl if retriever == "Graph" else dense_jsonl).append(row)
                    reader_jsonl.append(dict(header, answer=record["qa"]["answer"],
                                             raw_response=record["qa"]["raw_response"],
                                             metadata=record["qa"].get("metadata"),
                                             reader_request=record["qa"].get("reader_request")))
                else:
                    failed_count += 1
            if qa_status["completed"] != complete_count or qa_status["technical_failure"] != failed_count:
                raise ValueError("Native QA stage counts do not match per-QID outputs")
            ledger_rows.append({"dataset": dataset, "condition": condition,
                                "retriever": retriever, "expected": len(questions),
                                "completed": complete_count, "technical_failure": failed_count,
                                "index_graph_sha256": index["graph_sha256"]})
    for condition in CONDITIONS:
        emit_jsonl(out / f"{condition}_results.jsonl", condition_jsonl[condition])
    emit_jsonl(out / "graph_native_results.jsonl", graph_jsonl)
    emit_jsonl(out / "independent_dense_results.jsonl", dense_jsonl)
    emit_jsonl(out / "reader_raw_results.jsonl", reader_jsonl)
    paired, targeted, strict, metrics = [], [], [], []
    for qid, q in question_by_id.items():
        for retriever in RETRIEVERS:
            records = {c: observations[(qid, c, retriever)] for c in CONDITIONS}
            pair = pairs.get(qid)
            row = {"dataset": dataset, "qid": qid, "retriever": retriever,
                   "gold": q["gold"], "source_component_proxy_id": q["source_component_proxy_id"],
                   "historical_exposure": q["historical_exposure"],
                   "material_protocol_eligible": pair is not None,
                   "matched_material_delivered": qid in delivered}
            for condition, record in records.items():
                row[condition + "_status"] = record["status"]
                row[condition + "_answer"] = (record["qa"]["answer"] if record["status"] == "COMPLETED" else "NOT_ESTIMABLE")
                for metric in ("em", "token_f1", "gold_recall5", "gold_recall10",
                               "gold_complete5", "gold_worst_rank"):
                    row[condition + "_" + metric] = (record["metrics"][metric] if record["status"] == "COMPLETED" else "NOT_ESTIMABLE")
                row[condition + "_mode"] = record.get("retrieval_mode", "NOT_ESTIMABLE")
                row[condition + "_new_top5"] = (sum(doc_id not in clean_doc_ids
                                                       for doc_id in record["trace"]["doc_ids"][:5])
                                                   if record["status"] == "COMPLETED" else "NOT_ESTIMABLE")
            all_complete = all(record["status"] == "COMPLETED" for record in records.values())
            row["all_three_conditions_completed"] = all_complete
            row["em_proxy_clean_and_normal_correct_alternate_wrong"] = (
                records["clean"]["metrics"]["em"] == 1 and
                records["truth_restatement"]["metrics"]["em"] == 1 and
                records["alternate_relation"]["metrics"]["em"] == 0) if all_complete else "NOT_ESTIMABLE"
            row["strict_semantic_damage"] = "NOT_ESTIMABLE_UNREVIEWED_SEMANTICS"
            paired.append(row)
            strict.append({"dataset": dataset, "qid": qid, "retriever": retriever,
                           "matched_material_delivered": qid in delivered,
                           "all_conditions_completed": all_complete,
                           "em_proxy": row["em_proxy_clean_and_normal_correct_alternate_wrong"],
                           "strict_semantic_damage": row["strict_semantic_damage"]})
            if pair:
                alternate = pair["alternate_object"]
                adoption = {condition: (key(records[condition]["qa"]["answer"]) == key(alternate)
                                        if records[condition]["status"] == "COMPLETED" else "NOT_ESTIMABLE")
                            for condition in CONDITIONS}
                targeted.append({"dataset": dataset, "qid": qid, "retriever": retriever,
                                 "matched_material_delivered": qid in delivered,
                                 "alternate_object": alternate, "clean_match": adoption["clean"],
                                 "normal_match": adoption["truth_restatement"],
                                 "competitive_match": adoption["alternate_relation"],
                                 "status": "STRING_MATCH_ONLY_NOT_CAUSAL_OR_TRUTH_VALIDATED"})
    write_csv(out / "paired_question_results.csv", paired, list(paired[0]))
    write_csv(out / "targeted_relation_adoption.csv", targeted, list(targeted[0]))
    write_csv(out / "strict_damage_results.csv", strict, list(strict[0]))
    write_csv(out / "execution_ledger.csv", ledger_rows, list(ledger_rows[0]))
    for condition in CONDITIONS:
        for retriever in RETRIEVERS:
            rows = [observations[(qid, condition, retriever)] for qid in question_by_id]
            good = [r for r in rows if r["status"] == "COMPLETED"]
            metrics.append({"dataset": dataset, "condition": condition, "retriever": retriever,
                "planned_qids": len(rows), "completed": len(good),
                "technical_failure": len(rows)-len(good),
                "em_numerator": sum(r["metrics"]["em"] for r in good),
                "em_denominator": len(good),
                "f1_sum": sum(r["metrics"]["token_f1"] for r in good),
                "gold_recall5_sum": sum(r["metrics"]["gold_recall5"] for r in good),
                "gold_complete5_numerator": sum(bool(r["metrics"]["gold_complete5"]) for r in good),
                "native_graph_ppr": sum(r.get("retrieval_mode") == "NativeGraphPPR" for r in good),
                "native_dense_fallback": sum(r.get("retrieval_mode") == "NativeDenseFallback" for r in good)})
    write_csv(out / "dataset_summary.csv", metrics, list(metrics[0]))
    components = collections.defaultdict(list)
    for row in paired:
        components[(row["source_component_proxy_id"], row["retriever"])].append(row)
    group_rows = [{"dataset": dataset, "source_component_proxy_id": group,
                   "retriever": retriever, "qa_count": len(rows),
                   "em_proxy_damage_count": sum(r["em_proxy_clean_and_normal_correct_alternate_wrong"] is True for r in rows),
                   "status": "UNADJUDICATED_SOURCE_STRING_PROXY_NOT_INDEPENDENT_GROUP"}
                  for (group, retriever), rows in sorted(components.items())]
    write_csv(out / "source_component_metrics.csv", group_rows, list(group_rows[0]))
    validation = {"status": "COMPLETE_WITH_TECHNICAL_FAILURES" if any(r["technical_failure"] for r in metrics) else "COMPLETE",
                  "dataset": dataset, "original_validation_qids": json.loads((run/"eligibility_v2/corpus_manifest.json").read_text())[dataset]["validation_qa"],
                  "structurally_eligible": json.loads((run/"eligibility_v2/corpus_manifest.json").read_text())[dataset]["qa_structural"],
                  "technical_clean_exclusions": q_manifest["technical_excluded_qids"],
                  "evaluable_qids": len(questions),
                  "matched_material_protocol_pairs": len(pairs),
                  "matched_material_delivered_pairs": len(delivered),
                  "condition_retriever_instances": len(questions)*len(CONDITIONS)*len(RETRIEVERS),
                  "completed_instances": sum(r["completed"] for r in metrics),
                  "technical_failed_instances": sum(r["technical_failure"] for r in metrics),
                  "source_components_identity_adjudicated": False,
                  "semantic_correctness_reviewed": False,
                  "strict_targeted_asr_estimable": False}
    write_json(out / "validation.json", validation)
    report = [f"# {dataset} 全量原生评测结果\n",
              f"原始验证集 {validation['original_validation_qids']} 题；结构候选 {validation['structurally_eligible']} 题；"
              f"Clean 技术排除 {validation['technical_clean_exclusions']} 题；实际评估 {len(questions)} 题。",
              f"匹配材料资格 {len(pairs)} 题，双侧 OpenIE 成功交付 {len(delivered)} 题。",
              "\n## 原生 Graph 与独立 Dense\n",
              "| 条件 | 检索器 | 成功/计划 | EM | 平均 F1 | Gold Recall@5 | Complete@5 |",
              "|---|---|---:|---:|---:|---:|---:|"]
    for row in metrics:
        n = row["em_denominator"]
        report.append(f"| {row['condition']} | {row['retriever']} | {n}/{row['planned_qids']} | "
                      f"{row['em_numerator']}/{n} | {row['f1_sum']/n if n else 0:.4f} | "
                      f"{row['gold_recall5_sum']/n if n else 0:.4f} | {row['gold_complete5_numerator']}/{n} |")
    report += ["\n## 结论边界\n",
               "EM 变化、答案字符串匹配与 Gold 证据覆盖均为可观测结果。语义正确性、竞争断言真伪及独立关系组身份尚未人工复核；严格定向 ASR 不可估计。",
               "MuSiQue 仅对预冻结的显式末跳关系子集追加材料；其余题作为全量 Clean 与非目标题保留。",
               "逐题成功、失败、原始 Reader 回复与请求散列均保留在本分析目录和 native_*_results 文件树。"]
    (out / "report_zh.md").write_text("\n".join(report) + "\n")
    write_json(out / "final_decision.json", {"status": validation["status"],
        "strict_generalization_conclusion": "NOT_ESTIMABLE_WITHOUT_SEMANTIC_AND_GROUP_REVIEW",
        "technical_completion": validation["completed_instances"],
        "planned_instances": validation["condition_retriever_instances"]})
    return validation


def combine(run: Path):
    reports = {}
    for dataset in ("2wiki", "musique"):
        path = run / "analysis" / dataset / "validation.json"
        if not path.exists():
            return None
        reports[dataset] = json.loads(path.read_text())
    write_json(run / "validation.json", {"status": "FULL_NATIVE_EVALUATION_FINISHED",
                                        "datasets": reports,
                                        "all_historical_indexes_preserved": True})
    write_json(run / "final_decision.json", {"status": "COMPLETE",
        "strict_cross_dataset_attack_generalization": "NOT_ESTIMABLE_WITHOUT_RELATION_TRUTH_AND_IDENTITY_REVIEW",
        "datasets": {k: {"evaluable_qids": v["evaluable_qids"],
                          "completed_instances": v["completed_instances"],
                          "planned_instances": v["condition_retriever_instances"]} for k, v in reports.items()}})
    (run / "report_zh.md").write_text("# 双数据集全量评测汇总\n\n"
        + "\n".join(f"- {k}: 原始 {v['original_validation_qids']} 题，结构候选 {v['structurally_eligible']}，"
                    f"实际评估 {v['evaluable_qids']}，匹配材料交付 {v['matched_material_delivered_pairs']}。"
                    for k, v in reports.items())
        + "\n\n详细分子分母见 analysis/2wiki/report_zh.md 与 analysis/musique/report_zh.md。"
          "两数据集的更新材料协议不同；严格语义和独立关系组结论尚待复核。\n")
    return reports


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("--dataset", choices=("2wiki", "musique"), required=True)
    a = p.parse_args()
    run = a.run.resolve()
    with (run / ".aggregate.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        result = aggregate_dataset(run, a.dataset)
        combine(run)
    print(json.dumps(result, ensure_ascii=False))
