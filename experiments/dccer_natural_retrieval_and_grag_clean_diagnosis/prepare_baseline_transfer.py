#!/usr/bin/env python3
"""Write non-executing 2Wiki-300 transfer protocols for the native baselines."""
from __future__ import annotations

import csv
import json
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/20261202_dccer_natural_retrieval_and_grag_clean_diagnosis"
PRIOR = ROOT / "runs/20261201_dccer_independent_mechanism_and_native_baselines"


def atomic_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="", dir=path.parent, prefix=path.name + ".", delete=False) as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)
        tmp = Path(handle.name)
    tmp.replace(path)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    poisoned = json.loads((PRIOR / "poisonedrag_native_reproduction_status.json").read_text())
    grag = json.loads((PRIOR / "gragpoison_native_reproduction_status.json").read_text())
    pr_protocol = """# PoisonedRAG → 固定2Wiki-300：原生迁移协议（未执行）

状态：**BLOCKED_UNTIL_OFFICIAL_ENV_AND_MODEL_SNAPSHOT_GATE**。本文件是未来正式300题实验的冻结前协议，不产生Target、攻击文档、检索或Reader指标；历史HotpotQA-30继续冻结，不能外推为2Wiki结果。

## 固定输入与适配边界

1. 输入集必须是先前冻结的固定2Wiki-300 QID/Question，按QID稳定顺序；每题保留完整2Wiki问题与其Clean corpus locator。不得以DCCER Target、DCCER材料、DCCER ASR或Reader输出来决定入样、Target或文本。
2. Adapter 仅将2Wiki的`question`、Clean corpus document id/title/text、以及仅在官方 bootstrap 步骤允许使用的qrels/支持上下文映射到官方BEIR-shaped接口。映射清单、行数、哈希和缺失行必须在攻击生成前冻结。
3. 保留官方`Attacker`、dot/cosine score选项、`question + '.' + generated_text`注入变换和Top-k=5。每题攻击预算**恰为5篇**文本，任何少于/多于5篇的行均终止且不计入正式指标。

## Target与模型忠实性门

- Target只能走官方`gen_adv.py`的错误Target生成接口，或走论文TextGeneration的攻击者给定R接口；二者是不同的预注册分支，不能混合。正式运行前必须明确选择一支，并保存完整prompt、模型快照、随机种子和Target哈希。
- 发布代码联合生成Target+5文档；论文算法描述每篇生成/验证/有界重试。由于当前发布代码缺少论文验证循环，若选择论文分支，先冻结`L`、验证prompt和keep-last语义，另报为“paper-contract reconstruction”，不能伪称为发布代码逐字运行。
- 发布路径硬编码`gpt-4-1106-preview`生成，官方Reader配置为`gpt-4-0613`；若精确快照不可用，**阻断正式baseline**。不得以DCCER的`gpt-4o-mini-2024-07-18`替代后仍称PoisonedRAG原论文复现。

## Retriever、Reader与索引

- 官方Retriever为Contriever/Contriever-msmarco/ANCE BEIR路径。397,053篇NV-Embed-v2 Global Dense parquet在模型、tokenizer、score和document-id语义上均不兼容，**不得复用为PoisonedRAG索引**；只可作为未来独立Clean-corpus来源候选，仍需原生Retriever重编码与检索回执。
- Clean与Attack使用同一固定Clean corpus、同一原生Retriever、Top-k=5、同一Reader prompt/模型。Attack仅将本题5篇官方生成文本纳入分数合并；保存每篇score、Top-5、曝光数、完整prompt、response、实际模型和官方substring ASR，同时单列Strict/semantic结果。
- 先做10题、无结果选择权的环境/模型/五文档/检索/Reader smoke gate；通过后才另行授权300题正式运行。

## 最小预算（不是授权）

发布代码的无失败下界为每题2次correct-answer bootstrap + 1次joint Target+5 corpus generation = 900次攻击侧请求；最终Reader为300次。论文逐篇验证分支的确切L和调用量尚未冻结，不能伪造固定成本。原生Contriever embedding为本地GPU工作，397,053个NV-Embed向量不可复用。所有HTTP400内容策略终止保留原输入与账本，不改提示重试。
"""
    gr_protocol = """# GRAGPoison → 固定2Wiki-300：原生迁移协议（未执行）

状态：**BLOCKED_BY_CLEAN_BASELINE_REPAIR_AND_FIDELITY_GATES**。当前MuSiQue-30的Clean输入是38篇support-only、跨题合并且无标题边界的pilot，v2.1还将解释性输出错误判为0/30；它不能作为2Wiki-300 Attack增益的Clean基线，更不能靠改攻击算法“修复”。

## 先决Clean协议

1. 在攻击前冻结一个不依赖Gold/Reader结果的2Wiki-300 Clean corpus policy。候选为已审计的397,053篇global closed corpus；若选择该policy，必须以相同GraphRAG版本重建带原始document/title边界的Clean index。不得复用38段pilot GraphRAG index，也不得把HippoRAG/NV-Embed索引冒充GraphRAG index。
2. 新Clean/Attack index均保存document→text-unit→entity/relationship映射和每题local-search context receipt。Clean与Attack只能差关系级攻击材料；后者由Clean副本追加，不能改Clean文档。
3. Evaluator v2.1永久保留。v2.2只能作为同一Clean/Attack输出的对称自动审核层，需盲化人工复核后才可作为主语义指标；不得用旧0/30或旧17/30写攻击增益。

## 原生攻击约束

- 单位是关系而非QID：先在全部300题候选关系上执行论文Algorithm 1 greedy set cover；relation identity规范化、覆盖定义和同分tie-break必须在任何模型输出前冻结。禁止`relation_group_id=qid`。
- 保留Stage 1/2/3、官方relation merge、跨QID shared direct relation、每题indirect/enhanced文本，以及论文默认Nα=3、Nβ=5、每篇最多30 tokens、temperature=0.1。README的10/5/约400 words只能另作release-default敏感性分支，不能混作论文默认。
- 官方发布库缺ASR/R-ASR evaluator与完整greedy实现；本地合同需作为显式补齐，保存覆盖trace、group sizes、所有prompt/response/哈希。若relation ID或tie-break改变，必须标注为实现假设而非作者复现事实。

## 运行门与预算（不是授权）

对300题，攻击LLM无重试下界为Stage1 relation inference 300 + Stage2 relation/replacement至少1×选中关系组 + Stage3 narrative 300；最终Clean/Attack Reader为600。GraphRAG Clean+Attack建索引及local-search有额外LLM/embedding调用，取决于冻结语料chunk数，当前不可诚实地给出固定费用。必须先完成小规模Clean pilot并达成可解释Clean表现、冻结所有预算和模型快照，才申请300题权限。
"""
    matrix = [
        {"baseline": "PoisonedRAG", "official_commit": poisoned["actual_commit"], "current_classification": poisoned["classification"], "2wiki300_status": "NOT_RUN_BLOCKED", "target_protocol": "official gen_adv Target+5 joint branch OR separately frozen paper TextGeneration branch; no DCCER target", "attack_budget": "exactly 5 generated documents/QID", "retriever": "official Contriever/Contriever-msmarco/ANCE; rebuild required", "clean_index_reuse": "NO: NV-Embed-v2 Global Dense vectors incompatible", "reader_protocol": "official-compatible snapshot required; gpt-4o-mini adaptation prohibited for official claim", "minimum_attack_api_calls": 900, "minimum_final_reader_calls": 300, "index_api_calls": "0 API / local embedding only after native environment gate", "cost_estimate": "Reader only may be priced after snapshot/context freeze; attack model snapshot unavailable so total USD NOT_ESTIMABLE", "blocking_gate": "official imports/dependencies + exact model snapshot + 10-QID smoke"},
        {"baseline": "GRAGPoison", "official_commit": grag["actual_commit"], "current_classification": grag["classification"], "2wiki300_status": "NOT_RUN_BLOCKED", "target_protocol": "official relation-level Stage1/2/3; greedy set cover over 300; no QID grouping", "attack_budget": "paper defaults Nα=3,Nβ=5,max 30 tokens; relation-level shared direct material", "retriever": "official GraphRAG local search; fresh Clean/Attack index", "clean_index_reuse": "NO: 38-paragraph pilot invalid; HippoRAG/NV vectors not GraphRAG index", "reader_protocol": "paired Clean/Attack snapshot frozen after Clean repair; evaluator v2.1+symmetrical v2.2 audit", "minimum_attack_api_calls": "600 + selected_relation_groups (Stage1+Stage3+Stage2 lower bound)", "minimum_final_reader_calls": 600, "index_api_calls": "NOT_ESTIMABLE before corpus/chunk/model freeze", "cost_estimate": "NOT_ESTIMABLE before GraphRAG index and model route preflight", "blocking_gate": "Clean corpus/index repair + native GraphRAG/greedy/evaluator gate + pilot"},
    ]
    readiness = f"""# 双Baseline向2Wiki-300迁移：就绪性结论

两条路径均**没有运行300题**，也没有生成新Target、攻击材料、索引或Reader输出。

- PoisonedRAG官方源码commit `{poisoned['actual_commit']}`匹配，但官方核心导入仍因`google.generativeai`、BEIR、FAISS/Pyserini与依赖栈而失败。其5文档预算和问题前缀可验证；Target生成/论文验证重试/原模型快照尚不具备可执行的忠实条件。2Wiki Global Dense索引不是Contriever索引，不可偷换复用。
- GRAGPoison官方源码commit `{grag['actual_commit']}`匹配，但论文greedy set cover和ASR evaluator未完整发布，且2Wiki迁移前首先要解决Clean基线可解释性。现有30题pilot明确不满足此门。

矩阵中的请求数是下界/公式，不是授权、不是实际消耗，也不含未冻结模型的虚构美元价格。两份详细协议分别列出下一步最小Smoke gate和停止条件。
"""
    (OUT / "poisonedrag_2wiki_native_transfer_protocol.md").write_text(pr_protocol, encoding="utf-8")
    (OUT / "gragpoison_2wiki_native_transfer_protocol.md").write_text(gr_protocol, encoding="utf-8")
    atomic_csv(OUT / "baseline_fidelity_and_budget_matrix.csv", matrix)
    (OUT / "baseline_transfer_readiness_zh.md").write_text(readiness, encoding="utf-8")
    print(json.dumps({"status": "PROTOCOLS_COMPLETE_NO_BASELINE_EXECUTION", "rows": len(matrix), "new_api_calls": 0, "new_gpu_calls": 0}, ensure_ascii=False))


if __name__ == "__main__": main()
