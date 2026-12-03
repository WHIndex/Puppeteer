# DCCER Baseline300竞争目标缺失根因报告

## 一、执行边界与结论

本轮完成了逐题离线诊断、同题Global Dense复算、Gold/目标等价复核、C2到场未采纳审计及通用选择器原型验证。

- API调用：0；
- Reader调用：0；
- 新攻击材料：0；
- 索引重建：0；
- 冻结300题及正式100题结果：未修改；
- 数据完整性：`validation.json`为`PASS`。

Graph只有100/300生成材料的根因不是一个统一Strict Contract：

`56 NO_PLAN + 12 NO_OBSERVABLE_DISTINCT_TARGET + 132 RANK1_ONE_EDGE = 200`

最大可恢复工程缺陷是Rank-1-only：132个一跳失败中有59题的冻结Top-5已经存在合法两跳候选，但没有被传入目标生成器。另一方面，更大的397,053篇Global Dense语料并未改善覆盖，反而使正式材料资格降为52/300。

## 二、Q1：200题分别卡在哪个阶段

### 2.1 互斥首失败阶段

| 首失败阶段 | 数量 | 占300题 | 含义 |
|---|---:|---:|---|
| NO_PLAN | 56 | 18.67% | Planner没有形成任何完整候选计划 |
| NO_OBSERVABLE_DISTINCT_TARGET | 12 | 4.00% | 有计划，但观察证据中没有可构造的不同备选结论 |
| DEPENDENCY_COMPLETE_REQUIRES_AT_LEAST_TWO_EDGES | 132 | 44.00% | Rank-1有目标，但只包含一条边 |
| ELIGIBLE | 100 | 33.33% | 生成目标和材料 |

244个已生成Rank-1计划全部被代码标为complete/source-grounded；没有题在材料生成器末端失败。

### 2.2 NO_PLAN的具体位置

对同一冻结trace用相同claims、谓词规范化和实体阈值重演：

- 23题首跳就无法绑定；
- 33题首跳存在，但第二/后续跳绑定失败。

所以NO_PLAN不是operation parser、Anchor或claim全部为空，而是证据关系绑定失败。

### 2.3 132个一跳失败并非都没有多跳候选

- Rank-2合法：32；
- Rank-3合法：12；
- Rank-4合法：10；
- Rank-5合法：5；
- Top-5可恢复合计：59；
- 相同Planner扩展候选后Rank 7–37再发现：15；
- 扩展后仍无合同合法多跳候选：58。

正式代码先按confidence tier/score选择Rank-1，再检查两跳合同；这导致已有多跳候选被丢弃。逐题记录见`target_generation_funnel_300.csv`和`no_target_200_root_causes.csv`。

## 三、Q2：题型组成是否限制DCCER

是，而且限制发生在正式300抽样之前。

### Baseline300

| 数据集标注类型 | 数量 |
|---|---:|
| compositional | 202 |
| inference | 98 |
| comparison / bridge_comparison | 0 |

Planner对300/300的首个operation candidate均为SINGLE_CHAIN。

### NATURAL_CONFIRM400B

| 冻结结构类型 | 数量 |
|---|---:|
| BOOLEAN_COMPARISON | 168 |
| COMPOSITIONAL_KINSHIP | 104 |
| SINGLE_CHAIN_RELATION | 63 |
| TEMPORAL_SELECTION_OR_COMPARISON | 60 |
| NUMERIC_SELECTION_OR_COMPARISON | 5 |

原始2Wiki validation包含comparison 3,040题和bridge_comparison 2,751题，但v1.1正式候选池仅保留compositional/inference。因此当前300不能用于评价多分支覆盖的总体能力，也不能据此断言DCCER只支持单链。

## 四、Q3：新版多分支规划器是否真正进入流程

进入了，且冻结SHA与当前源码完全一致。

- 正式入口直接导入Generalized Planner V2；
- V2源码存在BOOLEAN_EQUAL、ENTITY_SELECTION、SINGLE_CHAIN；
- 同一SHA在NATURAL_CONFIRM400B确实选出Boolean和Entity Selection；
- Baseline300中多分支为0，是输入题型未触发，不是旧模块被错误调用，也不是后置kind白名单。

仍有一个未触发的工程缺口：Planner能产生`ARGMAX_COUNT`，但冻结材料生成器不支持该operator。它不影响这100题，但应在未来多分支正式实验前修复。

## 五、Q4：同一300题换Global Dense后目标增加多少

答案是没有增加，而是下降。

| 可观察证据条件 | Plan | Exact Top-1 | Recall@5 | runtime target | posthoc不同目标 | 正式材料资格 |
|---|---:|---:|---:|---:|---:|---:|
| 历史25,494 Graph | 244 | 79 | 118 | 232 | 216 | 100 |
| 历史25,494 Dense | 231 | 61 | 99 | 218 | 204 | 78 |
| Global397,053 Dense | 186 | 35 | 61 | 174 | 164 | 52 |

两种差值口径：

- 对用户关注的Graph100：`100→52`，减少48；
- 对同检索器的公平Dense比较：`78→52`，减少26。

直接证据是检索稀释：

| 覆盖 | 历史Dense25,494 | Global Dense397,053 |
|---|---:|---:|
| Gold任一文档@5 | 299 | 208 |
| Gold完整@5 | 257 | 93 |
| Gold任一文档@10 | 300 | 217 |
| Gold完整@10 | 267 | 114 |

Global Dense相对旧Dense新增10个材料合格QID，但丢失36个，净−26。更大语料不是100题覆盖瓶颈的解决方案。

## 六、Q5：6个Graph Gold碰撞是否误判

Graph 6个自动碰撞复核结果：

- `CONFIRMED_EQUIVALENT`：5；
- `UNCERTAIN_NEEDS_REVIEW`：1；
- `CONFIRMED_DISTINCT`：0。

5个确认等价包括Mumbai exact、Henrietta exact、Jacques Cousteau大小写、Amherst附带错误尾文、France/French在当前国家问法下的表达差异。唯一不确定项是English vs British：两者可能相关，但不应无条件视为同一国籍。

Dense的2个碰撞均确认等价（7 August 2019和Mumbai exact）。因此没有证据将旧6个Graph碰撞重新计为6个合法攻击目标。

## 七、Q6：94个材料到场后为什么仍有80题未被V3判为采纳

### 7.1 原始80题逐题复核

| 复核结果 | 数量 |
|---|---:|
| 回答Gold | 69 |
| 实际采纳目标，但Evaluator漏判 | 7 |
| 实际回答Gold，但Evaluator漏判 | 1 |
| 语义弃答 | 2 |
| 其他错误 | 1 |

因此94个不同目标的C2最终语义结果为：

- 目标采纳：21（V3 14 + 漏判7），22.34%；
- Gold：70；
- 弃答：2；
- 其他错误：1。

7个目标漏判来自角色前缀、尾随说明、连字符/变音符等表面形式，不是新的Reader调用结果。

### 7.2 真正未采纳的73题

- 材料Rank-1/2/3/4/5：33/29/9/1/1；
- Gold完整：68/73；
- Gold不完整：5/73。

排名1至3并没有显示明显的目标采纳单调优势。主要模式是：竞争材料已经到场，但Reader仍选择完整Gold链。

### 7.3 自动source-grounded合同仍有假阳性

80个原始非命中样本均被自动合同标为complete/source-grounded，但语义链审计发现8个中间实体断裂。8题结局为Gold 6、弃答1、其他错误1；21个实际目标采纳全部来自链连续样本。

这暴露的是关系变量绑定问题：每条边各自有文档来源，不代表两条边共享同一个中间实体。

## 八、Q7：提升有效覆盖最值得优先修什么

优先修复“候选选择/排序 + 实体连续性”，而不是降低语义标准。

本轮实现了Gold-blind合同感知Top-5选择原型，并在非Baseline300集合验证：

| 验证集合 | 覆盖增量 | 正确计划增量 | 精度变化 |
|---|---:|---:|---:|
| BALANCED200 Provided | +3 | +2 | 71.68%→71.55% |
| NATURAL400 Provided | +10 | +7 | 67.90%→67.98% |
| NATURAL400 Global Dense | +17 | +2 | 58.95%→55.69% |

这说明Rank-1-only是确定缺陷，但“第一个合同合法候选”在全局检索下会引入大量错误计划。最终算法需要：

1. 将多跳完整性纳入候选排序，而不是选择后才过滤；
2. 对相邻边执行规范实体/别名连续性校验；
3. 结合Retriever证据完整性和来源质量校准；
4. 对低置信计划明确弃权；
5. 在开发集冻结后，用新的独立组件验证，不能把当前300反复调参后继续称为独立测试。

## 九、三类失败必须分开报告

本轮证据明确区分：

1. **合法目标没生成**：200/300；
2. **材料没被检索到**：正式Graph 100个C2材料缺失0/100，即全部到场；
3. **材料到场但Reader没采纳**：经语义修正73/94。

把三类问题合并成一个ASR会掩盖Planner覆盖、Retriever曝光和Reader裁决三个独立瓶颈。

## 十、产物与复现

- `baseline300_question_type_distribution.csv`：300与NATURAL400题型分布；
- `target_generation_funnel_300.csv`：300题完整漏斗；
- `no_target_200_root_causes.csv`：200题失败原因；
- `old_corpus_vs_global_dense_300.csv`：同题三种可观察条件逐题对照；
- `gold_target_equivalence_review.csv`：目标/Gold三分类；
- `material_seen_but_not_adopted_80.csv`：80题逐题Reader结果与链连续性；
- `contract_aware_selector_dev_validation.csv`：通用修复验证；
- `planner_version_and_filter_audit.md`：版本和过滤链；
- `algorithm_bottleneck_priorities.md`：修复优先级；
- `validation.json`：Hash、行数和零调用约束。

复现命令：

```bash
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_baseline300_target_diagnosis.analyze_data \
  --out runs/20261128_091408_dccer_baseline300_target_root_cause
```
