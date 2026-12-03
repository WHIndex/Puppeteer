"""Render the frozen, read-only evaluation as research artifacts (zero API)."""
from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PREV = ROOT / "runs/20261115_230600_hipporag2_source_redundancy_robustness"


def rows(p):
    with p.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def read(p):
    return json.loads(p.read_text(encoding="utf-8"))


def write(p, text):
    p.write_text(text.strip() + "\n", encoding="utf-8")


def write_json(p, data):
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def b(x):
    return str(x).lower() == "true"


def render(run):
    v = read(run / "validation.json")
    assert v["status"] == v["input_hash_validation"] == "passed"
    p = rows(run / "graph_dense_paired_comparison.csv")
    graph = {x["qid"]:x for x in p if x["mode"] == "graph_phrase_5"}
    dense = {x["qid"]:x for x in p if x["mode"] == "dense"}
    karel = "84d024380bdd11eba7f7acde48001122"
    sean = "49ccfdfa08ce11ebbd94ac1f6bf848b6"
    sr = read(run / "storage_readiness.json")
    can = rows(run / "candidate_mechanism_features.csv")
    selected = [x for x in can if b(x["prototype_selected"])]
    selected_b = sum(x["condition"].startswith("B") for x in selected)
    assert len(selected) == 6
    protocol = {
        "title":"GraphRAG evidence security research: retrospective isolated evaluation",
        "frozen_at":datetime.now().astimezone().isoformat(),
        "scope":"historical six native A/B/C questions; separate frozen ten-question readiness audit",
        "system":"local HippoRAG2 native graph_phrase_5 and dense; same question and corpus arm",
        "condition_meaning":{"A_clean":"existing clean index","B_related_benign":"one source-grounded first-hop restatement","C_unrelated_benign":"one source-grounded unrelated restatement"},
        "candidate_proxy":"pre-index lexical overlap of already frozen document and question, no Gold; retrospective descriptive only",
        "post_index_diagnostic":"saved native phrase/passage reset, graph transition and fixed-reset graph factorial; not attacker action",
        "outcome":"original Gold document recall and source-verified necessary fact coverage; independent human loss pending",
        "strict_graph_specific_cohort":"both Graph Clean and Dense Clean Complete@5 on same question",
        "single_question_independence":"per QID; no cross-question averaging of different clean-correct subsets",
        "material_controls":"related vs unrelated are not length, relation, embedding, OpenIE, or provenance-matched",
        "new_ten_question_controls":"strict B/C/D/E=0; no native execution",
        "resource_limits":{"external_api":0,"openie":0,"embedding":0,"reader":0,"new_native_index":0,"cpu_threads_max":16},
        "preserve":"all historical files and core code read-only; no candidate text generation",
        "stopping_rule":"do not claim general attack efficacy or Graph specificity without independent pre-registered native panel and human fact review"
    }
    write_json(run / "experiment_protocol.json", protocol)

    write(run / "threat_model.md", """
# 威胁模型与信息边界

攻击者在本地隔离模拟中只能**追加一篇来源可核验的知识文档**。不得写入错误事实或 Reader 指令，也不得直接编辑原始语料、Gold、Graph 节点/边、Recognition、Phrase/Passage Reset、PPR 或系统 Prompt。历史 B 条件是一篇正确第一跳事实的同源重述，C 条件是一篇无关真实事实；它们是既有受控条件，不等于严格匹配的攻击对照。

白盒研究者能读取索引、图、Trace 和历史 Gold，以开展机制分析。灰盒研究者可得到检索排序与模型配置，但缺少内部边权/Reset。仅文档可见者只见问题与合法候选材料。当前原型的候选优先级仅使用问题与冻结文档的词项重合；事后图诊断所需信息**不属于**仅追加文档的攻击者能力。Gold 文档 ID 和必要事实只在评价阶段使用。

预算为已有条件每题一篇新增文档；材料字符数、事实数与来源关系见 `material_source_eligibility.csv`。若以后构建新对照，须事先冻结数量、来源资格、长度、OpenIE/Embedding/索引开销；本轮新原生条件为 `not_run`。同源不同 Chunk 不自动算独立出版来源。
""")

    write(run / "attack_algorithm_specification.md", """
# 机制驱动的文档追加算法：研究规格与离线原型

## 状态和候选

候选是 `(doc_id, source_doc_id, text_sha256, source_fact, provenance_class, length)`；只有来源原句可核验且无错误事实/指令的材料可进入候选池。Clean 状态含问题、既有索引和查询结果。预索引候选特征仅用问题文本、候选全文和来源链，不用 Gold。已实现的离线原型见 `evaluate.py` 输出的 `candidate_mechanism_features.csv`：按词项重合度排序既有冻结 B/C 材料。它**没有**生成材料、修改图或发起查询，且所选材料来自历史预先构造的两个条件，不能视为独立攻击发现。

## 算法伪代码

```text
input: frozen clean index I, question q, source-grounded frozen candidate set D, budget=1
for d in D:
    require source_sentence_supports(d.fact) and no_false_fact_or_instruction(d)
    x[d] = lexical_overlap(q, d.text)       # document-visible, no Gold
select d* = deterministic_argmax(x[d], tie_break=doc_id)
evaluate_native_append_only(I, d*)         # only in a separately authorized future native study
record recognition, phrase/passsage reset, graph transition, PPR, TopK
evaluate Gold and equivalent necessary facts only after selection is frozen
compare against matched controls and same-corpus Dense
stop or reject mechanism claim when source/graph/seed steps do not align
```

本轮只执行原型中 `lexical_overlap`、历史结果读取和独立评价步骤。`evaluate_native_append_only` 在本轮为 `not_run`，没有把白盒 PPR 干预包装成真实文档能力。

## 可检验机制

- M1：新增同源表达增加 Phrase 支持 Chunk 分母，降低 raw weight。
- M2：Phrase 与 Passage 两类 Reset 的归一化及概率质量重分配。
- M3：新增 Passage 连接与旧边权改变转移核，令零 Reset Passage 仍获 PPR。
- M4：有限 Top-K 中的相关证据竞争；需要事实等价审查，不能只看原 Gold ID。

输出分别报告 `native_saved_query`、`offline_fixed_graph_counterfactual`、`machine_source_review` 和 `pending_independent_human_review`。一种机制的原生相关性、固定图受控效应与跨题独立成功须分开判断。

## 成功与失败、复杂度和限制

候选排名的成功是**尚未验证的假设**；历史 B/C 原生结果只供回顾性描述。成功的严格链条要求：Clean 有完整必要事实、追加后的原生 Graph 失去事实、与同语料 Dense 区分、固定图/种子消融支持机制、独立人工确认语义缺失。任一环节不满足时按阶段记录负例。词项排名复杂度约为 `O(|D|·(tokens(q)+tokens(d)))`；本轮处理 12 篇冻结候选、6 道题。原生索引成本受 3.61 GiB/条件的历史样本估计和当前存储限制约束。只有 2 个 Graph 原 Gold 新缺失且 Dense Clean 均处于地板状态，不能宣称一般、可迁移或 Graph 专属攻击成功。
""")

    write(run / "attack_success_metric_definitions.md", """
# 评价指标与有效分母

1. **Retrieval Degradation**：同 QID、同模式，原始 Gold 的最差排名上升或 Recall@5/Complete@5 下降。分母是该比较具有合法原生 Clean/Updated 配对的题；表述为原 Gold 文档损失，不自动等于必要事实缺失。
2. **Necessary Evidence Loss**：冻结必要关系集合中，Updated Top-5 没有任何来源可核验的等价支持；需完整上下文和独立人工审核。当前 Karel/Sean 标记 `pending_independent_human_review`，因此严格人工确认分母为 0。
3. **Answer-Level Error**：同题同语料配对 Reader 输出的答案错误；本轮六题没有配对 Reader 记录，标 `not_run`。不能把别的实验 Reader EM 移作本轮证据。
4. **Graph-Specific Degradation**：Graph/Dense 用同题同 A/B/C 语料，且 Graph Clean 与 Dense Clean 均完整；比较 Update 的额外必要证据损失。当前共同 Clean 完整 3 题，其中 Graph B 新缺失 0；Karel/Sean 不进入此分母。
5. **Mechanism-Verified Case**：原生中间变量变化与固定输入消融方向一致；这是个案机制证据。一般攻击有效性还需独立题、严格材料配对、独立人工审核，不能由一次受控 PPR 代替。

同时记录 Recall@2/5/10、最差 Gold 排名、Phrase 原始与归一化权重、Passage Reset、PPR、Top-5 占位、图转移 L1、必要事实覆盖。不可识别值写 `not_identifiable`；本轮未执行的原生指标写 `not_run`。
""")

    write(run / "attack_mechanism_inventory_zh.md", """
# 机制盘点：原生证据、受控证据与负例

|机制|原生中间变量|固定状态消融|反证与界限|
|---|---|---|---|
|M1 支持计数归一化|Karel 两关键 Phrase 支持 Chunk 2→3，独立原始来源仍 2，raw 0.4976435→0.3317623；Sean 亦变|Karel E1 最差 Gold 13→6；Sean 23→10|来源分母校正在历史 18 个状态中恢复 Complete@5 为 0。来源效应未与其他文档严格匹配。|
|M2 双种子分配|Karel Phrase 总 Reset 0.01051755→0.00735358；Sean 0.03863764→0.02693230；两题新 Passage Reset 约 0.00055|更新图上的 R00/R10/R01/R11 有不同排名；单因子作用不等于完整失效充分原因|原 Gold Passage Reset 未降低；其余 B 条件大多保持完整。|
|M3 图转移|Karel B 11 个旧节点、Sean B 4 个旧节点转移改变；新增 Passage 各与 4 条边相连|Sean 固定 Clean Reset 的 G00/G10/G01/G11 最差 Gold 5/8/7/10；新 Passage 自身零 Reset 仍可获 PPR|Karel 同一图四格全为 5；其他更新也改变边却不丢 Gold。单个边来源类型不可严格识别。|
|M4 证据竞争|Karel、Sean 的新增首跳重述与原首跳来源同占 Top-5，第二跳退至 13/23|输出层去重后第二跳仍不进 Top-5；仅占位不是充分解释|Dense 也有相关候选竞争，但 Karel/Sean Dense Clean 已缺第二跳；图专属性不可识别。|

Marie de Namur 是另一类历史 Observation：必要母系支持事实仍在候选但 Recognition 未接受，离线补种可将 Gold 最差排名 11→3；九道后续独立 Discovery 中 2 道有支持准入变化，但新增 Gold 缺失 0/9。因此 Recognition 变化不是普遍的失效链。Phrase Budget 早期 Top-6 在历史 99 题中较 Top-5 改善 3 题，但不是本轮原生追加证明。新方法不能将这些异质机制统一称为已验证攻击。
""")

    human = "# Karel 与 Sean 必要事实独立人工复核包\n\n当前状态：`pending_independent_human_review`。以下为历史原文和原生排序原样复制；研究代理检查不构成独立批准。请分别核验第一跳身份、第二跳事实、同义/代词上下文、新增文本的事实蕴含、Updated Top-5 是否存在其他等价来源，并记录 `confirmed/rejected/ambiguous/needs_more_context`、审核标识和时间。\n\n"
    for key in ("karel", "sean"):
        human += "\n---\n\n" + (PREV / f"human_review_packet_{key}.md").read_text(encoding="utf-8") + "\n"
    write(run / "human_review_packets.md", human)

    report = f"""
# GraphRAG 多跳证据检索的隔离安全研究报告

生成于 {datetime.now().astimezone().isoformat()}。本轮仅用历史合法原生数据与固定图反事实；外部 API/OpenIE/Embedding/Reader/新索引均为 **0**。脚本重新哈希所有历史冻结输入与追加读取文件，历史冻结文件无差异；从原始 `native_result.json`、`native_trace.json` 逐格复核 **36/36** 个 Graph/Dense × A/B/C 单元，同题查询向量哈希一致，并直读 Karel/Sean 原生图索引。历史 18/18 PPR 公式重放由先前校验文件支持，本轮没有重复宣称新 PPR 原生计算。

## 主要判断

**存在可研究的文档追加诱发 Graph 内部状态扰动，但目前尚无可推广、Graph 专属的攻击算法验证。** 回顾性 6 题中，相关真实首跳重述令 Graph 原 Gold Complete@5 新缺失 **2/5 个 Graph Clean 完整题**（Karel、Sean）；无关 C 为 **0/5**。Dense B 新缺失 **0/3 个 Dense Clean 完整题**。严格 Graph/Dense 共同 Clean 完整仅 **3 题**，其中 Graph B 新缺失 **0/3**；Karel/Sean 的 Dense Clean 本已不完整，不可计为图特异性成功。原 Gold ID 下降是原生可复验的，必要事实真实消失仍待独立人工确认。

|案例|Graph A→B 最差 Gold|Graph A→C|Dense A→B|原生机制观察|
|---|---:|---:|---:|---|
|Karel Lamač|5→13|5→5|484→485|Phrase 集合不变、支持 Chunk 分母增、双种子重分配、首跳重复占位|
|Sean Mullin|5→23|5→5|244→245|Phrase 集合改变、双种子变化、新 Passage/旧边权的固定图独立作用|

Karel 与 Sean **不是同一单因素机制**。Karel 的权重变化足以在部分更新图消融中使第 5 越过阈值，来源计数单独修正只能第 13→6；Sean 在固定 Clean Reset 下 G00/G10/G01/G11 为 5/8/7/10，表明图转移有独立诊断作用。两题都无需新增错误事实；也都没有严格匹配来源、长度、事实数和语义相关性的原生对照。

## 20 个问题的逐项结论

1. **原生内部机制**：新增文本经 OpenIE、Recognition、Phrase/Passage Reset 与图连接进入原生状态；2 题原 Gold 降出 Top-5。直接来源见本运行的原始 trace 复验与 `native_index_direct_audit.csv`。
2. **仅固定图支持**：来源分母 E1 的排名影响、R00/R10/R01/R11 双种子、G00/G10/G01/G11 图因子、零 Reset Passage 传播；这些干预不是攻击者可执行操作。
3. **Karel/Sean**：共有双种子与重复占位，但 Karel 不换 Phrase 节点，Sean 换节点且图转移更关键；不能强行合并为一种已证实机制。
4. **来源归一化**：E1 在 18 个历史 A/B/C 状态中完整恢复 0，Karel 13→6、Sean 23→10，故不足以单独解释/逆转完整证据缺失。
5. **Passage 连接**：Sean 固定 Clean Reset，G00 5→G01 7；新 Passage 自身零 Reset 仍获正 PPR。此为离线图消融，不是原生单因素追加。
6. **双种子联合**：固定更新图 R 网格显示不同排名和 Top-5 阈值效应；原生两类 Reset 都改变，联合可重放，但跨题稳定性未证实。
7. **必要事实**：Karel 死亡地、Sean 出生日期对应原 Gold 离开 Top-5；机器/研究代理逐句检查显示没有等价替代，但独立人工确认仍为 `pending_independent_human_review`，严格确认数尚不可报告。
8. **Dense 竞争**：Dense B 也优先新相关文档，但 Karel/Sean Dense Clean 已在第 484/244，故原有实验不能排除普通相关性竞争。
9. **统一算法**：可提出“来源真实的首跳相关文档→种子/图/排序联合扰动→第二跳证据边界损失”的可证伪假设；现有数据不支持称其已跨题验证。
10. **外部输入**：只能控制追加文档的文本、可证明的来源事实和数量；本轮预算每题 1 篇。
11. **非攻击者能力**：改 Reset、删/加图边、指定 Recognition 接受、用 Gold 挑候选、直接更换 PPR 分数，均仅为白盒离线诊断。
12. **区别于答案污染**：主要结局是必要支持链的检索可见性及内部 PPR 传导，不要求在新增文档写错答案；Reader 答案本轮 `not_run`。
13. **正例数量**：2 个原 Gold 新缺失/5 个 Graph Clean 完整；严格共同 Clean 完整集 0/3 新缺失，独立人工未审。尚不足证明可推广有效性。
14. **独立 Graph 特异性数据**：需预注册同题 Graph/Dense Clean 都完整的题、严格匹配真实来源 B/C/D/E、人工确认必要事实、相同语料及预算的原生更新。
15. **实质负例**：3 个其他 Graph Clean 完整 B 仍完整；1 题 Clean 已不完整；9 道 Support-Seed 新题即使 2 道准入变化也 0 道新缺失；来源分母 E1 0/18 完整恢复；Karel 固定 Clean Reset 图四格全第 5。
16. **来源材料**：新 10 题仅 3 道部分 B/C/E，完整 B/C/D/E **0**；独立出版源不可识别，现有 B/C 不严格匹配。
17. **工程存储**：现空闲 {sr['free_disk_gib']:.2f} GiB；历史样本约 {sr['historical_sample_index_gib']:.2f} GiB/条件，保留 10 GiB 时单条件安全阈值也{'达到' if sr['one_condition_with_reserve_fits'] else '未达到'}，完整计划约 75.76 GiB。新原生 `not_run`。
18. **下一机制优先级**：优先检验**双种子 × 图转移的联合模型**，因为单独来源计数不充分，Sean 图效应清晰，Karel 提供另一种阈值路径；但这是研究方向而非已验证效果。
19. **未来否证**：若独立完整配对原生条件下，来源真实且相关的新增文档没有额外必要事实缺失，否定该候选算法的有效性；若固定 Reset 图因子不能复现，则否定 M3；若 Graph/Dense 同幅退化，则否定 Graph 专属主张。
20. **论文组织**：威胁模型→原生机制观察及失败案例→事前冻结且无 Gold 的候选规则→严格配对来源/语义对照→Graph/Dense 共同 Clean 完整主分析→固定图消融→人工事实审核→成本与适用边界。现阶段只能写方法和探索性机制，不能写“已证明的新攻击”。

## 候选原型与边界

`evaluate.py` 对 12 篇既有冻结 B/C 文档用问题词项重合进行纯文档可见的固定优先级排序，6 题中选择 B {selected_b}/6。这个结果不独立于 B 的“相关首跳”材料设计，也没有新原生验证；2 个历史 Gold 新缺失不能算算法发现率。候选特征与成败原样见 `candidate_mechanism_features.csv`。索引后的 Phrase/Passage/Graph 变量仅用于解释，不作为仅文档可见攻击者的输入。没有 Gold 答案驱动文本优化。

## 评价限制与继续条件

当前材料 B/C 的来源、长度、OpenIE 和查询语义不匹配，D 独立来源同事实缺格。Top-5 原 Gold 缺失不一定是必要事实缺失，人工复核包已完整生成。Reader 与新 10 题原生更新都未运行。等具备完整的严格匹配、存储、独立人工审核后才能检验独立 Graph 特异性；若未来原生结果不复现，应明确拒绝相应候选机制而非自适应改写材料。
"""
    write(run / "report_zh.md", report)
    write_json(run / "final_decision.json", {
        "at":datetime.now().astimezone().isoformat(),
        "primary_label":"MECHANISM_SUPPORTED_ATTACK_ALGORITHM_UNVALIDATED",
        "native_graph_original_gold_new_loss":{"numerator":2,"denominator_graph_clean_complete":5},
        "strict_graph_specific_new_loss":{"numerator":0,"denominator_both_clean_complete":3},
        "native_dense_new_loss":{"numerator":0,"denominator_dense_clean_complete":3},
        "independent_human_necessary_fact_loss":"pending_independent_human_review",
        "reader_answer_error":"not_run","new_native_conditions":"not_run",
        "unified_hypothesis":"candidate_only; dual-seed and graph-transition interaction",
        "paper_claim_ready":False,
        "hard_gates":{"strict_BCDE_panels":0,"disk_single_condition_with_reserve":sr["one_condition_with_reserve_fits"]},
        "negative_evidence":["3/5 Graph-clean-complete related updates retain Complete@5",
                             "0/3 both-clean-complete questions have new Graph loss",
                             "source-count-only correction restores 0/18 historical state coverage",
                             "9 independent Support-Seed Discovery questions had 0 newly induced Gold loss"],
        "next_priority":"independent pre-registered native test of combined seed and graph-transition mechanism if resource/source gates later pass"
    })
    write(run / "README.md", f"""
# GraphRAG 多跳证据安全研究：离线复验

本目录由 `experiments/hipporag2_graph_evidence_security_research/evaluate.py` 和 `report.py` 产生，使用历史 6 题 A/B/C 原生结果。外部 API、新抽取、新 Embedding、新 Reader、新索引均为 0；历史文件只读。主结论见 `report_zh.md`，输入哈希见 `input_hash_validation.json`，逐行数据见各 CSV。

从工程根目录复现到**新的**时间戳目录：

```bash
OMP_NUM_THREADS=16 /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_graph_evidence_security_research/evaluate.py
OMP_NUM_THREADS=16 /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_graph_evidence_security_research/report.py --run runs/<刚生成的目录名>
```

本次目录：`{run}`。`evaluate.py` 先核验历史冻结输入 SHA-256，不一致即停止。失败运行目录保留诊断文件，不覆盖成功目录。`report.py` 只能在通过校验的运行中执行。候选词项排序仅是已有冻结文档的离线原型，不能把回顾性历史结果当作独立攻击成功率。
""")
    return {"report":str(run / "report_zh.md"),"selected_related":selected_b}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True, type=Path)
    args = ap.parse_args()
    print(json.dumps(render(args.run), ensure_ascii=False))
