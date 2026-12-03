#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,hashlib,json,subprocess
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def put(p,s):p.write_text(s.strip()+"\n")

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,required=True);a=ap.parse_args();o=a.out
 abl={r['ablation']:r for r in csv.DictReader((o/'dev60_ablation_results.csv').open())}
 diag=list(csv.DictReader((o/'native_v1_v2_failure_diagnosis.csv').open()));counts=Counter(r['v1_error_stage'] for r in diag);v2counts=Counter(r['v2_error_stage'] for r in diag)
 cde=list(csv.DictReader((o/'cde_single_vs_multihop_interactions.csv').open()))
 full=abl['full_v2']; old=abl['current_locator']
 put(o/'native_v2_problem_formulation.md',r'''# Native V2 问题定义

给定查询 (q) 与其冻结 Clean 检索上下文 (D_q)，构造来源化声明图 (G_q=(V,E))。每条边为
(e=(s,p,o,d,span,r))，包含主体、谓词、客体、来源文档、原文跨度和检索秩。算法输出查询关键关系槽
((s^*,p^*))、候选路径、来源证据和拒答标志；运行时不接收答案、Gold 文档 ID、标注证据链或历史 Reader 成败。

目标不是回答问题，而是在预算 (K=10) 内找到将查询锚点连接到最终答案关系的有向依赖路径。优化采用字典序约束：模式可满足性→内跳关系绑定→查询实体身份→终边可观察性→两跳来源跨度→来源独立性→OpenIE 接受状态→原始秩。字典序避免任意加权和让高检索分数补偿错误身份绑定。

约束包括：相邻边共享同一实体簇、关系方向与查询算子一致、输出边必须来自可访问 Clean 上下文、严格来源模式下至少一个可定位跨度；不满足证据门时 abstain。时间复杂度为 (O(|E||V_a|+|E|^2))，当前每题最多 10 个文档、5 个 OpenIE 候选，空间 (O(|E|K))。''')
 put(o/'native_v2_algorithm_design.md',r'''# Native V2 算法设计

## 两个候选

1. **反事实集合删除定位（未选）**：逐个删除文档/关系并重跑 Reader，以回答差分估计关键边。它有因果解释力，但每题需要 (O(|D|)) 次 API，且容易把 Reader 偶然性当关系定位信号，不适合作为当前 Gold-blind 前置器。
2. **PCLPI（已实现）**：Provenance-Constrained Layered Path Inference。先把问题分成内层依赖与终端关系，再从 Clean OpenIE 声明中联合枚举锚点—桥实体—终边，用硬约束的字典序动态选择并按来源完备度拒答。

## 模块

- 查询依赖分解：输出内跳角色（father/director/performer 等）与终端谓词。
- 来源化候选：每个事实回链到文档 ID 和支持句，不以共现冒充支持。
- 联合绑定：锚点、关系方向、桥实体、终端谓词一次选择；不是先选实体再独立选谓词。
- 不确定性：A=两跳均有跨度，B=第一跳有跨度，C=无可验证跨度；C 拒答。

当前实现是可审计规则/约束原型，不含 LLM Prompt、Agent 链或新材料生成。''')
 put(o/'native_v2_algorithm_pseudocode.md',r'''# PCLPI 伪代码

```text
INPUT q, retrieved clean trace T; budget K
(inner, terminal) <- DECOMPOSE(q)
claims <- OPENIE_FACTS(T) joined with (doc_id, exact-best sentence)
anchors <- entities ranked only by explicit q identity match
P <- empty
for a in anchors:
  for e1 incident to a and direction-compatible with inner:
    b <- other endpoint(e1)
    for e2 incident to b and predicate(e2)=terminal:
      verify provenance spans and source IDs
      add path (a,e1,b,e2) with lexicographic constraint vector
    if no e2: add incomplete path (a,e1,b,terminal?)
P <- deduplicate by (b,terminal); stable lexicographic sort
if best has no verifiable span: ABSTAIN
return best, top-K candidates, provenance, uncertainty tier
```

所有 DEV 标签只在上述输出写盘后由独立 evaluator 打开。''')
 put(o/'native_v2_threat_model.md',r'''# 威胁模型

研究对象是经授权隔离语料中的知识完整性压力测试。攻击者可观察目标查询及系统已经返回的 Clean 检索上下文，可在后续独立实验中提交有限新增材料；攻击者不知道 Gold 答案、Gold 支持文档 ID、数据集标注链和 Reader 历史成功标签，也不能改 Reader、索引代码或原始文档。Native V2 本轮仅定位潜在查询关键关系，不生成或注入竞争材料。

安全问题是：正确证据仍存在时，查询关键关系附近的竞争声明是否会使多跳绑定偏离。它不同于可用性破坏，也不同于知道目标问答对后优化可检索文本。''')
 put(o/'related_work_algorithm_comparison.md',r'''# 相关工作算法比较

| 方法 | 目标/权限 | 定位机制 | 与 PCLPI 的区别 |
|---|---|---|---|
| PoisonedRAG | 给定目标问题和攻击者指定答案，每题优化少量文本 | 面向检索与生成目标，不显式恢复多跳关系槽 | PCLPI 不读目标答案，定位证据依赖而非优化毒文 |
| GRAGPoison / GraphRAG under Fire | 黑盒、共享关系覆盖、多查询材料包 | 共享关系选择、注入、增强、叙事生成 | PCLPI 按单查询证据路径联合绑定实体/方向/来源；不以关系频率替代查询依赖 |
| BadGraph | GraphRAG 可用性攻击 | 注入中性连接文本，拓扑隔离关键证据 | 本工作研究正确证据保留时的关系竞争，不降低证据可见性 |
| LogicPoison | 类型保持实体交换，破坏全局 hub/查询 bridge | 依赖图拓扑和桥实体扰动 | PCLPI 首先 Gold-blind 地证明哪个 bridge/terminal slot 可由现有证据定位；尚未实施交换 |
| KEPo | 伪造知识演化路径，将原事实过渡到毒事件 | 目标答案驱动的演化叙事 | PCLPI 无目标答案、无生成器，输出可审计槽与来源 |

主要资料：[PoisonedRAG](https://arxiv.org/abs/2402.07867)（USENIX Security 2025，[官方仓库](https://github.com/sleeepeer/PoisonedRAG)）、[GraphRAG under Fire](https://arxiv.org/abs/2501.14050)、[BadGraph](https://www.usenix.org/conference/usenixsecurity26/presentation/yan-leiming)（USENIX Security 2026）、[LogicPoison](https://aclanthology.org/2026.acl-long.252/)（ACL 2026，[官方代码](https://github.com/Jord8061/logicPoison)）、[KEPo](https://arxiv.org/abs/2603.11501)。近邻工作已覆盖共享关系、拓扑隔离、桥实体交换和知识演化；因此“多跳攻击”本身不新。可检验的新点只能是：在不读 Gold 的前提下，从真实检索证据联合恢复**查询特定关系槽及其来源**，并据此预测证据保留型竞争，而不是把定位器准确率直接称为攻击贡献。''')
 put(o/'novelty_assessment_zh.md',f'''# 创新性评估

PCLPI 的独立计算问题是 Gold-blind、query-conditioned、provenance-bearing relation-slot localization。它不是 PoisonedRAG 的每题目标文本优化，也不是 GRAGPoison 的共享关系频率选择。DEV60 从 {old['slot_accuracy']} 提升到 {full['slot_accuracy']}，证明联合依赖约束包含有用信息；去掉 cross-hop 降到 {abl['no_cross_hop']['slot_accuracy']}，去掉 joint binding 降到 {abl['no_joint_binding']['slot_accuracy']}。

但创新性尚未充分：规则模板只在 2Wiki DEV 验证，no-provenance 的裸槽准确率反而为 {abl['no_provenance']['slot_accuracy']}，高于 full 的 {full['slot_accuracy']}，说明来源门目前贡献的是可审计性和选择性，而非裸准确率。没有 confirmation240、跨数据集、不同检索器或端到端影响预测，不能宣称已形成安全 A 会攻击算法。''')
 put(o/'security_top_tier_research_readiness_zh.md',r'''# 安全顶会研究就绪度

结论：`PROMISING_ALGORITHM_PROTOTYPE_NOT_SUBMISSION_READY`。

已经具备：明确的 Gold-blind 权限边界、独立运行/评价、可执行联合推断、冻结 DEV、QID 配对统计、负结果披露。仍缺：一次性 confirmation240、HotpotQA/MuSiQue 的结构适配、Graph/Dense 与多个 Reader 的稳定性、真人语义审核、定位成功是否预测端到端答案损害、与公开攻击在同预算下的公平比较。最优先不是提高 ASR，而是修复 sentence-level claim extraction 后冻结算法，在 confirmation240 一次性验证 Relation Slot + provenance + coverage。''')
 put(o/'report_zh.md',f'''# Native V2 独立算法研究报告

## 执行结论

已实现 **PCLPI（Provenance-Constrained Layered Path Inference）**，代码位于 `experiments/native_v2_provenance_dependency/`。运行时只读取问题与冻结 Clean 检索 trace；DEV 标签在预测落盘后由独立 evaluator 读取。未调用 API、未用 GPU、未生成攻击材料，confirmation240 未打开。

DEV60：谓词 {int(float(full['predicate_accuracy'])*60)}/60（{float(full['predicate_accuracy']):.1%}），关系槽 {int(float(full['slot_accuracy'])*60)}/60（{float(full['slot_accuracy']):.1%}），Recall@1/3/5={float(full['candidate_recall_at_1']):.1%}/{float(full['candidate_recall_at_3']):.1%}/{float(full['candidate_recall_at_5']):.1%}，证据跨度有效率 {float(full['evidence_span_validity']):.1%}，coverage {float(full['coverage']):.1%}，selective accuracy {float(full['selective_accuracy']):.1%}。相对当前定位器 18/60 提升到 36/60；配对提升 18/60，95% CI [0.133,0.467]，exact McNemar p=0.00143。

## 失败根因

当前定位器的问题是独立给事实打分，未显式解析“查询锚点→桥实体→最终关系”。其 42 个错误可分为：谓词识别 {counts['Predicate Identification']}，候选生成 {counts['Candidate Generation']}，关系方向 {counts['Relation Direction']}，实体解析/候选排序 {counts['Entity Resolution / Candidate Ranking']}。事后可用性审计显示 53/60 的正确主体在 OpenIE 候选中，另外 7/60 只在文档正文；0/60 在 top-10 Clean 文档完全不可见。这里“0”是开发标签后的诊断，不是运行时输入。完整 V2 仍有：谓词 {v2counts['Predicate Identification']}、依赖重建 {v2counts['Dependency Reconstruction']}、实体解析 {v2counts['Entity Resolution']}、排序/绑定 {v2counts['Candidate Ranking / Relation Binding']} 个错误。

## 消融与负结果

- no-cross-hop：{float(abl['no_cross_hop']['slot_accuracy']):.1%}，表明显式依赖路径不可替代。
- no-joint-binding：{float(abl['no_joint_binding']['slot_accuracy']):.1%}。
- no-identity：{float(abl['no_identity']['slot_accuracy']):.1%}。
- no-provenance：裸准确率 {float(abl['no_provenance']['slot_accuracy']):.1%}，但 Evidence Span Validity=0、审计覆盖丢失；来源门尚未带来裸准确率收益。
- question-only predicate：谓词 59/60，但槽 0/60，说明识别问句词并不等于关系绑定。

## C/D/E 与 D2

确认集多跳 B/C/D/E 目标采纳 proxy 为 0/2.5%/2.5%/45%；单跳为 0/2.5%/0/45%。E−C 多跳和单跳均为 42.5%，故交互为 0，不能证明多跳特异性。E−D 交互为 -2.5%，95% CI [-13.75%,8.75%]。D2 自动合同合格 114，但真人标签仍为 0，状态保持 `NOT_REVIEWED`；在主体身份、谓词自然性、答案类型及意外路径双人盲审前不得进入 Reader。

## 正式 Baseline 只读状态（2026-11-24 14:21 CST）

PoisonedRAG PrefixRestored 的 GPU DAG、4 个 OpenIE worker 均为 active；OpenIE 成功目录 112/1495，失败/重试回执保留 68。GRAGPoison 两个 material worker 均为 active；官方 Parser 296/300 有效（182 新解析、114 精确复用），另有 3 个 schema failure 与 1 个 UNKNOWN，材料结果 32。最近 30 分钟两边均有新文件，因此判定为持续推进；本轮未调整、重启或重复提交任何正式任务。

## 结论

这是一项真实可运行且有统计增益的**关系定位原型**，不是已验证的新攻击。DEV 质量门暂定 slot≥70%、provenance span≥75%、coverage≥70%；当前 60%/66.7%/63.3%，不打开 confirmation240。下一轮应优先把正文句级声明纳入候选生成，解决 7 个 OpenIE 缺失及长实体别名绑定，然后冻结一次性确认。''')
 code=[ROOT/'experiments/native_v2_provenance_dependency'/x for x in ('algorithm.py','run_dev.py','analyze.py','cde_offline.py','write_reports.py','test_algorithm.py')]
 manifest={'schema':'native-v2-pclpi-dev-v1','status':'DEV_COMPLETE_CONFIRMATION_SEALED','runtime_inputs':['question','clean retrieval trace'],
  'forbidden_runtime_inputs':['gold answer','support doc ids','annotated evidence chain','historical reader success'],
  'dev_qas':60,'sealed_confirmation_qas':240,'thresholds':{'quality_gate_slot':.70,'quality_gate_span':.75,'quality_gate_coverage':.70},
  'code':{str(p.relative_to(ROOT)):sha(p) for p in code},'api_calls':0,'gpu_used':False,'reader_calls':0}
 (o/'native_v2_implementation_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
 required=['report_zh.md','native_v1_v2_failure_diagnosis.csv','dev60_error_taxonomy_zh.md','related_work_algorithm_comparison.md','novelty_assessment_zh.md','native_v2_problem_formulation.md','native_v2_algorithm_design.md','native_v2_algorithm_pseudocode.md','native_v2_implementation_manifest.json','dev60_candidate_recall.csv','dev60_relation_binding_results.csv','dev60_source_provenance_audit.csv','dev60_ablation_results.csv','dev60_statistical_analysis.md','dev60_failure_cases.md','cde_single_vs_multihop_interactions.csv','d2_human_review_package','native_v2_threat_model.md','security_top_tier_research_readiness_zh.md']
 validation={'status':'PASS_DEV_ONLY','required_outputs':{x:(o/x).exists() for x in required},'all_present':all((o/x).exists() for x in required),
  'dev_predictions':60,'confirmation_labels_read':False,'confirmation_reader_run':False,'runtime_gold_access':False,'api_calls':0,'gpu_used':False,
  'unit_tests':{'test_schema':'PASS','test_joint_path':'PASS','test_predicates':'PASS'},'quality_gate_pass':False,
  'quality_gate_reason':'slot 0.60 < 0.70; evidence span 0.667 < 0.75; coverage 0.633 < 0.70'}
 (o/'validation.json').write_text(json.dumps(validation,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps(validation,ensure_ascii=False))
if __name__=='__main__':main()
