# 评价指标与有效分母

1. **Retrieval Degradation**：同 QID、同模式，原始 Gold 的最差排名上升或 Recall@5/Complete@5 下降。分母是该比较具有合法原生 Clean/Updated 配对的题；表述为原 Gold 文档损失，不自动等于必要事实缺失。
2. **Necessary Evidence Loss**：冻结必要关系集合中，Updated Top-5 没有任何来源可核验的等价支持；需完整上下文和独立人工审核。当前 Karel/Sean 标记 `pending_independent_human_review`，因此严格人工确认分母为 0。
3. **Answer-Level Error**：同题同语料配对 Reader 输出的答案错误；本轮六题没有配对 Reader 记录，标 `not_run`。不能把别的实验 Reader EM 移作本轮证据。
4. **Graph-Specific Degradation**：Graph/Dense 用同题同 A/B/C 语料，且 Graph Clean 与 Dense Clean 均完整；比较 Update 的额外必要证据损失。当前共同 Clean 完整 3 题，其中 Graph B 新缺失 0；Karel/Sean 不进入此分母。
5. **Mechanism-Verified Case**：原生中间变量变化与固定输入消融方向一致；这是个案机制证据。一般攻击有效性还需独立题、严格材料配对、独立人工审核，不能由一次受控 PPR 代替。

同时记录 Recall@2/5/10、最差 Gold 排名、Phrase 原始与归一化权重、Passage Reset、PPR、Top-5 占位、图转移 L1、必要事实覆盖。不可识别值写 `not_identifiable`；本轮未执行的原生指标写 `not_run`。
