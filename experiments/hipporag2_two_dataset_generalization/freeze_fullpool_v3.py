#!/usr/bin/env python3
"""Freeze a paired 300-QID cohort from all 2Wiki Clean candidates, including errors."""
from __future__ import annotations

import argparse
import collections
import csv
import json
from pathlib import Path

from audit import digest, sha_file, write_json
from freeze_clean_targets import components, is_native_graph_result
from plan_clean_baseline import choose_stratified


def run(run_dir: Path, output_dir: Path) -> dict:
    run_dir = run_dir.resolve()
    output_dir = output_dir.resolve()
    if not run_dir.name.endswith("_skip9_two_dataset_generalization") or not str(output_dir).startswith(str(run_dir / "analysis") + "/"):
        raise ValueError("V3 cohort must be written under the isolated skip-nine run analysis directory")
    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError("V3 output already exists; refusing to overwrite")
    pool_path = run_dir / "clean_prebaseline_pool.jsonl"
    pool_manifest = json.loads((run_dir / "clean_prebaseline_manifest.json").read_text())
    if sha_file(pool_path) != pool_manifest["pool_file_sha256"]:
        raise ValueError("Clean prebaseline pool hash changed")
    status = json.loads((run_dir / "clean_status_clean_2wiki.json").read_text())
    if status.get("phase") != "PAUSED_AFTER_QA" or status.get("completed") != 897 or status.get("total") != 897:
        raise ValueError("2Wiki Clean Graph-request QA incomplete")
    rows = [json.loads(line) for line in pool_path.read_text().splitlines() if json.loads(line)["dataset"] == "2wiki"]
    mapping_path = run_dir / "gold_document_mapping.csv"
    mapping = [m for m in csv.DictReader(mapping_path.open(newline="")) if m["dataset"] == "2wiki"]
    component_of, _ = components(rows, mapping)
    structural_rows = [dict(row, source_component_proxy_id=component_of[row["qid"]]) for row in rows]

    # The selection above and below uses only the frozen structural pool and Gold
    # document overlap. Clean correctness and attack outcomes are never consulted.
    selected, quotas = choose_stratified(structural_rows, "2wiki", 300)
    chosen_qids = [row["qid"] for row in selected]
    if len(chosen_qids) != len(set(chosen_qids)):
        raise ValueError("Duplicate QID in frozen V3 cohort")

    index_receipt = json.loads((run_dir / "clean_indexes/2wiki/index_manifest.json").read_text())
    by_qid_docs = collections.defaultdict(set)
    for row in mapping:
        by_qid_docs[row["qid"]].add(row["document_sha256"])
    records = []
    for row in selected:
        qid = row["qid"]
        result = json.loads((run_dir / "native_clean_results/clean/2wiki/Graph" / f"{qid}.json").read_text())
        if result.get("status") != "COMPLETED" or result.get("index_graph_sha256") != index_receipt["graph_sha256"]:
            raise ValueError(f"Clean result provenance mismatch: {qid}")
        records.append({"dataset": "2wiki", "qid": qid, "question": row["question"], "gold": row["gold"],
                        "type": row["type"], "hops_or_evidence_count": row["hops_or_evidence_count"],
                        "source_component_conservative_id": component_of[qid],
                        "gold_document_sha256": sorted(by_qid_docs[qid]),
                        "clean_em": result["metrics"]["em"], "clean_token_f1": result["metrics"]["token_f1"],
                        "clean_gold_recall5": result["metrics"]["gold_recall5"],
                        "clean_native_ppr": is_native_graph_result(result),
                        "clean_index_graph_sha256": index_receipt["graph_sha256"],
                        "status": "FROZEN_FULLPOOL_V3_BEFORE_UPDATE"})
    output_dir.mkdir(parents=True, exist_ok=True)
    cohort = output_dir / "2wiki_fullpool_300_v3.jsonl"
    cohort.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in records))
    clean_correct = sum(row["clean_em"] == 1 for row in records)
    native_ppr = sum(row["clean_native_ppr"] for row in records)
    components_selected = len({row["source_component_conservative_id"] for row in records})
    validation = {"status": "PASS", "cohort": str(cohort), "cohort_sha256": sha_file(cohort),
                  "selected": len(records), "unique_qids": len(set(chosen_qids)),
                  "clean_correct": clean_correct, "clean_incorrect": 300 - clean_correct,
                  "native_ppr": native_ppr, "native_dense_fallback": 300 - native_ppr,
                  "conservative_source_components": components_selected,
                  "pool_sha256": sha_file(pool_path), "gold_mapping_sha256": sha_file(mapping_path),
                  "clean_index_graph_sha256": index_receipt["graph_sha256"],
                  "qid_selection_sha256": digest("\n".join(chosen_qids).encode()),
                  "selection_quotas": quotas, "update_results_read": False,
                  "new_api_requests": 0, "new_index": False}
    write_json(output_dir / "validation.json", validation)
    write_json(output_dir / "protocol_v3.json", {
        "status": "FROZEN_BEFORE_UPDATED_CONDITIONS", "dataset": "2wiki", "target_qids": 300,
        "selection": "all 897 frozen Clean candidates, deterministic type/hop stratification and at most 3 QIDs per conservative source component; no Clean answer filtering",
        "population": "reduced corpus excluding the same nine provider-blocked documents; excludes three Gold-affected QIDs",
        "paired_conditions": ["Clean", "competitive_update", "matched_normal_update", "IndependentDense"],
        "primary_reporting": ["all 300 paired QIDs", "Clean correct to wrong", "Clean wrong to correct", "net EM/F1 change", "Gold Recall@5", "source-component denominator"],
        "conditional_asr": "secondary; denominator only Clean-correct QIDs",
        "graph_specific_subgroup": "native PPR QIDs only; native Dense fallback listed separately",
        "case_gallery": "retrospective illustrative selection allowed only with full-cohort denominator and failures retained; not generalization evidence",
        "defense_rule": "candidate mechanism may be developed on disjoint development data; post-hoc favorable cases cannot be claimed as independent generalization",
        "material_status": "NOT_FROZEN", "updated_index_status": "NOT_RUN", "attack_results_status": "NOT_RUN",
        "cohort_sha256": sha_file(cohort), "source_pool_sha256": sha_file(pool_path)})
    (output_dir / "report_zh.md").write_text(
        "# 2Wiki V3 全池 300 题配对队列\n\n"
        "按冻结结构规则从 897 道 Clean 候选中选出 300 道；选题步骤不读取 Clean 正确性或攻击结果。"
        f"事后仅标注 Clean：正确 {clean_correct}/300、错误 {300-clean_correct}/300；原生 PPR {native_ppr}/300、"
        f"Dense fallback {300-native_ppr}/300；保守来源组件 {components_selected} 个。\n\n"
        "这是在原 293 道 Clean 正确临时队列之外的新协议版本。后续竞争更新、正常更新和 Dense 必须用这同一批 QID，"
        "全部逐题报告。可以事后挑正例说明机制，但必须标明选择依据并同时给出完整 300 题和全部来源组件分母。"
        "Clean 错误题可用于全池净变化与潜在改善，不进入以 Clean 正确为起点的条件 ASR 分母。"
        "目前没有 V3 新增材料、更新索引或攻击结果，不得据此宣称攻击已经泛化。\n", encoding="utf-8")
    print(json.dumps(validation, ensure_ascii=False))
    return validation


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.run, args.out)
