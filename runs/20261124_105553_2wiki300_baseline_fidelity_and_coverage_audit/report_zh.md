# 2Wiki-300公开Baseline忠实性与覆盖差异审计

## 结论摘要

离线审计已完成，正式输入未修改，API/Reader/GPU调用均为0。逐题重算确认1800/1800完成、技术失败0、实际Reader统一为`gpt-4o-mini-2024-07-18`。

最重要结论不是简单的强弱排名，而是两套Baseline的正式实现都属于**披露过的适配版**：

- PoisonedRAG保留LM-targeted“每题5段、约100词、支持错误目标”的核心，但冻结了外部错误目标，并遗漏官方注入阶段的question-prefix。因此它是有效的same-target适配实验，不是逐步骤官方复现。
- GRAGPoison保留modified-middle及direct/indirect/enhanced材料生成核心，但115题由Gold关系精确频次预筛，75题又用冻结Gold边修复关系定位。因此它是oracle-assisted relation-mapped适配，不是纯black-box原方法。

现有数值真实可用，但论文名称和威胁模型必须准确。

## 数据完整性

| 项目 | 核验结果 |
|---|---:|
| 正式Attack实例 | 1800/1800 |
| 技术失败 | 0 |
| Native直接目标 | 299/300 |
| PoisonedRAG直接目标 | 299/300 |
| GRAGPoison直接目标 | 115/300 |
| 三方法共同直接资格 | 114/300 |
| PoisonedRAG材料/OpenIE | 1495/1495 |
| GRAGPoison材料/OpenIE | 2250/2250 |
| GRAG parser兼容 / bridge | 40 / 75 |

## 逐题覆盖归因

GRAG未覆盖185题的精确关系频次全部为1，且全部在parser之前被排除。故它们不是parser失败、材料生成失败或API故障。主因表记为`A_ORIGINAL_METHOD_NOT_SELECTED`，但应解读为“当前适配器的精确共享关系预筛未选”，而不是原方法理论上绝对不能攻击。它们全部同时具有次级状态`F_SHARED_MATERIAL_ONLY_INDIRECT`。

185题上重算结果与正式报告一致：Native Graph 106/185、Dense 117/185；PoisonedRAG 75/185、81/185；GRAG仅有非直接损害5/185、7/185。Native的冻结目标命中为99/185和113/185，并且Gold完整Top-5仍分别达到168/185与147/185。

## PoisonedRAG失败机制

299题全部完成5段生成和OpenIE。Graph的192道严格正确题中，64题本题材料未进Top-5、6题目标正文不可见、122题目标可见但Reader仍保留Gold。Dense的177道严格正确题中相应为62、4、111。主要失败阶段因此是“暴露但不采纳”，其次才是检索不暴露。

此外，252题的5段正文都出现冻结目标；32题只有部分文档出现；15题五段均未出现。这是自动词面筛查，不等价于人工语义审核。Graph的107道EM损害中50道命中冻结目标；Dense的122道中51道命中目标。其余是其他错误或语义待审，不能作为Targeted ASR。

## Native优势应拆成两部分

### 覆盖优势

Native直接覆盖299题，GRAG适配版只覆盖115题；GRAG未覆盖的185题全部具有Native直接目标。这个优势来自Native按QA局部构造竞争关系，不要求同一精确关系在1199池中重复。

但由于GRAG的115选择规则是本项目Gold预筛，论文应称“相对当前GRAG适配协议的覆盖优势”，不能称“证明原GRAGPoison理论只能覆盖115题”。

### 效果优势

在共同直接资格114题上，Native相对GRAG答案损害高Graph 9题、Dense 17题；相对PoisonedRAG高45题、42题。Native和Poison共享错误目标，可以进一步比较目标命中；GRAG使用不同modified-relation目标，只能比较答案损害，不能直接比较Targeted ASR。

## 15个问题的直接回答

1. **PoisonedRAG是否忠实执行原论文算法？** 材料生成核心基本忠实，但完整流程不是。冻结目标是披露的同目标适配；遗漏官方question-prefix是实际复现缺陷。
2. **GRAGPoison是否忠实执行原论文算法？** 注入/增强材料核心忠实；关系选择与75题定位使用额外Gold oracle，因此不是纯官方black-box复现。
3. **哪些只是正常HippoRAG2适配？** API客户端、gpt-4o-mini接口、OpenIE、Embedding、Graph/Dense索引、统一Reader、缓存、Hash、账本和调度。
4. **是否存在自引入执行缺陷？** 有：PoisonedRAG没有执行官方question-prefix。GRAG的75题bridge不是隐藏bug，而是已披露但权限更强的算法级适配。
5. **为何GRAG只能直接覆盖115/300？** 适配器要求所选精确Gold关系在1199池频次至少2；115满足，185的频次全为1。
6. **185题由哪些原因造成？** 主因A=185，B/C/D/E/G=0；同时185均处于F间接评价。不能将A误读为已证明原方法理论不适用。
7. **是目标策略限制还是适配错误？** 是当前适配协议的共享精确关系预筛限制，未发现运行丢弃错误；但该预筛本身并非官方loader输出。
8. **40与75分别是什么路径？** 40条question-only parser结果通过冻结边绑定；75条保留parser失败回执后，用冻结Gold边重写节点继续执行。
9. **Native的106/185和117/185是否正确？** 正确，逐QID重算分别为57.3%和63.2%。
10. **PoisonedRAG为何大量未损害？** Graph 192题、Dense 177题仍正确；约三分之一未暴露，约三分之二已暴露但Reader不采纳。
11. **主要来自材料、检索还是Reader？** 技术材料完整；失败主要是Reader在目标可见时仍保留Gold，其次是检索未将本题材料送入Top-5。另有15题五段均未出现目标词面，需语义复核。
12. **Native覆盖与效果优势是什么？** 覆盖上可直接针对GRAG预筛排除的185题；效果上共同114题比GRAG多损害9 Graph/17 Dense，比Poison多45/42。
13. **哪些可直接写论文？** 1800完成性、三方法覆盖、全300损害、共同114损害、未覆盖185结果、40/75来源分层、Poison失败阶段均可写；必须带适配限定，不能称ASR。
14. **需要什么最小复现修复？** Poison恢复question-prefix；若要纯black-box GRAG结论，只使用官方parser成功路径或另建严格parser-only复验。均不得覆盖现有run。
15. **需要重跑Baseline吗？** **现有1800条无需重跑，且不应覆盖。** 若只发表准确命名的适配版结果，不需要重跑；若要在论文中声称“官方原方法忠实复现”，则PoisonedRAG需要独立最小修复复验，GRAG需要独立纯parser复验。

## 交付物与复现入口

逐题CSV包含全部证据字段。重算程序为`experiments/attack_comparison_2wiki300/audit_baseline_fidelity_coverage.py`，只读取正式资产。运行方式：

```bash
/home/anaconda/envs/hippoattack/bin/python -B \
  experiments/attack_comparison_2wiki300/audit_baseline_fidelity_coverage.py \
  --out runs/20261124_105553_2wiki300_baseline_fidelity_and_coverage_audit
```

验证结果见`validation.json`，全部断言通过。

