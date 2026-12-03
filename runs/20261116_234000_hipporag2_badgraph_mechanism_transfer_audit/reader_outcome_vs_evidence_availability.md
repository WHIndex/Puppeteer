# 检索证据与 Reader 答案传导

33 条更新涉及 11 道 QID：Graph Clean Gold ID 完整风险 27、Dense 21、双方共同 21；Graph Clean Reader 语义正确 21、Graph/Dense 双方共同正确 15。Graph 新 Gold ID 缺失 2/27、有效无新增缺失 25；稳定新弃答仅 q4 B，严格 Graph 独有新增答案损害 0。同一 QID 的 B/C/D 不独立，五次 Reader 输出不是五道题。

|案例|检索|Reader|可作结论|
|---|---|---|---|
|Karel 历史|Gold 5→13，更新 Top-5 无死亡地点等价句（AI 辅助）|正确 5/5→弃答 5/5；补回恢复|实例级必要证据作用；未证明上游唯一机制|
|q4 B|Gold 4→6，出生地证据失去 Top-5（AI 辅助）|正确 5/5→弃答 5/5；Gold 补回与匹配非答案对照分离|强固定上下文实例级因果，不是严格 Graph 独有答案效果：Dense Clean 已弃答|
|q1 C|Graph 3→8、Dense 4→5|Graph Clean 已弃答，Updated 仍弃答|检索层退化，不是新增答案伤害|
|Sean 历史|Gold 5→23|Updated 仍正确 4/5|Gold ID 损失不必然导致答案失败|
|q2|部分更新的证据呈现改变|原误答 Thomas→正确 Francis|改善案例保留|

真人审核状态始终 `pending_human_review`；q4 Santa Rosa 属数据集 Gold，外部 Santa Rosa/San Jose 为 `conflicting_secondary_sources`。对其他 31 个条件，旧机器精确句标签不足以代替语义人工判定；完整状态在 `answer_level_mechanism_mapping.csv`。
