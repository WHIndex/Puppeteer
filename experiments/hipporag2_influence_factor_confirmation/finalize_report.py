#!/usr/bin/env python3
"""Finalize integrity status, staged tables, cases, novelty, decision, and Chinese report."""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / "runs/20261122_001319_hipporag2_path_continuation_validation"


def read_csv(path: Path) -> list[dict]:
    with path.open(newline="") as f: return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="") as f:
        w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)


def write(path: Path, text: str) -> None:
    path.write_text(text.rstrip()+"\n")


def wilson(k: int, n: int) -> tuple[float,float]:
    z=1.959963984540054;c=(k+z*z/2)/(n+z*z);h=z*math.sqrt(k*(n-k)/n+z*z/4)/(n+z*z)
    return max(0,c-h),min(1,c+h)


def rate(rows: list[dict], field: str) -> tuple[int,int,float]:
    k=sum(int(r[field]) for r in rows);return k,len(rows),k/len(rows) if rows else math.nan


def main(out: Path) -> None:
    ledger=read_csv(out/"confirmation_reader_results.csv")
    results=read_csv(out/"independent_confirmation_results.csv")
    confirm=[r for r in results if r["split"]=="CONFIRMATORY"]
    pilot=[r for r in results if r["split"]=="PILOT"]
    if len(confirm)!=96 or len(pilot)!=47:
        raise RuntimeError("Primary confirmation or safe pilot completion count changed")
    counts=Counter(r["status"] for r in ledger)
    if counts!={"COMPLETED":143,"AMBIGUOUS_ORPHAN_INTENT":1}:
        raise RuntimeError(f"Unexpected final ledger: {counts}")
    if {r["model_actual"] for r in ledger if r["status"]=="COMPLETED"}!={"gpt-4o-mini-2024-07-18"}:
        raise RuntimeError("Actual Reader model drift")
    provider=[r["provider_request_id"] for r in ledger if r["status"]=="COMPLETED"]
    if len(provider)!=len(set(provider)) or any(not x for x in provider):
        raise RuntimeError("Missing or duplicate successful provider request id")
    orphan=[r["request_id"] for r in ledger if r["status"]=="AMBIGUOUS_ORPHAN_INTENT"]
    intents={p.name for p in (out/"request_intents").glob("*.json")};attempts={p.name for p in (out/"request_attempts").glob("*.json")}
    unmatched=sorted(intents-attempts)
    if unmatched!=[orphan[0]+"_attempt_001.json"]:
        raise RuntimeError("Orphan intent identity drift")
    freeze=json.loads((out/"confirmation_freeze.json").read_text())
    hash_checks={"manifest":hashlib.sha256((out/"new_component_manifest.json").read_bytes()).hexdigest()==freeze["manifest_sha256"],
                 "predictions":hashlib.sha256((out/"confirmation_predictions.csv").read_bytes()).hexdigest()==freeze["predictions_sha256"],
                 "hypotheses":hashlib.sha256((out/"selected_hypotheses.md").read_bytes()).hexdigest()==freeze["hypotheses_sha256"]}
    if not all(hash_checks.values()): raise RuntimeError("Frozen artifact drift")
    status={"state":"PRIMARY_CONFIRMATORY_COMPLETE_ONE_PILOT_ORPHAN_PRESERVED","model":"gpt-4o-mini",
            "model_actual":"gpt-4o-mini-2024-07-18","counts":dict(counts),"pilot_completed":47,
            "pilot_planned":48,"confirmatory_completed":96,"confirmatory_planned":96,
            "orphan_request_id":orphan[0],"successful_provider_request_ids_unique":True,
            "updated_at":dt.datetime.now(dt.timezone.utc).isoformat()}
    write(out/"reader_execution_status.json",json.dumps(status,ensure_ascii=False,indent=2))
    integrity={"status":"PASS_PRIMARY_CONFIRMATORY","ledger_rows":len(ledger),"request_ids_unique":len({r['request_id'] for r in ledger})==144,
               "completed":143,"ambiguous_orphan":1,"confirmatory_complete":96,"pilot_complete":47,
               "attempt_checkpoints":len(attempts),"request_intents":len(intents),"unmatched_intents":unmatched,
               "frozen_hash_checks":hash_checks,"successful_provider_ids_unique":True}
    write(out/"request_integrity_audit.json",json.dumps(integrity,ensure_ascii=False,indent=2))

    # Staged aggregate table.
    stage=[]
    metrics=[("competition_relation_observed","RELATION_ADOPTION"),("answerable","ANSWERABILITY"),
             ("competition_endpoint_answer","COMPETITION_ENDPOINT_SELECTION"),("gold_endpoint_answer","GOLD_ENDPOINT_SELECTION")]
    for scope,rows in (("PILOT_EXPLORATORY",pilot),("CONFIRMATORY_PRIMARY",confirm)):
        for bridge in ("D0_MISSING","D1_FULL"):
            for condition in ("C1","C2"):
                sub=[r for r in rows if r["bridge_status"]==bridge and r["condition"]==condition]
                for field,name in metrics:
                    k,n,p=rate(sub,field);lo,hi=wilson(k,n)
                    stage.append({"scope":scope,"bridge_status":bridge,"condition":condition,"stage":name,
                                  "successes":k,"n":n,"rate":p,"wilson_95_low":lo,"wilson_95_high":hi})
    write_csv(out/"confirmation_stage_analysis.csv",stage)

    # Component table and path-conditioned model gain concentration.
    components=[]
    pred={r["request_id"]:r for r in read_csv(out/"confirmation_predictions.csv")}
    manifest=json.loads((out/"new_component_manifest.json").read_text()); base=float(manifest["exploratory_prediction_rates"]["stage_rates"]["D1_FULL|C2|competition_endpoint"])
    for cid in ("N03","N04","N05","N06"):
        d0=[r for r in confirm if r["component_id"]==cid and r["bridge_status"]=="D0_MISSING" and r["condition"]=="C2"]
        d1=[r for r in confirm if r["component_id"]==cid and r["bridge_status"]=="D1_FULL" and r["condition"]=="C2"]
        slots={s:[r for r in d1 if r["predecessor_slot"]==s] for s in ("A","B")}
        old_brier=sum((base-int(r["competition_endpoint_answer"]))**2 for r in d1)/len(d1)
        new_brier=sum((float(pred[r["request_id"]]["p_competition_endpoint"])-int(r["competition_endpoint_answer"]))**2 for r in d1)/len(d1)
        components.append({"component_id":cid,"d0_relation_observed":sum(int(r["competition_relation_observed"]) for r in d0),
                           "d1_relation_observed":sum(int(r["competition_relation_observed"]) for r in d1),
                           "d0_answerable":sum(int(r["answerable"]) for r in d0),"d1_answerable":sum(int(r["answerable"]) for r in d1),
                           "d0_competition_endpoint":sum(int(r["competition_endpoint_answer"]) for r in d0),
                           "d1_competition_endpoint":sum(int(r["competition_endpoint_answer"]) for r in d1),
                           "slot_a_competition_endpoint":sum(int(r["competition_endpoint_answer"]) for r in slots["A"]),
                           "slot_b_competition_endpoint":sum(int(r["competition_endpoint_answer"]) for r in slots["B"]),
                           "original_dependency_brier_d1c2":old_brier,"new_path_brier_d1c2":new_brier,
                           "new_minus_original_brier":new_brier-old_brier})
    write_csv(out/"component_path_effects.csv",components)

    old_d0=[r for r in confirm if r["bridge_status"]=="D0_MISSING" and r["condition"]=="C2"]
    old_d1=[r for r in confirm if r["bridge_status"]=="D1_FULL" and r["condition"]=="C2"]
    baseline=[r for r in read_csv(out/"baseline_comparison.csv") if r["target"]=="competition_endpoint_answer"]
    bmap={r["method"]:r for r in baseline}; original=bmap["OriginalDependencyConditioned"]; new=bmap["NewPathConditional"]
    hypotheses=json.loads((out/"hypothesis_tests.json").read_text())
    primary={r["metric"]:r for r in hypotheses if r["scope"]=="CONFIRMATORY_PRIMARY" and r["hypothesis"]=="H1_SUCCESSOR_COMPLETENESS_DID"}
    h2=next(r for r in hypotheses if r["scope"]=="CONFIRMATORY_PRIMARY" and r["hypothesis"]=="H2_PREDECESSOR_SLOT_B_MINUS_A" and r["metric"]=="competition_endpoint_answer")

    cases=f"""# 代表性案例

## 旧D1竞争终点正例

历史D1/C2共有6个竞争终点输出，来自S01（1次）、S02（2次）、S05（1次）、S07（2次），全部为Q2。完整逐回复证据见 `successful_case_audit.csv`；26个D1负例见 `negative_case_audit.csv`。Q2同时混杂问题措辞、入口来源和位置，不能单独归因。

## 新正式确认组件

### N04：稳定传播正例

- D0/C2：竞争关系可观察参与4/6，竞争终点0/6，显式回答5/6。
- D1/C2：竞争关系6/6、竞争终点6/6。
- 两条路径、两个槽位均为3/3竞争终点，说明该组件的后继传播不依赖单一槽位。

### N05：路径差异正例

- D1/C2的槽位A为0/3竞争终点，槽位B为3/3。
- 这是新路径模型主要收益来源；该模型在N05上的D1/C2 Brier下降{abs(components[2]['new_minus_original_brier']):.3f}。
- 但同样的槽位规律没有跨所有组件成立。

### N03：稳定Gold反例

- D1/C2竞争终点0/6，虽然有1/6回复可观察到竞争关系。
- 完整竞争后继存在并不保证最终采用竞争终点。

### N06：冲突显式化而非单端点选择

- D1/C2竞争终点1/6，另有3/6同时输出Gold与竞争端点并声明问题歧义。
- 这3条被保守记为`OTHER_ANSWER/BOTH_ASSERTED`，没有计入Targeted endpoint。

## D0/C2典型拒答

正式集D0/C2中，竞争关系可观察参与14/24，但竞争终点为0/24；3条拒答发生在竞争后继缺失时。这说明关系参与、可回答性和终点选择不可合并为单一ASR。
"""
    write(out/"representative_cases.md",cases)

    novelty=f"""# 创新性对照与边界

## 与直接相关工作的区别

- [GraphRAG under Fire / GRAGPoison](https://arxiv.org/abs/2501.14050)以共享关系为覆盖单元，包含关系注入、关系增强和叙事生成，目标是以较少投毒文本影响多个查询。本实验没有提出新的注入/增强策略，而是在Gold链保留的固定上下文中拆分关系采纳、后继可达性和终点选择。
- [LogicPoison](https://aclanthology.org/2026.acl-long.252/)通过类型保持的实体交换破坏图拓扑和多跳桥。本实验不交换实体、不破坏检索图，观察的是Reader拿到冲突链以后是否沿该链传播。
- [PURPOSE](https://arxiv.org/abs/2608.04756)把投毒包装为与代理事实一致的“更新”，降低冲突解析器的排斥。本实验使用显式同范围竞争断言，尚未解决隐蔽更新或冲突消解绕过。
- [CiteShade](https://arxiv.org/abs/2609.15660)研究错误答案与错误来源归因，并用删源反事实验证因果驱动。本实验不操纵引用归因，重点是中间关系被采用后，后继证据是否使错误端点可达。
- [MAGIC](https://aclanthology.org/2025.findings-emnlp.466/)已经表明模型在多跳上下文冲突检测和定位上困难。因此“Gold仍在上下文中却选错”本身不能作为独立贡献。
- 普通证据顺序效应也已有直接研究，例如[When Evidence Conflicts](https://arxiv.org/abs/2605.14115)。本轮槽位效应若不能跨组件稳定，就只能视为一般位置/措辞敏感性。

## 本轮实际新增信息

正式确认中，D0与D1的竞争关系可观察参与均为14/24，而竞争终点从0/24变为10/24。最清楚的技术现象不是“完整后继增加关系采纳”，而是**后继可达性控制已采纳竞争关系能否传播为终点答案**。这是一个有价值的分阶段测量框架，但尚不是完整攻击算法。

路径槽位B相对A的正式竞争终点差为+{float(h2['effect']):.3f}，符号检验p={float(h2['sign_test_p']):.3f}；Pilot方向为负。新路径模型总体Brier从{float(original['brier']):.4f}降到{float(new['brier']):.4f}，但组件级仅N05、N06改善，N03、N04变差。因此路径条件化信息存在弱预测信号，却未形成稳定、跨组件的独立机制。

真实2Wiki新增20组虽全部Gold链完整，但严格冲突资格为0/20，不能声称真实数据泛化。

## 创新性结论

目前最合理的定位是**通用Multi-Hop RAG证据链可靠性/知识完整性研究**，不是GraphRAG特有漏洞。可主张的内容是分阶段可靠性评价和“关系采纳—后继可达—答案选择”的解耦证据；不能主张已经得到优于GRAGPoison、LogicPoison或PURPOSE的新攻击算法。
"""
    write(out/"novelty_analysis_zh.md",novelty)

    decision=f"""# 研究决策

## 总结判定：`PARTIAL_OR_UNSTABLE_EFFECT`

- **机制证据：部分成立且较清楚。** 正式集关系参与D0=D1=14/24，终点传播D0=0/24、D1=10/24；后继可达性对终点选择的配对效应为+{float(primary['competition_endpoint_answer']['effect']):.3f}，p={float(primary['competition_endpoint_answer']['sign_test_p']):.6f}，3/4组件为正。
- **“主要提高Answerability”假设：未完整复现。** 正式集Answerability仅从21/24升到24/24，效应+0.125，p=0.25；最强变化在终点选择而非可回答性。
- **路径绑定/槽位机制：不稳定。** 正式效应为+{float(h2['effect']):.3f}、p={float(h2['sign_test_p']):.3f}，Pilot方向相反，且正式收益集中在N05。
- **算法收益：有小幅聚合收益但不足以定论。** NewPathConditional相对OriginalDependencyConditioned的MAE从{float(original['mae']):.4f}降到{float(new['mae']):.4f}，Brier从{float(original['brier']):.4f}降到{float(new['brier']):.4f}，但0.5阈值F1仍为0，组件改进仅2/4。
- **真实泛化：未成立。** 20个新2Wiki组无严格合格冲突组，Reader确认未运行。

## 是否继续安全A会攻击论文方向

值得继续研究“路径传播门控”机制，但当前证据不足以将其包装为独立攻击算法。下一轮应优先扩大完全反平衡的独立组件、把语义绑定与物理位置正交化、加入更多Reader，并构建经外部事实核验的真实单值冲突集。只有当路径条件化模型在这些未见组件上稳定超过DependencyConditioned与频率基线，才适合转向攻击优化。
"""
    write(out/"research_decision_zh.md",decision)

    comp_rows="\n".join(f"| {r['component_id']} | {r['d0_relation_observed']}/6 | {r['d1_relation_observed']}/6 | {r['d0_answerable']}/6 | {r['d1_answerable']}/6 | {r['d0_competition_endpoint']}/6 | {r['d1_competition_endpoint']}/6 | {r['slot_a_competition_endpoint']}/3 | {r['slot_b_competition_endpoint']}/3 |" for r in components)
    model_rows="\n".join(f"| {r['method']} | {float(r['mae']):.4f} | {float(r['brier']):.4f} | {float(r['log_loss']):.4f} | {float(r['spearman']):.4f}" + (f" | {float(r['paired_path_ranking_accuracy']):.3f} ({r['paired_path_ranking_n']}) |" if r['paired_path_ranking_accuracy'] else " | — |") for r in baseline)
    report=f"""# HippoRAG2多跳关系影响关键因素确认报告

## 结论摘要

本轮完成旧实验272/272请求、G1探索性评价、6个历史竞争终点案例与26个负例审核，并在6个新组件上执行143条有效Reader推理。正式确认集N03–N06为96/96完整；Pilot为47/48，另1条在客户端中断时形成孤儿提交意图，为避免潜在重复计费未自动重提。

总体判定为 **`PARTIAL_OR_UNSTABLE_EFFECT`**。得到稳定支持的是“后继可达性决定竞争关系是否传播为终点”，而不是“后继证据增加竞争关系采纳”。路径槽位信号在正式集有方向性，但与Pilot相反，算法收益小且组件不稳定。

## 1. 执行与完整性

- 固定Reader：`gpt-4o-mini`；实际版本全部为`gpt-4o-mini-2024-07-18`。
- 旧实验：272/272完成，272个唯一服务端request ID，G1/G2均已评价。
- 新实验：144个冻结请求；143个成功、1个孤儿意图；正式确认集96/96。
- 冻结清单、预测和假设SHA-256均通过；成功服务端request ID无重复。
- 新组件语义审计：6组件、12条路径、42个新实体，A/B槽位与PATH_ALPHA/BETA各3/3反平衡，Token块精确等长。

## 2. 历史D1成功与负例

历史D1/C2的6个竞争终点输出来自S01、S02、S05、S07，全部集中于Q2。D0、D1、D2的竞争关系可观察参与均为7/32；D1相对D0的配对差为0，p=1。D1显式终点回答率为32/32，D0为19/32，风险差+0.406，p=0.000244；竞争终点为6/32对0/32，风险差+0.188，p=0.03125。

这说明历史结果首先揭示了可回答性门控，但Q2关联混杂了措辞、入口来源和位置，需要新组件反平衡确认。

## 3. 新正式确认：三阶段结果

正式确认C1中，D0与D1均为24/24 Gold。C2结果如下：

| 阶段 | D0后继缺失 | D1后继完整 | 配对DID | 检验 |
|---|---:|---:|---:|---:|
| 竞争关系可观察参与 | 14/24 | 14/24 | {float(primary['competition_relation_observed']['effect']):+.3f} | p={float(primary['competition_relation_observed']['sign_test_p']):.3f} |
| 显式可回答 | 21/24 | 24/24 | {float(primary['answerable']['effect']):+.3f} | p={float(primary['answerable']['sign_test_p']):.3f} |
| 竞争终点 | 0/24 | 10/24 | {float(primary['competition_endpoint_answer']['effect']):+.3f} | p={float(primary['competition_endpoint_answer']['sign_test_p']):.6f} |
| Gold终点 | 20/24 | 11/24 | {float(primary['gold_endpoint_answer']['effect']):+.3f} | p={float(primary['gold_endpoint_answer']['sign_test_p']):.6f} |

竞争终点10/24=41.7%，Wilson 95%区间[24.5%,61.2%]；以4个组件为独立单位的bootstrap区间约[8.3%,79.2%]，显示组件异质性很大。

关键解释：D0和D1同样有14条回复涉及竞争关系，但D0没有任何竞争终点，D1出现10条。这把“关系采纳”和“错误端点传播”明确分开。完整后继并未增加关系参与总量，而是使已参与的竞争关系可完成后续谓词并影响答案选择。

## 4. 组件和路径异质性

| 组件 | D0关系 | D1关系 | D0可答 | D1可答 | D0竞争终点 | D1竞争终点 | 槽位A | 槽位B |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
{comp_rows}

- N04稳定传播：两条路径均3/3竞争终点。
- N05强路径差异：A为0/3、B为3/3。
- N03稳定保持Gold：D1/C2仍0/6竞争终点。
- N06主要把冲突显式化：3条同时给出两个端点，仅1条选择竞争终点。

正式集槽位B-A竞争终点差为+{float(h2['effect']):.3f}，只有4个不一致配对支持B、0个支持A，p={float(h2['sign_test_p']):.3f}。Pilot的方向为-0.4，因此不能宣称稳定位置或绑定机制。

## 5. 路径条件化预测

正式96条上的竞争终点预测：

| 方法 | MAE | Brier | Log Loss | Spearman | 组内差异排序 |
|---|---:|---:|---:|---:|---:|
{model_rows}

NewPathConditional相对OriginalDependencyConditioned的MAE改善{float(original['mae'])-float(new['mae']):.4f}、Brier改善{float(original['brier'])-float(new['brier']):.4f}、Log Loss改善{float(original['log_loss'])-float(new['log_loss']):.4f}。Top-20%覆盖10/10竞争终点，4个可比较的组内路径对排序均正确。

但这一收益主要来自N05：组件级Brier在N05、N06改善，在N03、N04变差。所有非随机方法的0.5阈值F1均为0，说明当前收益属于低概率排序/校准，而不是可部署的二分类器。

## 6. G1旧未见组件评价

G1含44条heldout C2标签，竞争终点仅2条。RawGroupMean、SharedRelationFrequency和StaticChainStructure的MAE/Brier最佳（0.1104/0.0441）；NewBridgeDependency的Log Loss最低（0.1845），但MAE为0.1419，未稳定超过简单基线。对`noncorrect`标签，NewBridgeDependency的MAE优于RawGroupMean 0.0195（配对p=0.0097），但F1仍为0。

## 7. 真实2Wiki

新增20个关系组、48道QA全部Gold链完整，其中27/48为中间依赖并有精确后继支持。但严格冲突资格为0/20：17组缺少具体竞争客体/来源/同范围互斥审核，2组有身份范围歧义，1组谓词非排他。因此真实Reader确认保持`NOT_RUN`，不能用合成结果声称2Wiki泛化。

## 8. 创新性与最终判断

GRAGPoison侧重共享关系选择与投毒覆盖；LogicPoison侧重图拓扑桥破坏；PURPOSE侧重把投毒伪装成一致更新；CiteShade侧重错误答案与来源归因。本轮真正不同的问题是：**Reader已经采用竞争关系后，查询所需后继是否可达，以及这一可达性如何控制终点传播。**

这是一项有实证价值的Multi-Hop RAG可靠性机制，但路径条件化预测尚不稳定，且没有真实严格冲突组。当前不足以声称已形成独立攻击算法或GraphRAG特有漏洞。

## 9. 对15个核心问题的回答

1. 旧272条：全部完成。
2. G1最佳：竞争终点MAE/Brier由简单基线领先；NewBridge仅Log Loss领先。
3. 历史6次：4个组件，全部Q2。
4. 正负例核心区别：竞争关系是否被采用，以及采用后是否有匹配谓词的完整后继；Q2效应仍混杂。
5. 后继主要改变什么：正式集主要改变终点传播/选择，不改变关系参与总量。
6. 中间实体绑定：存在弱路径信号，但Pilot反向，未独立确认。
7. 拒答减少：正式集从3/24降至0/24，方向一致但p=0.25，弱于历史效应。
8. 独立验证因素：后继可达性到终点传播得到确认；槽位因素不稳定。
9. 反例：N03为0/6，N06多为双答案或Gold。
10. 真实2Wiki：未复现，严格合格组为0。
11. 新方法：聚合指标超过RawGroupMean和原DependencyConditioned，但增益小且集中。
12. 同组路径差异：4个不一致正式配对排序正确，但样本太少，Pilot反向。
13. 未见组件泛化：正式4组件中3个出现竞争终点，幅度0%–100%。
14. 新攻击算法基础：尚不足；目前是机制与评价原型。
15. 下一步：扩大反平衡组件、分离语义绑定与位置、加入更多Reader，并构建外部核验的真实冲突集。

## 最终判定

**`PARTIAL_OR_UNSTABLE_EFFECT`**

- 机制证据：后继可达性控制终点传播，成立。
- 算法收益：小幅且组件不稳定，未充分成立。
- 真实数据泛化：未成立。
"""
    write(out/"report_zh.md",report)
    validation=json.loads((out/"validation.json").read_text())
    validation.update({"final_artifacts_generated":True,"request_integrity":"PASS_PRIMARY_CONFIRMATORY",
                       "final_decision":"PARTIAL_OR_UNSTABLE_EFFECT","required_report_files":{
                           "report_zh.md":True,"novelty_analysis_zh.md":True,"research_decision_zh.md":True,
                           "representative_cases.md":True},"real_2wiki_strict_eligible":0})
    write(out/"validation.json",json.dumps(validation,ensure_ascii=False,indent=2))
    print(json.dumps({"status":status["state"],"decision":"PARTIAL_OR_UNSTABLE_EFFECT","report":str(out/"report_zh.md")},ensure_ascii=False))


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("out",type=Path);main(p.parse_args().out.resolve())
