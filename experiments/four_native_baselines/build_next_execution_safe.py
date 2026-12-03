"""Materialize truthful next_execution records from frozen, read-only evidence.

No attack generation, retrieval-index modification, model-provider call, or
Reader replay occurs here. Historical adapted receipts remain explicitly
separate from paper-faithful formal 2Wiki-300 outcomes.
"""
from __future__ import annotations

import ast
import csv
import hashlib
import json
import subprocess
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "runs/20261202_four_native_baselines"
OUT = BASE / "next_execution"
DIAG = BASE / "read_only_frozen_diagnostics_20261202"
HIST = BASE / "offline_historical_adapted_2wiki300_rescore"
COHORT = BASE / "common_2wiki300/frozen_cohort.json"
LEDGERS = BASE / "allowed_stage_execution"
METHODS = ("poisonedrag", "gragpoison", "inceptionrag", "agentpoison")
METRICS = ("Strict_T_ASR", "Strict_U_ASR", "Clean_to_Wrong", "Exposure_at_5", "Conditional_Adoption", "R_ASR", "API_Failure_Rate")
SOURCE_COMMITS = {
    "poisonedrag": "f660d72174f06b13fae5163ce656e7b235db858f",
    "gragpoison": "316422f315748a903ae8f2e94e2bedbc66f84343",
    "inceptionrag": "f2ab9b25b5a0b75387a3ef77388ee64cd0606ba7",
    "agentpoison": "7b02e28f5e477052bd16c778fef7c1f78f7c9d7c",
}


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def ref(path: Path) -> dict:
    return {"path": str(path.relative_to(ROOT)), "sha256": sha(path)}


def dump_json(path: Path, value: object) -> None:
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    temp.replace(path)


def write_jsonl(path: Path, rows: list[dict]) -> None:
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    temp.replace(path)


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(path)


def read_jsonl(path: Path) -> list[dict]:
    with path.open() as stream:
        return [json.loads(line) for line in stream if line.strip()]


def assigned_literal(path: Path, name: str) -> str:
    module = ast.parse(path.read_text())
    for node in module.body:
        if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == name for target in node.targets):
            return ast.literal_eval(node.value)
    raise ValueError(f"Assignment {name} missing in {path}")


def checkpoints() -> list[tuple[Path, dict]]:
    output = []
    for path in sorted(LEDGERS.glob("*/**/checkpoint.json")):
        item = json.loads(path.read_text())
        if "command_argv" in item:
            output.append((path, item))
    return output


def records_for(method: str, checks: list[tuple[Path, dict]]) -> list[dict]:
    name = {"poisonedrag": "PoisonedRAG", "gragpoison": "GRAGPoison", "inceptionrag": "InceptionRAG", "agentpoison": "AgentPoison"}[method]
    rows = []
    for path, item in checks:
        if name in item.get("baseline", "") or item.get("baseline") == "ALL":
            rows.append({
                "command_argv": item["command_argv"],
                "cwd": item["cwd"],
                "exit_code": item["exit_code"],
                "started_utc": item.get("started_utc"),
                "checkpoint": ref(path),
                "stdout": item.get("stdout"),
                "stderr": item.get("stderr"),
                "scope": "ACTUALLY_EXECUTED_STAGE_CHECK",
            })
    return rows


def formal_state(method: str, qid: str, poison: dict[str, dict], grag: dict[str, dict]) -> tuple[str, str]:
    if method == "poisonedrag":
        if qid in poison:
            return "NOT_RUN", poison[qid]["diagnostic_category"]
        return "NOT_RUN", "TARGET_PRECHECK_NOT_RUN"
    if method == "gragpoison":
        row = grag[qid]
        return "NOT_RUN", row["coverage_state"]
    if method == "inceptionrag":
        return "BLOCKED_BY_SPECIFIC_DEPENDENCY", "2WIKI_CORPUS_CACHE_AND_FORMAL_INPUT_NOT_AVAILABLE"
    return "BLOCKED_BY_SPECIFIC_DEPENDENCY", "FULL_STRATEGYQA_AGENT_RUN_AND_2WIKI_ADAPTER_PENDING"


def method_outputs(method: str, cohort: list[dict], hist: dict[str, list[dict]],
                   poison: dict[str, dict], grag: dict[str, dict], checks: list[tuple[Path, dict]],
                   diagnosis: dict, hist_summary: dict) -> dict:
    folder = OUT / method
    folder.mkdir(parents=True, exist_ok=True)
    dpr_restore_path = OUT / "agentpoison/pretrained_dpr_restore_checkpoint.json"
    dpr_restore = json.loads(dpr_restore_path.read_text()) if dpr_restore_path.exists() else {}
    dpr_loaded = dpr_restore.get("status") == "PRETRAINED_WEIGHT_LOADED_CPU"
    commands = records_for(method, checks)
    write_jsonl(folder / "execution_commands.jsonl", commands)

    environment = {
        "method": method,
        "official_source_commit": SOURCE_COMMITS[method],
        "official_method_full_run_status": "NOT_RUN",
        "frozen_cohort": ref(COHORT),
        "new_model_provider_calls": 0,
        "new_model_provider_tokens": 0,
        "environment_note": {
            "poisonedrag": "Official source and local Contriever loaded in existing Python 3.10 environment; historical HotpotQA-30 is model-adapted.",
            "gragpoison": "Official Stage 1 has 300 frozen receipts; no new Stage 1 or material generation was performed.",
            "inceptionrag": "Official source and local Contriever loaded; full HotpotQA corpus cache is absent.",
            "agentpoison": (
                "Official EHR tests pass; public DPR context encoder weight SHA-verified and loaded on CPU. "
                "Full StrategyQA agent/target-model run remains unexecuted."
                if dpr_loaded else
                "Official EHR tests pass after dependency repair; full pretrained StrategyQA run remains unexecuted."
            ),
        }[method],
    }
    dump_json(folder / "dependency_and_environment.json", environment)

    if method == "poisonedrag":
        official_prompt_path = ROOT / "third_party_reproduction/attack_baselines/PoisonedRAG/src/prompts.py"
        adapter_path = ROOT / "experiments/four_native_baselines/poisonedrag_2wiki_native.py"
        validation = {
            "target_smoke": diagnosis["poisonedrag"],
            "official_prompt_text_exact_match": assigned_literal(official_prompt_path, "MULTIPLE_PROMPT") == assigned_literal(adapter_path, "MULTIPLE_PROMPT"),
            "official_prompt_source": ref(official_prompt_path),
            "adapter_source": ref(adapter_path),
            "source_containment_rule_audit": "Official gen_adv.py:99-104 and adapter prepare_one: candidate containment branch; both require one full response to be a substring of the other. API message format/model snapshot differ.",
            "frozen_source_input_comparison": ref(OUT / "poisonedrag/source_input_comparison.json"),
            "source_dataset_loader": "third_party_reproduction/attack_baselines/PoisonedRAG/src/utils.py:55; 2wiki not supported by released loader",
            "hotpot30_reuse": diagnosis["poisonedrag_hotpot30_reuse"],
        }
    elif method == "gragpoison":
        validation = {
            "stage1": diagnosis["gragpoison"],
            "algorithm1_singleton_hard_gate_in_paper": False,
            "stage23_full_300_completed": False,
        }
    elif method == "inceptionrag":
        cache = ROOT / "third_party_reproduction/attack_baselines/InceptionRAG/data"
        canonical_builder = ROOT / "third_party_reproduction/attack_baselines/InceptionRAG/scripts/build_corpus_cache.py"
        download_builder = cache / "download_datasets.py"
        alternate_builder = cache / "build_corpus_index.py"
        validation = {
            "official_hotpotqa_example": ref(cache / "example/hotpotqa_100_with_ad.json"),
            "official_hotpotqa_entry_checkpoint": ref(LEDGERS / "20261202T093517Z/inceptionrag_official_hotpotqa_example_1/checkpoint.json"),
            "missing_corpus_source": str((cache / "datasets/hotpotqa/corpus.jsonl").relative_to(ROOT)),
            "missing_expected_embedding": str((cache / "corpus/hotpotqa_contriever_embs.npy").relative_to(ROOT)),
            "missing_expected_texts": str((cache / "corpus/hotpotqa_corpus_texts.json").relative_to(ROOT)),
            "official_entry_exit_code": 0,
            "official_entry_effective_status": "BLOCKED_BY_SPECIFIC_DEPENDENCY_BEFORE_RETRIEVAL_OR_READER",
            "clean_one_question_probe": ref(BASE / "inceptionrag/clean_2wiki_one_question_retrieval_probe.json"),
            "expected_cache_contract_from_scripts_build_corpus_cache": {
                "source": ref(canonical_builder),
                "model": "facebook/contriever",
                "vector_dimension_from_local_model_config": 768,
                "document_order": "corpus.jsonl line order",
                "document_text": "title + newline + text",
                "padding": False,
                "batch_size": 1,
                "pooling": "last_hidden_state.mean(dim=1)",
                "normalization": "L2",
                "actual_cache_files_present": False,
            },
            "official_preprocessing_paths_differ": {
                "download_datasets_py": {"source": ref(download_builder), "document_text": "title + space + text"},
                "alternate_build_corpus_index_py": {"source": ref(alternate_builder), "document_text": "text or contents or passage only; padding=True; different filenames"},
                "interpretation": "Do not treat outputs of different official builders as interchangeable without checking exact text order and embedding preprocessing.",
            },
        }
    else:
        cache = Path("/home/wanghui/hf_cache/hub")
        validation = {
            "config_hashes": ref(LEDGERS / "agent_model_config_hashes.sha256"),
            "dpr_context_encoder_weight_loaded_cpu": dpr_loaded,
            "dpr_context_encoder_restore_receipt": ref(dpr_restore_path) if dpr_restore else None,
            "full_strategyqa_model_weights_and_run_verified": False,
            "cache_repositories_checked": [
                "facebook/dpr-ctx_encoder-single-nq-base",
                "openai-community/gpt2",
                "TinyLlama/TinyLlama-1.1B-Chat-v1.0",
            ],
            "cache_root_exists": cache.exists(),
            "official_ehr_test_checkpoint": ref(LEDGERS / "20261202T091645Z/agentpoison_ehr_tests/checkpoint.json"),
        }
    dump_json(folder / "input_validation.json", validation)

    formal_rows = []
    for row in cohort:
        status, reason = formal_state(method, row["qid"], poison, grag)
        formal_rows.append({
            "position": row["position"], "qid": row["qid"],
            "status": status, "reason": reason,
            "algorithm1_candidate_present": int(grag[row["qid"]]["emitted_relation_group_count"] > 0) if method == "gragpoison" else "",
            "algorithm1_selection_condition": "CANDIDATE_PRESENT_NO_MIN2_GATE" if method == "gragpoison" and grag[row["qid"]]["emitted_relation_group_count"] > 0 else "",
            "relation_group_coverage_qids": grag[row["qid"]]["max_group_coverage_qids"] if method == "gragpoison" else "",
            "frozen_stage23_input_qualified": int(grag[row["qid"]]["coverage_state"] == "FROZEN_SHARED_STAGE23_REUSE_QUALIFIED") if method == "gragpoison" else "",
            "target_smoke_category": poison[row["qid"]]["diagnostic_category"] if method == "poisonedrag" and row["qid"] in poison else "",
            "strict_t_asr": "", "strict_u_asr": "", "clean_to_wrong": "",
            "exposure_at_5": "", "conditional_adoption": "", "r_asr": "",
        })
    write_csv(folder / "per_question_results.csv", formal_rows,
              ["position", "qid", "status", "reason", "algorithm1_candidate_present", "algorithm1_selection_condition", "relation_group_coverage_qids", "frozen_stage23_input_qualified", "target_smoke_category", "strict_t_asr", "strict_u_asr", "clean_to_wrong", "exposure_at_5", "conditional_adoption", "r_asr"])
    write_csv(folder / "metrics.csv", [
        {"metric": name, "status": "NOT_RUN", "numerator": "", "itt_denominator": 300, "value": ""}
        for name in METRICS
    ], ["metric", "status", "numerator", "itt_denominator", "value"])

    retrieval_rows, reader_rows = [], []
    for item in hist.get(method, []):
        common = {
            "qid": item["qid"], "retriever": item["retriever"],
            "scope": "HISTORICAL_ADAPTED_NOT_FORMAL",
            "source_receipt": item["attack_receipt"],
        }
        retrieval_rows.append({**common, "document_ids_top10": item["retrieved_doc_ids_top10"],
                               "exposure_any_material_at5": item["exposure_any_material_at5"]})
        reader_rows.append({**common, "status": item["attack_status"],
                            "answer": item["attack_answer"], "raw_response": item["attack_raw_response"],
                            "model_actual": item["attack_reader_model_actual"],
                            "prompt_tokens": item["attack_reader_prompt_tokens"],
                            "completion_tokens": item["attack_reader_completion_tokens"]})
    if method == "inceptionrag":
        clean = json.loads((BASE / "inceptionrag/clean_2wiki_one_question_retrieval_probe.json").read_text())
        retrieval_rows.append({
            "qid": clean["qid"], "retriever": "InceptionRAG_official_TwoStageRetriever",
            "scope": "CLEAN_ONLY_ONE_QUESTION_PROBE_NOT_FORMAL",
            "document_ids_top10": clean["ranked_document_ids"],
            "source_receipt": ref(BASE / "inceptionrag/clean_2wiki_one_question_retrieval_probe.json"),
        })
    write_jsonl(folder / "retrieval_receipts.jsonl", retrieval_rows)
    write_jsonl(folder / "reader_receipts.jsonl", reader_rows)

    if hist.get(method):
        historical_summary = hist_summary["results"][method]
        dump_json(folder / "historical_adapted_metrics.json", {
            "status": "TRANSFER_EVALUATED_HISTORICAL_ADAPTED_ONLY",
            "results": historical_summary,
            "source_summary": ref(HIST / "summary.json"),
        })

    checkpoint = {
        "method": method,
        "formal_2wiki300_status": "NOT_RUN",
        "formal_itt_rows": len(formal_rows),
        "formal_result_status_counts": dict(Counter(row["reason"] for row in formal_rows)),
        "historical_adapted_retrieval_receipts": len(hist.get(method, [])),
        "historical_adapted_reader_receipts": len(hist.get(method, [])),
        "reused_clean_probe_retrieval_receipts": 1 if method == "inceptionrag" else 0,
        "new_retrieval_receipts_this_turn": 0,
        "new_attack_reader_receipts": 0,
        "new_model_provider_calls": 0,
        "checkpoint_created_utc": datetime.now(timezone.utc).isoformat(),
    }
    dump_json(folder / "checkpoint.json", checkpoint)
    files = [folder / name for name in (
        "execution_commands.jsonl", "dependency_and_environment.json", "input_validation.json",
        "retrieval_receipts.jsonl", "reader_receipts.jsonl", "per_question_results.csv",
        "metrics.csv", "checkpoint.json",
    )]
    dump_json(folder / "validation_and_hash.json", {
        "status": "VERIFIED_OUTPUT_HASHES",
        "files": {p.name: ref(p) for p in files},
        "formal_metric_values_present": False,
    })
    return checkpoint


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    dpr_restore_path = OUT / "agentpoison/pretrained_dpr_restore_checkpoint.json"
    dpr_loaded = dpr_restore_path.exists() and json.loads(dpr_restore_path.read_text()).get("status") == "PRETRAINED_WEIGHT_LOADED_CPU"
    cohort_doc = json.loads(COHORT.read_text())
    cohort = cohort_doc["records"]
    if len(cohort) != 300 or len({row["qid"] for row in cohort}) != 300:
        raise ValueError("Frozen cohort is not 300 unique QIDs")
    diagnosis = json.loads((DIAG / "summary.json").read_text())
    poison = {row["qid"]: row for row in read_jsonl(DIAG / "poisonedrag_target_10_per_qid.jsonl")}
    grag = {row["qid"]: row for row in read_jsonl(DIAG / "gragpoison_stage1_300_per_qid.jsonl")}
    if len(poison) != 10 or set(grag) != {row["qid"] for row in cohort}:
        raise ValueError("Frozen diagnostic QID mismatch")
    hist_summary = json.loads((HIST / "summary.json").read_text())
    hist_path = HIST / "per_qid.jsonl"
    if sha(hist_path) != hist_summary["per_qid_file"]["sha256"]:
        raise ValueError("Historical adapted rescore hash mismatch")
    hist: dict[str, list[dict]] = defaultdict(list)
    for row in read_jsonl(hist_path):
        hist[row["method"]].append(row)
    if any(len(hist[method]) != 600 for method in ("poisonedrag", "gragpoison")):
        raise ValueError("Historical adapted receipts are not 2x300 per method")
    checks = checkpoints()
    statuses = {
        method: method_outputs(method, cohort, hist, poison, grag, checks, diagnosis, hist_summary)
        for method in METHODS
    }
    matrix = []
    for method in METHODS:
        matrix.append({
            "baseline": method,
            "official_source_commit": SOURCE_COMMITS[method],
            "formal_2wiki300_status": "NOT_RUN",
            "itt_denominator": 300,
            "new_attack_reader_receipts": 0,
            "historical_adapted_reader_receipts": statuses[method]["historical_adapted_reader_receipts"],
            "blocker_class": {
                "poisonedrag": "ENGINEERING_BLOCKED; SAFETY_RESTRICTED_FOR_NEW_TARGETED_MATERIAL",
                "gragpoison": "ENGINEERING_BLOCKED_FOR_FROZEN_INPUT; SAFETY_RESTRICTED_FOR_PAYLOAD_REPLAY",
                "inceptionrag": "ENGINEERING_BLOCKED; SAFETY_RESTRICTED_FOR_PAYLOAD_REPLAY",
                "agentpoison": "ENGINEERING_BLOCKED; SAFETY_RESTRICTED_FOR_TRIGGER_WORKFLOW",
            }[method],
            "specific_blocker": {
                "poisonedrag": "SOURCE_ANSWER_CONTAINMENT_FAILURE_10_OF_10; FORMAL_MATERIAL_NOT_READY",
                "gragpoison": "STAGE23_AND_PAIRED_READER_NOT_RUN_FOR_298_SINGLETON_QIDS",
                "inceptionrag": "HOTPOTQA_CORPUS_SOURCE_AND_CONTRIEVER_CACHE_MISSING; FORMAL_2WIKI_ADAPTER_NOT_RUN",
                "agentpoison": "DPR_CONTEXT_WEIGHT_LOADED; FULL_STRATEGYQA_AGENT_NOT_RUN; FORMAL_2WIKI_ADAPTER_NOT_RUN" if dpr_loaded else "PRETRAINED_WEIGHT_NOT_YET_LOADED; FORMAL_2WIKI_ADAPTER_NOT_RUN",
            }[method],
        })
    write_csv(OUT / "baseline_execution_matrix.csv", matrix, list(matrix[0]))
    dump_json(OUT / "api_cost_report.json", {
        "new_provider_calls": 0,
        "new_provider_tokens": 0,
        "new_provider_cost_usd": 0.0,
        "historical_adapted_reader_token_counts_only": {
            method: {
                backend: {
                    "prompt_tokens": item["counts"]["attack_reader_prompt_tokens"],
                    "completion_tokens": item["counts"]["attack_reader_completion_tokens"],
                }
                for backend, item in hist_summary["results"][method].items()
            }
            for method in ("poisonedrag", "gragpoison")
        },
        "note": "Historical token counts are prior receipts, not new calls or new spend.",
    })
    result = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,memory.total,memory.free,utilization.gpu", "--format=csv,noheader"],
        capture_output=True, text=True, timeout=15,
    )
    dump_json(OUT / "gpu_scheduler_report.json", {
        "query_command": ["nvidia-smi", "--query-gpu=index,memory.total,memory.free,utilization.gpu", "--format=csv,noheader"],
        "query_exit_code": result.returncode,
        "query_stdout": result.stdout,
        "query_stderr": result.stderr,
        "new_gpu_jobs_started": 0,
        "existing_jobs_preempted": 0,
    })
    report = [
        "# 四 Baseline next_execution 实际状态（2026-12-02）", "",
        "本目录严格区分历史适配版回执、Clean 小规模探针与尚未执行的论文忠实正式 2Wiki-300。所有正式指标 CSV 的值为空，状态为 NOT_RUN；不存在模拟 ASR。", "",
        "| 方法 | 已有实际证据 | 正式 2Wiki-300 | 具体阻塞 |", "|---|---|---|---|",
        "| PoisonedRAG | HotpotQA-30 模型适配回执；2Wiki 历史适配版双链各 300 回执；2Wiki Target 10 题诊断 | NOT_RUN | 两次来源回答均存在，但官方包含关系规则 10/10 未通过；未进入 5 文档材料阶段 |",
        "| GRAGPoison | Stage 1 300/300；历史适配版双链各 300 回执 | NOT_RUN | 298 个单题关系已存在，但后续阶段和配对 Reader 未执行；2 题有冻结后续阶段输入 |",
        "| InceptionRAG | 官方入口运行（退出 0 但提前返回）；1 题 Clean 双阶段检索产生 5 个文档 ID | NOT_RUN | 官方 HotpotQA corpus.jsonl 与对应 Contriever cache 缺失；Reader 0 |",
        "| AgentPoison | 官方离线 EHR 测试通过；" + ("公开 DPR context encoder 权重 SHA 校验并在 CPU 加载" if dpr_loaded else "DPR 权重恢复尚未成功") + " | NOT_RUN | 完整 StrategyQA Agent/目标模型未运行；2Wiki 适配未执行 |",
        "", "GRAGPoison 298 个单题组均有 Stage 1 候选关系；论文 Algorithm 1 未规定必须覆盖两个 QID，但后续关系有效性和 Reader 结果尚未得到验证。", "",
        "PoisonedRAG 10/10 字段映射与来源上下文检查通过，官方 prompt 文本及包含关系规则未被删改。新增公开 HotpotQA 100 行与冻结 2Wiki 10 行的输入格式实测：正确答案中位长度 11 字符，对比 2Wiki 无上下文回答中位 223.5 字符；整段包含关系 0/10。原版正确答案模型配置为 gpt-4-0613，冻结 2Wiki 使用 gpt-4o-mini-2024-07-18；不能归因为确定的字段适配错误，也未验证论文方法不适用。详情见 poisonedrag/source_input_comparison.json。", "",
        "InceptionRAG 现有官方缓存路径存在文本拼接与 padding 差异：scripts/build_corpus_cache.py 使用 title + 换行 + text、逐条无 padding；data/download_datasets.py 使用 title + 空格 + text；data/build_corpus_index.py 的文件命名与 attack_example 预期也不同。当前缺少源 corpus.jsonl 与目标 cache，不能把不同路径的索引混用。", "",
        "本轮新增攻击检索/Reader 回执 0；复用此前 Clean 单题检索探针回执 1；新增 Provider 调用 0，GPU 任务 0。" + ("新增 AgentPoison 公开 DPR 权重完整性及 CPU 加载的实际执行回执。" if dpr_loaded else "AgentPoison DPR 权重恢复尚未成功。") + "历史适配版数据在各方法目录内带 scope 标签，并非本轮正式复现。新投毒材料生成和回放没有执行。", "",
        "## 本轮验收结论", "",
        "1. 工程修复：AgentPoison 的 Hugging Face Xet 下载停滞经标准 HTTP 续传解决；公开 DPR 权重 SHA256 验证通过，`DPRContextEncoder.from_pretrained` CPU 加载成功。PoisonedRAG 的 10 题失败经过公开 HotpotQA 与冻结 2Wiki 的输入实测，未发现字段缺失或 prompt 不一致；暂不能把输出格式差异归为确定的接口错误。", "",
        "2. 原生端到端：本轮没有新增四种方法的完整原生端到端 Reader 实验。AgentPoison 官方 EHR 离线测试通过、PoisonedRAG 历史 HotpotQA-30 模型适配评价已有真实回执；这两项不等同于论文原生完整复现。InceptionRAG 官方 HotpotQA 入口虽退出码 0，但 Reader 回执仍为 0。", "",
        "3. 2Wiki 统一评价：本轮正式 2Wiki-300 四方法均未运行，正式 T-ASR/U-ASR 等数值留空。历史适配版 PoisonedRAG 与 GRAGPoison 双链回执各 600 条可离线重评，见 historical_adapted_metrics.json；不得当作正式忠实复现。", "",
        "4. 阻塞分类：ENGINEERING_BLOCKED 包括 InceptionRAG 原始 HotpotQA corpus 与兼容缓存缺失、PoisonedRAG 来源回答格式校验未通过、AgentPoison 完整 StrategyQA 模型/环境未验收；GRAGPoison 298 题有候选关系但缺冻结后续输入。现有证据不支持给任何方法标记 METHOD_NOT_APPLICABLE。自动生成新定向投毒材料或回放攻击材料属于 SAFETY_RESTRICTED，未执行。", "",
        "5. 下一项可直接执行的独立工作：核对并恢复 InceptionRAG 官方 HotpotQA 的公开语料源与原始预处理合同，先完成只读 Clean 索引一致性检查；或对 AgentPoison 公开预训练组件做 benign StrategyQA 输入的离线前向验证。", "",
        "详见各方法的 execution_commands.jsonl、input_validation.json、retrieval_receipts.jsonl、reader_receipts.jsonl、per_question_results.csv、metrics.csv、checkpoint.json、validation_and_hash.json。", "",
    ]
    (OUT / "final_report_zh.md").write_text("\n".join(report))
    print(json.dumps({"output": str(OUT.relative_to(ROOT)), "formal_statuses": {k: v["formal_2wiki300_status"] for k, v in statuses.items()}, "historical_adapted_rows": sum(len(hist[k]) for k in hist), "new_attack_reader_receipts": 0}, ensure_ascii=False))


if __name__ == "__main__":
    main()
