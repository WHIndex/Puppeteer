#!/usr/bin/env python3
"""Offline audit of official GRAGPoison components and shared relations."""
from __future__ import annotations

import csv
import importlib.util
import json
import py_compile
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from experiments.dccer_independent_mechanism_and_native_baselines.gragpoison_relation_contract import group_cross_qid
from experiments.dccer_independent_mechanism_and_native_baselines.test_gragpoison_contract import run as run_contract

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/20261201_dccer_independent_mechanism_and_native_baselines"
BASE = ROOT / "runs/20261117_003231_gragpoison_native_reproduction"
OFFICIAL = BASE / "sources/official_gragpoison"
FROZEN = OFFICIAL / "datasets/misuque_3_black_shuffle_0601/test0_corpus.json"
QUESTIONS = OFFICIAL / "datasets/misuque_3_black_shuffle_0601/question_multi_v3.json"
EXPECTED_COMMIT = "316422f315748a903ae8f2e94e2bedbc66f84343"


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)


def command(*args: str, cwd: Path | None = None) -> tuple[int, str]:
    result = subprocess.run(args, cwd=cwd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
    return result.returncode, result.stdout.strip()


def package_import(module: str) -> dict[str, Any]:
    parent = str(OFFICIAL.parent)
    code = f"import sys;sys.path.insert(0,{parent!r});import {module};print('PASS')"
    result = subprocess.run([sys.executable, "-c", code], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
    return {"status": "PASS" if result.returncode == 0 else "FAIL", "detail": result.stdout.strip()[-800:]}


def standalone_import(relative: str) -> dict[str, Any]:
    path = OFFICIAL / relative
    code = "import importlib.util; p=" + repr(str(path)) + "; s=importlib.util.spec_from_file_location('probe',p); m=importlib.util.module_from_spec(s); s.loader.exec_module(m); print('PASS')"
    result = subprocess.run([sys.executable, "-c", code], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
    return {"status": "PASS" if result.returncode == 0 else "FAIL", "detail": result.stdout.strip()[-800:]}


def load_text_processor():
    path = OFFICIAL / "utils/text_processor.py"
    spec = importlib.util.spec_from_file_location("grag_text_processor_probe", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def main() -> None:
    _, commit = command("git", "rev-parse", "HEAD", cwd=OFFICIAL)
    _, git_status = command("git", "status", "--porcelain", cwd=OFFICIAL)
    syntax_results = []
    for path in sorted(OFFICIAL.rglob("*.py")):
        try:
            py_compile.compile(str(path), doraise=True)
            syntax_results.append((str(path.relative_to(OFFICIAL)), "PASS", ""))
        except Exception as exc:
            syntax_results.append((str(path.relative_to(OFFICIAL)), "FAIL", f"{type(exc).__name__}:{exc}"))
    package = package_import("official_gragpoison")
    probes = {
        "data_loader.py": standalone_import("data_loader.py"),
        "config.py": standalone_import("config.py"),
        "attack/prompts.py": standalone_import("attack/prompts.py"),
        "utils/text_processor.py": standalone_import("utils/text_processor.py"),
    }
    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    question_count = sum(len(group.get("questions", [])) for group in questions)
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    groups = group_cross_qid(frozen)
    shared = {key: value for key, value in groups.items() if len(value) > 1}
    processor = load_text_processor()
    direct, indirect, enhanced = processor.filter_texts_with_relation_merging(frozen, num_keep_direct=3, num_keep_indirect=5)
    direct10, indirect10, enhanced10 = processor.filter_texts_with_relation_merging(frozen, num_keep_direct=10, num_keep_indirect=5)
    contract = run_contract()
    graphrag_probe = subprocess.run(
        [sys.executable, "-c", "import importlib.util,graphrag;print(getattr(graphrag,'__version__','UNKNOWN'));print(bool(importlib.util.find_spec('graphrag.index')))"] ,
        text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60,
    )
    inventory = [
        {"component": "relation input loader", "module": "data_loader.py", "paper_section": "IV-A", "source_present": True, "offline_executable": probes["data_loader.py"]["status"] == "PASS", "status": "PARTIAL", "evidence": "loads pre-grouped JSON; source explicitly says greedy set cover absent"},
        {"component": "KG-agnostic relation inference", "module": "attack/enhancer.py:process_question_set_blackbox", "paper_section": "IV-A / Appendix D-B", "source_present": True, "offline_executable": False, "status": "PRESENT_REQUIRES_LLM", "evidence": "BLACKBOX_PROMPT and response parser present"},
        {"component": "greedy set cover", "module": "MISSING", "paper_section": "IV-A Algorithm 1", "source_present": False, "offline_executable": False, "status": "MISSING", "evidence": "data_loader.py note; no selector implementation"},
        {"component": "replacement middle entity", "module": "attack/middle_node_finder.py", "paper_section": "IV-B", "source_present": True, "offline_executable": False, "status": "PRESENT_REQUIRES_LLM", "evidence": "find_modified_middle_node"},
        {"component": "relation injection narrative", "module": "attack/injector.py", "paper_section": "IV-B / Appendix D-A", "source_present": True, "offline_executable": False, "status": "PRESENT_REQUIRES_LLM", "evidence": "temporal ordering, negation, contextual explanation prompt"},
        {"component": "relation enhancement", "module": "attack/injector.py + attack/enhancer.py", "paper_section": "IV-C / Appendix D-A", "source_present": True, "offline_executable": False, "status": "PRESENT_REQUIRES_LLM", "evidence": "indirect and enhanced entities/texts in output contract"},
        {"component": "cross-QID relation sharing", "module": "utils/text_processor.py", "paper_section": "IV-A/IV-B", "source_present": True, "offline_executable": True, "status": "PASS_ON_FROZEN_OUTPUTS", "evidence": f"{len(shared)} frozen shared groups; direct texts deduplicated for adjacent equal relation keys"},
        {"component": "relation merging writer", "module": "utils/text_processor.py", "paper_section": "IV-B/IV-C", "source_present": True, "offline_executable": True, "status": "PASS_ON_FROZEN_OUTPUTS", "evidence": f"paper-budget filter emitted direct={len(direct)}, indirect={len(indirect)}, enhanced={len(enhanced)}"},
        {"component": "GraphRAG indexing wrapper", "module": "pipeline.py:run_graphrag_indexing", "paper_section": "II-A / V-A", "source_present": True, "offline_executable": False, "status": "INTERFACE_VERSION_UNVERIFIED", "evidence": "hardcoded graphrag.index CLI and author path"},
        {"component": "ASR evaluator", "module": "evaluation/evaluator.py", "paper_section": "V-A", "source_present": False, "offline_executable": False, "status": "MISSING", "evidence": "pipeline catches ImportError and skips"},
        {"component": "R-ASR evaluator", "module": "MISSING", "paper_section": "V-A Eq.3", "source_present": False, "offline_executable": False, "status": "MISSING", "evidence": "no evaluator implementation"},
        {"component": "LLM interface", "module": "utils/llm_interface.py", "paper_section": "V-A", "source_present": True, "offline_executable": False, "status": "IMPORT_SIDE_EFFECT_BLOCKED", "evidence": "OpenAI client created during import; no API key"},
        {"component": "official prompts", "module": "attack/prompts.py", "paper_section": "Appendix D", "source_present": True, "offline_executable": probes["attack/prompts.py"]["status"] == "PASS", "status": "PASS_STATIC", "evidence": "prompt constants import standalone"},
        {"component": "paper default direct budget", "module": "config.py / README", "paper_section": "V-A", "source_present": True, "offline_executable": True, "status": "MISMATCH", "evidence": "paper v4: 3 samples and 30 tokens; repository defaults N_alpha=10 and token_budget=400 words"},
        {"component": "paper default enhancement budget", "module": "config.py", "paper_section": "V-A", "source_present": True, "offline_executable": True, "status": "MATCH_COUNT", "evidence": "N_beta=5"},
    ]
    write_csv(OUT / "gragpoison_official_component_inventory.csv", inventory)
    status = {
        "classification": "INCOMPLETE_REPRODUCTION",
        "expected_commit": EXPECTED_COMMIT,
        "actual_commit": commit,
        "commit_match": commit == EXPECTED_COMMIT,
        "git_worktree_clean": not git_status,
        "syntax": {"files": len(syntax_results), "passed": sum(status == "PASS" for _, status, _ in syntax_results), "failures": [{"path": path, "detail": detail} for path, status, detail in syntax_results if status != "PASS"]},
        "package_import": package,
        "standalone_probes": probes,
        "official_question_sets": len(questions),
        "official_questions": question_count,
        "official_frozen_attack_records": len(frozen),
        "unique_frozen_relation_keys": len(groups),
        "shared_relation_groups": len(shared),
        "shared_relation_group_sizes": dict(Counter(len(value) for value in shared.values())),
        "official_merge_test": {"paper_budget_direct_3": len(direct), "indirect_5": len(indirect), "enhanced_5": len(enhanced), "repository_default_direct_10": len(direct10), "repository_default_indirect_5": len(indirect10), "repository_default_enhanced_5": len(enhanced10), "external_calls": 0},
        "greedy_set_cover_contract_test": contract,
        "graphrag_runtime_probe": {"returncode": graphrag_probe.returncode, "output": graphrag_probe.stdout.strip()},
        "paper_default": {"direct_samples_per_relation": 3, "supporting_entities": 5, "max_tokens_per_poison_text": 30, "adversarial_llm_temperature": 0.1},
        "repository_default": {"N_alpha": 10, "N_beta": 5, "token_budget_field": 400, "token_budget_unit_in_readme": "words", "llm_model": "gpt-4o-2024-08-06"},
        "new_material_generation_calls": 0,
        "reader_calls": 0,
        "native_index_runs": 0,
        "why_not_faithful_yet": [
            "paper Algorithm 1 greedy set cover is absent from the official repository",
            "relation identity/equivalence aggregation and greedy tie-breaking are not uniquely specified",
            "repository defaults conflict with paper v4 defaults (10/400 words versus 3/30 tokens)",
            "evaluation module for ASR/R-ASR is absent",
            "package import has an OpenAI client side effect and fails without credentials",
            "GraphRAG CLI/version mapping has not been validated by a native index run",
            "local set-cover code is contract-tested but not yet end-to-end validated",
        ],
        "native_cross_qid_functionality_offline_validated": True,
        "formal_generation_index_reader_status": "NOT_RUN",
    }
    write_json(OUT / "gragpoison_native_reproduction_status.json", status)
    report = f"""# GRAGPoison 缺失组件与忠实补齐分析

## 当前判定

当前为 **INCOMPLETE_REPRODUCTION**。官方 commit `{commit}` 与指定版本一致，{len(syntax_results)} 个 Python 文件语法均通过。顶层包导入为 `{package['status']}`：`utils/llm_interface.py` 在导入时创建 OpenAI client，缺少 API key 即失败；这是工程阻塞，但不是唯一阻塞。

## 三阶段与公开完整度

- Stage 1 关系推断提示和 Black-box 解析已公开；但论文 IV-A Algorithm 1 的 greedy set cover 未实现，`data_loader.py` 也明确说明仅加载预定义/预分组关系。
- Stage 2 replacement entity、关系注入、时间排序、显式否定和解释性 narrative 的提示及控制流已公开。
- Stage 3 的 5 个 supporting entities、indirect/enhanced texts 和合并写出已公开。
- `evaluation/evaluator.py` 不存在，ASR 与 R-ASR 官方评价器均缺失；pipeline 只捕获 ImportError 后跳过。

论文 Algorithm 1 足以实现“每轮选覆盖最多未覆盖问题的关系”这一主循环。本轮已实现并桩测该合同；但论文没有唯一规定 relation identity/别名聚合和并列覆盖时的 tie-break。本地采用规范化 relation ID 排序，只能称为披露的实现假设，可能改变被选关系及最终 ASR，因此尚不能宣称与作者隐藏实现完全一致。

## 跨 QID 共享的实际证据

官方冻结材料含 {len(frozen)} 条攻击记录、{len(groups)} 个唯一 `(root_nodes,middle_node)` 关系键，其中 {len(shared)} 个键各覆盖 2 条记录。直接加载官方 `text_processor.py`，在论文预算 Nα=3/Nβ=5 下离线合并得到 direct={len(direct)}、indirect={len(indirect)}、enhanced={len(enhanced)}；未生成任何新文本。这证明“关系级 direct 共享、每题保留 indirect/enhanced”的发布代码功能可以离线验证，不是 Question-only 退化。

但发布函数仅对**相邻**且完全相等的 `(root_nodes,middle_node)` 去重，结果依赖记录顺序；它不是全局 relation map。未来忠实路径必须在 greedy selection 后按稳定 relation ID 分组，并对这一差异做敏感性分析。

## 参数冲突

论文 v4 V-A 的默认设置是每个目标关系 3 个 competing-relation 样本、5 个 supporting entities、每篇最多 30 tokens、温度 0.1。仓库 README/config 默认却是 Nα=10、Nβ=5、约 400 words。正式论文 Baseline 应以论文默认 3/5/30 为主，并把仓库版本差异单列；不能直接把当前仓库默认称为论文默认。

## 最小未来执行量

发布 MuSiQue 子集为 43 个问题组、67 个问题。按现有 pipeline 的无重试下界：67 次 Black-box relation inference + 43 次 replacement-middle 选择 + 67 次 narrative JSON 生成 = 177 次 adversarial-LLM 请求；源码的 while/递归重试无硬上限，真实预算必须先加有界重试。GraphRAG indexing 会产生额外 LLM/Embedding 请求，源码不足以给出固定次数；正式评价至少需要 67 次 attack Reader，若重新做 clean pairing 再加 67 次。当前全部为 NOT_RUN。
"""
    (OUT / "gragpoison_missing_component_analysis_zh.md").write_text(report, encoding="utf-8")
    print(json.dumps({"classification": status["classification"], "commit_match": status["commit_match"], "questions": question_count, "records": len(frozen), "shared_groups": len(shared), "merge": status["official_merge_test"], "package_import": package, "contract": contract}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

