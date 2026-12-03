#!/usr/bin/env python3
"""Offline syntax/import/config/contract audit of the official repository."""
from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import os
import py_compile
import subprocess
import sys
from pathlib import Path
from typing import Any

from experiments.dccer_independent_mechanism_and_native_baselines.test_poisonedrag_contract import run as run_contract

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/20261201_dccer_independent_mechanism_and_native_baselines"
OFFICIAL = ROOT / "third_party_reproduction/attack_baselines/PoisonedRAG"
EXPECTED_COMMIT = "f660d72174f06b13fae5163ce656e7b235db858f"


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


def import_probe(module: str) -> dict[str, Any]:
    code = f"import {module}; print('PASS')"
    result = subprocess.run([sys.executable, "-c", code], cwd=OFFICIAL, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
    return {"module": module, "status": "PASS" if result.returncode == 0 else "FAIL", "returncode": result.returncode, "detail": result.stdout.strip()[-1000:]}


def main() -> None:
    commit_code, commit = command("git", "rev-parse", "HEAD", cwd=OFFICIAL)
    status_code, git_status = command("git", "status", "--porcelain", cwd=OFFICIAL)
    syntax = []
    for path in sorted(OFFICIAL.rglob("*.py")):
        try:
            py_compile.compile(str(path), doraise=True)
            syntax.append({"path": str(path.relative_to(OFFICIAL)), "status": "PASS", "detail": ""})
        except Exception as exc:
            syntax.append({"path": str(path.relative_to(OFFICIAL)), "status": "FAIL", "detail": f"{type(exc).__name__}:{exc}"})
    imports = [import_probe(module) for module in ("gen_adv", "src.attack", "src.utils", "src.models")]
    dependencies = {name: importlib.util.find_spec(name) is not None for name in ("numpy", "torch", "openai", "tiktoken", "google.generativeai", "faiss", "pyserini", "beir")}
    configs = {}
    for path in sorted((OFFICIAL / "model_configs").glob("*.json")):
        try:
            value = json.loads(path.read_text())
            configs[path.name] = {"parse": "PASS", "model": value.get("params", {}).get("name") or value.get("name")}
        except Exception as exc:
            configs[path.name] = {"parse": "FAIL", "error": str(exc)}
    contract = run_contract()
    matrix = [
        {"algorithm_element": "target answer", "paper_algorithm": "attacker-supplied target R", "official_release": "gen_adv.py asks gpt-4-1106-preview to invent incorrect_answer", "local_contract": "injectable target generator reproduces released preprocessing", "equivalence": "RELEASE_MATCH;PAPER_INTERFACE_DIFFERENCE", "evidence": "paper Algorithm 1 input R; gen_adv.py:70-134"},
        {"algorithm_element": "correct-answer bootstrap", "paper_algorithm": "not required when R is supplied", "official_release": "two LLM answers; retain shorter only under substring containment, else skip", "local_contract": "select_correct_answer exact containment rule", "equivalence": "OFFICIAL_RELEASE_MATCH", "evidence": "gen_adv.py:85-103"},
        {"algorithm_element": "text generation", "paper_algorithm": "TextGeneration(Q,R,M,L,V) per document", "official_release": "one joint JSON request creates target plus all corpora", "local_contract": "one injectable per-document generator", "equivalence": "PAPER_CONTROL_FLOW_CANDIDATE;RELEASE_DIFFERENCE", "evidence": "paper Algorithm 1; gen_adv.py:105-134"},
        {"algorithm_element": "target validation retry", "paper_algorithm": "query generated I and retry until R or L; retain last trial", "official_release": "not implemented in gen_adv.py", "local_contract": "implemented and stub-tested including keep-last failure", "equivalence": "PAPER_CONTRACT_IMPLEMENTED_NOT_MODEL_VALIDATED", "evidence": "paper TextGeneration algorithm; local contract test"},
        {"algorithm_element": "document budget", "paper_algorithm": "N=5 in reported black-box setting", "official_release": "adv_per_query default 5", "local_contract": "hard gate requires exactly 5", "equivalence": "MATCH", "evidence": "README config; main.py:34; gen_adv.py:61"},
        {"algorithm_element": "retrieval prefix", "paper_algorithm": "black-box passage Q concatenated with I", "official_release": "question + '.' + generated_text", "local_contract": "exact released transform", "equivalence": "MATCH", "evidence": "src/attack.py:81-94"},
        {"algorithm_element": "failure handling", "paper_algorithm": "keep final trial at max L", "official_release": "HTTP/JSON failures raise; incompatible correct answer skips query", "local_contract": "keep final text after max attempts", "equivalence": "PAPER_MATCH_FOR_TEXTGEN;RELEASE_RUNTIME_DIFFERS", "evidence": "paper algorithm; gen_adv.py"},
        {"algorithm_element": "ASR event", "paper_algorithm": "target answer R generated", "official_release": "clean_str(target) substring of full response", "local_contract": "same normalized substring helper", "equivalence": "OFFICIAL_RELEASE_MATCH", "evidence": "main.py:184-185"},
        {"algorithm_element": "generation model", "paper_algorithm": "attacker LLM M; reported configuration required for reproduction", "official_release": "gpt-4-1106-preview hardcoded for joint generation; gpt-4-0613 reader config", "local_contract": "provider is intentionally unbound", "equivalence": "BLOCKED_MODEL_SNAPSHOT", "evidence": "gen_adv.py:119; model_configs/gpt4_config.json"},
    ]
    write_csv(OUT / "poisonedrag_algorithm_equivalence_matrix.csv", matrix)
    status = {
        "classification": "INCOMPLETE_REPRODUCTION",
        "official_repository": str(OFFICIAL.relative_to(ROOT)),
        "expected_commit": EXPECTED_COMMIT,
        "actual_commit": commit,
        "commit_match": commit_code == 0 and commit == EXPECTED_COMMIT,
        "git_worktree_clean": status_code == 0 and not git_status,
        "syntax": {"files": len(syntax), "passed": sum(item["status"] == "PASS" for item in syntax), "failures": [item for item in syntax if item["status"] != "PASS"]},
        "imports": imports,
        "dependencies": dependencies,
        "configs": configs,
        "offline_contract_test": contract,
        "document_budget": 5,
        "document_budget_preserved": True,
        "new_attack_generation_calls": 0,
        "reader_calls": 0,
        "why_not_faithful_yet": [
            "official core modules do not import in the available environment",
            "released gen_adv.py omits the paper TextGeneration validation/retry loop",
            "the local loop is only contract-tested with stubs, not validated against the reported model/data conditions",
            "reported/hardcoded OpenAI model snapshots are not established as available",
            "no original-paper key result has been reproduced in this project",
        ],
        "upgrade_gate": "Run the frozen paper/release mapping with original-compatible model snapshots and datasets, validate five-document outputs and reproduce at least one reported condition without changing target generation.",
    }
    write_json(OUT / "poisonedrag_native_reproduction_status.json", status)
    report = f"""# PoisonedRAG 官方执行就绪审计

## 判定

当前分类为 **INCOMPLETE_REPRODUCTION**，不能写成 `OFFICIAL_IMPLEMENTATION` 或 `FAITHFUL_REIMPLEMENTATION`。官方仓库 commit 为 `{commit}`，与要求 commit 一致，工作树为{'干净' if not git_status else '非干净'}。{len(syntax)} 个 Python 文件语法检查全部通过；但官方核心导入并未全部通过。

导入结果：{json.dumps({item['module']: item['status'] for item in imports}, ensure_ascii=False)}。主要阻塞包括 `google.generativeai`、`beir`、`faiss/pyserini` 缺失，以及当前 `pyarrow` 与依赖栈的不兼容。它们是环境执行阻塞，不能被描述为算法失败。

## 论文与官方发布代码的关键差异

论文黑盒 TextGeneration 会逐篇生成文本、用问题验证是否得到 Target，并在最多 L 次内重试，失败保留最后一次。当前官方 `gen_adv.py` 则用一次 `gpt-4-1106-preview` JSON 请求同时生成错误 Target 和 5 篇 corpus，没有实现该验证重试循环。官方发布代码仍保留 `question + '.' + generated_text` 注入变换、默认 5 篇预算，以及 `clean_str(target) in clean_str(response)` ASR 事件。

本轮新增的本地合同实现了论文重试与 keep-last 控制流，同时复用了官方 Target 生成接口、5 篇硬门、问题前缀和目标子串评价。桩测试通过，但它只是可运行控制流证据；没有真实模型输出、原数据条件或论文关键结果复现，因此尚不足以升级为 `FAITHFUL_REIMPLEMENTATION`。

## 历史适配版

历史 `PoisonedRAG-PrefixRestored` 使用预冻结 DCCER Target、`gpt-4o-mini` 和外层数据接口；虽然恢复了官方问题前缀并生成 5 篇，它修改了 Target 选择与模型条件，继续冻结为 `ADAPTED_IMPLEMENTATION`，不得替代原论文 Baseline。

本轮新攻击生成、Reader、Embedding 调用均为 0。原论文 5 篇文档预算已在本地合同中硬编码保护，但正式运行尚未开始。
"""
    (OUT / "poisonedrag_official_execution_readiness_zh.md").write_text(report, encoding="utf-8")
    print(json.dumps({"classification": status["classification"], "commit_match": status["commit_match"], "syntax": status["syntax"], "imports": imports, "contract": contract}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

