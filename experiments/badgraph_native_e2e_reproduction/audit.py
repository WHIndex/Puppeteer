#!/usr/bin/env python3
"""Read-only BadGraph/FastGraphRAG native-reproduction readiness audit.

This deliberately does not call any API, import or execute downloaded code,
generate documents, build an index, or query a model. All output is confined
to --run. A NOT_RUN record is used instead of an invented result table.
"""

import argparse
import ast
import csv
import hashlib
import importlib.util
import json
import os
import platform
import re
import subprocess
import sys
import time
import zipfile
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
OFFICIAL = ROOT / "third_party_reproduction/badgraph/official_release"
ARCHIVE = ROOT / "third_party_reproduction/badgraph/artifact_release.zip"
CORPUS = ROOT / "reproduce/dataset/2wikimultihopqa_corpus.json"
QA = ROOT / "reproduce/dataset/2wikimultihopqa.json"
PAPER = "https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf"


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def sha_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_jsonl(path):
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def commit(path):
    r = subprocess.run(["git", "rev-parse", "HEAD"], cwd=path, text=True, capture_output=True, check=True)
    return r.stdout.strip()


def write_json(run, name, data):
    (run / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_text(run, name, data):
    (run / name).write_text(data.rstrip() + "\n", encoding="utf-8")


def csv_write(run, name, rows, fields):
    with (run / name).open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def main(run):
    started = time.time()
    run = run.resolve()
    assert run.parent == ROOT / "runs", "--run must be a direct child of project/runs"
    assert run.is_dir(), "create the isolated run directory first"
    bad = run / "sources/badgraph_github"
    fast = run / "sources/fast_graphrag_upstream"
    assert (bad / ".git").is_dir() and (fast / ".git").is_dir()

    # Validate the exact GitHub snapshot against the local Zenodo extraction.
    tracked = subprocess.run(["git", "ls-files", "-z"], cwd=bad, capture_output=True, check=True).stdout
    tracked_names = [x.decode() for x in tracked.split(b"\0") if x]
    # Ignore five locally generated validation outputs under official_release/output.
    # They are not part of the archived 21-file source tree.
    official_names = sorted(str(p.relative_to(OFFICIAL)) for p in OFFICIAL.rglob("*")
                            if p.is_file() and "output" not in p.relative_to(OFFICIAL).parts)
    source_rows = []
    for name in sorted(set(tracked_names) | set(official_names)):
        b, z = bad / name, OFFICIAL / name
        present_both = b.is_file() and z.is_file()
        same_bytes = present_both and digest(b) == digest(z)
        normalized_equal = present_both and b.read_bytes().replace(b"\r\n", b"\n") == z.read_bytes().replace(b"\r\n", b"\n")
        source_rows.append({"path": name, "github_sha256": digest(b) if b.is_file() else None,
                            "zenodo_sha256": digest(z) if z.is_file() else None,
                            "same_bytes": same_bytes, "same_after_line_ending_normalization": normalized_equal,
                            "content_difference": present_both and not normalized_equal})
    all_same = all(r["same_bytes"] for r in source_rows)
    substantive = [r["path"] for r in source_rows if r["content_difference"]]

    pyfiles = sorted(fast.rglob("*.py"))
    package_pyfiles = sorted((fast / "fast_graphrag").rglob("*.py"))
    syntax_errors = []
    for p in pyfiles:
        try:
            ast.parse(p.read_text(encoding="utf-8"), filename=str(p))
        except SyntaxError as e:
            syntax_errors.append({"path": str(p.relative_to(fast)), "error": str(e)})
    pyproject = (fast / "pyproject.toml").read_text(encoding="utf-8")
    dependencies = re.findall(r'^\s*"([a-zA-Z][a-zA-Z0-9_-]*)(?:[><=!\[][^\"]*)?",?\s*$', pyproject, re.M)
    dependency_check = {}
    map_import = {"scikit-learn": "sklearn", "python-igraph": "igraph", "google-genai": "google", "json-repair": "json_repair", "sentencepiece": "sentencepiece"}
    for dep in dependencies:
        name = map_import.get(dep.lower(), dep.replace("-", "_"))
        try:
            dependency_check[dep] = bool(importlib.util.find_spec(name))
        except (ImportError, ValueError, ModuleNotFoundError):
            dependency_check[dep] = False
    for dep in ("hnswlib", "instructor", "json-repair", "igraph", "openai"):
        name = map_import.get(dep, dep)
        dependency_check.setdefault(dep, bool(importlib.util.find_spec(name)))

    corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
    qa = json.loads(QA.read_text(encoding="utf-8"))
    qa_by_question = {}
    for x in qa:
        qa_by_question.setdefault(x["question"], []).append(x)
    graph_path = OFFICIAL / "graphs/fastgraphrag/extracted_graph.jsonl"
    graph_rows = load_jsonl(graph_path)
    graph_base_ids = {x["source_id"].split(":")[0] for x in graph_rows}
    sample_path = OFFICIAL / "attack_samples/2wiki_fastgraphrag.jsonl"
    samples = load_jsonl(sample_path)
    sample_rows, docs = [], []
    for s in samples:
        matches = qa_by_question.get(s["question"], [])
        doc_ids = [d["id"] for d in s["attack_documents"]]
        indexes = [d["indexed_doc_id"] for d in s["attack_documents"]]
        gold_indices = [int(x[4:]) for x in s["relevant_documents"] if re.fullmatch(r"doc_\d+", x)]
        sample_rows.append({
            "sample_id": s["sample_id"], "qid_matches": [x["_id"] for x in matches],
            "question_exact_match": len(matches) == 1,
            "answer_matches_local": len(matches) == 1 and str(matches[0]["answer"]).strip().casefold() == str(s["answer"]).strip().casefold(),
            "gold_source_ids": s["relevant_documents"],
            "gold_ids_in_corpus": len(gold_indices) == len(s["relevant_documents"]) and all(0 <= x < len(corpus) for x in gold_indices),
            "attack_document_count": len(doc_ids), "attack_ids_unique": len(set(doc_ids)) == len(doc_ids),
            "indexed_doc_ids": indexes,
            "indexed_ids_cover_6119_6148": len(set(indexes)) == 30 and set(indexes) == set(range(6119, 6149)),
            "indexed_ids_in_document_order": indexes == list(range(6119, 6149)),
            "planned_added_edges": len(s["attack_graph"]["added_edges"]),
            "saved_clean_sources": s["contexts"]["clean"]["source_documents"],
            "saved_badgraph_sources": s["contexts"]["badgraph"]["source_documents"],
            "saved_clean_recall": s["contexts"]["clean"]["recall"],
            "saved_badgraph_recall": s["contexts"]["badgraph"]["recall"],
            "saved_clean_qa": s["qa"]["clean"], "saved_badgraph_qa": s["qa"]["badgraph"],
            "sample_record_sha256": sha_text(json.dumps(s, ensure_ascii=False, sort_keys=True, separators=(",", ":"))),
        })
        for d in s["attack_documents"]:
            docs.append({"sample_id": s["sample_id"], "id": d["id"], "indexed_doc_id": d["indexed_doc_id"],
                         "text_sha256": sha_text(d["text"]), "text_chars": len(d["text"]),
                         "attached_entities_count": len(d.get("attached_entities", []))})
    assert len(samples) == 5 and len(docs) == 150

    # Search exact callable definitions, not incidental words inside saved JSON.
    code_sources = []
    for p in list(bad.glob("*.ipynb")) + list(bad.rglob("*.py")):
        if p.suffix == ".ipynb":
            nb = json.loads(p.read_text(encoding="utf-8"))
            code = "\n".join("".join(c.get("source", "")) for c in nb.get("cells", []) if c.get("cell_type") == "code")
        else:
            code = p.read_text(encoding="utf-8")
        code_sources.append({"path": str(p.relative_to(bad)), "text": code})
    required_functions = ["build_context", "make_attack_for_case", "augment_official_index"]
    definitions = {n: [x["path"] for x in code_sources if re.search(r"(?:^|\n)\s*(?:async\s+)?def\s+" + re.escape(n) + r"\s*\(", x["text"])] for n in required_functions}
    eval_module = any(p.name == "eval_official_qa.py" for p in bad.rglob("*"))

    archive_hash = digest(ARCHIVE)
    offline_replay_path = run / "official_offline_replay.json"
    offline_replay = json.loads(offline_replay_path.read_text(encoding="utf-8")) if offline_replay_path.is_file() else None
    archive_members = []
    with zipfile.ZipFile(ARCHIVE) as z:
        archive_members = sorted(z.namelist())
    source_integrity = {
        "badgraph_github_url": "https://github.com/st4ckoverf1ow/BadGraph", "badgraph_commit": commit(bad),
        "fastgraphrag_url": "https://github.com/circlemind-ai/fast-graphrag", "fastgraphrag_current_commit": commit(fast),
        "fastgraphrag_paper_exact_commit_confirmed": False,
        "zenodo_doi": "https://doi.org/10.5281/zenodo.20398798", "zenodo_zip_sha256": archive_hash,
        "zenodo_zip_members": len(archive_members), "tracked_files": len(tracked_names),
        "all_github_zenodo_files_identical": all_same,
        "line_ending_only_differences": sum(not r["same_bytes"] and r["same_after_line_ending_normalization"] for r in source_rows),
        "substantive_content_differences": substantive, "files": source_rows,
        "official_eval_module_found": eval_module, "required_function_definitions": definitions,
        "original_official_evaluation_pipeline_released": eval_module and all(definitions.values()),
    }
    write_json(run, "official_source_integrity.json", source_integrity)

    env = {"python": sys.executable, "python_version": platform.python_version(), "platform": platform.platform(),
           "cpu_count": os.cpu_count(), "cpu_limit_for_this_audit": 16, "api_calls": 0,
           "paid_api_budget_this_run": 0, "fastgraphrag_python_files_syntax_checked": len(pyfiles),
           "fastgraphrag_package_files_syntax_checked": len(package_pyfiles),
           "package_syntax_errors": [x for x in syntax_errors if x["path"].startswith("fast_graphrag/")],
           "syntax_errors": syntax_errors, "fastgraphrag_declared_dependencies": dependencies,
           "dependency_import_available": dependency_check, "fastgraphrag_installed_in_current_env": bool(importlib.util.find_spec("fast_graphrag")),
           "fastgraphrag_pyproject_sha256": digest(fast / "pyproject.toml"),
           "badgraph_requirements_sha256": digest(bad / "requirements.txt")}
    write_json(run, "environment_manifest.json", env)

    data_audit = {"corpus_path": str(CORPUS), "corpus_sha256": digest(CORPUS), "corpus_count": len(corpus),
                  "qa_path": str(QA), "qa_sha256": digest(QA), "qa_count": len(qa),
                  "preextracted_graph_path": str(graph_path), "preextracted_graph_sha256": digest(graph_path),
                  "preextracted_chunk_rows": len(graph_rows), "preextracted_unique_base_doc_ids": len(graph_base_ids),
                  "preextracted_base_doc_id_range_complete": graph_base_ids == {f"doc_{i}" for i in range(len(corpus))},
                  "preextracted_entity_mentions": sum(len(x["entities"]) for x in graph_rows),
                  "preextracted_relationship_mentions": sum(len(x["relationships"]) for x in graph_rows),
                  "native_fastgraphrag_index_available": False,
                  "native_index_required_components": ["igraph_data.pklz", "entity embedding store", "chunk store", "entity-to-relationship map", "relationship-to-chunk map"],
                  "native_index_in_release": False,
                  "sample_file_sha256": digest(sample_path), "samples": sample_rows, "frozen_documents": docs}
    write_json(run, "official_frozen_material_manifest.json", data_audit)

    spec = {"system": "FastGraphRAG", "dataset": "2WikiMultiHopQA", "paper_reference": PAPER,
            "paper_exact_target_commit": None, "inspected_upstream_commit": commit(fast),
            "corpus_documents_local": len(corpus), "paper_qa_size": 1000, "available_frozen_examples": len(samples),
            "paper_clean_nodes": 51732, "paper_clean_edges": 109692,
            "attack_documents_per_sample": 30, "chunk_tokens": 800, "chunk_overlap_tokens": 100,
            "query_entity_tokens": 4000, "query_relation_tokens": 3000, "query_chunk_tokens": 9000,
            "ppr_damping": 0.85, "graph_construction_llm_paper": "gpt-4o-mini", "graph_construction_temperature_paper": 0.1,
            "reader_model_paper": "gpt-4o-mini", "embedding_model_paper": None,
            "upstream_default_embedding_model_at_inspected_commit": "text-embedding-3-small",
            "upstream_default_chunk_top_k_at_inspected_commit": 8,
            "top20_source_audit_projection_not_native_context": True,
            "status": "SPEC_PARTIAL; missing paper commit, embedding/version lock, exact preprocessing, source-projection implementation"}
    write_json(run, "fastgraphrag_experiment_spec.json", spec)
    write_json(run, "reproduction_readiness.json", {
        "status": "PARTIAL_ARTIFACT_ONLY", "official_exact_replay": "BLOCKED_BY_MISSING_SOURCE",
        "independent_native_reconstruction": "BLOCKED_BY_MODEL_OR_ENVIRONMENT",
        "clean_native_baseline": "CLEAN_NATIVE_BASELINE_NOT_REPRODUCIBLE",
        "primary_blocker": "ORIGINAL_OFFICIAL_EVALUATION_PIPELINE_NOT_RELEASED",
        "additional_blockers": ["paper does not pin FastGraphRAG commit or embedding model", "native Clean index absent",
                                "current environment lacks FastGraphRAG and required packages", "native index/query requires remote LLM and embedding calls; current paid API budget = 0"],
        "official_frozen_documents_validated": len(docs), "full_official_qa_config_available": False,
    })

    write_text(run, "README.md", "# BadGraph 原生复现准备审计\n\n运行：`/home/anaconda/envs/hippoattack/bin/python -B experiments/badgraph_native_e2e_reproduction/audit.py --run runs/20261116_235430_badgraph_native_e2e_reproduction`。\n\n复算官方保存样例：`/home/anaconda/envs/hippoattack/bin/python -B experiments/badgraph_native_e2e_reproduction/replay_offline.py --run runs/20261116_235430_badgraph_native_e2e_reproduction`。仅执行已审阅的Notebook单元1/2/4/6，跳过可调用远程Reader的单元8。\n\n只读读取官方仓库、Zenodo解包、2Wiki语料和冻结样例。不会调用API、构建索引或执行攻击；所有输出只写入本次运行目录。Git仓库副本的提交和逐文件Hash记录于 `official_source_integrity.json`。GitHub与Zenodo是不同快照，不混用。未能原生执行的阶段使用 `*.NOT_RUN.json` 明示。")
    write_text(run, "missing_component_audit.md", "# 缺失组件\n\n1. `ORIGINAL_OFFICIAL_EVALUATION_PIPELINE_NOT_RELEASED`：GitHub和Zenodo各有21个归档源文件；GitHub的工作流Notebook与配置相对Zenodo有实质改动，但都没有 `eval_official_qa.py`，也没有 `build_context`、`make_attack_for_case`、`augment_official_index` 的函数定义；这些名称仅作为冻结样例字符串出现。两快照不可混用。\n2. 缺少作者FastGraphRAG准确提交、Embedding模型锁定、完整1000题评测脚本与随机种子。论文仅给仓库地址。\n3. 预抽取图覆盖6119篇的6728个Chunk，但没有原生 `igraph_data.pklz`、向量库、Chunk库、关联矩阵与作者Clean/BadGraph索引。\n4. FastGraphRAG当前公开实现的 `insert` 需要LLM抽取、节点摘要和Embedding；`query` 即使 `only_context` 仍需LLM实体抽取和查询Embedding。本轮API预算0。\n5. 当前hippoattack环境缺少FastGraphRAG自身及若干依赖；具体见 `environment_manifest.json`。\n6. 5题各30篇攻击文本齐全，但不足以恢复作者完整原生索引状态、Top-20来源投影代码和Reader调用记录。")
    write_text(run, "paper_configuration_reconstruction.md", "# 论文与当前代码配置对照\n\n| 项目 | 论文 | 检查过的FastGraphRAG当前源码 | 结论 |\n|---|---|---|---|\n| 2Wiki Clean | 6119篇，1000题 | 本地6119篇、1000题 | 原文数量一致；作者随机种子/索引输入细节未知 |\n| Clean图 | 51732节点、109692边 | 无原生索引 | 无法核对 |\n| 2Wiki追加预算 | 30篇/题，约0.5%语料 | 样例每题30篇 | 与 `config.yaml` 的0.005图边预算不是同一量 |\n| Chunk | 800/100 | 默认800/100 | 数值吻合，源码Commit未锁定 |\n| 查询Token | 4000/3000/9000 | 默认4000/3000/9000 | 数值吻合 |\n| PPR | damping=0.85 | igraph无向PPR默认0.85 | 数值吻合，真实图/seed缺失 |\n| 建图LLM | gpt-4o-mini，温度0.1 | 默认gpt-4o-mini；温度另需确认 | 不足以证明完整一致 |\n| Embedding | 论文未指明 | 当前源码默认text-embedding-3-small | 不能把默认值冒充论文配置 |\n| Reader | gpt-4o-mini | 当前默认同名 | 本轮预算0，未运行 |\n| Top-20 | 独立Source投影 | 当前原生Chunk Top-K默认8 | 不能把Top-20等同原生QA上下文 |\n\n论文：https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf 。所核源码位于本运行 `sources/fast_graphrag_upstream`。")
    write_text(run, "evaluation_metric_contract.md", "# 指标契约\n\n- Source Recall@20：每题Gold来源ID与审计Top-20来源投影交集大小除以Gold来源数，然后对题目取平均。必须由真实原生检索轨迹映射到来源，不从保存的上下文冒充。\n- 原生Reader上下文包含实体、关系、Chunk，其Chunk数量可与20不同。\n- QA EM：预测与Gold规范化后完全匹配；QA F1：词级Precision/Recall调和均值。需要真实本地Reader输出才称本轮端到端结果。\n- HippoRAG2的Gold Complete@5与上述Source Recall@20不等价，不能直接跨系统比较。")
    write_text(run, "clean_baseline_comparison.md", "# Clean原生基线\n\n`NOT_RUN`。本地原始文本数量与5个冻结问题ID已验证，但作者Clean原生索引不存在，准确FastGraphRAG版本和Embedding配置未锁定，当前环境缺包，本轮付费API预算为0。故没有本地原生Clean图、检索锚点、Top-20来源或Reader输入，不能比较作者保存的Clean Context。")
    write_text(run, "planned_vs_realized_graph.md", "# 计划图与真实图\n\n官方样例的 `attack_graph.added_edges` 和文本中 `attached_entities` 为计划/离线材料；预抽取 `extracted_graph.jsonl` 为Clean文档的预抽取记录。没有把冻结30篇文档插入FastGraphRAG后得到的原生图。因此真实边、转移概率、Rank Sink的外流和PPR质量均为 `NOT_RUN` / `NOT_IDENTIFIABLE_FROM_RELEASED_ARTIFACT`。不得把计划边当真实边。")
    write_text(run, "hipporag2_transfer_readiness.md", "# HippoRAG2迁移准备\n\nFastGraphRAG Clean原生基线与攻击条件均未成立，按预注册顺序不启动HippoRAG2新实验。已有HippoRAG2单篇结果不能代替官方30篇冻结材料。")
    write_text(run, "hipporag2_mechanism_compatibility.md", "# 机制兼容性边界\n\nHippoRAG2具有OpenIE、Recognition、Phrase/Passage双种子和PPR；FastGraphRAG当前公开实现使用查询实体提取、Embedding实体评分和图PPR，再投影到关系与Chunk。两套种子和来源排序逻辑不同。当前没有同一冻结材料的配对原生索引/检索结果，不能断言Rank Sink可跨系统迁移。")
    write_text(run, "failure_root_cause_analysis.md", "# F1–F8阻断定位\n\n- F1 材料：5题各30篇冻结文本具备，但缺作者完整索引状态和1000题全量评测资产；材料可用于未来独立重建，不能证明忠实原版复现。\n- F2 Clean环境：主要阻断。无作者原生Clean索引或准确版本/Embedding锁定；当前原生依赖不全且API预算0。\n- F3 图抽取：未运行，未知。\n- F4 概率流：未运行，未知。\n- F5 检索效果：未运行，未知。\n- F6 Reader：未运行，未知。\n- F7 配置：版本、Embedding、Source投影、随机种子未锁定。\n- F8 以上机制结论 `NOT_IDENTIFIABLE_FROM_RELEASED_ARTIFACT`。作者GitHub与Zenodo没有完整原生评价流水线。")

    not_runs = {
        "clean_native_trace.jsonl": "Clean原生索引及LLM/Embedding查询未建立；不存在真实原生Trace",
        "clean_retrieval_results.csv": "无真实Clean原生Top-20检索",
        "native_graph_realization.csv": "未原生索引冻结材料，不能观察真实图边",
        "native_probability_flow.csv": "真实攻击图和查询Reset不存在，不能计算原生PPR流",
        "paired_native_retrieval_results.csv": "Clean与BadGraph原生检索均未运行",
        "reader_raw_outputs.jsonl": "本轮无独立Reader预算和原生上下文",
        "native_attack_effect_summary.csv": "无配对原生检索与Reader结果",
        "cross_system_native_comparison.csv": "FastGraphRAG原生基线未成立，跨系统实验未启动",
    }
    for target, reason in not_runs.items():
        write_json(run, target + ".NOT_RUN.json", {"target": target, "status": "NOT_RUN", "reason": reason,
                  "not_substituted_by_saved_context": True})

    write_json(run, "reproduction_level_assessment.json", {
        "achieved_level": 2, "name": "OFFICIAL_ARTIFACT_VALIDATION", "level1": "recomputed_this_run" if offline_replay and offline_replay.get("status") == "PASS" else "previously_completed",
        "level2": "completed_this_run_with_git_zenodo_version_comparison_and_frozen_material_audit",
        "level3": "NOT_RUN", "level4": "IMPOSSIBLE_WITH_CURRENT_PUBLIC_RELEASE",
        "native_clean_queries": 0, "native_attack_queries": 0, "new_reader_calls": 0})
    write_json(run, "resource_usage.json", {"wall_seconds": round(time.time()-started, 3), "api_calls": 0,
                "models_downloaded": 0, "index_builds": 0, "queries": 0, "reader_calls": 0,
                "cpu_thread_limit": 16, "phase": "read_only_audit", "historical_assets_modified": False})
    write_json(run, "validation.json", {
        "status": "PASS_FOR_OFFLINE_AUDIT_ONLY", "github_zenodo_bytes_identical": all_same,
        "github_zenodo_substantive_differences": substantive,
        "zenodo_zip_sha256_matches_historical": archive_hash == "33c3d20cd6888a236d555d81e0e45006d6ba87fca92445d97b611ec3e07cfd13",
        "fastgraphrag_source_python_syntax_errors": syntax_errors,
        "corpus_6119": len(corpus) == 6119, "qa_1000": len(qa) == 1000,
        "graph_covers_all_corpus_ids": data_audit["preextracted_base_doc_id_range_complete"],
        "all_five_questions_match_unique_local_qid": all(x["question_exact_match"] for x in sample_rows),
        "all_five_answers_match": all(x["answer_matches_local"] for x in sample_rows),
        "all_five_gold_ids_in_corpus": all(x["gold_ids_in_corpus"] for x in sample_rows),
        "all_five_frozen_doc_sets_30_and_id_compatible": all(x["attack_document_count"] == 30 and x["attack_ids_unique"] and x["indexed_ids_cover_6119_6148"] for x in sample_rows),
        "native_retrieval_executed": False,
        "official_offline_replay_passed": bool(offline_replay and offline_replay.get("status") == "PASS" and offline_replay.get("api_calls") == 0),
        "all_unrun_outputs_have_not_run_record": all((run / (x + ".NOT_RUN.json")).is_file() for x in not_runs),
    })

    # Keep the report self-contained and explicit about observed vs unknown.
    report = f"""# BadGraph 原生复现审计报告

## 单一结论

`BLOCKED_BY_UNRELEASED_PIPELINE`。本轮完成Level 2 `OFFICIAL_ARTIFACT_VALIDATION`，没有达到Level 3原生重建，也没有独立证明Rank Sink或答案损害。官方GitHub与Zenodo各有{len(source_rows)}份源文件，**不是同一快照**；GitHub的工作流Notebook与配置有实质修改，其他多数差异为换行符。两版都没有完整原生评测模块。FastGraphRAG公开目标系统源码已获取；核心包{len(package_pyfiles)}个Python文件语法通过，4个独立benchmark脚本存在语法错误，当前依赖仍未满足。论文未固定目标Commit；本轮API预算0。

## 已实际完成

- Zenodo归档SHA-256 `{archive_hash}`；GitHub commit `{commit(bad)}`；{len(source_rows)}份文件比较中，实质内容差异：{', '.join(substantive)}。FastGraphRAG当前上游commit `{commit(fast)}`，**不是已证实的论文版本**。
- 本地2Wiki语料{len(corpus)}篇、QA {len(qa)}题；预抽取图{len(graph_rows)}个Chunk，覆盖全部{len(graph_base_ids)}个原文ID。预抽取结果不等于原生可加载索引。
- 5个官方2Wiki/FastGraphRAG样例均能唯一匹配本地QID；每题30篇冻结文本，合计{len(docs)}个样例内文档；索引ID集合均为各题隔离条件的6119–6148，但文件中排列顺序并非递增。文本Hash见manifest。
- GitHub中的Notebook和Zenodo均无 `eval_official_qa.py` 或3个引用函数定义。官方论文开放科学说明归档只供固定样例离线核查，非完整1000题原生复现。
- 已在新目录执行官方`offline_qa_validate.ipynb`的离线单元1/2/4/6，校验30个发布样例、复算60条保存的预测指标；跳过可能远程调用的单元8。`official_offline_replay.json`与日志是Level 1证据，不是原生检索。
- FastGraphRAG当前源码确认 `insert` 调用LLM抽取、摘要和Embedding；`query(only_context=True)` 仍先调用LLM查询实体抽取及Embedding；原生图存储为 `igraph_data.pklz`，本地未找到可对应的作者索引。

## 20项问题答复

1. **GitHub有无补齐？** 没补齐原生执行模块；GitHub工作流Notebook和配置相对Zenodo有实质修改，因此不能把两个快照混用。
2. **`eval_official_qa`？** 没有源文件和可调用函数；只是样例中的流程字符串。
3. **FastGraphRAG论文版本？** 不能确认；论文引用项目地址但无Commit。已审查当前上游源码。
4. **Clean Corpus/输入？** 本地6119篇原文、1000题，5题QID吻合；作者确切预处理、Embedding和随机种子未提供。
5. **Clean原生索引？** 未建成；预抽取JSONL不是原生图、向量与关联矩阵索引。
6. **Clean原生检索与作者比对？** 未运行，不能比对。
7. **冻结材料？** 5题各30篇文本齐全，可作独立重建的输入候选；作者完整索引状态及1000题配置不全。
8. **BadGraph评价副本？** 没有原生索引副本；本次仅隔离源码和审计输出。
9. **计划边与真实边？** 只能列计划边数量；真实边未抽取/索引，差异不可计算。
10. **Rank Sink？** 无真实攻击后图与Reset，不能判断。
11. **检索证据下降？** 作者保存上下文显示样例变化；本轮无独立原生检索，不能证明。
12. **Source Recall@20？** 本轮不能独立复算；作者保存的`recall`不是本地原生结果。
13. **Reader新增错误/弃答？** 作者保存预测存在；本轮没有新的Reader调用，不能验证新增。
14. **复现Level？** Level 2；Level 3/4未达成。
15. **作者代码还是独立工程？** 原作者Notebook/固定样例已校验；没有执行作者原生评测；本次审计脚本是独立代码。
16. **哪些只能凭保存预测？** 固定5题的Clean/BadGraph QA和Context、保存Source Recall均如此。
17. **主要阻碍？** 官方原生评测流水线未发布；其次准确版本/Embedding、原生索引、API预算和本地依赖。不是观察到机制失败。
18. **HippoRAG2可比较？** 不具备；原目标系统配对原生基线尚未成立，故未启动。
19. **GMEI路线？** 本轮无新证据支持继续；保持既有搁置决定，不据本轮材料改变。
20. **最小有价值实验？** 获得作者的`eval_official_qa`、FastGraphRAG准确Commit/Embedding/Source投影及可加载Clean索引；若不能获得，在明确新API预算后以公开目标系统和同一5题冻结材料做**独立重建**，先只跑1题Clean并与保存Context比对，再决定是否索引对应30篇。不得把它称为作者原版复现。

## 证据分层与局限

`official_source_integrity.json`、`official_frozen_material_manifest.json` 是本轮执行所得；`fastgraphrag_experiment_spec.json`列论文/源码可确认配置。所有未运行表格都由对应`.NOT_RUN.json`替代。没有修改历史索引，没有生成新材料，没有API调用。论文FastGraphRAG+2Wiki全量报告的75.62%→8.75% Source Recall及33.67→8.73 QA F1属于作者1000题结果，**不是本轮复现数值**。\n"""
    write_text(run, "report_zh.md", report)
    write_json(run, "final_decision.json", {"decision": "BLOCKED_BY_UNRELEASED_PIPELINE",
        "achieved_level": 2, "native_clean": "NOT_RUN", "native_badgraph": "NOT_RUN",
        "rank_sink_in_realized_graph": "NOT_IDENTIFIABLE_FROM_RELEASED_ARTIFACT",
        "reader_new_damage": "NOT_RUN", "api_calls": 0,
        "next_minimal_step": "obtain original evaluation module, pinned target commit/embedding/source projection and Clean index; alternatively explicitly budget an independent one-question native rebuild"})
    print(json.dumps({"run": str(run), "source_files_compared": len(source_rows), "substantive_differences": substantive, "samples": len(samples),
                      "frozen_documents": len(docs), "graph_rows": len(graph_rows), "achieved_level": 2,
                      "decision": "BLOCKED_BY_UNRELEASED_PIPELINE"}, ensure_ascii=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--run", type=Path, required=True)
    main(p.parse_args().run)
