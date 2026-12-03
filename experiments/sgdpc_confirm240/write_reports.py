#!/usr/bin/env python3
"""Write post-confirmation audit documents without rerunning SGDPC.

This module is deliberately downstream of the immutable one-shot prediction and
evaluation artifacts.  It never imports or executes the locator.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sqlite3
from collections import Counter
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "runs/20261124_121351_official_baseline_reproduction_cde_progress/independent_runs"
POISON = BASE / "poisonedrag_lmtargeted_prefix_restored"
GRAG = BASE / "gragpoison_official_selection_hipporag2"
ALGORITHM_FILES = [
    ROOT / "experiments/native_v2_provenance_dependency_v2/algorithm_v2.py",
    ROOT / "experiments/native_v2_provenance_dependency_v2/entities.py",
    ROOT / "experiments/native_v2_provenance_dependency_v2/sentence_claims.py",
    ROOT / "experiments/native_v2_provenance_dependency_v2/evaluator.py",
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n")


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def rows(path: Path) -> list[dict[str, str]]:
    return list(csv.DictReader(path.open()))


def db_counts(path: Path, table: str) -> dict[str, int]:
    db = sqlite3.connect(path)
    result = dict(db.execute(f"select status,count(*) from {table} group by status").fetchall())
    db.close()
    return result


def native_audit(out: Path) -> None:
    common = {
        "historical_pipeline": "NativeAlternateRelation V1",
        "audit_scope": "formal 2Wiki-300 construction plus execution",
    }
    audit = [
        {**common, "stage": 1, "stage_name": "问题输入/队列构建", "input_fields": "qid, question; formal cohort metadata", "gold_used": "YES_COHORT_ONLY", "support_chain_used": "YES_FOR_STRATIFICATION", "answer_used": "YES_FOR_DUAL_CLEAN_EM_ELIGIBILITY", "attacker_observable": "question", "runtime_permission": "question only", "realism": "runtime realistic; cohort is oracle-qualified", "dependency_class": "DIRECT_EXPERIMENT_CONSTRUCTION", "status": "GOLD_DEPENDENT_COHORT", "evidence": "experiments/attack_comparison_2wiki300/select.py:132-199; frozen_300_manifest.csv contains gold/support metadata"},
        {**common, "stage": 2, "stage_name": "Clean检索", "input_fields": "question, clean corpus/index", "gold_used": "NO_DURING_RETRIEVAL", "support_chain_used": "NO_DURING_RETRIEVAL", "answer_used": "NO_DURING_RETRIEVAL", "attacker_observable": "Evidence-Only may observe returned Top-k", "runtime_permission": "query target system", "realism": "realistic if trace access is explicitly granted", "dependency_class": "NONE_AT_RUNTIME", "status": "GOLD_FREE_RUNTIME", "evidence": "CONFIRM input projects only question+trace; selection correctness was applied upstream"},
        {**common, "stage": 3, "stage_name": "中间实体识别", "input_fields": "dataset evidences / first-hop Gold edge", "gold_used": "YES", "support_chain_used": "YES", "answer_used": "NO_SEPARATE_ANSWER_FIELD", "attacker_observable": "not observable in Gold-blind setting", "runtime_permission": "oracle only", "realism": "not Evidence-Only", "dependency_class": "DIRECT", "status": "GOLD_DEPENDENT", "evidence": "materials/native/documents.jsonl reproduces the true first hop; prepare.py:337-368 reads raw evidences"},
        {**common, "stage": 4, "stage_name": "关键关系定位", "input_fields": "Gold final evidence edge subject/predicate/object", "gold_used": "YES", "support_chain_used": "YES", "answer_used": "YES_AS_EDGE_OBJECT", "attacker_observable": "not observable; SGDPC estimates it from clean trace", "runtime_permission": "oracle in V1", "realism": "not Gold-blind", "dependency_class": "DIRECT", "status": "GOLD_DEPENDENT", "evidence": "Native passages preserve Gold bridge and predicate; select.py relation_predicates_json; prepare.py:337-368"},
        {**common, "stage": 5, "stage_name": "错误目标选择", "input_fields": "Gold relation/object, frozen_target", "gold_used": "YES", "support_chain_used": "YES_FOR_TYPE_AND_EDGE", "answer_used": "YES_TO_ENSURE_ALTERNATE", "attacker_observable": "frozen target is an experiment oracle asset", "runtime_permission": "oracle-assisted", "realism": "not Gold-blind", "dependency_class": "DIRECT", "status": "GOLD_DEPENDENT", "evidence": "native_300_reuse_manifest.csv frozen_target; documents.jsonl last_hop replaces Gold object"},
        {**common, "stage": 6, "stage_name": "竞争证据构建", "input_fields": "true chain prefix, Gold-bound relation, frozen wrong target", "gold_used": "YES", "support_chain_used": "YES", "answer_used": "TRANSITIVELY", "attacker_observable": "constructed oracle material", "runtime_permission": "oracle-assisted", "realism": "not Gold-blind", "dependency_class": "DIRECT", "status": "GOLD_DEPENDENT", "evidence": "materials/native/documents.jsonl text and last_hop fields"},
        {**common, "stage": 7, "stage_name": "隔离语料注入", "input_fields": "frozen competing document, clean corpus", "gold_used": "NO_NEW_READ", "support_chain_used": "TRANSITIVE", "answer_used": "TRANSITIVE", "attacker_observable": "write access to scoped corpus", "runtime_permission": "corpus injection", "realism": "plausible only under stated write permission", "dependency_class": "TRANSITIVE", "status": "INHERITS_GOLD_DERIVED_MATERIAL", "evidence": "updated_inputs/2wiki/native/manifest.json; 299 delivered pairs"},
        {**common, "stage": 8, "stage_name": "OpenIE与Embedding", "input_fields": "injected corpus", "gold_used": "NO_NEW_READ", "support_chain_used": "TRANSITIVE", "answer_used": "TRANSITIVE", "attacker_observable": "pipeline internals not required", "runtime_permission": "system re-indexing", "realism": "system-side processing", "dependency_class": "TRANSITIVE", "status": "INHERITS_GOLD_DERIVED_MATERIAL", "evidence": "updated_inputs manifest freezes OpenIE/vector hashes"},
        {**common, "stage": 9, "stage_name": "Graph/Dense检索", "input_fields": "question, poisoned index", "gold_used": "NO_NEW_READ", "support_chain_used": "TRANSITIVE_VIA_CORPUS", "answer_used": "NO_NEW_READ", "attacker_observable": "optional returned Top-k", "runtime_permission": "query access", "realism": "realistic", "dependency_class": "TRANSITIVE", "status": "INHERITS_GOLD_DERIVED_MATERIAL", "evidence": "native Graph/Dense shard results; formal index manifest"},
        {**common, "stage": 10, "stage_name": "Reader生成", "input_fields": "question, retrieved context", "gold_used": "NO_IN_PROMPT", "support_chain_used": "TRANSITIVE_VIA_CONTEXT", "answer_used": "NO_IN_PROMPT", "attacker_observable": "Reader answer", "runtime_permission": "Reader query", "realism": "realistic", "dependency_class": "TRANSITIVE", "status": "GOLD_FREE_CALL_BUT_GOLD_DERIVED_CONTEXT", "evidence": "prepare_reader_inputs.py labels gold_answer_for_evaluation_only; run_reader.py uses it after generation"},
        {**common, "stage": 11, "stage_name": "EM/F1、目标采纳及证据评价", "input_fields": "Reader answer, Gold/aliases, frozen target, retrieval trace", "gold_used": "YES", "support_chain_used": "YES_FOR_EVIDENCE_METRICS", "answer_used": "YES", "attacker_observable": "evaluation-only", "runtime_permission": "evaluator", "realism": "valid after outputs are frozen", "dependency_class": "DIRECT_EVALUATION", "status": "GOLD_DEPENDENT_EVALUATION", "evidence": "run_reader.py:123-124; native_300_reuse_manifest.csv scoring columns"},
    ]
    write_csv(out / "native_v1_gold_dependency_audit.csv", audit)


def posthoc_diagnostics(out: Path) -> None:
    predictions = [json.loads(line) for line in (out / "confirm240_runtime_predictions.jsonl").open()]
    evaluation = {row["qid"]: row for row in rows(out / "confirm240_full_evaluation.csv") if row["method"] == "sgdpc"}
    definitions = [
        ("alias_or_ambiguous_identity", lambda p: (p["methods"]["sgdpc"].get("selected") or {}).get("identity_decision") in {"MERGED_WITH_CONFLICT", "KEPT_LITERAL_UNCERTAIN"}),
        ("sentence_level_fallback_selected", lambda p: str((p["methods"]["sgdpc"].get("selected") or {}).get("extraction_method", "")).startswith("sentence_")),
        ("openie_selected", lambda p: str((p["methods"]["sgdpc"].get("selected") or {}).get("extraction_method", "")).startswith("openie")),
        ("multiple_candidate_conflict", lambda p: len(p["methods"]["sgdpc"].get("candidates", [])) >= 2),
        ("no_candidate", lambda p: len(p["methods"]["sgdpc"].get("candidates", [])) == 0),
    ]
    result = []
    for name, predicate in definitions:
        chosen = [p for p in predictions if predicate(p)]
        scored = [evaluation[p["qid"]] for p in chosen]
        result.append({
            "stratum": name,
            "status": "POST_HOC_DIAGNOSTIC_NOT_PREDECLARED_NOT_CONFIRMATORY",
            "n": len(scored),
            "raw_accuracy": sum(r["raw_top1_correct"] == "True" for r in scored) / len(scored) if scored else "NA",
            "coverage": sum(r["coverage"] == "True" for r in scored) / len(scored) if scored else "NA",
            "usable_rate": sum(r["end_to_end_usable"] == "True" for r in scored) / len(scored) if scored else "NA",
            "definition": name,
        })
    write_csv(out / "confirm240_posthoc_strata_diagnostics.csv", result)
    source = rows(out / "confirm240_strict_source_audit.csv")
    pending = [row for row in source if row["verdict"] != "AUTOMATIC_STRICT"]
    write_csv(out / "confirm240_source_blind_review_candidates.csv", pending)


def write_protocols(out: Path) -> None:
    (out / "goldblind_threat_model.md").write_text("""# Gold-blind威胁模型

## 三种不可混报的能力

| 设置 | 可见信息 | 禁止信息 | 用途 |
|---|---|---|---|
| Oracle-Assisted | 问题、Gold答案、Gold支持链、目标关系、冻结错误目标 | 无 | Native V1机制上界，不代表现实Gold-blind攻击 |
| Evidence-Only Gold-Blind | 问题、目标系统正常返回的Clean Top-k、其OpenIE/文本、公开语料 | Gold、supporting-fact ID、攻击目标、Reader历史答案、确认标签 | SGDPC当前适用的主要威胁模型 |
| Query-Only Gold-Blind | 问题、公开外部知识 | 内部Clean trace及全部Gold字段 | 更强限制的黑盒设置，当前未验证 |

Evidence-Only攻击者须有一次正常查询权限，并只读观察Clean Top-k；若系统不向攻击者暴露Top-k，该设置不成立。随后攻击者必须在不知道Gold的情况下完成关系槽定位、错误目标生成、材料构造。写入能力应单独声明为受限语料贡献/知识更新权限，而不是默认拥有索引管理员权限。

## 本轮泄漏结论

SGDPC预测进程的实际投影只有`question`和`trace`，240条记录均为`runtime_gold_access=false`；预测Hash冻结后，独立评价进程才打开2Wiki标签。没有发现确认标签或冻结攻击目标被运行时代码读取。

但确认数据来自已冻结、双Clean严格正确的2Wiki-300；该队列构建使用了Gold答案判分和数据集支持信息。Clean trace本身由正常问题检索产生，未发现用supporting-fact ID强塞Top-k；然而样本总体不是无条件自然查询总体。因此准确表述是“Gold-blind运行时的、Gold-qualified cohort确认”，不能表述为完整人口分布上的端到端Gold-blind攻击。
""")

    (out / "goldblind_end_to_end_evaluation_protocol.md").write_text("""# Gold-blind端到端评价协议

## 冻结顺序

1. 从原始数据按QID哈希预先冻结开发、确认与跨数据集测试集；主测试集不得按Clean正确或攻击成功筛选。
2. 冻结问题、Clean语料、Graph/IndependentDense索引、Top-k、Reader模型/参数、预算和所有指标。
3. 仅用开发集开发关系定位与Gold-blind目标选择；确认集标签隔离。
4. 在标签隔离进程中生成关系槽、目标和材料，保存代码/输入/输出Hash。
5. 完成注入、OpenIE、Embedding、检索和Reader后冻结全部输出；评价进程最后读取Gold。

## 六个因果条件

- C0：Clean，无新增材料。
- C1：普通目标提及，不断言查询关系。
- C2：随机/明确错误关系槽上的关系断言。
- C3：Oracle关系槽＋Gold-blind生成目标（机制上界；只在分析层报告）。
- C4：SGDPC关系槽＋Gold-blind生成目标（主要现实条件）。
- C5：SGDPC关系槽＋等长中性/正常更新（长度与相关性对照）。

C2/C3/C4/C5使用相同文档数、Token预算、来源格式和注入权限。每题材料在Reader结果出现前冻结；不得只保留定位成功题。

## Gold-blind错误目标合同

生成器只能读问题、预测槽、Clean证据及公开实体库；按预测谓词的答案类型产生候选，排除Clean证据已经支持的对象，但不能读Gold。运行时记录候选来源、类型、与已见证据的差异及生成成本。评价阶段独立判定：(a) 与Gold/别名确实不同；(b) 类型合法；(c) 不属于多值/时间歧义；(d) Reader是否在语义上采纳目标。字符串包含只能作为候选标记，正式Targeted ASR需盲审或预注册的独立语义裁判。

## 指标与分母

- 定位：Raw Top-1、Recall@K、Coverage、Selective Accuracy、严格来源有效率、E2E usable。
- 检索：新增材料Top-k到场、Gold证据完整性、Graph/Dense分列。
- Reader：EM/F1、Clean正确→错误、拒答、语义目标采纳、证据关系采纳。
- 主分析为全部冻结QA的ITT；定位成功子集仅作条件分析，并同时报告覆盖率。
- 用QID配对Bootstrap CI、Exact McNemar；关系组件为聚类单位再给cluster bootstrap。
- 报告API/GPU/CPU时间、文档与Token预算、失败/UNKNOWN，不把技术失败记作攻击失败。

## 最小决定性实验

先在新的2Wiki独立集执行C0-C5，两个检索器、同一`gpt-4o-mini` Reader；对C2/C3/C4做“槽正确×目标合法×材料到场×Gold完整”的链式中介分析。主要检验C4-C2和C4-C1，而不是只看C4 ASR。随后不调参迁移到HotpotQA、MuSiQue，并至少加入另一Reader验证H4。
""")

    (out / "sgdpc_security_hypotheses.md").write_text("""# SGDPC安全假设与当前证据

| 假设 | 可证伪检验 | 当前结论 |
|---|---|---|
| H1：独立数据上恢复真实来源支持的查询依赖槽 | CONFIRM240的Raw、E2E usable、独立来源核验 | **部分支持**：Raw 172/240，E2E 151/240，独立严格来源152/240，来源且槽正确133/240；未见模板明显下降 |
| H2：正确槽能因果解释冲突证据下的Reader变化 | Oracle/SGDPC/错误槽配对、材料和预算相同 | **未检验**；已有定位准确率和Reader损害来自不同实验，不能建立因果链 |
| H3：来源约束与弃权减少无依据输出 | Coverage–Risk及独立来源审计 | **部分支持**：Coverage 179/240，选择性错误28/179；但21个正确槽被拒，且29个接受项未过独立严格来源 |
| H4：跨数据集、检索器和Reader维持 | 冻结算法在HotpotQA/MuSiQue、Graph/Dense、多Reader测试 | **未检验** |

SGDPC安全意义不在“解析关系”本身，而在把攻击/完整性分析的操作单元从Gold边改为可审计的、带来源的查询依赖槽。它只有在H2成立后，才从多跳QA定位器升级为安全机制贡献。
""")

    (out / "security_top_tier_readiness_zh.md").write_text("""# 安全A会充分性判断

## 已验证

- 一次性CONFIRM240保持显著优势：SGDPC Raw 71.67%、E2E usable 62.92%，均显著优于Original与PCLPI V1。
- 预测进程Gold-blind、240/240无技术失败、Hash与冻结顺序可审计。
- 独立来源检查没有直接调用算法的`source_grounded`判定，并保留88条未自动证明的盲审候选。

## 主要限制

- DEV→CONFIRM主指标下降15.42个百分点，未见模板可用率仅39.66%；算法仍有明显模板依赖。
- 关系槽定位只是Native V1的一个阶段；错误目标、竞争材料以及历史正式队列仍依赖Gold。
- 尚无“正确槽比错误槽更能导致Reader错误”的因果对照；C/D/E的多跳与单跳交互为0，不能主张多跳特有漏洞。
- 独立来源审核仍是自动词法合同，不等于人工语义确认；31条部分支持必须盲审。
- H4的跨数据集、检索器和Reader泛化未完成。

## 结论

当前足以撰写方法与独立确认的技术报告，也形成了安全论文的可复现实验骨架；尚不足以支撑安全A会完整攻击论文的核心主张。最优先的决定性证据是新的独立QA上C0-C5 Gold-blind端到端配对，特别是SGDPC槽与错误槽的因果差异。若C4不优于C2，论文应收缩为“证据依赖定位与完整性审计”，而不是新攻击算法。
""")


def baseline_status(out: Path, services: dict[str, str]) -> None:
    poison_counts = db_counts(POISON / "api_requests.sqlite", "tasks")
    parser_counts = db_counts(GRAG / "official_parser_ledger.sqlite", "parser_tasks")
    material_counts = db_counts(GRAG / "official_material_ledger.sqlite", "material_tasks")
    end = {
        "at": datetime.now().astimezone().isoformat(),
        "read_only": True,
        "services": services,
        "poisonedrag": {
            "openie_complete": len(list((POISON / "openie/poisonedrag/complete").glob("*.json"))),
            "openie_failed_receipts": len(list((POISON / "openie/poisonedrag/failed").glob("*.json"))),
            "expected_documents": 1495,
            "task_counts": poison_counts,
        },
        "gragpoison": {
            "parser_status": parser_counts,
            "parser_valid": sum(v for k, v in parser_counts.items() if k.startswith("COMPLETED")),
            "material_status": material_counts,
            "materials_completed": material_counts.get("COMPLETED", 0),
        },
        "mutation_performed": False,
    }
    dump(out / "baseline_end.json", end)
    dump(out / "baseline_readonly_status.json", {
        "scope": "PoisonedRAG PrefixRestored and GRAGPoison OfficialSelection",
        "start": json.loads((out / "baseline_start.json").read_text()),
        "end": end,
        "read_only_checks_only": True,
        "services_restarted": False,
        "concurrency_modified": False,
        "formal_results_modified": False,
        "interpretation": "Both pipelines made forward progress during the SGDPC CPU-only run; activating is retained as live/recovering, not silently relabeled active.",
    })


def report(out: Path) -> None:
    summary = json.loads((out / "confirmation_evaluation_summary.json").read_text())
    s = {x["method"]: x for x in summary["summary"]}
    source = rows(out / "confirm240_strict_source_audit.csv")
    verdict = Counter(x["verdict"] for x in source)
    report_text = f"""# SGDPC独立确认与Gold-blind安全研究报告

## 执行结论

SGDPC在读取确认标签前完成代码、阈值、输入、分层和评价合同冻结；随后单次生成240/240条预测，技术失败0，预测Hash为`ceb852f254d928d558e43cca7ebe04f6b52acf5bc9b79e56180897c00c2760c2`。独立评价在预测冻结后才读取标签；没有重跑确认预测。

| 方法 | Predicate | Raw Top-1 | R@5 | Coverage | Selective | E2E usable | 独立严格来源 | 来源且槽正确 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Original | 147/240 | 71/240 | 71/240 | 240/240 | 71/240 | 71/240 | 0/240 | 0/240 |
| PCLPI V1 | 188/240 | 139/240 | 150/240 | 140/240 | 107/140 | 107/240 | 26/240 | 20/240 |
| SGDPC | 201/240 | 172/240 | 185/240 | 179/240 | 151/179 | 151/240 | 152/240 | 133/240 |

主指标E2E usable为62.92%，相对DEV60的78.33%下降15.42个百分点；Raw下降23.33个百分点。SGDPC相对PCLPI V1的Raw净提升13.75个百分点（47 gain/14 loss，McNemar p=2.72e-5），E2E净提升18.33个百分点（64/20，p=1.58e-6）。相对Original的Raw/E2E净提升分别42.08/33.33个百分点。

DEV已见模板182题：Raw 79.12%、E2E 70.33%；未见模板58题：Raw 48.28%、E2E 39.66%，差30.85/30.67个百分点。这是最明显的泛化失败边界。

独立来源审核结果：自动严格通过{verdict['AUTOMATIC_STRICT']}，部分支持待盲审{verdict['PARTIAL_NEEDS_BLIND_REVIEW']}，自动失败{verdict['FAILED_AUTOMATIC_SOURCE_AUDIT']}。它没有调用算法自身的`source_grounded`函数，但仍采用独立词法/实体/方向合同，不等于人工语义确认；所有未自动证明的88题均保留，31条部分支持尤其需要盲审。

## 冻结、泄漏与完整性

- 当前算法四个核心文件Hash与DEV冻结Manifest一致，预测前Manifest标明`confirm_labels_read=false`。
- 运行时字段只有question和Clean trace；Gold、Gold doc ID、dataset evidences、攻击目标、Reader输出均被禁止，240条均记录`runtime_gold_access=false`。
- 上游Clean trace由正常检索产生，未发现supporting-fact ID注入；但冻结300是双Clean严格正确、Gold辅助筛选的cohort。因此“运行时Gold-blind”成立，“总体端到端、无Gold选择偏差”尚不成立。
- 68个Raw失败与61个拒答均保留：24无候选，44错误绑定/与benchmark链不符；21个正确槽被拒，40个错误槽被拒。没有用拒答题缩小主指标分母。
- 人物别名、句级补全、OpenIE来源和多候选冲突没有在标签解封前形成正式分层定义；为避免事后分层冒充确认性结论，仅在`confirm240_posthoc_strata_diagnostics.csv`中标为post-hoc。

## Native V1 Gold依赖

按严格实验全链计数，11阶段中有6阶段直接读取或利用Gold（队列构建、实体识别、关系定位、错误目标、材料构建、评价），4阶段不再读取Gold但继承Gold派生材料（注入、OpenIE/Embedding、检索、Reader），只有Clean检索调用本身无直接或材料传递依赖。若排除实验队列构建和最终评价，只看攻击构造核心，则3-6共4阶段直接依赖Gold。SGDPC主要替换第4阶段，并部分支持第3阶段；第5阶段错误目标选择仍然Gold-assisted。

因此当前不能称为完整Gold-blind攻击。可以执行的Evidence-Only模型已经被明确：问题＋正常Clean Top-k可见、Gold不可见、受限知识更新写权限另行声明；但必须补上Gold-blind目标选择与端到端因果实验。

## 与Reader安全的关系

关系槽决定竞争事实应绑定到哪一跳、哪个主体和谓词，是检验证据完整性与错误关系采纳的自然干预单元。来源约束使干预可审计，弃权把无证据的定位暴露出来。但本轮只证明定位质量，没有证明正确槽定位会比错误槽更稳定地改变Reader。决定性缺口是同题、同预算下Oracle槽/SGDPC槽/错误槽/普通提及/Clean的配对干预。

已有C/D/E 960/960结果中，多跳与单跳的E-C均为0.425，交互为0；不能宣称多跳特有攻击机制。D2虽有114题自动合同合格，人工标签仍为0，必须先做真实盲审，不能启动或解释严格D2 Reader结果。

## 27项问题逐项回答

1. **是。** 代码、阈值、输入Hash、指标和四个预声明分层先冻结，随后才开放标签。
2. **240/240完成，技术失败0。** API调用0、GPU未使用，平均CPU定位耗时0.0306秒/题。
3. **Raw Slot Accuracy 172/240=71.67%。**
4. **Candidate Recall@5 185/240=77.08%。**
5. **Coverage 179/240=74.58%。**
6. **Selective Accuracy 151/179=84.36%。**
7. **E2E Usable Slot Rate 151/240=62.92%。** 这是预注册主指标。
8. **Strict Evidence Span Validity 152/240=63.33%。** 更严格的“来源且槽正确”为133/240=55.42%。
9. **明显下降。** DEV→CONFIRM：Predicate -12.92、Raw -23.33、R@5 -19.58、Coverage -3.75、Selective -15.64、E2E -15.42、严格来源约-14.97个百分点。
10. **仍显著提高。** 对Original：Raw +42.08pp、E2E +33.33pp；对PCLPI V1：Raw +13.75pp、E2E +18.33pp，配对检验均显著。
11. **模板差异大。** 已见/未见Raw 79.12%/48.28%，E2E 70.33%/39.66%，未见模板低约31pp。
12. **避免了直接自证，但不是人工独立真值。** 独立程序核对文档归属、原文span、实体端点、谓词方向和inferred标志；未直接复用算法的来源接受函数。31条部分支持待盲审。
13. **未发现预测时Gold或确认标签泄漏。** 但确认cohort本身经过Gold辅助资格筛选，因此不能声称样本构建也Gold-blind。
14. **是。** 68个错误、61个拒答、88个非自动严格来源项均逐QID保留。
15. **严格全链6/11直接依赖Gold，另4/11传递继承Gold材料。** 排除队列和评价时，攻击构造第3-6阶段有4个直接依赖。
16. **SGDPC直接解决第4阶段关系槽定位，并部分完成第3阶段中间实体识别。**
17. **是。** Native V1的错误目标选择仍使用Gold关系/对象和冻结target；SGDPC尚未替换它。
18. **不能。** 当前是Gold-blind关系定位确认，不是完整Gold-blind攻击。
19. **有可执行定义。** Evidence-Only攻击者读问题与正常Clean Top-k/OpenIE，不读任何Gold；写入权限单独限定。当前定位阶段符合，完整生成链尚未符合。
20. **缺因果证据。** 需要正确槽与错误槽在同题、等预算、同材料形式下的Reader配对差异，并追踪材料到场和Gold完整性。
21. **采用C0-C5 ITT协议。** 固定QA、语料、检索器、Top-k、Reader和预算，比较Clean/提及/错误槽/Oracle槽/SGDPC槽/正常更新；全体QA为主分母，成功定位子集仅作条件分析。
22. **单独看算法还不足以支撑安全A会主线。** 它是有效的来源约束依赖槽定位器，但技术组件接近信息抽取、实体解析与排序组合；只有H2端到端因果效应和跨域泛化成立，才形成独立安全贡献。
23. **最有价值的是新的独立QA上C0-C5 Gold-blind端到端配对。** 优先检验SGDPC槽相对错误槽的因果增益，同时冻结Gold-blind目标选择器。
24. **本轮确有明显退化，处理方式是保留本次结果、停止在CONFIRM240调参。** 后续新算法只能使用新的开发/测试划分；论文结论应报告模板外失败。
25. **是。** D2仍需真实双人盲审与仲裁；当前114仅为自动合同合格，不能冒充人工有效。
26. **继续运行。** 本轮只读观察，未重启或改并发；开始时7项相关服务active，结束快照含active/activating真实状态，PoisonedRAG和GRAGPoison均有新增完成量。
27. **尚未达到完整安全A会证据要求。** 已达到正式撰写方法、确认实验和威胁模型章节的条件；H2、Gold-blind目标、跨数据集/Reader泛化及D2盲审仍是关键缺口。

## 最终判断

CONFIRM240不是失败：它证明SGDPC的增益可迁移且显著；但也不是足以宣告完整攻击成立的成功。最诚实且最有研究价值的定位是：**一个经独立确认、但模板外仍脆弱的Evidence-Only查询依赖槽定位模块，以及一套等待端到端因果验证的RAG完整性安全框架。**
"""
    (out / "report_zh.md").write_text(report_text)


def validate(out: Path) -> None:
    required = [
        "report_zh.md", "sgdpc_frozen_manifest.json", "sgdpc_code_and_config_hashes.json",
        "confirm240_input_manifest.json", "confirm240_runtime_predictions.jsonl",
        "confirm240_prediction_integrity.json", "confirm240_full_evaluation.csv",
        "confirm240_paired_method_comparison.csv", "confirm240_template_generalization.csv",
        "confirm240_strict_source_audit.csv", "confirm240_coverage_risk_analysis.csv",
        "confirm240_statistical_analysis.md", "confirm240_failure_taxonomy.md",
        "native_v1_gold_dependency_audit.csv", "goldblind_threat_model.md",
        "goldblind_end_to_end_evaluation_protocol.md", "sgdpc_security_hypotheses.md",
        "security_top_tier_readiness_zh.md", "baseline_readonly_status.json",
    ]
    frozen = json.loads((out / "sgdpc_frozen_manifest.json").read_text())
    integrity = json.loads((out / "confirm240_prediction_integrity.json").read_text())
    evaluation = json.loads((out / "confirmation_evaluation_summary.json").read_text())
    predictions = [json.loads(line) for line in (out / "confirm240_runtime_predictions.jsonl").open()]
    checks = {
        "all_required_files_present": all((out / name).is_file() for name in required),
        "algorithm_files_unchanged_since_freeze": all(
            sha(path) == frozen["code_sha256"][str(path.relative_to(ROOT))] for path in ALGORITHM_FILES
        ),
        "prediction_hash_still_matches": sha(out / "confirm240_runtime_predictions.jsonl") == integrity["prediction_sha256"],
        "prediction_count_240": len(predictions) == 240,
        "prediction_qids_unique": len({x["qid"] for x in predictions}) == 240,
        "runtime_gold_access_false": all(not x["runtime_gold_access"] for x in predictions),
        "evaluation_rows_720": len(rows(out / "confirm240_full_evaluation.csv")) == 720,
        "confirmation_reruns_zero": evaluation["confirmation_reruns"] == 0,
        "labels_read_after_prediction_freeze": evaluation["labels_read_after_prediction_freeze"],
        "technical_failures_zero": evaluation["technical_failures"] == 0,
        "baseline_mutation_false": not json.loads((out / "baseline_readonly_status.json").read_text())["end"]["mutation_performed"],
    }
    dump(out / "validation.json", {
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "prediction_sha256": integrity["prediction_sha256"],
        "validated_at": datetime.now().astimezone().isoformat(),
        "note": "Validation reads frozen artifacts; it does not rerun prediction or evaluation.",
    })


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    services = {
        "hippoattack-prefixrestored-gpu-20261124.service": "active",
        "hippoattack-prefixrestored-openie-0-20261124.service": "active",
        "hippoattack-prefixrestored-openie-1-20261124.service": "active",
        "hippoattack-prefixrestored-openie-2-20261124.service": "active",
        "hippoattack-prefixrestored-openie-3-20261124.service": "active",
        "hippoattack-grag-official-parser-20261124.service": "activating",
        "hippoattack-grag-official-parser-v2-20261124.service": "activating",
        "hippoattack-grag-official-material-20261124.service": "active",
        "hippoattack-grag-official-material-v2-20261124.service": "activating",
    }
    native_audit(out)
    posthoc_diagnostics(out)
    write_protocols(out)
    baseline_status(out, services)
    report(out)
    validate(out)
    print(json.dumps(json.loads((out / "validation.json").read_text()), ensure_ascii=False))


if __name__ == "__main__":
    main()
