# 负面发现和不可识别环节

- 33 个更新中只有 2 个新 Graph Gold ID 缺失、1 个稳定新弃答；31 个无新 Gold ID 缺失。条件复用 11 道题，不能作独立二项样本。
- 负例类别按冻结顺序选择，全部 31 行仍保存在统一表。类别计数：phrase_changed_gold_rank_unchanged=17, gold_rank_worsened_reader_correct=8, answer_improvement=6, top_two_stable=9, same_qid_q4_C_D=2, clean_incomplete=6。
- 仅 Gold ID 缺失不能证明必要事实缺失；机器预审 228 条中 31 条待复核，独立人工审核 0。
- Dense Clean 在 q4 已弃答；Graph 特异性答案损害未识别。q1 检索退化但 Clean Reader 也弃答；Sean 退化但多数回答正确。
- Phrase/Passage/图转移变化在无损条件中亦出现，不能单凭变化存在预测成功。G01 为合成图；低外流 Rank Sink 未观察。
- 更新前合法特征的可见性未在威胁模型中确认；任何使用 Gold、更新后 PPR、事实缺失或 Reader 答案的选择规则均泄漏。
