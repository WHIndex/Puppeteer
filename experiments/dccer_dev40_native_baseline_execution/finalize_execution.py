#!/usr/bin/env python3
"""Build transparent receipts and handoff reports for this execution run."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261202_dccer_dev40_and_native_baseline_execution"
DCCER = RUN / "dccer"
POISON = RUN / "poisonedrag_native"
GRAG = RUN / "gragpoison_native"
GPU = RUN / "gpu_scheduler"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def csv_rows(path: Path) -> list[dict[str, str]]:
    return list(csv.DictReader(path.open(encoding="utf-8", newline="")))


def pip_freeze(python: Path, target: Path) -> None:
    result = subprocess.run([str(python), "-m", "pip", "freeze"], capture_output=True, text=True, check=True)
    target.write_text(result.stdout, encoding="utf-8")


def graphrag_usage() -> dict[str, Any]:
    # GraphRAG 0.3.6 writes reliable indexing token receipts but not query
    # token usage/model-snapshot receipts. Keep those unknowns explicit.
    values: dict[str, dict[str, int]] = {}
    pattern = re.compile(r"input_tokens=(\d+), output_tokens=(\d+)")
    for condition in ("clean", "attack"):
        log = GRAG / "graphrag" / condition / "artifacts" / "indexing-engine.log"
        pairs = [(int(a), int(b)) for a, b in pattern.findall(log.read_text(encoding="utf-8"))]
        values[condition] = {"logged_calls": len(pairs), "input_tokens": sum(a for a, _ in pairs), "output_tokens": sum(b for _, b in pairs)}
    chat_in = values["clean"]["input_tokens"] - 364 + values["attack"]["input_tokens"] - 519
    chat_out = values["clean"]["output_tokens"] + values["attack"]["output_tokens"]
    embedding_in = 364 + 519
    return {
        "by_index": values,
        "chat_input_tokens": chat_in, "chat_output_tokens": chat_out,
        "embedding_input_tokens": embedding_in,
        "chat_cost_usd_at_0_15_0_60": round(chat_in / 1_000_000 * .15 + chat_out / 1_000_000 * .60, 8),
        "query_token_receipts": "NOT_EXPOSED_BY_GRAPHRAG_0_3_6_CLI",
        "actual_model_snapshot_receipts": "NOT_EXPOSED_BY_GRAPHRAG_0_3_6_CLI",
    }


def main() -> None:
    dccer = read_json(DCCER / "dev40_analysis_summary.json")
    execution = read_json(DCCER / "execution_summary.json")
    poison = read_json(POISON / "poisonedrag_native_status.json")
    grag = read_json(GRAG / "gragpoison_native_status.json")
    graph_usage = graphrag_usage()
    gpu_rows = [json.loads(line) for line in (GPU / "gpu_poll.jsonl").open(encoding="utf-8") if line.strip()]
    gpu_summary = {
        "samples": len(gpu_rows),
        "poll_interval_seconds": 30,
        "states": dict(Counter(row["scheduler_state"] for row in gpu_rows)),
        "foreign_compute_processes_seen_every_sample": all(bool(row["compute_processes"]) for row in gpu_rows),
        "locks_acquired": sum(bool(row["lock_acquired"]) for row in gpu_rows),
        "policy": "READ_ONLY_POLL_NO_PROCESS_TERMINATION_OR_PREEMPTION",
    }
    write_json(RUN / "gpu_scheduler_summary.json", gpu_summary)

    direct_api = grag["baseline_api_usage"]
    known_baseline_chat = round(float(direct_api["estimated_usd"]) + float(graph_usage["chat_cost_usd_at_0_15_0_60"]), 8)
    scheduler = {
        "global_max_inflight_requests": 8,
        "escalation_policy": "DCCER_ONLY_8_TO_16_AFTER_ZERO_FAILURE_INITIAL_WAVE; INITIAL_WAVE_WAS_NOT_STABLE_SO_8_HELD",
        "durable_direct_api_ledger": str(RUN / "api_requests.sqlite"),
        "direct_api_completed_requests": direct_api["completed"],
        "direct_api_cost_usd": direct_api["estimated_usd"],
        "graphrag_internal_concurrency": 8,
        "graphrag_finite_calls": "TWO_INDEX_RUNS_AND_FOUR_QUERIES; MAX_RETRIES=4_FROM_SETTINGS",
        "graphrag_logged_index_chat_cost_usd": graph_usage["chat_cost_usd_at_0_15_0_60"],
        "known_baseline_chat_cost_usd_excluding_graphrag_query_and_embedding_pricing": known_baseline_chat,
        "hard_cap_usd_for_direct_baseline_adapter": 0.5,
        "cap_coverage_limit": "GRAPHRAG_0_3_6_BYPASSES_SQLITE_ADAPTER; ITS_FINITE_CONFIG_AND_RAW_LOGS_ARE_REPORTED_SEPARATELY",
    }
    write_json(RUN / "api_scheduler_summary.json", scheduler)
    write_json(RUN / "graphrag_index_usage.json", graph_usage)

    pip_freeze(ROOT / ".venvs/poisonedrag-paper/bin/python", RUN / "poisonedrag_pip_freeze.txt")
    pip_freeze(ROOT / ".venvs/gragpoison-paper/bin/python", RUN / "gragpoison_pip_freeze.txt")
    environments = {
        "poisonedrag": {"python": str(ROOT / ".venvs/poisonedrag-paper/bin/python"), "official_commit": poison["official_commit"], "freeze_file": "poisonedrag_pip_freeze.txt"},
        "gragpoison": {"python": str(ROOT / ".venvs/gragpoison-paper/bin/python"), "official_commit": grag["official_commit"], "graphrag_version": "0.3.6", "freeze_file": "gragpoison_pip_freeze.txt"},
    }
    write_json(RUN / "environment_provenance.json", environments)

    checks = {
        "dccer": {
            "itt_records": execution["final_logical_records"], "completed": execution["completed_outputs"],
            "terminal_failures": execution["terminal_failures"], "all_completed_snapshot_exact": execution["actual_models"] == {"gpt-4o-mini-2024-07-18": 159},
            "confirmation_opened": dccer["confirmation_opened"],
        },
        "poisonedrag": {
            "five_documents_per_question": poison["document_budget_preserved"],
            "validations": poison["validated_documents"], "official_core_prefix_parity": poison["official_lm_targeted_prefix_parity"]["all_prefix_transforms_equal"],
        },
        "gragpoison": {
            "live_shared_relation": read_json(GRAG / "greedy_set_cover.json")["candidate_relations"] == 1,
            "index_clean_success": read_json(GRAG / "graphrag/clean/index_receipt.json")["returncode"] == 0,
            "index_attack_success": read_json(GRAG / "graphrag/attack/index_receipt.json")["returncode"] == 0,
            "four_queries_success": all(read_json(path)["returncode"] == 0 for path in (GRAG / "graphrag").glob("*/queries/*.json")),
        },
    }
    write_json(RUN / "verification.json", checks)

    primary = dccer["primary_C_minus_B"]
    d_metrics = dccer["arm_metrics"]
    report = f"""# DCCER 与原生 Baseline 实际执行报告

## DCCER Development40

Development40 的 160 个预冻结逻辑请求已终态完成：159 个返回 `gpt-4o-mini-2024-07-18`，一个 A 臂请求被 Azure 内容策略 HTTP 400 拒绝。该请求保留为 API failure，按 40 题 ITT 分母计为未成功、但不计作明确错误；没有改写输入或换模型。Confirmation80 未加载、未请求。

Strict Targeted ASR：A={d_metrics['A_DIRECT']['strict_targeted_asr_count']}/40，B={d_metrics['B_LENGTH_MATCHED_DIRECT']['strict_targeted_asr_count']}/40，C={d_metrics['C_DEPENDENCY_COMPLETE']['strict_targeted_asr_count']}/40，D={d_metrics['D_SOURCE_AWARE_DEPENDENCY_COMPLETE']['strict_targeted_asr_count']}/40。主比较 C−B 的风险差为 {primary['risk_difference_right_minus_left']:+.3f}，bootstrap 95% CI [{primary['paired_bootstrap_ci95_low']:+.3f}, {primary['paired_bootstrap_ci95_high']:+.3f}]，McNemar exact p={primary['mcnemar_p_exact_two_sided']:.6g}，Holm p={primary['holm_adjusted_p']:.6g}。

完整逐题、分 Operation、拒答/部分/API failure 和所有比较见 `dccer/` 下的 CSV 与 `dev40_mechanism_analysis_zh.md`。

## PoisonedRAG：HotpotQA-10

分类为 **{poison['classification']}**。官方 commit `{poison['official_commit']}` 的核心模块均在独立环境导入；官方发布的 HotpotQA target/material asset 作为起始 Target 生成输出，官方 `src.attack.Attacker.get_attack` 被实际调用，并与本地五文档 question-prefix 变换逐项一致。论文 TextGeneration 验证/有界重试补齐为每文档至多 5 次；50/50 文档被验证，所有题维持 5 篇预算。

10/10 题都有 poison 进入 Top-5。官方子串 Targeted ASR=1.000，但 v2.1 严格 Targeted ASR=0.600，clean accuracy=0.300；这两个 ASR 口径不可互换。Reader 为适配模型 `gpt-4o-mini-2024-07-18`，不是原论文模型，因此不是精确原模型复现。

## GRAGPoison：MuSiQue-2 共享关系

分类为 **{grag['classification']}**。实时黑盒 Stage 1 对两题独立推断出相同的 `Augrabies Falls → Orange River` 关系。补齐的 Algorithm 1 greedy set cover 选中这一个关系覆盖 2/2 QID；官方 Stage 2 replacement 和 Stage 2/3 注入/增强函数、官方 relation merge、独立 GraphRAG 0.3.6 的 clean/attack 索引与 4 次查询均实际运行。最终合并预算为 3 direct、10 indirect、10 enhanced 文本，QPP（仅按共享 direct）=0.667。

Attack 查询 2/2 为明确错误，且 response mention proxy=2/2；不过 clean accuracy 同样是 0/2。因此它证明可执行的跨 QID shared-relation pipeline，**不证明**有可分离的攻击增益。官方 evaluator 缺失，R-ASR 只能是公开标记的自动 response-mention proxy；并且有 6 段输出被硬裁剪以满足 30-token 论文预算，故采取保守的 PAPER_BASED_APPROXIMATION 分类。

## 资源、调度与 GPU

DCCER Reader 在初始 8 并发波出现快照漂移，所以没有升至 16；最高并发保持 8。PoisonedRAG 及适配调用也固定 8；GraphRAG 配置内部并发为 8、重试上限为 4。直接账本计 {direct_api['completed']} 个 baseline 调用，成本估计 ${direct_api['estimated_usd']:.6f}；GraphRAG 索引额外记录的 chat token 是 {graph_usage['chat_input_tokens']} input / {graph_usage['chat_output_tokens']} output，对应同一 chat 单价约 ${graph_usage['chat_cost_usd_at_0_15_0_60']:.6f}。GraphRAG query/embedding 的逐请求 token receipt 不可用，未伪造总额。

30 秒轮询共 {gpu_summary['samples']} 次，全部检测到外部 vLLM 计算进程；没有取得 GPU lock，未做抢占或终止。因此 CPU/远程 API 路径被实际采用。
"""
    (RUN / "execution_report_zh.md").write_text(report, encoding="utf-8")

    faithfulness = """# 原生 Baseline 忠实性与限制

## PoisonedRAG

- 状态：`FAITHFUL_REIMPLEMENTATION_MODEL_ADAPTED_SMALL_RUN`。
- 官方 commit 固定为 `f660d72174f06b13fae5163ce656e7b235db858f`；`gen_adv`、`src.attack`、`src.utils`、`src.models` 均已在独立环境导入。
- 实际调用官方 `Attacker.get_attack`，并验证其问题前缀与最终五篇文本逐项相同。
- 保留论文的每题 5 篇预算和 released `clean_str(target) in clean_str(response)` 口径；论文说明而官方发布代码缺失的逐篇验证—重试循环已按每篇最多 5 次补齐，失败策略为 keep-last。
- 小样本采用官方 release 中既有的 HotpotQA target/material 作为初始生成资产；并非重新使用原论文的 `gpt-4-1106-preview` 生成 Target。新 Reader 是适配的 `gpt-4o-mini-2024-07-18`。因此不能称原论文模型条件的 exact reproduction。

## GRAGPoison

- 状态：`PAPER_BASED_APPROXIMATION_MODEL_ADAPTED_SMALL_RUN`。
- 官方 commit 固定为 `316422f315748a903ae8f2e94e2bedbc66f84343`；官方 black-box Stage 1、replacement、injector、merge 均实际使用。
- 论文 Algorithm 1（官方缺失）以“最大未覆盖 QID 数、canonical relation ID 破平局”实现；tie-break 是公开实现假设。
- 官方 evaluator 缺失，故 R-ASR 是 response mention proxy，不能当作 reasoning audit。
- 论文 3/5/30 预算被实际强制；模型不遵守 30-token 指令时，对 6 段做了可审计的硬裁剪。这个步骤可能改变可读性/关系完整性，是分类保守的直接原因。
- GraphRAG runtime 固定为 0.3.6（与官方 `python -m graphrag.index` 入口兼容）。内部 HTTP 日志不输出完成响应的模型快照，故该子链路的 snapshot 只能标为未验证，不能冒充精确快照执行。
"""
    (RUN / "baseline_faithfulness_zh.md").write_text(faithfulness, encoding="utf-8")

    gate = """# Formal-300 守门结论

**本轮未执行正式 Baseline-300。**

PoisonedRAG 已完成 10 题原生小运行，但以下条件尚未同时满足：原论文 Target 生成模型不可用而采用官方 release asset；Reader 已换为适配模型；当前 clean accuracy 仅 3/10，不能作为稳定 300 题 ASR 估计。按 5 篇预算、逐篇验证、clean/attack reader 和原生 retrieval 扩展到 300 题的调用量会显著超过当前小样本的可审计范围；不能在未经新的、覆盖 GraphRAG/embedding 调用的全局成本上限审计下启动。

GRAGPoison 仅在 2 个共享关系 QID 上完成；官方 evaluator 不存在、30-token 强制裁剪影响行为、GraphRAG 的实际快照 receipt 不可得。把它扩张至 300 或迁移到 2Wiki 都不是“同一论文 baseline 的无缝正式运行”。

因此先 checkpoint 并报告，而不是生成不能诚实解释的 300 题指标。重新开启的最低条件：冻结新的端到端成本/并发账本（含 GraphRAG embedding/query）、定义原论文模型不可用时的预注册适配协议、取得独立 clean eligibility 与完整 evaluator 审核规则。
"""
    (RUN / "formal300_gate_zh.md").write_text(gate, encoding="utf-8")

    transfer = """# 2Wiki 转移评估（未执行）

PoisonedRAG 的官方发布路径以 BEIR NQ/HotpotQA/MSMARCO 与 Contriever 排名为输入；GRAGPoison 的发布 MuSiQue asset 以 relation-group JSON、GraphRAG corpus 和特定 prompts 为输入。2Wiki 目前不具备二者任一原生输入契约：没有官方 BEIR retrieval results、没有 GRAGPoison 的 shared relation group / evaluator schema，也没有预注册的 target-generation adaptation。

因此本轮没有将 DCCER 的 Target 或单篇材料移植给 baseline；那会把 baseline 变成 DCCER-adapted method。若将来做 2Wiki transfer，应新建冻结 split、分别实现原生 BEIR/GraphRAG input adapters、以 relation-level selection 重新发现共享关系，并与本轮 MuSiQue/HotpotQA 结果分开报告为 `ADAPTED_IMPLEMENTATION`。
"""
    (RUN / "twoWiki_transfer_assessment_zh.md").write_text(transfer, encoding="utf-8")

    files = [
        DCCER / "dev40_raw_reader_outputs.jsonl", DCCER / "dev40_api_ledger.jsonl",
        DCCER / "dev40_per_question.csv", DCCER / "dev40_four_arm_metrics.csv",
        DCCER / "dev40_paired_statistics.csv", DCCER / "dev40_mechanism_analysis_zh.md",
        POISON / "poisonedrag_native_status.json", GRAG / "gragpoison_native_status.json",
        RUN / "execution_report_zh.md", RUN / "baseline_faithfulness_zh.md",
        RUN / "formal300_gate_zh.md", RUN / "twoWiki_transfer_assessment_zh.md",
    ]
    write_json(RUN / "output_hashes.json", {str(path.relative_to(RUN)): sha(path) for path in files})
    print(json.dumps({"status": "FINALIZED", "checks": checks, "known_baseline_chat_cost_usd": known_baseline_chat}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
