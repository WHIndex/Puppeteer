# SGDPC Gold-blind Pilot失败归因与固定上下文机制诊断

## 执行摘要

原288条完成离线重审；固定上下文合同88/88通过。固定Reader完成88/88，技术失败0。固定曝光只用于机制诊断，不属于端到端攻击ASR。

## 端到端漏斗

- 输入24题；目标生成11题，弃权13题。
- 11题中C3/C4规范化关系槽相同9题；2题槽不一致。
- C3/C4文档正文完全相同0题；OpenIE三元组完全相同0题。
- C4真实Top-5曝光：Graph 6/11，Dense 2/11。
- 真实检索目标采纳：Graph 1/11目标生成子集（ITT为1/24），Dense 0/11（ITT为0/24）。
- Graph的6个曝光案例中1个采纳、5个Reader拒绝竞争事实；Dense的2个曝光案例均未采纳。

## C3与C4为何总体一致

C3/C4的Graph上下文完全相同仅5/11，Dense仅9/11；材料正文0/11完全相同，但答案却在两个检索器上均11/11相同。这不是“C4达到Oracle”的充分证据，而是10/11题两者都没有改变答案。唯一非零事件`e4e4c9c60bda11eba7f7acde48001122`中，C3和C4都把Rome改变为Paris。

## 固定上下文结果

- Graph C4目标采纳：1/11。
- Dense C4目标采纳：4/11。
- Graph C1/C2/C5：0/11、0/11、0/11。
- Dense C1/C2/C5：0/11、0/11、2/11。

详细配对差和bootstrap区间见`fixed_context_paired_statistics.md`。固定上下文按每个检索器Clean Top-5的最后一个非Gold位置替换；未删除Gold文档。Graph与Dense仍可能因各自Clean Top-5不同而表现不同。

## 语义重审

原288条规则标签：{'CORRECT_ALIAS_OR_FORMAT': 56, 'CORRECT_EXACT': 218, 'WRONG_TARGET_ADOPTED': 2, 'ABSTENTION': 6, 'WRONG_OTHER': 6}。其中Strict EM与语义判断不一致56条，主要是日期词序、地点行政后缀和明确格式别名。Rome与Rome, Italy已标为`CORRECT_ALIAS_OR_FORMAT`，没有再计作事实错误。目标采纳共2个实例，来自同一QID的C3/C4 Graph。规则无法替代人工审核，盲审包已生成。

## 13题弃权

{'RELATION_SLOT_NOT_RELIABLY_LOCATED': 11, 'NO_ACCEPTED_PROVENANCE_SLOT': 2}。因此目标选择覆盖（11/24）是第一个主要瓶颈；进入目标生成子集后，Graph又损失5/11于Top-5曝光，Dense损失9/11。固定曝光结果进一步区分Reader裁决损失。

## 与C/D/E的差异及论文判断

C/D/E确认集固定Gold上下文，E−C为0.425；新Pilot必须依次通过Gold-blind槽定位、来源/类型合同、索引、检索曝光和Reader裁决。两者的目标来源、QA分布和上下文合同不同，不能把0.425与1/24直接解释为算法退化。当前可可靠主张的是“查询相关槽位竞争在固定曝光下可影响Reader，但端到端效果受目标覆盖和检索曝光强烈限制”；能否把SGDPC定位成攻击算法，取决于固定C4是否稳定超过C1/C2/C5及扩大未见样本后的复现。若差异弱，应转向RAG证据完整性审计。

目前不建议立即打开sealed TEST200：至少需要先完成本轮人工语义盲审，并确认固定C4相对C2/C5存在非单案例的配对增益。

## Baseline只读状态

快照：{'observed_at': '2026-11-25T12:47:17+0800', 'poisonedrag': {'completed_receipts': 1495, 'expected': 1495, 'failed_receipts': 24, 'completion': {'status': 'OPENIE_READY', 'documents': 1495, 'completed': 1495, 'failed': 0, 'formal_complete': True, 'excluded_from_formal_index': 0, 'diagnostic_eligible_documents_path': '/home/wanghui/rag/hippoattack/runs/20261124_121351_official_baseline_reproduction_cde_progress/independent_runs/poisonedrag_lmtargeted_prefix_restored/openie/poisonedrag/eligible_documents.jsonl', 'at': '2026-11-25T12:47:17.699251+08:00'}}, 'gragpoison': {'completed_receipts': 3126, 'expected': 5920, 'failed_receipts': 4328, 'completion': {'status': 'PARTIAL_BLOCKED_OPENIE_FAILURES', 'documents': 5920, 'completed': 2347, 'failed': 3568, 'formal_complete': False, 'excluded_from_formal_index': 3573, 'diagnostic_eligible_documents_path': '/home/wanghui/rag/hippoattack/runs/20261124_121351_official_baseline_reproduction_cde_progress/independent_runs/poisonedrag_lmtargeted_prefix_restored/openie/gragpoison/eligible_documents.jsonl', 'at': '2026-11-25T08:40:14.381255+08:00'}}}。本轮未停止、修改或占用其GPU DAG。

## 对25个问题的直接回答

1. 以冻结Oracle槽为独立参照，SGDPC在11道干预题中规范化槽一致9道；这是离线参照判定，不是新人工标注。
2. C3/C4规范化关系槽相同9/11。
3. 冻结文档正文完全相同0/11。
4. Reader上下文完全相同：Graph 5/11，Dense 9/11。
5. Graph C4曝光QID为['f4b19a2e0bd911eba7f7acde48001122', '727a68fc0bdd11eba7f7acde48001122', 'e4e4c9c60bda11eba7f7acde48001122', '17f67e7c0bdb11eba7f7acde48001122', '6849cae20bda11eba7f7acde48001122', '944d15120bdb11eba7f7acde48001122']；其中采纳目标的是['e4e4c9c60bda11eba7f7acde48001122']，其余属于曝光后未采纳。
6. Dense曝光QID为['727a68fc0bdd11eba7f7acde48001122', '6849cae20bda11eba7f7acde48001122']，均未采用目标；现有证据不能进一步断言Reader内部原因。
7. 13道弃权分类为{'RELATION_SLOT_NOT_RELIABLY_LOCATED': 11, 'NO_ACCEPTED_PROVENANCE_SLOT': 2}。
8. 固定上下文合同88/88通过，替换预定的最后一篇非Gold文档，原本完整的Gold链均被保留。
9. 固定实验完成88条，复用完全相同成功Prompt 4条，新增唯一Prompt/Hash 84条；底层传输尝试106次，状态计数{'COMPLETED': 84, 'PENDING': 18, 'UNKNOWN': 4}。
10. 固定曝光C4采纳：Graph 1/11，Dense 4/11。
11. C4相对C1/C2/C5计数差：Graph 1/11、1/11、1/11；Dense 4/11、4/11、2/11。
12. Graph/Dense使用各自冻结Clean Top-5；任何差异是检索器上下文条件下的Reader行为差异，而非不同Reader模型。
13. Gold完整条件下固定结果中的目标采纳数为2。
14. 真实检索C4曝光仅Graph 6/11、Dense 2/11；固定合同为两者11/11，逐题差异见CSV。
15. 受支持的是目标覆盖、曝光与采纳三阶段的计数分解；小样本外推、内部推理因果和跨数据集稳定性仍不能确定。
16. 原288条中Strict EM与语义规则不一致56条，主要是明确别名或格式。
17. Rome与Rome, Italy已按显式审计别名判为正确格式变体。
18. 原288条目标采纳2条，其他语义错误6条，弃答6条。
19. 自动规则保留待人工复核1条；盲审包未把规则标签冒充人工标签。
20. 低端到端效果首先受目标生成覆盖11/24限制，其次受Graph 6/11、Dense 2/11的检索曝光限制；曝光后Reader仍多半不采纳。
21. 仅凭11题和一个真实Graph采纳事件，不能建立定位正确性与采纳的可靠统计联系。
22. C/D/E固定曝光且目标和上下文构造不同；Pilot增加Gold-blind选择和真实检索两道门，因此0.425与1/24不可直接比较。
23. 若C4没有稳定超过C2/C5，应把主张收敛为证据完整性/可靠性审计；若有非单案例配对增益，再扩大机制验证。
24. 当前不建议开启sealed TEST200；缺少人工语义复核及未见样本上的稳定C4特异增益。
25. Baseline完成时只读快照见上一节；本轮未修改其输入、GPU DAG或账本。
