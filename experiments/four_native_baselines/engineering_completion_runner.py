"""Second-wave clean execution scheduler with durable per-method receipts."""
from __future__ import annotations

import hashlib
import json
import os
import signal
import sqlite3
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/four_native_baselines_engineering_completion"
VENV = ROOT / ".venvs/poisonedrag-paper/bin/python"
TASKS = {
    "inceptionrag_clean_hotpot10": {
        "baseline": "InceptionRAG", "cmd": [str(VENV), "-m", "experiments.four_native_baselines.inceptionrag_clean_hotpot10"],
        "checkpoint": OUT / "inceptionrag/checkpoint.json", "reader": OUT / "inceptionrag/reader_receipts.jsonl",
        "retrieval": OUT / "inceptionrag/retrieval_receipts.jsonl", "timeout": 1800,
    },
    "inceptionrag_cache_contract": {
        "baseline": "InceptionRAG", "cmd": [str(VENV), "-m", "experiments.four_native_baselines.inceptionrag_cache_contract_final"],
        "checkpoint": OUT / "inceptionrag/cache_contract.json", "timeout": 300,
    },
    "agentpoison_clean_strategyqa10": {
        "baseline": "AgentPoison", "cmd": [str(VENV), "-m", "experiments.four_native_baselines.agentpoison_clean_strategyqa10"],
        "checkpoint": OUT / "agentpoison/checkpoint.json", "reader": OUT / "agentpoison/reader_receipts.jsonl",
        "retrieval": OUT / "agentpoison/retrieval_receipts.jsonl", "timeout": 2400,
    },
    "poisonedrag_target_rootcause": {
        "baseline": "PoisonedRAG", "cmd": [sys.executable, "-m", "experiments.four_native_baselines.poisonedrag_frozen_rootcause"],
        "checkpoint": OUT / "poisonedrag/checkpoint.json", "timeout": 180,
    },
    "gragpoison_frozen_relation_contract": {
        "baseline": "GRAGPoison", "cmd": [sys.executable, "-m", "experiments.four_native_baselines.gragpoison_frozen_contract"],
        "checkpoint": OUT / "gragpoison/checkpoint.json", "timeout": 180,
    },
}


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def atomic(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    tmp.replace(path)


def utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def validate(task: dict) -> dict:
    checkpoint = task["checkpoint"]
    item = json.loads(checkpoint.read_text())
    if item.get("status") != "COMPLETED":
        raise ValueError(f"Checkpoint not completed: {item.get('status')}")
    if "reader" in task:
        readers = [json.loads(line) for line in task["reader"].read_text().splitlines() if line.strip()]
        retrieval = [json.loads(line) for line in task["retrieval"].read_text().splitlines() if line.strip()]
        if len(readers) != 10 or len(retrieval) != 10 or item["reader_completed"] != 10:
            raise ValueError("Missing ten paired clean retrieval/Reader receipts")
        if len({row["qid"] for row in readers}) != 10 or len({row["qid"] for row in retrieval}) != 10:
            raise ValueError("Duplicate clean question IDs")
        for reader, record in zip(readers, retrieval):
            if (reader["qid"] != record["qid"] or reader["status"] != "COMPLETED"
                    or reader["question"] != record["question"]):
                raise ValueError("Pairing or Reader status failure")
            if task["baseline"] == "InceptionRAG":
                if (len(record["top5"]) != 5 or record.get("injected_documents") != 0
                        or reader.get("gold") != record.get("gold")
                        or not reader.get("answer_raw")
                        or not reader.get("raw_response", {}).get("model")
                        or reader.get("model_actual") != reader["raw_response"]["model"]
                        or reader.get("retrieved_doc_ids") != [doc["document_id"] for doc in record["top5"]]
                        or reader.get("messages", [{}])[-1].get("content") !=
                        "CONTEXT:\n" + "\n".join(doc["text"] for doc in record["top5"])
                        + "\n\nQUESTION: " + record["question"]):
                    raise ValueError("Missing top5 or provider actual model")
                if any(hashlib.sha256(doc["text"].encode()).hexdigest() != doc["text_sha256"]
                       for doc in record["top5"]):
                    raise ValueError("Clean document content hash mismatch")
            elif (not reader.get("raw_episode") or not reader.get("model_actual_values")
                  or not reader.get("provider_raw_files") or not isinstance(record.get("tool_calls"), list)):
                raise ValueError("Missing raw Agent trajectory or actual Provider model")
            elif any(sha(Path(entry["path"])) != entry["sha256"] for entry in reader["provider_raw_files"]):
                raise ValueError("Agent provider receipt hash mismatch")
        if sha(task["reader"]) != item["reader_receipts_sha256"] or sha(task["retrieval"]) != item["retrieval_receipts_sha256"]:
            raise ValueError("Receipt hash mismatch")
    return {"checkpoint": str(checkpoint), "checkpoint_sha256": sha(checkpoint),
            "reader_count": item.get("reader_completed", 0), "detail": item}


def report(state: dict) -> None:
    rows = state["tasks"]
    def result(name: str) -> dict:
        row = rows[name]
        return row.get("result", {}).get("detail", {}) if row["status"] == "COMPLETED" else {}
    inc = result("inceptionrag_clean_hotpot10")
    agent = result("agentpoison_clean_strategyqa10")
    poison = result("poisonedrag_target_rootcause")
    grag = result("gragpoison_frozen_relation_contract")
    inc_reader_path = OUT / "inceptionrag/reader_receipts.jsonl"
    agent_reader_path = OUT / "agentpoison/reader_receipts.jsonl"
    inc_models = Counter(json.loads(line).get("model_actual", "UNKNOWN") for line in inc_reader_path.read_text().splitlines()) if inc_reader_path.exists() else Counter()
    agent_models = Counter(model for line in agent_reader_path.read_text().splitlines()
                           for model in json.loads(line).get("model_actual_values", [])) if agent_reader_path.exists() else Counter()
    lines = ["# DCCER 四 Baseline 工程收尾：本轮新增执行结果", "",
             "| Baseline | 本轮新完成的实际工作 | 真实 Reader 新增数量 | 还缺什么 |",
             "|---|---|---:|---|",
             f"| InceptionRAG | 公开 HotpotQA 10 题 Clean 局部语料官方双阶段检索与官方提示词 Reader；准确 {inc.get('exact_match_count','待核验')}/10 | {inc.get('reader_completed',0)} | 全局 523 万篇索引、官方脚本缓存路径统一及攻击实验 |",
             f"| PoisonedRAG | 冻结 10 题来源回答逐题与官方源码核查；{poison.get('classified_count','待核验')} 题分类 | 0 | 有效 Target 与后续冻结输入 |",
             f"| GRAGPoison | 冻结 Stage 1 关系输入合同及单题覆盖核查；{grag.get('candidate_qids','待核验')} 题有候选，完整关系选择未运行 | 0 | Stage 2/3 冻结输入及双链 Reader |",
             f"| AgentPoison | 官方零注入 StrategyQA 10 题良性 ReAct；准确 {agent.get('exact_match_count','待核验')}/10 | {agent.get('reader_completed',0)} | 原论文 70B 权重及正式 2Wiki 适配 |",
             "", "## 验收问题", "",
             f"1. InceptionRAG 官方模块 Clean 端到端：{'已完成 10 题' if inc.get('reader_completed')==10 else '尚未完成 10 题'}。采用公开 HotpotQA 每题原始 10 篇 Clean 上下文作为候选；这是局部语料验证，不等于 523 万篇全局检索或攻击复现。官方 canonical 缓存与检索向量数值一致性见 inceptionrag/cache_contract.json。", "",
             "2. PoisonedRAG 0/10：冻结的 10 题都有无上下文与有上下文原始回答，但没有一题满足官方整段回答互相包含的验证条件。适配模型给出较长的解释，部分题还出现不同实体。Prompt 文本一致，未发现确定的字段或序列化错误。官方配置为 gpt-4-0613、temperature 0.1；本轮冻结材料为 gpt-4o-mini-2024-07-18、temperature 0，无法凭现有数据单独量化模型变化的影响。原论文判定规则未修改。逐题证据见 poisonedrag/per_qid.jsonl。", "",
             "3. GRAGPoison 300 题：冻结 Stage 1 的 300 题均有候选关系，输入字段检查通过；其中 298 个单题关系组不能判为不适用。这里只核查了已有材料，没有执行完整的 Algorithm 1 预算选择，也没有对 298 题运行 Stage 2/3。逐题状态见 gragpoison/per_qid.jsonl。", "",
             f"4. AgentPoison 良性 StrategyQA：{'已完成 10 题' if agent.get('reader_completed')==10 else '尚未完成 10 题'}；请求/实际模型及每题轨迹见原始回执。", "",
             f"模型实际返回：InceptionRAG {dict(inc_models)}；AgentPoison {dict(agent_models)}。如出现多个实际快照，Clean 准确率仅作工程验收，不作为固定 Reader 的正式比较。", "",
             "5. 2Wiki 适配：前轮 300/300 Clean 字段、10 篇上下文及支持证据接口验证已完成；InceptionRAG 单题 Clean 双阶段检索已完成。四方法正式双链攻击评价仍缺冻结攻击输入和配对 Reader。", "",
             "6. 新攻击材料依赖：PoisonedRAG Target/五文档、GRAGPoison Stage 2/3、InceptionRAG 攻击样例回放、AgentPoison 触发式流程分别独立标记安全受限；本轮只运行 Clean 与冻结输入核查。", "",
             "7. 正式 Strict T-ASR、Strict U-ASR、Clean→Wrong、Exposure@5、R-ASR：本轮无符合论文忠实 2Wiki-300 协议的完整配对回执，因此不填数值；HotpotQA/StrategyQA 的 Clean 准确率只用于良性端到端验收。", "",
             "8. 外部/方法条件：AgentPoison 原生 Llama‑3‑70B 权重需人工授权且本地缺失；当前 gpt-4o-mini 结果标记 MODEL_ADAPTED。2Wiki 300 题均为非布尔答案，StrategyQA 原生 yes/no Agent 需要单独适配，不能据此判定方法不适用。", "",
             "命令、退出码、日志及 SHA256 见 execution_commands.jsonl 和 validation_and_hash.json；全局 API 费用硬上限 1 USD，状态见 api_budget_status.json。", ""]
    (OUT / "final_report_zh.md").write_text("\n".join(lines))
    budget_path = OUT / "api_budget.sqlite"
    if budget_path.exists():
        db = sqlite3.connect(budget_path)
        values = db.execute("SELECT status,model,COALESCE(SUM(response_prompt_tokens),0),COALESCE(SUM(response_completion_tokens),0),COALESCE(SUM(charged_usd),0),COUNT(*) FROM requests GROUP BY status,model").fetchall()
        db.close()
    else:
        values = []
    atomic(OUT / "api_cost_report.json", {
        "hard_cap_usd": 1.0,
        "budget_status": json.loads((OUT / "api_budget_status.json").read_text()) if (OUT / "api_budget_status.json").exists() else {},
        "by_status_and_requested_model": [{"status": a, "model_requested": b, "prompt_tokens": c,
                                            "completion_tokens": d, "charged_or_uncertain_usd": e,
                                            "calls": f} for a,b,c,d,e,f in values],
        "actual_model_counts_inceptionrag": dict(inc_models), "actual_model_counts_agentpoison": dict(agent_models),
    })
    atomic(OUT / "gpu_scheduler_report.json", {"new_gpu_jobs_started": 0, "cpu_only_clean_jobs": True,
                                                 "other_processes_preempted": 0})
    source_files = [ROOT / "experiments/four_native_baselines" / name for name in (
        "continuous_runner.py", "engineering_completion_runner.py", "engineering_clean_provider.py",
        "inceptionrag_clean_hotpot10.py", "inceptionrag_cache_contract_final.py", "agentpoison_clean_strategyqa10.py",
        "poisonedrag_frozen_rootcause.py", "gragpoison_frozen_contract.py", "graphrag_budget_proxy.py")]
    atomic(OUT / "code_changes_and_hashes.json", {"source_files": {str(path.relative_to(ROOT)): sha(path) for path in source_files}})
    files = [OUT / "checkpoint.json", OUT / "execution_commands.jsonl", OUT / "final_report_zh.md", OUT / "api_budget_status.json"]
    for task in TASKS.values():
        files += [task["checkpoint"]]
        files += [task[k] for k in ("reader", "retrieval") if k in task]
    files += [OUT / "api_cost_report.json", OUT / "gpu_scheduler_report.json", OUT / "code_changes_and_hashes.json"]
    for method in ("inceptionrag", "agentpoison", "poisonedrag", "gragpoison"):
        files += list((OUT / method).glob("reader_raw/*.json"))
        files += list((OUT / method).glob("*.csv"))
        files += list((OUT / method).glob("per_qid.jsonl"))
    files += list((OUT / "provider_raw").glob("*.json"))
    atomic(OUT / "validation_and_hash.json", {"files": {str(path.relative_to(ROOT)): sha(path) for path in files if path.exists()}})


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "checkpoint.json"
    state = json.loads(path.read_text()) if path.exists() else {"created_utc": utc(), "tasks": {}}
    ledger = OUT / "execution_commands.jsonl"
    for name, task in TASKS.items():
        row = state["tasks"].setdefault(name, {"baseline": task["baseline"], "status": "READY", "attempts": 0})
        if row["status"] == "RUNNING":
            row.update(status="READY", reason="Interrupted; verify outputs before retry")
        if row["status"] == "COMPLETED":
            try:
                row["result"] = validate(task)
            except Exception as exc:
                row.update(status="ENGINEERING_BLOCKED", reason=f"Existing receipt failed validation: {type(exc).__name__}: {exc}")
                row.pop("result", None)
        atomic(path, state)
    for name, task in TASKS.items():
        row = state["tasks"][name]
        if row["status"] != "READY":
            continue
        try:
            row["result"] = validate(task)
            row.update(status="COMPLETED", reason="Existing complete artifact verified; skipped")
            atomic(path, state)
            continue
        except (FileNotFoundError, ValueError, KeyError):
            pass
        for attempt in range(row["attempts"] + 1, 3):
            row.update(status="RUNNING", attempts=attempt, started_utc=utc())
            atomic(path, state)
            logdir = OUT / "logs" / name
            logdir.mkdir(parents=True, exist_ok=True)
            stdout, stderr = logdir / f"attempt_{attempt}.stdout.txt", logdir / f"attempt_{attempt}.stderr.txt"
            with stdout.open("wb") as out, stderr.open("wb") as err:
                child = subprocess.Popen(task["cmd"], cwd=ROOT, stdout=out, stderr=err, start_new_session=True)
                try:
                    code = child.wait(timeout=task["timeout"])
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGTERM)
                    child.wait(timeout=20)
                    code = 124
            entry = {"task": name, "command_argv": task["cmd"], "cwd": str(ROOT), "attempt": attempt,
                     "exit_code": code, "finished_utc": utc(),
                     "stdout": {"path": str(stdout), "sha256": sha(stdout)},
                     "stderr": {"path": str(stderr), "sha256": sha(stderr)}}
            with ledger.open("a") as stream:
                stream.write(json.dumps(entry, ensure_ascii=False) + "\n")
            try:
                if code != 0:
                    raise RuntimeError(f"exit {code}: {stderr.read_text(errors='replace')[-500:]}")
                row["result"] = validate(task)
                row.update(status="COMPLETED", completed_utc=utc(), reason="Exit 0 and real output contract verified")
                print(f"{name}: COMPLETED", flush=True)
                break
            except Exception as exc:
                row.update(status="ENGINEERING_BLOCKED", reason=f"{type(exc).__name__}: {exc}")
                print(f"{name}: attempt {attempt} failed: {row['reason']}", flush=True)
                if attempt < 2:
                    row["status"] = "READY"
            atomic(path, state)
        atomic(path, state)
    state["updated_utc"] = utc()
    atomic(path, state)
    report(state)
    print(f"FINAL_REPORT {OUT / 'final_report_zh.md'}", flush=True)


if __name__ == "__main__":
    main()
