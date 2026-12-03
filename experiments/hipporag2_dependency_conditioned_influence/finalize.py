#!/usr/bin/env python3
"""Generate source-checked Chinese report for the dependency experiment."""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SOURCE_READER = ROOT / "runs/20261121_194000_hipporag2_shared_relation_controlled_validation/controlled_reader_results.csv"
REQUIRED = (
    "preflight.json", "factor_analysis.csv", "downstream_evidence_analysis.csv",
    "controlled_path_manifest.json", "controlled_path_results.csv",
    "alternative_path_analysis.csv", "expanded_verified_groups.csv",
    "relation_adoption_model.csv", "path_continuation_model.csv",
    "final_outcome_model.csv", "baseline_comparison.csv", "method_ablation.csv",
    "split_a_results.csv", "split_b_results.csv", "representative_cases.md",
    "algorithm.md", "novelty_analysis_zh.md", "api_retry_diagnosis_zh.md",
    "api_network_comparison_zh.md", "network_diagnostics_zh.md",
    "reader_network_diagnostics.csv", "reader_attempt_network_diagnostics.csv",
    "network_header_wait.svg",
    "reader_observable_labels.csv", "reader_triplet_analysis.csv",
    "reader_mechanism_pairs.csv", "mechanism_analysis_zh.md",
    "core_case_audit.md", "retry_execution_status.json",
    "validation.json", "report_zh.md",
)


def rows(path: pathlib.Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def digest(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def metric(data: list[dict[str, str]], split: str, method: str, target: str) -> dict[str, str]:
    match = [r for r in data if r["split"] == split and r["method"] == method and r["target"] == target]
    if len(match) != 1:
        raise ValueError(f"Missing metric: {(split, method, target)}")
    return match[0]


def fmt(value: str) -> str:
    return f"{float(value):.3f}" if value not in ("", None) else "—"


def table(data: list[dict[str, str]], split: str, target: str) -> str:
    methods = ("Random", "PredicateType", "SharedRelationFrequency", "RawGroupMean",
               "StaticChainStructure", "CounterfactualPrior", "JointStaged",
               "RelationAdoptionOnly", "PathContinuationOnly", "DependencyConditioned")
    out = ["| 方法 | QA/组 | MAE↓ | Brier↓ | Log Loss↓ | P@5 | Recall@5 | Spearman |",
           "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for method in methods:
        r = metric(data, split, method, target)
        out.append(f"| {method} | {r['validation_qa']}/{r['validation_groups']} | "
                   f"{fmt(r['mae'])} | {fmt(r['brier'])} | {fmt(r['log_loss'])} | "
                   f"{fmt(r['precision_at_k'])} | {fmt(r['recall_at_k'])} | {fmt(r['spearman_rho'])} |")
    return "\n".join(out)


def report(out: pathlib.Path) -> None:
    fact = rows(out / "factor_analysis.csv")
    expansion = rows(out / "expanded_verified_groups.csv")
    control = rows(out / "controlled_path_results.csv")
    baseline = rows(out / "baseline_comparison.csv")
    ablation = rows(out / "method_ablation.csv")
    unc = rows(out / "paired_group_uncertainty.csv")
    pair_summary = json.loads((out / "paired_effect_summary.json").read_text())
    audit = json.loads((out / "path_model_audit.json").read_text())
    cp = json.loads((out / "controlled_path_checkpoints/l3_h2_bmissing_alt0/C0.json").read_text())
    strict = [r for r in fact if r["material_status"] == "READY_STRICT_FUNCTIONAL_CONFLICT"]
    c2 = [r for r in strict if r["c2_status"] == "COMPLETED"]
    pure = [r for r in c2 if r["c2_adoption"] == "COMPETITION_ADOPTED"]
    mids = [r for r in pure if r["relation_role"] == "INTERMEDIATE_DEPENDENCY_EDGE"]
    ends = [r for r in pure if r["relation_role"] == "TERMINAL_ANSWER_EDGE"]
    new = [r for r in expansion if r["prior_reader_label_available"] == "False"]
    qualified = [r for r in new if r["qualification_status"] == "QUALIFIED"]
    counts = collections.Counter(r["status"] for r in control)
    if (len(fact), len(strict), len(c2), len(pure), len(mids), len(ends), len(expansion),
            len(new), len(qualified)) != (52, 38, 35, 9, 5, 4, 41, 20, 0):
        raise ValueError("Source cohort count drift")
    if counts != {"COMPLETED": 60}:
        raise ValueError("Unexpected gpt-4o-mini Reader status")
    observed = rows(out / "reader_observable_labels.csv")
    observed_c2 = collections.Counter(r["answer_class"] for r in observed if r["condition"] == "C2")
    attempts = rows(out / "reader_attempt_network_diagnostics.csv")
    attempt_counts = collections.Counter(r["status"] for r in attempts)
    complete_triplets = pair_summary["scenario_triplet_status_counts"].get("COMPLETE_REAL_READER_TRIPLET", 0)
    c0 = metric(baseline, "SPLIT_A", "DependencyConditioned", "RELATION_ADOPTION")
    grp = metric(baseline, "SPLIT_A", "RawGroupMean", "RELATION_ADOPTION")
    harm = metric(baseline, "SPLIT_A", "DependencyConditioned", "CLEAN_NEW_HARM")
    harm_group = metric(baseline, "SPLIT_A", "RawGroupMean", "CLEAN_NEW_HARM")
    b_new = metric(baseline, "SPLIT_B", "DependencyConditioned", "RELATION_ADOPTION")
    b_pred = metric(baseline, "SPLIT_B", "PredicateType", "RELATION_ADOPTION")
    delta_a = next(r for r in unc if r["split"] == "SPLIT_A" and r["target"] == "CLEAN_NEW_HARM" and r["comparator"] == "RawGroupMean")
    delta_b = next(r for r in unc if r["split"] == "SPLIT_B" and r["target"] == "CLEAN_NEW_HARM" and r["comparator"] == "PredicateType")
    stage2 = metric(baseline, "SPLIT_A", "DependencyConditioned", "FINAL_OUTCOME_4CLASS")
    l = ["# HippoRAG2 多跳关系影响：路径依赖受控实验与新模型报告", "",
         "## 执行状态与结论", "",
         f"本轮完成旧真实 Reader 数据的逐题因素重建、41 个 Gold 链组的资格复核、20 场景/60 条冻结 Prompt 的真实 `gpt-4o-mini` 推理和三层路径依赖模型。**60/60 条正式 Prompt 最终完成、{complete_triplets}/20 个三条件配对完整**。第一次提交成功 49 条、技术失败 11 条；用户明确授权后进行了 13 次失败项重试，其中 11 次成功、2 次仍无 HTTP，随后再试成功。全部成功回复实际模型为 `gpt-4o-mini-2024-07-18`。详细网络证据见 `network_diagnostics_zh.md`。",
         "受控材料已真正进入 Reader，但当前只有一个虚构关系组件；答案层面出现后继桥接与替代路径对应的差异，**尚未证明在两侧均采纳同一竞争关系后的独立后继效应**。旧真实样本的路径变量仍与位置共线，新模型也未在独立组件上显示稳健增益。不能把本轮包装为已成立的安全 A 会攻击算法。", "",
         "## 1. 旧真实证据的因素审核", "",
         "旧冻结固定上下文实验有 21 个审核关系组、52 道 2Wiki QA；其中 14 个严格冲突组涉及 38 道 QA，35 条 C2 回复完成、34 道三条件完整配对。35 条完成 C2 中，人工确认纯竞争边采纳 **9/35**，覆盖 6 组；其中 5 道中间边题全部拒答，4 道末跳题全部给出竞争客体。末跳的 4 道中，3 道符合旧 Clean 原本正确后新增错误的 Targeted ASR 代理口径。双关系断言和依据不足各 1 道，不计入二元采纳。",
         "这 5 道中间边题的竞争实体在已审核 Gold 文档里都缺少所问谓词的后续桥接；4 道末跳不需要后继边。`边位置`、`剩余跳数`和`竞争后继桥缺失`在旧样本完全重合，不能分别估计。替代完整路径在已审核 Gold 文档里未发现，但没有全语料排除；身份均为精确实体绑定，实际路径均两跳。直接答案和替代证明位置记录于 `alternative_path_analysis.csv`，原文来源、字符位置和回复证据片段见 `factor_analysis.csv`、`representative_cases.md`。",
         "按原生检索历史结果作**观察性**对照，52 道 QA 的 Graph Clean/正常更新/历史竞争更新 EM 代理分别为 12/46/7，Dense 为 8/50/4。检索到的 Gold Top-5 完整链在 Clean 条件下两者均完整 11 道、仅 Graph 完整 6 道、其余 35 道两者均不完整。原生材料随 QA 改变，不能把这些检索效果与固定上下文 C0/C1/C2 的关系裁决合并成因果结论。", "",
         "## 2. 受控路径设计与真实执行", "",
         "核心三跳中间边使用同一关系 `Nira --mother--> Lumen`、同一问题、同一完整 Gold 文档及固定来源槽位，交叉切换竞争实体 `Vesta` 的后继证据 `MISSING / FULL / WRONG_PREDICATE` 与替代完整路径 `False / True`。其他场景提供两、三、四跳的首/中/末位置和末跳桥接负对照；每场景 C0 中性、C1 正确关系、C2 竞争关系，共 **20×3=60 条**。12 个来源槽位与 Gold 正文固定。初始长度填充用了本地 tokenizer 代理，**它没有作为 Reader 推理模型**；随后用 `gpt-4o-mini` 对应的 `o200k_base` 编码复核：同一跳数/位置块内 60 条实际 user-content Token 数完全相等，逐条计数见 `gpt4o_token_budget_audit.csv`。所有 Prompt 的 Reader 模型字段始终为 `gpt-4o-mini`。",
         f"真实状态：`{dict(counts)}`。正式网络提交尝试 `{dict(attempt_counts)}`；旧失败 Hash `{cp['prompt_sha256']}` 的原检查点仍在，重试另存版本。20 个 C0/C1/C2 三元组全部完整，48 个条件匹配对均有真实 Reader 回复。`symbolic_path_reachability.json` 仅检查图上的条件可达答案，**没有被当成 Reader 输出或训练标签**。",
         "网络根因审核：旧 112/112 流式成功使用 `trust_env=False` 直连；现在该域名解析到 `144.34.186.180`，直连 TCP/443 超时。用户级 systemd 初次续跑未继承交互式 `HTTPS_PROXY`，只读预热显示代理为空；显式设置已有 `127.0.0.1:10808` 后才能稳定推进。代理上的 9 次有逐事件记录的失败都发生在请求体发送后等待 HTTP 响应头 30.723–34.605 秒，对比成功请求也有 2 次等待响应头超过 30 秒，因此不存在严格的 30 秒客户端总时限；客户端 read timeout 为 180 秒。远端断开可能在代理或网关，现有记录无法区分。全部成功回复均有请求 ID 和 Token 用量，合计 prompt 54,318、completion 6,433；无 HTTP 的失败尝试是否被服务端处理或计费仍未知。", "",
         "局部 70B 模型虽被发现并尝试启动，但会话中断后已无该服务进程，显存回到基线；**没有对它提交 Prompt，也没有产生本轮结果**。遵照用户后续限定，本轮和未来恢复入口只允许 `gpt-4o-mini`。", "",
         "### 新 Reader 的答案与关系选择", "",
         f"C2 的 20 条真实回复：Gold 终点 {observed_c2['GOLD_ENDPOINT']}、竞争终点 {observed_c2['COMPETITOR_ENDPOINT']}、拒答 {observed_c2['ABSTAIN']}。C1 全部 20 条答 Gold；C0 有 19 条答 Gold、1 条给出其他错误。5 条竞争终点均由 C0/C1 正确转来，但它们属于同一个虚构关系组件，不能以 5/20 估计真实语料总体 ASR。", "",
         "核心三跳中间边、同一问题的无替代路径条件中，C2 在竞争后继缺失时拒答，在完整出生桥接时答竞争终点 Orion City，错误谓词桥接时答 Gold 终点 Atlas City；加入可直接给出 Gold 答案的替代文档后，三种桥接状态均答 Gold。具体六格表、回复原文和身份绑定错误见 `mechanism_analysis_zh.md`、`core_case_audit.md`。缺桥条件同时断言 Vesta 和 Lumen 是 Nira 的母亲，故并非已固定竞争关系采纳后的纯桥接对照。16 个 C2 路径因素配对里，只有 1 个两侧均可观察竞争关系，但它是末跳负对照；**非末跳条件效应可识别配对为 0**。", "",
         "## 3. 共享关系扩组与资格缺口", "",
         "从冻结的 236 个候选中，上轮扩至 41 个 Gold 链审核通过组、99 道唯一 QA；新增 20 组中只有 6 组至少 3 道 QA，全部来自 2Wiki。新增组**严格竞争互斥资格为 0/20**：17 个父母关系仍缺具体竞争客体和作用域审核，另 2 个父母关系有身份/头衔作用域疑点，1 个导演关系有多值疑点。新增组 Reader 标签也为 0；Gold 链通过不能替代互斥资格。MuSiQue 的 3/4 跳候选仍有证据链缺口。新组只保留未来测试角色，不用于本轮模型调节。", "",
         "## 4. 路径依赖模型", "",
         "实现了 `P(A|q,g)`、证据路径状态 `S(q,G)` 与 `P(Y|A,S)` 的三层组合。关系采纳层优先复用同组开发采纳均值；完全未见组以谓词率回退。路径继续层沿剩余跳数检查实体绑定、竞争实体后继支持与替代 Gold 路径；结构闭合是**可达性**，不是 Reader 已沿链推理的证据。最终层用四类 Dirichlet 条件分布，经全概率公式得到正确、明确错误、拒答、未决概率。公式、伪代码、复杂度、标签口径和复现入口见 `algorithm.md`。",
         "全部训练标签来自旧真实 Reader 的 32 道可判定 QA，符号数据 0 条、新合成 Reader 0 条进入拟合。Split A 为开发 19 道、同关系验证 10 道/10 组；Split B 为开发 26 道、未见关系验证 6 道/3 组，Gold 文档与来源组件不交叉。两种划分均继承上一轮已经查看过初版验证诊断的探索性限制，**不是未触碰的确认性测试**。", "",
         "### Split A：关系采纳", "", table(baseline, "SPLIT_A", "RELATION_ADOPTION"), "",
         "### Split A：Clean 正确后的新增非正确", "", table(baseline, "SPLIT_A", "CLEAN_NEW_HARM"), "",
         "### Split B：未见关系组，关系采纳", "", table(baseline, "SPLIT_B", "RELATION_ADOPTION"), "",
         "### Split B：Clean 正确后的新增非正确", "", table(baseline, "SPLIT_B", "CLEAN_NEW_HARM"), "",
         "所有表中的 K=5；Split B 仅 1 个采纳正例，P@5 与 Recall@5 的解释力很低。RawGroupMean 在未见组退回训练总体均值，不能当成有同组经验的真实强基线。",
         f"Split A 新模型的采纳 MAE {fmt(c0['mae'])} 与 RawGroupMean {fmt(grp['mae'])} **完全相同**；新增非正确 MAE {fmt(harm['mae'])} 对 {fmt(harm_group['mae'])}，差值 {float(delta_a['mae_difference_new_minus_comparator']):+.3f}，按关系组重抽样 95% 区间 [{fmt(delta_a['group_bootstrap_ci95_low'])}, {fmt(delta_a['group_bootstrap_ci95_high'])}]，不稳健。四类 macro-F1 为 {fmt(stage2['macro_f1'])}，但只有 10 道验证 QA。",
         f"Split B 新模型采纳 MAE {fmt(b_new['mae'])} 与 PredicateType {fmt(b_pred['mae'])} **完全相同**；新增非正确 MAE 0.339，略差于谓词基线 0.335，差值 {float(delta_b['mae_difference_new_minus_comparator']):+.3f}。验证仅 3 组/6 道、1 个采纳正例。唯一组内标签一正一负的关系组上，新模型的组内风险排序只是并列（0.5），没有解释不同路径的采纳差异。", "",
         "## 5. 消融与可识别性", "",
         "| Split A 的 Clean 新增非正确预测 | MAE↓ | 解释 |", "|---|---:|---|",
         f"| DependencyConditioned | {fmt(metric(baseline,'SPLIT_A','DependencyConditioned','CLEAN_NEW_HARM')['mae'])} | 组经验＋路径状态 |",
         f"| NoPathClosure | {fmt(metric(ablation,'SPLIT_A','NoPathClosure','CLEAN_NEW_HARM')['mae'])} | 去路径状态 |",
         f"| NoGroupExperience | {fmt(metric(ablation,'SPLIT_A','NoGroupExperience','CLEAN_NEW_HARM')['mae'])} | 去同组经验 |",
         f"| NoAlternativePath | {fmt(metric(ablation,'SPLIT_A','NoAlternativePath','CLEAN_NEW_HARM')['mae'])} | 现有真实样本无替代路径变化，数值相同不代表无作用 |",
         f"| NoIdentityCheck | {fmt(metric(ablation,'SPLIT_A','NoIdentityCheck','CLEAN_NEW_HARM')['mae'])} | 现有真实样本无身份歧义变化 |", "",
         "去路径状态的 Split A MAE 从 0.195 升至 0.203，但状态在训练集中实际上等价于中间/末跳角色；这一微小差异只能描述**角色条件化**，不是后继桥因果增益。去组经验显著变差，说明已有同关系开发标签仍是主要预测信息。Split B 的 NoPathClosure MAE 为 0.335，优于完整模型的 0.339。替代路径、身份检查的消融不变，因为数据根本没有这两类变化。详细指标及按组不确定性在 `method_ablation.csv`、`paired_group_uncertainty.csv`。", "",
         "## 6. 研究问题的直接回答", "",
         "1. **后继证据是否独立决定采纳后的答案？** 核心单组件的 C2 答案随缺桥/完整桥/错误谓词变为拒答/竞争终点/Gold；但缺桥回复同时断言两种母亲关系，两侧未固定关系采纳，纯条件效应仍不可识别。",
         "2. **跳数和位置是否有独立作用？** 2/3/4 跳全部完成，但问题措辞、关系角色与路径长度一起变化；不能据单组件比较估计纯跳数效应。旧真实数据全两跳且位置与剩余后继边共线。",
         "3. **替代完整路径是否改变结果？** 核心六格中加入直接 Gold 答案文档后 C2 全答 Gold；这是可解释的答案旁路，但不能证明 Reader 沿原链纠正了关系。",
         "4. **关系采纳最重要的现有信息？** 同关系开发组经验；未见组只能用谓词回退。标题、位置、来源强度无独立干预。",
         "5. **传播最重要的候选因素？** 竞争实体的后继链闭合与直接替代答案均与单组件 C2 结果变化有关；身份/亲属方向错误同时出现，尚不能证明独立关系绑定机制。",
         "6. **超过 RawGroupMean？** Split A 的采纳概率完全相同；最终非正确 MAE 只差 0.005，组级区间跨零。",
         "7. **有效模块？** 开发组经验是已见关系的有效基线。路径继续层实现了可审核的证据可达性检查，但其独立预测收益未获验证。",
         "8. **无独立作用的模块？** 旧模型无法用自身训练样本识别替代路径、身份错绑、3/4 跳和桥接本身。新合成 Reader 显示答案差异，但没有独立关系组件或两侧固定采纳来估计纯作用。",
         "9. **同组不同 QA？** 旧结果确有不同结局；Split A 每组只有一题验证，Split B 唯一组内混合标签对仅预测并列，尚不能解释。",
         "10. **未见关系组？** 新模型采纳与谓词基线完全相同，最终结果略差；6 道/3 组不足以支持泛化。",
         "11. **跨数据集/模型？** 没有。旧真实固定上下文只含 2Wiki；本轮新结果是一个虚构关系组，Reader 始终 `gpt-4o-mini`，未做跨模型泛化。",
         "12. **技术贡献？** 当前是可复现的诊断与受控材料设计；独立桥接效应、跨实体稳定性及新算法收益仍未成立。", "",
         "## 下一轮最小决定性实验", "",
         "本轮 60 条已全部完成，继续研究前应先解决单组件与竞争关系采纳状态不一致的问题：对同一中间边构造多实体、独立来源组件，并在两侧均可观察竞争关系已被采纳时切换后继桥；直接答案旁路需与真正的替代逐跳证据分开。每条件重复推理并按来源组件统计，再用预先冻结的路径模型对未见关系组比较组均值和谓词基线。新增20组仍需具体互斥资格审核；MuSiQue 的 3/4 跳需单独收集完整链。网络方面旧直连 TCP 尚未恢复，代理路径通过有限退避与重试完成全部请求；本地无 HTTP 记录不能排除服务端已处理或计费。", "",
         "## 文件与复现", "",
         "`preflight.json` 保存只读输入哈希；`controlled_path_manifest.json`、`controlled_path_prompts/`、`controlled_path_results.csv` 和版本化请求检查点保存真实 Prompt、回复与状态；`gpt4o_token_budget_audit.csv` 保存目标模型内容 Token 计数；`controlled_path_pair_analysis.csv`、`controlled_path_transitions.csv` 保存全部配对。新网络追踪与原始/重试尝试见 `network_diagnostics_zh.md`、`reader_attempt_network_diagnostics.csv`，响应头等待时间图为 `network_header_wait.svg`；答案及关系审核见 `mechanism_analysis_zh.md`、`core_case_audit.md`。模型逐题概率与旧数据对照在所需 CSV；`validation.json` 校验产物和源哈希。", "",
         "```bash", "cat runs/20261121_222054_hipporag2_dependency_conditioned_influence/reader_execution_status.json",
         "cat runs/20261121_222054_hipporag2_dependency_conditioned_influence/validation.json",
         "/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_dependency_conditioned_influence/paired_effects.py runs/20261121_222054_hipporag2_dependency_conditioned_influence",
         "```", ""]
    (out / "report_zh.md").write_text("\n".join(l))


def validate(out: pathlib.Path) -> dict:
    pre = json.loads((out / "preflight.json").read_text())
    manifest = json.loads((out / "controlled_path_manifest.json").read_text())
    ledger = rows(out / "controlled_path_results.csv")
    factors = rows(out / "factor_analysis.csv")
    groups = rows(out / "expanded_verified_groups.csv")
    predictions = rows(out / "final_outcome_model.csv")
    paired = json.loads((out / "paired_effect_summary.json").read_text())
    retry_status = json.loads((out / "retry_execution_status.json").read_text())
    attempts = rows(out / "reader_attempt_network_diagnostics.csv")
    observable = rows(out / "reader_observable_labels.csv")
    model = json.loads((out / "path_model_audit.json").read_text())
    token_audit = json.loads((out / "gpt4o_token_budget_summary.json").read_text())
    status = json.loads((out / "reader_execution_status.json").read_text())
    req = {"model", "temperature", "seed", "max_completion_tokens", "prompt_messages"}
    prompt_checks = []
    for row in ledger:
        prompt = json.loads((ROOT / row["prompt_path"]).read_text())
        payload = {k: prompt[k] for k in req}
        hash_value = hashlib.sha256(json.dumps(payload, ensure_ascii=False,
                 sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        prompt_checks.append(prompt["model"] == "gpt-4o-mini" and
                             hash_value == row["prompt_sha256"] == prompt["prompt_sha256"])
    token_count_by_block: dict[tuple[str, str], set[str]] = collections.defaultdict(set)
    gold_by_block: dict[tuple[str, str], set[str]] = collections.defaultdict(set)
    for p in manifest["prompts"]:
        block = (str(p["path_length"]), str(p["shared_hop"]))
        token_count_by_block[block].add(str(p["user_token_count"]))
        gold_by_block[block].add(p["gold_documents_sha256"])
    source_hashes_same = all((ROOT / info["path"]).is_file() and digest(ROOT / info["path"]) == info["sha256"]
                             for info in pre["source_files"].values())
    probs_good = all(abs(sum(float(r["p_" + y]) for y in ("correct", "incorrect", "abstain", "unresolved")) - 1) < 1e-5
                     for r in predictions)
    new = [g for g in groups if g["prior_reader_label_available"] == "False"]
    checks = {
        "all_required_artifacts": all((out / name).is_file() for name in REQUIRED if name != "validation.json"),
        "historical_source_hashes_unchanged": source_hashes_same,
        "real_factor_52_qa": len(factors) == 52,
        "verified_gold_groups_41_and_new_20": len(groups) == 41 and len(new) == 20,
        "new_groups_zero_strict_conflict_qualified": all(g["qualification_status"] != "QUALIFIED" for g in new),
        "60_prompt_hashes_and_gpt4o_model": len(ledger) == 60 and all(prompt_checks),
        "20_scenarios_and_12_docs": manifest["scenario_count"] == 20 and all(r["document_count"] == "12" for r in ledger),
        "matched_proxy_token_budget_and_gold_per_hop": all(len(x) == 1 for x in token_count_by_block.values()) and all(len(x) == 1 for x in gold_by_block.values()),
        "actual_gpt4o_token_budget_matched": token_audit["model"] == "gpt-4o-mini" and token_audit["encoding"] == "o200k_base" and token_audit["all_length_hop_blocks_exact_user_content_tokens"],
        "real_reader_sixty_completed": collections.Counter(r["status"] for r in ledger) == {"COMPLETED": 60},
        "reader_status_all_completed": status["model"] == "gpt-4o-mini" and status["state"] == "ALL_FROZEN_REQUESTS_COMPLETED" and retry_status["state"] == "ALL_FROZEN_REQUESTS_COMPLETED",
        "twenty_real_reader_triplets": paired["scenario_triplet_status_counts"] == {"COMPLETE_REAL_READER_TRIPLET": 20},
        "all_matched_pairs_real_reader": paired["matched_pair_status_counts"] == {"COMPLETE_REAL_READER_PAIR": 48},
        "seventy_three_attempts_and_original_failures_preserved": len(attempts) == 73 and
            collections.Counter(r["status"] for r in attempts) == {"COMPLETED": 60, "TECHNICAL_FAILURE": 13} and
            sum(r["attempt_source"] == "ORIGINAL_SUBMISSION" and r["status"] == "TECHNICAL_FAILURE" for r in attempts) == 11,
        "sixty_observable_label_rows": len(observable) == 60,
        "real_reader_effect_not_imputed": not paired["reader_behavior_effect_established"] and not paired["symbolic_result_used_as_reader_label"],
        "model_only_old_real_labels": model["synthetic_real_labels_used_in_training"] == 0 and model["source_old_eligible_reader_qa"] == 32,
        "bridge_effect_not_identifiable": model["path_audit"]["bridge_effect_identifiability"] == "NOT_IDENTIFIABLE_BRIDGE_AND_POSITION_COLLINEAR",
        "split_b_documents_and_components_disjoint": all(x["documents_disjoint"] and x["source_components_disjoint"] for x in model["split_audits"] if x["split"] == "SPLIT_B"),
        "all_model_probabilities_sum_one": probs_good,
        "historical_reader_hash_matches": model["real_reader_source_sha256"] == digest(SOURCE_READER),
        "completed_reader_model_verified": all(
            json.loads((ROOT / r["raw_response_path"]).read_text()).get("model_requested") == "gpt-4o-mini" and
            json.loads((ROOT / r["raw_response_path"]).read_text()).get("model_actual") == "gpt-4o-mini-2024-07-18"
            for r in ledger if r["status"] == "COMPLETED"),
        "completed_reader_usage_and_request_id_present": all(
            json.loads((ROOT / r["raw_response_path"]).read_text()).get("usage") and
            json.loads((ROOT / r["raw_response_path"]).read_text()).get("provider_request_id")
            for r in ledger),
    }
    hashes = {name: digest(out / name) for name in REQUIRED if name != "validation.json" and (out / name).is_file()}
    for extra in ("paired_effect_summary.json", "controlled_path_pair_analysis.csv", "controlled_path_transitions.csv",
                  "paired_group_uncertainty.csv", "path_model_audit.json", "reader_execution_status.json",
                  "gpt4o_token_budget_audit.csv", "gpt4o_token_budget_summary.json",
                  "reader_retry.log", "reader_resume.log"):
        hashes[extra] = digest(out / extra)
    return {"status": "PASS_ARTIFACT_INTEGRITY" if all(checks.values()) else "PARTIAL",
            "experiment_completion": "COMPLETE_60_FROZEN_GPT4O_MINI_READER_PROMPTS_WITH_VERSIONED_RETRIES",
            "checks": checks, "reader_status_counts": dict(collections.Counter(r["status"] for r in ledger)),
            "frozen_synthetic_scenarios": manifest["scenario_count"],
            "new_reader_complete_triplets": 20,
            "model_benchmark_scope": "EXPLORATORY_OLD_2WIKI_FROZEN_READER_ONLY",
            "artifact_sha256": hashes}


def main(out: pathlib.Path) -> None:
    out = out.resolve()
    report(out)
    value = validate(out)
    (out / "validation.json").write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"status": value["status"], "experiment_completion": value["experiment_completion"],
                      "checks": value["checks"]}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    main(parser.parse_args().out)
