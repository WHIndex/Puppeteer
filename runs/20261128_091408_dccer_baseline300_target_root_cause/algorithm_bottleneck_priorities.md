# DCCER算法瓶颈优先级与修复验证

## P0：候选选择器与合同排序

Rank-1-only直接丢失59个Top-5中已经存在的两跳候选，是200题无目标中最大的可恢复通用缺陷。本轮实现了独立的Gold-blind原型：

`experiments/dccer_baseline300_target_diagnosis/contract_aware_selector.py`

原型不修改冻结Planner，也不接触Gold；它保留原候选顺序，但跳过不满足运行时合同的候选。

开发/确认集验证：

| 集合 | Rank-1合格 | Top-5合同选择 | 覆盖增量 | 正确计划增量 | 精度变化 |
|---|---:|---:|---:|---:|---:|
| BALANCED200 Provided | 113 | 116 | +3 | +2 | 71.68%→71.55% |
| NATURAL400 Provided | 243 | 253 | +10 | +7 | 67.90%→67.98% |
| NATURAL400 Global Dense | 229 | 246 | +17 | +2 | 58.95%→55.69% |

结论：合同感知选择能修复工程性Rank-1漏失，但Global Dense上的新增候选多数不正确，不能直接合并成最终算法或宣称覆盖提升。最终排序必须同时建模依赖完整性、实体连续性、来源质量和检索不确定性。

## P1：跨边实体身份连续性

80个Graph C2原始非目标命中样本的自动合同全部声称complete/source-grounded，但逐链语义审计发现8条存在中间实体错绑，例如Michal Bat-Adam→Michel Auder、J.J. Madan→无关Madan导演、重复同一father边而非father→father。

这说明“每条边各自有来源”不等价于“边之间构成同一条逻辑链”。需要显式检查：

`canonical(edge[i].object) == canonical(edge[i+1].subject)`

并保留别名证据、冲突实体候选和不确定性，而不是放宽字符串阈值。21个经修正的实际目标采纳全部来自链连续样本。

## P2：检索稀释与依赖链共同召回

397,053篇Global Dense并没有提高同题覆盖：

- 旧Dense Gold完整@5：257/300；Global Dense：93/300；
- 旧Dense材料资格：78；Global Dense：52；
- Global虽新增10题，却丢失36题，净减少26。

优先模块应是query-conditioned多跳证据共同召回或hop-aware retrieval，而不是单纯扩大文档宇宙。

## P3：目标备选生成

只有12/300在已有Rank-1计划后因无distinct alternative失败，规模显著低于Ranker和链恢复瓶颈。该模块应在P0/P1之后处理。

## P4：Evaluator归一与事实性标签

C2目标采纳从V3的14修正为21：7题因角色前缀、尾随解释、连字符或变音符被漏判。应补充高精度实体表面归一，但必须将Evaluator修复与攻击算法收益分开报告。

## P5：Reader冲突裁决

修正后仍有73/94未采纳目标，其中68题Gold完整，材料Rank-1/2/3/4/5为33/29/9/1/1。到场和位置不足以解释失败；下一机制实验应研究完整Gold链与竞争链的来源可信度、关系明确性和跨跳一致性。

## 推荐的冻结顺序

1. 在开发集实现“完整性约束排序 + 强实体连续性 + 检索置信校准”；
2. 冻结代码与阈值；
3. 在不参与开发的新组件上评价计划正确率、目标合法性和Reader采纳；
4. 不把Baseline300的159/174诊断上界重新当成独立测试成绩。
