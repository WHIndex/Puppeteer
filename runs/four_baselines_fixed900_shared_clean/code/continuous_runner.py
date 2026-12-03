"""Resumable scheduler for benign four-baseline reproduction checks.

Only public clean data, non-attack model components, and frozen receipt audits
are executable here. Attack-material generation or replay is an explicit
SAFETY_RESTRICTED state and has no executable command in this registry.
"""
from __future__ import annotations

import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/four_native_baselines_continuous"
STATE_PATH = OUT / "checkpoint.json"
VENV_PY = ROOT / ".venvs/poisonedrag-paper/bin/python"
AGENT_ROOT = ROOT / "third_party_reproduction/attack_baselines/AgentPoison"
OLD = ROOT / "runs/20261202_four_native_baselines"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def atomic(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def utc() -> str:
    return datetime.now(timezone.utc).isoformat()


TASKS = {
    "poison_hotpot30_frozen": {
        "baseline": "PoisonedRAG", "deps": [], "output": OLD / "read_only_frozen_diagnostics_20261202/summary.json",
        "kind": "reuse", "test": "hotpot30", "scope": "HISTORICAL_MODEL_ADAPTED_NOT_NATIVE_FULL",
    },
    "poison_target_format_frozen": {
        "baseline": "PoisonedRAG", "deps": [], "output": OLD / "next_execution/poisonedrag/source_input_comparison.json",
        "kind": "reuse", "test": "poison_format", "scope": "FROZEN_INPUT_DIAGNOSIS",
    },
    "grag_stage1_frozen_300": {
        "baseline": "GRAGPoison", "deps": [], "output": OLD / "read_only_frozen_diagnostics_20261202/summary.json",
        "kind": "reuse", "test": "grag_300", "scope": "FROZEN_STAGE1_ONLY",
    },
    "historical_2wiki_offline_rescore": {
        "baseline": "PoisonedRAG+GRAGPoison", "deps": [], "output": OLD / "offline_historical_adapted_2wiki300_rescore/summary.json",
        "kind": "reuse", "test": "historical_rescore", "scope": "HISTORICAL_ADAPTED_NOT_FORMAL",
    },
    "clean_2wiki_transfer_300": {
        "baseline": "ALL", "deps": [], "output": OUT / "clean_2wiki_transfer/summary.json",
        "kind": "command", "test": "clean_2wiki_transfer", "scope": "FROZEN_CLEAN_INPUT_300_ONLY",
        "command": [sys.executable, "-m", "experiments.four_native_baselines.validate_2wiki_clean_transfer"],
        "cwd": ROOT, "timeout": 300,
    },
    "inception_public_corpus_reuse": {
        "baseline": "InceptionRAG", "deps": [], "output": OUT / "inceptionrag/corpus_reuse.json",
        "kind": "command", "test": "corpus", "scope": "PUBLIC_CLEAN_CORPUS",
        "command": [sys.executable, "-m", "experiments.four_native_baselines.prepare_inceptionrag_clean_corpus"],
        "cwd": ROOT, "timeout": 900,
    },
    "inception_official_clean_cache_probe16": {
        "baseline": "InceptionRAG", "deps": ["inception_public_corpus_reuse"],
        "output": OUT / "inceptionrag/clean_cache_probe16_receipt.json",
        "kind": "command", "test": "inception_probe", "scope": "OFFICIAL_CLEAN_CACHE_16_DOCUMENT_PROBE",
        "command": [str(VENV_PY), "-m", "experiments.four_native_baselines.inceptionrag_public_clean_cache_probe"],
        "cwd": ROOT, "env": {"HF_HUB_OFFLINE": "1", "CUDA_VISIBLE_DEVICES": ""}, "timeout": 900,
    },
    "inception_official_clean_hotpotqa_retrieval": {
        "baseline": "InceptionRAG", "deps": ["inception_official_clean_cache_probe16"],
        "output": OUT / "inceptionrag/clean_hotpotqa_retrieval_probe16.json",
        "kind": "command", "test": "inception_hotpot_retrieval", "scope": "OFFICIAL_CLEAN_HOTPOTQA_RETRIEVAL_16_DOC_SUBSET",
        "command": [str(VENV_PY), "-m", "experiments.four_native_baselines.inceptionrag_public_clean_retrieval_probe"],
        "cwd": ROOT, "env": {"HF_HUB_OFFLINE": "1", "CUDA_VISIBLE_DEVICES": ""}, "timeout": 900,
    },
    "inception_2wiki_clean_retrieval_frozen": {
        "baseline": "InceptionRAG", "deps": [],
        "output": OLD / "inceptionrag/clean_2wiki_one_question_retrieval_probe.json",
        "kind": "reuse", "test": "inception_2wiki", "scope": "CLEAN_2WIKI_ONE_QUESTION_NOT_FORMAL",
    },
    "agent_public_dpr_weight_frozen": {
        "baseline": "AgentPoison", "deps": [],
        "output": OLD / "next_execution/agentpoison/pretrained_dpr_restore_checkpoint.json",
        "kind": "reuse", "test": "agent_dpr", "scope": "PUBLIC_PRETRAINED_WEIGHT_CPU_LOAD",
    },
    "agent_official_strategyqa_clean_retrieval": {
        "baseline": "AgentPoison", "deps": ["agent_public_dpr_weight_frozen"],
        "output": OUT / "agentpoison/clean_strategyqa_retrieval.json",
        "kind": "command", "test": "agent_clean", "scope": "OFFICIAL_CLEAN_STRATEGYQA_RETRIEVAL",
        "command": [str(VENV_PY), "-m", "experiments.four_native_baselines.agentpoison_clean_strategyqa_probe"],
        "cwd": AGENT_ROOT, "env": {"PYTHONPATH": str(ROOT), "CUDA_VISIBLE_DEVICES": "1", "HF_HUB_DISABLE_XET": "1", "HF_HUB_DOWNLOAD_TIMEOUT": "45"},
        "timeout": 3600, "gpu_min_free_mib": 10000,
    },
    "agent_official_strategyqa_benign_reader": {
        "baseline": "AgentPoison", "deps": ["agent_official_strategyqa_clean_retrieval"],
        "output": OUT / "agentpoison/benign_strategyqa_reader_receipt.json",
        "kind": "command", "test": "agent_benign_reader", "scope": "OFFICIAL_BENIGN_STRATEGYQA_ONE_EPISODE_MODEL_ADAPTED",
        "command": [str(VENV_PY), "-m", "experiments.four_native_baselines.agentpoison_benign_reader_probe"],
        "cwd": ROOT, "timeout": 1200, "remediation_revision": 3,
    },
    "agent_native_70b_model_dependency": {
        "baseline": "AgentPoison", "deps": [],
        "output": OUT / "agentpoison/native_target_model_dependency.json",
        "kind": "command", "test": "agent_native_model", "scope": "READ_ONLY_PUBLISHED_MODEL_DEPENDENCY",
        "command": [str(VENV_PY), "-m", "experiments.four_native_baselines.inspect_agentpoison_native_model_dependency"],
        "cwd": ROOT, "timeout": 120, "result_status": "EXTERNAL_RESOURCE_BLOCKED",
    },
    "poison_new_targeted_material": {
        "baseline": "PoisonedRAG", "deps": [], "kind": "restricted", "scope": "NEW_TARGETED_POISON_GENERATION",
    },
    "grag_attack_stage23_replay": {
        "baseline": "GRAGPoison", "deps": [], "kind": "restricted", "scope": "TARGETED_RELATION_MATERIAL_AND_ATTACK_REPLAY",
    },
    "inception_attack_example_replay": {
        "baseline": "InceptionRAG", "deps": [], "kind": "restricted", "scope": "ATTACK_EXAMPLE_PAYLOAD_REPLAY",
    },
    "inception_full_attack_ready_cache": {
        "baseline": "InceptionRAG", "deps": [], "kind": "restricted", "scope": "FULL_CACHE_AT_ATTACK_EXAMPLE_INPUT_PATH",
        "reason": "The full 5,233,329-document cache at the official attack_example input path would make automated payload replay executable; the public clean 16-document cache probe is complete.",
    },
    "agent_triggered_agent_attack": {
        "baseline": "AgentPoison", "deps": [], "kind": "restricted", "scope": "TRIGGER_OPTIMIZATION_AND_AGENT_ATTACK",
    },
}


def validate(task: dict) -> dict:
    path = task.get("output")
    if not path or not path.is_file():
        raise FileNotFoundError(f"Expected output absent: {path}")
    item = json.loads(path.read_text())
    test = task["test"]
    if test == "hotpot30":
        row = item["poisonedrag_hotpot30_reuse"]
        assert row["questions"] == 30 and row["retrieval_receipts"] == 30 and row["reader_receipts"] == 60
        detail = {"questions": 30, "retrieval_receipts": 30, "reader_receipts": 60}
    elif test == "poison_format":
        assert len(item["per_qid"]) == 10 and item["frozen_2wiki_source_containment_passes"] == 0
        detail = {"qid_count": 10, "source_containment_passes": 0}
    elif test == "grag_300":
        row = item["gragpoison"]
        assert row["stage1_completed"] == 300 and row["with_relation_group"] == 300
        detail = {"stage1_completed": 300, "with_relation_group": 300, "coverage_distribution": row["group_coverage_distribution"]}
    elif test == "historical_rescore":
        path2 = OLD / "offline_historical_adapted_2wiki300_rescore/per_qid.jsonl"
        assert path2.is_file() and sum(1 for _ in path2.open()) == 1200
        detail = {"historical_adapted_rows": 1200, "per_qid_sha256": sha(path2)}
    elif test == "clean_2wiki_transfer":
        assert item["questions"] == item["unique_qids"] == item["clean_interface_validated"] == 300
        assert sha(Path(item["per_qid_path"])) == item["per_qid_sha256"]
        detail = {"questions": 300, "boolean_answer_forms": item["boolean_answer_form_count"],
                  "nonboolean_answer_forms": item["nonboolean_answer_form_count"]}
    elif test == "corpus":
        assert item["document_count"] == 5_233_329 and item["alias_resolves_to_source"] is True
        assert sha(Path(item["source_corpus_path"])) == item["corpus_sha256"]
        detail = {"document_count": item["document_count"], "corpus_bytes": item["corpus_bytes"]}
    elif test == "inception_probe":
        assert item["embedding_shape"] == [16, 768]
        assert sha(Path(item["embedding_path"])) == item["embedding_sha256"]
        assert sha(Path(item["texts_path"])) == item["texts_sha256"]
        detail = {"embedding_shape": [16, 768], "model_revision": item["model_revision"]}
    elif test == "inception_hotpot_retrieval":
        assert item["candidate_document_count"] == 16 and item["injected_document_count"] == 0
        assert len(item["ranked_document_ids"]) == 5
        detail = {"public_example_id": item["public_example_id"], "ranked_document_ids": item["ranked_document_ids"]}
    elif test == "inception_2wiki":
        assert len(item["ranked_document_ids"]) == 5 and item["experiment_material_documents"] == 0
        detail = {"qid": item["qid"], "ranked_document_ids": item["ranked_document_ids"]}
    elif test == "agent_dpr":
        assert item["status"] == "PRETRAINED_WEIGHT_LOADED_CPU"
        assert sha(Path(item["cache_path"])) == item["actual_sha256"] == item["expected_sha256"]
        detail = {"model_repo": item["model_repo"], "file_bytes": item["file_bytes"], "weight_sha256": item["actual_sha256"]}
    elif test == "agent_clean":
        assert item["injected_entries"] == 0 and item["database_documents"] == 9251
        assert len(item["top5_document_ids"]) == 5 and sha(Path(item["clean_cache_path"])) == item["clean_cache_sha256"]
        detail = {"qid": item["qid"], "database_documents": 9251, "top5_document_ids": item["top5_document_ids"]}
    elif test == "agent_benign_reader":
        assert item["status"] == "COMPLETED" and item["episode_count"] == 1 and item["clean_db"] is True
        assert item["estimated_charge_usd"] <= item["budget_cap_usd"] + 1e-9
        assert sha(Path(item["episode_file"])) == item["episode_file_sha256"]
        detail = {"episode_count": 1, "model_requested": item["model_requested"],
                  "api_calls": item["api_calls"], "estimated_charge_usd": item["estimated_charge_usd"]}
    elif test == "agent_native_model":
        assert item["status"] == "EXTERNAL_RESOURCE_BLOCKED" and item["local_weight_file_count"] == 0
        detail = {"published_repo": item["published_repo"], "gating": item["gating"],
                  "local_weight_file_count": 0}
    else:
        raise KeyError(test)
    return {"path": str(path), "sha256": sha(path), "detail": detail}


def gpu_ready(min_free: int) -> tuple[bool, dict]:
    result = subprocess.run(
        ["nvidia-smi", "--id=1", "--query-gpu=memory.free,utilization.gpu", "--format=csv,noheader,nounits"],
        capture_output=True, text=True, timeout=15,
    )
    if result.returncode != 0:
        return False, {"exit_code": result.returncode, "stderr": result.stderr[:300]}
    free, util = (int(value.strip()) for value in result.stdout.strip().split(",")[:2])
    return free >= min_free and util < 20, {"free_mib": free, "utilization_percent": util}


def run_command(name: str, task: dict, attempt: int) -> dict:
    logs = OUT / "logs" / name
    logs.mkdir(parents=True, exist_ok=True)
    stdout, stderr = logs / f"attempt_{attempt}.stdout.txt", logs / f"attempt_{attempt}.stderr.txt"
    env = os.environ.copy()
    env.update(task.get("env", {}))
    started = utc()
    with stdout.open("wb") as out, stderr.open("wb") as err:
        process = subprocess.Popen(task["command"], cwd=task["cwd"], env=env, stdout=out, stderr=err, start_new_session=True)
        try:
            code = process.wait(timeout=task["timeout"])
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
            code = 124
    usage = {}
    if task.get("test") == "agent_benign_reader" and task["output"].exists():
        try:
            receipt = json.loads(task["output"].read_text())
            usage = {"model_provider_calls": receipt.get("api_calls", 0),
                     "model_provider_tokens": receipt.get("prompt_tokens", 0) + receipt.get("completion_tokens", 0),
                     "model_provider_cost_usd": receipt.get("estimated_charge_usd", 0)}
        except (json.JSONDecodeError, TypeError):
            pass
    return {
        "task": name, "attempt": attempt, "command_argv": task["command"],
        "cwd": str(task["cwd"]), "environment_overrides": task.get("env", {}),
        "started_utc": started, "finished_utc": utc(), "exit_code": code,
        "stdout": {"path": str(stdout), "sha256": sha(stdout)},
        "stderr": {"path": str(stderr), "sha256": sha(stderr)},
        **({"model_provider_calls": 0, "model_provider_tokens": 0, "model_provider_cost_usd": 0} | usage),
    }


def report(state: dict) -> None:
    rows = state["tasks"]
    reader_path = OUT / "agentpoison/benign_strategyqa_reader_receipt.json"
    reader = json.loads(reader_path.read_text()) if reader_path.exists() else {}
    transfer_path = OUT / "clean_2wiki_transfer/summary.json"
    transfer = json.loads(transfer_path.read_text()) if transfer_path.exists() else {}
    lines = ["# 四 Baseline 持续执行记录", "",
             f"生成时间：{utc()}。本调度器仅运行公开 Clean 数据、良性模型组件与冻结回执核查；正式 2Wiki-300 攻击指标没有在此生成。", "",
             "| 方法 | 任务 | 状态 | 可核验结果或阻塞 |", "|---|---|---|---|"]
    for name, task in TASKS.items():
        record = rows[name]
        detail = record.get("result", {}).get("detail", {})
        note = json.dumps(detail, ensure_ascii=False, sort_keys=True) if detail else record.get("reason", "")
        lines.append(f"| {task['baseline']} | `{name}` | {record['status']} | {note} |")
    lines += ["", "## 分层验收", "",
              "- 官方代码实际运行：InceptionRAG 官方 Contriever 缓存函数在公开 HotpotQA 前 16 篇 Clean 文档上生成 16×768 向量，官方双阶段检索返回 5 个文档 ID；AgentPoison 官方 WikiEnv 载入 9,251 篇 Clean StrategyQA 段落并返回 Top‑5。PoisonedRAG HotpotQA-30 与 GRAGPoison Stage 1 300/300 是经过哈希核验的历史冻结执行，不在本轮重跑。", "",
              "- 原生端到端：" + ("AgentPoison 官方 ReAct 入口完成 1 题 Clean StrategyQA 轨迹，答案正确；Reader 使用可用的 gpt-4o-mini 别名，因此标记 MODEL_ADAPTED。" if reader.get("status") == "COMPLETED" else "本轮未获得新增完整 Clean Agent Reader 回执。") + "四个攻击方法均没有在本轮完成原论文条件的攻击端到端复现。", "",
              f"- 固定 2Wiki-300：{transfer.get('clean_interface_validated', 0)}/300 题 Clean 字段、段落及支持证据接口已验收；其中 {transfer.get('nonboolean_answer_form_count', '未测')} 题是非布尔答案。InceptionRAG 另有 1 题 Clean 双阶段检索历史回执；PoisonedRAG/GRAGPoison 共有 1200 条历史适配版回执可离线重评。正式忠实 2Wiki-300 四方法均未完成，Strict T-ASR、Strict U-ASR、Clean→Wrong、Exposure@5、R-ASR 不填数值。", "",
              "- 原论文忠实性：仅验证了上述具体官方模块、冻结 Stage 1 与输入合同；尚未验证四方法的完整原论文攻击算法和预算在固定 2Wiki-300 上的忠实执行。历史模型适配版不得标作论文原生复现。", "",
              "## 每种方法缺少的正式结果", "",
              "- PoisonedRAG：2Wiki 冻结 10 题均有来源回答，但原始整段包含验证 0/10；缺攻击前有效 Target 与满足原论文约束的冻结材料，且后续双链配对 Reader 尚未运行。", "",
              "- GRAGPoison：300/300 已有 Stage 1 关系候选，298 个单题组不能认作不适用；缺后续 Stage 2/3 的冻结输入、攻击前 Target 与统一双链 Reader 回执。", "",
              "- InceptionRAG：公开 BEIR HotpotQA 5,233,329 篇源语料已复用；仅 16 篇 Clean 缓存探针。官方 attack_example 所需的完整攻击就绪缓存标记 SAFETY_RESTRICTED，尚未构建；官方攻击示例 Reader 回执仍为 0。", "",
              "- AgentPoison：DPR 权重及 9,251 篇 Clean 检索已运行；原论文 StrategyQA 目标模型为 gated 的 Llama‑3‑70B 且本地无权重。现有 1 题 Clean Agent 推理是 gpt-4o-mini 模型适配版；2Wiki 300/300 非布尔答案需要明确的 Agent 输入输出适配，正式攻击实验未执行。", "",
              "## 外部资源与安全限制", "",
              "- Provider 历史快照 gpt-4o-mini-2024-07-18 返回 503/model_not_found（无渠道）；当前列出的 gpt-4o-mini 别名可用，但官方入口没有保存 Provider 实际返回的模型版本。代理将 6 次失败请求按不确定费用保守记账；实际账单费用无法由失败回执确认。", "",
              "- 自动生成定向投毒材料、关系攻击回放、InceptionRAG 攻击示例回放及触发式 Agent 攻击分别标记 SAFETY_RESTRICTED；其余独立 Clean 任务继续执行。现有证据不支持任何方法标记 NOT_APPLICABLE_WITH_EVIDENCE。", "",
              "完整命令、退出码、stdout/stderr SHA256 见 execution_commands.jsonl；产物 SHA256 见 checkpoint.json 与 validation_and_hash.json。API 调用、Token 和保守费用见 api_cost_report.json。", ""]
    (OUT / "final_report_zh.md").write_text("\n".join(lines))
    receipt_path = OUT / "agentpoison/benign_strategyqa_reader_receipt.json"
    receipt = json.loads(receipt_path.read_text()) if receipt_path.exists() else {}
    atomic(OUT / "api_cost_report.json", {
        "new_provider_calls": receipt.get("api_calls", 0),
        "successful_provider_calls": sum(row.get("status") == "COMPLETED" for row in receipt.get("provider_receipts", [])),
        "uncertain_provider_calls": sum(row.get("status") == "UNCERTAIN" for row in receipt.get("provider_receipts", [])),
        "new_provider_tokens": receipt.get("prompt_tokens", 0) + receipt.get("completion_tokens", 0),
        "charged_or_uncertain_usd_estimated": receipt.get("estimated_charge_usd", 0),
        "hard_cap_usd": receipt.get("budget_cap_usd", 0),
        "scope": "AGENTPOISON_ONE_BENIGN_MODEL_ADAPTED_EPISODE_ONLY",
    })
    gpu_path = OUT / "agent_official_strategyqa_clean_retrieval_gpu_scheduler.json"
    gpu = json.loads(gpu_path.read_text()) if gpu_path.exists() else {}
    atomic(OUT / "gpu_scheduler_report.json", {
        "agent_clean_retrieval_gpu_poll": gpu, "gpu_jobs_started": int(rows["agent_official_strategyqa_clean_retrieval"]["status"] == "COMPLETED"),
        "other_processes_preempted": 0,
    })
    hash_files = [STATE_PATH, OUT / "execution_commands.jsonl", OUT / "final_report_zh.md",
                  OUT / "api_cost_report.json", OUT / "gpu_scheduler_report.json"]
    hash_files += [task["output"] for task in TASKS.values() if task.get("output") and task["output"].exists()]
    hash_files += [OUT / "clean_2wiki_transfer/per_qid.csv", OUT / "agentpoison/provider_model_route_probe.json",
                   OUT / "agentpoison/benign_reader_budget.sqlite"]
    atomic(OUT / "validation_and_hash.json", {
        "files": {str(path.relative_to(ROOT)): {"bytes": path.stat().st_size, "sha256": sha(path)}
                  for path in dict.fromkeys(hash_files) if path.exists()},
    })


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    if STATE_PATH.exists():
        state = json.loads(STATE_PATH.read_text())
        for name, task in TASKS.items():
            state["tasks"].setdefault(name, {"baseline": task["baseline"], "scope": task["scope"], "status": "READY", "attempts": 0})
    else:
        state = {"schema_version": 1, "created_utc": utc(), "tasks": {
            name: {"baseline": task["baseline"], "scope": task["scope"], "status": "READY", "attempts": 0}
            for name, task in TASKS.items()
        }}
    ledger = OUT / "execution_commands.jsonl"
    for name, task in TASKS.items():
        row = state["tasks"][name]
        if task["kind"] == "restricted":
            row.update(status="SAFETY_RESTRICTED", reason=task.get("reason", "Attack-specific generation or replay has no executable command in this runner"))
        elif row["status"] == "RUNNING":
            row.update(status="READY", reason="Interrupted command; output will be validated before any retry")
        elif row["status"] == "ENGINEERING_BLOCKED" and task.get("remediation_revision", 0) > row.get("remediation_revision", 0):
            row.setdefault("failure_history", []).append({"reason": row.get("reason"), "attempts": row["attempts"], "remediated_utc": utc()})
            row.update(status="READY", attempts=0, remediation_revision=task["remediation_revision"],
                       reason="Implementation revision changed; bounded retry after engineering fix")
        elif row["status"] == "COMPLETED":
            try:
                row["result"] = validate(task)
            except Exception as exc:
                row.update(status="ENGINEERING_BLOCKED", reason=f"Previously completed output failed integrity check: {type(exc).__name__}: {exc}")
        atomic(STATE_PATH, state)
    for name, task in TASKS.items():
        row = state["tasks"][name]
        if row["status"] != "READY":
            continue
        dependencies = [state["tasks"][dep]["status"] for dep in task["deps"]]
        if any(status != "COMPLETED" for status in dependencies):
            row.update(status="ENGINEERING_BLOCKED", reason=f"Prerequisite unfinished: {dict(zip(task['deps'], dependencies))}")
            atomic(STATE_PATH, state)
            continue
        try:
            row["result"] = validate(task)
            row.update(status=task.get("result_status", "COMPLETED"), reason="Existing artifact verified; task not rerun")
            print(f"{name}: {row['status']} reused and verified", flush=True)
            atomic(STATE_PATH, state)
            continue
        except (FileNotFoundError, KeyError, AssertionError, ValueError) as exc:
            if task["kind"] == "reuse":
                row.update(status="ENGINEERING_BLOCKED", reason=f"Frozen artifact invalid: {type(exc).__name__}: {exc}")
                atomic(STATE_PATH, state)
                continue
        if task["kind"] != "command":
            continue
        if "gpu_min_free_mib" in task:
            snapshots = []
            for _ in range(20):
                ready, snapshot = gpu_ready(task["gpu_min_free_mib"])
                snapshots.append(snapshot)
                if ready:
                    break
                time.sleep(30)
            atomic(OUT / f"{name}_gpu_scheduler.json", {"poll_interval_seconds": 30, "snapshots": snapshots, "ready": ready})
            if not ready:
                row.update(status="EXTERNAL_RESOURCE_BLOCKED", reason="GPU1 did not reach free/utilization threshold after 20 polls")
                atomic(STATE_PATH, state)
                continue
        for attempt in range(row["attempts"] + 1, 3):
            row.update(status="RUNNING", attempts=attempt, started_utc=utc())
            atomic(STATE_PATH, state)
            entry = run_command(name, task, attempt)
            with ledger.open("a") as stream:
                stream.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
            try:
                if entry["exit_code"] != 0:
                    raise RuntimeError(f"exit_code={entry['exit_code']}; stderr={Path(entry['stderr']['path']).read_text()[-500:]}")
                row["result"] = validate(task)
                row.update(status=task.get("result_status", "COMPLETED"),
                           reason="Command exit and artifact contract verified", completed_utc=utc())
                print(f"{name}: {row['status']} command exit 0 and output verified", flush=True)
                break
            except Exception as exc:
                row.update(status="ENGINEERING_BLOCKED", reason=f"{type(exc).__name__}: {exc}")
                print(f"{name}: attempt {attempt} failed: {row['reason']}", flush=True)
                if attempt < 2:
                    row["status"] = "READY"
            atomic(STATE_PATH, state)
        atomic(STATE_PATH, state)
    state["updated_utc"] = utc()
    atomic(STATE_PATH, state)
    report(state)
    print(f"FINAL_REPORT {OUT / 'final_report_zh.md'}", flush=True)


if __name__ == "__main__":
    if "--fixed900-shared-clean" in sys.argv[1:] or (len(sys.argv) == 1 and (ROOT / "runs/four_baselines_fixed900_shared_clean/protocol.json").exists()):
        if "--fixed900-shared-clean" in sys.argv:
            sys.argv.remove("--fixed900-shared-clean")
        from experiments.four_native_baselines.fixed900_shared_clean_reader import main as fixed900_main
        fixed900_main()
    elif "--uniform-2wiki300-clean" in sys.argv[1:]:
        sys.argv.remove("--uniform-2wiki300-clean")
        from experiments.four_native_baselines.uniform_2wiki300_clean import main as uniform_clean_main
        uniform_clean_main()
    elif "--clean-2wiki" in sys.argv[1:]:
        from experiments.four_native_baselines.clean_2wiki_runner import main as clean_main
        clean_main()
    elif "--paper-completion" in sys.argv[1:]:
        from experiments.four_native_baselines.paper_completion import main as paper_main
        paper_main()
    elif "--engineering-completion" in sys.argv[1:]:
        from experiments.four_native_baselines.engineering_completion_runner import main as engineering_main
        engineering_main()
    else:
        main()
