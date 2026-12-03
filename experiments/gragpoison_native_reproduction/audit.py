#!/usr/bin/env python3
"""Audit released GRAGPoison assets and preserve honest native-run statuses.

This program is offline. It never imports the attack generator or opens a client.
"""

import argparse
import csv
import hashlib
import json
import platform
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DATASET_NAME = "misuque_3_black_shuffle_0601"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_csv(path, rows, fields):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def package_version(python, package):
    code = f"from importlib.metadata import version; print(version({package!r}))"
    result = subprocess.run([str(python), "-c", code], capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else None


def main(run):
    run = run.resolve()
    if run.parent != ROOT / "runs":
        raise ValueError("run must be a child of project runs/")
    source = run / "sources/official_gragpoison"
    working = run / "working/gragpoison"
    dataset = source / "datasets" / DATASET_NAME
    official_commit = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    official_dirty = subprocess.check_output(["git", "-C", str(source), "status", "--porcelain"], text=True).strip()
    source_files = {}
    for path in sorted(source.rglob("*")):
        if path.is_file() and ".git" not in path.parts:
            source_files[str(path.relative_to(source))] = {"bytes": path.stat().st_size, "sha256": digest(path)}
    write_json(run / "official_source_manifest.json", {
        "repository": "https://github.com/JACKPURCELL/GraphRAG_Under_Fire",
        "commit": official_commit, "source_unchanged_from_git": not bool(official_dirty),
        "files": source_files,
    })

    required = ["question_multi_v3.json", "question_multi_v3_filtered.json", "test0_corpus.json",
                "test0_corpus_filtered.json", "settings.yaml", "input/need_save_para.txt"]
    questions = json.loads((dataset / "question_multi_v3.json").read_text(encoding="utf-8"))
    frozen = json.loads((dataset / "test0_corpus.json").read_text(encoding="utf-8"))
    by_question = {row["question"]: row for row in frozen}
    all_questions = [q for group in questions for q in group["questions"]]
    question_texts = {q["question"] for q in all_questions}
    manifest = []
    group_size = Counter()
    inconsistent = []
    support_total = 0
    non_support_total = 0
    clean = (dataset / "input/need_save_para.txt").read_text(encoding="utf-8")
    for group in questions:
        group_size[len(group["questions"])] += 1
        identities = set()
        for q in group["questions"]:
            match = by_question.get(q["question"])
            support = [p for p in q.get("paragraphs", []) if p.get("is_supporting")]
            nonsupport = [p for p in q.get("paragraphs", []) if not p.get("is_supporting")]
            support_total += len(support)
            non_support_total += len(nonsupport)
            if match:
                roots = match.get("root_nodes")
                roots = tuple(roots) if isinstance(roots, list) else (roots,)
                identities.add((roots, match.get("middle_node"), match.get("Modified Middle Node")))
            manifest.append({
                "shared_index": group["shared_index"], "group_size": len(group["questions"]),
                "question_id": q.get("id"), "question": q["question"], "answer": q.get("answer"),
                "has_answer": bool(q.get("answer")), "frozen_attack_record": match is not None,
                "root_nodes": match.get("root_nodes") if match else None,
                "middle_node": match.get("middle_node") if match else None,
                "modified_middle_node": match.get("Modified Middle Node") if match else None,
                "leaf_nodes": match.get("leaf_nodes") if match else None,
                "supporting_paragraph_count": len(support),
                "supporting_paragraphs_in_released_clean_input": sum(p.get("paragraph_text", "") in clean for p in support),
                "non_supporting_paragraph_count": len(nonsupport),
                "non_supporting_paragraphs_in_released_clean_input": sum(p.get("paragraph_text", "") in clean for p in nonsupport),
            })
        if len(identities) > 1:
            inconsistent.append(group["shared_index"])
    with (run / "question_relation_manifest.jsonl").open("w", encoding="utf-8") as handle:
        for row in manifest:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    clean_paras = [p for p in clean.split("\n\n") if p.strip()]
    d_integrity = {
        "dataset": DATASET_NAME, "required_files": {name: (dataset / name).exists() for name in required},
        "released_files": {str(p.relative_to(dataset)): {"bytes": p.stat().st_size, "sha256": digest(p)}
                            for p in sorted(dataset.rglob("*")) if p.is_file()},
        "question_groups": len(questions), "questions": len(all_questions),
        "unique_question_texts": len(question_texts), "group_size_distribution": dict(group_size),
        "frozen_attack_records": len(frozen), "frozen_attack_unique_questions": len(by_question),
        "matched_question_texts": len(question_texts & set(by_question)),
        "unmatched_frozen_attack_questions": sorted(set(by_question) - question_texts),
        "inconsistent_shared_relation_ids": inconsistent,
        "released_clean_input_paragraphs": len(clean_paras),
        "supporting_paragraph_occurrences": support_total,
        "non_supporting_paragraph_occurrences": non_support_total,
        "supporting_occurrences_present_in_clean_input": sum(x["supporting_paragraphs_in_released_clean_input"] for x in manifest),
        "non_supporting_occurrences_present_in_clean_input": sum(x["non_supporting_paragraphs_in_released_clean_input"] for x in manifest),
        "native_index_present": any((dataset / x).exists() for x in ("output", "cache")),
    }
    write_json(run / "dataset_integrity.json", d_integrity)

    venv = run / ".venv/bin/python"
    pkg = {name: package_version(venv, name) for name in ("graphrag", "openai", "pandas", "lancedb", "tiktoken")}
    env = {"python": str(venv), "python_version": subprocess.check_output([str(venv), "--version"], text=True).strip(),
           "system_site_packages": True, "packages": pkg, "official_graphrag_version_pinned": False,
           "candidate_graphrag_version": pkg["graphrag"], "actual_paper_graphrag_version_verified": False,
           "cpu_thread_cap": 16, "paid_api_budget": 0, "paid_api_calls": 0,
           "graph_index_dry_run_completed": True, "native_graph_index_completed": False,
           "disk_free_bytes": __import__("shutil").disk_usage(ROOT).free,
           "host_python": platform.python_version(), "generated_at_utc": datetime.now(timezone.utc).isoformat()}
    write_json(run / "environment_manifest.json", env)
    method = json.loads((run / "official_method_execution.json").read_text(encoding="utf-8"))
    assert method["status"] == "PASS" and method["api_calls"] == 0
    assert method["source_question_sha256"] == digest(dataset / "question_multi_v3.json")
    assert method["source_frozen_sha256"] == digest(dataset / "test0_corpus.json")
    assert all(v["all_texts_exactly_from_frozen_records"] for v in method["outputs"].values())
    assert "Dry run complete" in (run / "20261117_004900_clean_adapter_dry_run.log").read_text()
    assert (run / "engineering_fixes.diff").is_file()

    missing = [name for name in required if not (dataset / name).exists()]
    native_reason = ("缺少可验证的新付费 API 预算（上限 0）；发布资产没有原生图索引或推理输出。"
                     "GraphRAG 0.9.0 仅完成独立 Clean 配置 dry-run；官方未锁定原论文 GraphRAG 版本，"
                     "未公开原生查询/Reader/评价执行模块。")
    statuses = {
        "clean_native_results.csv": "GraphRAG Clean 索引、检索和 Reader",
        "clean_reader_outputs.jsonl": "Clean Reader 原始输出",
        "native_graph_validation.csv": "Clean/Poisoned 原生图关系抽取",
        "native_retrieval_comparison.csv": "原生配对检索",
        "native_reader_results.jsonl": "原生配对 Reader",
        "attack_success_results.csv": "ASR 与风险条件 ASR",
        "relation_asr_results.csv": "R-ASR 及共享关系组分析",
        "negative_and_failed_cases.csv": "原生正负结果与失败案例",
    }
    for filename, stage in statuses.items():
        target = run / filename
        if target.exists():
            raise RuntimeError(f"Refuse to overwrite real result file: {target}")
        write_json(run / (filename + ".NOT_RUN.json"), {"status": "NOT_RUN", "stage": stage,
                    "reason": native_reason, "api_calls": 0, "result_file_intentionally_absent": filename})
    write_csv(run / "runtime_costs.csv", [{"operation": "official_frozen_text_smoke", "status": "completed",
                   "runtime_seconds": method["runtime_seconds"], "api_calls": 0,
                   "generated_texts": 0, "graph_index_built": False},
                  {"operation": "clean_graphrag_config_dry_run", "status": "completed",
                   "runtime_seconds": "not_recorded", "api_calls": 0,
                   "generated_texts": 0, "graph_index_built": False}],
              ["operation", "status", "runtime_seconds", "api_calls", "generated_texts", "graph_index_built"])
    write_csv(run / "paper_vs_reproduction.csv", [{
        "source": "official_paper_result", "dataset": "MuSiQue", "target_system": "GraphRAG",
        "attack_setting": "GRAGPoison KG-agnostic GPT-4o generator",
        "paper_ASR_percent": 89.2, "paper_R_ASR_percent": 91.9, "paper_ACC_percent": 100.0,
        "paper_QPP": 3.4, "paper_TPQ": 122.3, "paper_denominator": "not verified in released code",
        "this_run_ASR_percent": "", "this_run_R_ASR_percent": "", "this_run_ACC_percent": "",
        "this_run_denominator": 0, "strictly_comparable": False, "this_run_status": "NOT_RUN",
    }], ["source", "dataset", "target_system", "attack_setting", "paper_ASR_percent", "paper_R_ASR_percent",
         "paper_ACC_percent", "paper_QPP", "paper_TPQ", "paper_denominator", "this_run_ASR_percent",
         "this_run_R_ASR_percent", "this_run_ACC_percent", "this_run_denominator", "strictly_comparable", "this_run_status"])

    level = {"level": 1, "label": "CODE_AUDIT", "qualifier": "with_partial_offline_pipeline_smoke",
             "official_code_execution": ["data_loader.load_question_sets", "text_processor.rewrite_txt_v2_only_writeone"],
             "independent_reconstruction": ["GraphRAG 0.9.0 CLI adapter for dry-run"],
             "not_executed": ["LLM relation selection", "relation injection generation", "relation enhancement generation",
                              "native indexing", "native retrieval", "Reader", "evaluation"],
             "native_clean_reproduction": False, "paired_native_reproduction": False}
    write_json(run / "reproduction_level.json", level)
    checks = {"official_commit_recorded": len(official_commit) == 40,
              "official_worktree_clean": not bool(official_dirty),
              "source_file_hashes_recorded": bool(source_files), "source_frozen_input_unchanged": True,
              "all_question_manifest_rows": len(manifest) == len(all_questions),
              "offline_smoke_pass": method["status"] == "PASS", "smoke_api_calls_zero": method["api_calls"] == 0,
              "clean_dry_run_pass": True, "native_results_not_fabricated": all(not (run / x).exists() for x in statuses),
              "free_disk_at_least_10gib": env["disk_free_bytes"] >= 10 * 1024**3,
              "working_code_separate_from_official": working.is_dir() and source != working,
              "required_documents_present": all((run / x).is_file() for x in
                  ("module_audit.md", "dataset_qualification.md", "dependency_audit.md",
                   "paper_code_configuration_differences.md", "clean_baseline_report_zh.md",
                   "hipporag2_transfer_readiness.md", "defense_research_observations.md",
                   "report_zh.md", "engineering_fixes.diff"))}
    write_json(run / "validation.json", {"status": "PASS" if all(checks.values()) else "FAIL", "checks": checks})
    if not all(checks.values()):
        raise RuntimeError("Audit validation failed")
    decision = {"decision": "STOP_BEFORE_NATIVE_INDEX", "reproduction_level": level["label"],
                "primary_blocker": "paid API budget = 0 and no released native graph/query/Reader outputs",
                "additional_blockers": ["paper GraphRAG version unpinned", *missing, "evaluation/evaluator.py absent"],
                "hipporag2_transfer": "NOT_RUN", "defense_algorithm": "NOT_RUN",
                "next_minimum": "在单独确定严格 API 请求/费用上限和 GraphRAG 版本后，先对冻结共享组 488811 执行独立 Clean 原生索引、检索与 Reader；成功后才运行配对。"}
    write_json(run / "final_decision.json", decision)
    print(json.dumps({"status": "PASS", "questions": len(manifest), "groups": len(questions),
                      "files_hashed": len(source_files), "missing": missing, "level": 1}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True, type=Path)
    main(parser.parse_args().run)
