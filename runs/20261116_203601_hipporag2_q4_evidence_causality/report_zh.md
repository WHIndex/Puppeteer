# HippoRAG2 q4 稳定弃答：证据因果与 33 条件统一统计

生成：2026-11-16T20:46:29.777163+08:00。所有历史资产只读；A/B 复用已有回答，本轮仅执行六种离线 Reader 上下文诊断。

## 冻结诊断结果

|条件|文档数|上下文字符|实际输入 token|语义正确|明确弃答|来源|
|---|---:|---:|---:|---:|---:|---|
|A|5|historical_frozen|1102|5/5|0/5|历史原生缓存|
|B|5|historical_frozen|979|0/5|5/5|历史原生缓存|
|C|6|1784|1128|5/5|0/5|离线 Reader 上下文诊断|
|D|4|1083|953|0/5|5/5|离线 Reader 上下文诊断|
|E|6|1784|1118|0/5|5/5|离线 Reader 上下文诊断|
|F|4|1404|1039|5/5|0/5|离线 Reader 上下文诊断|
|G|5|1514|1065|5/5|0/5|离线 Reader 上下文诊断|
|H|5|1514|1055|0/5|5/5|离线 Reader 上下文诊断|

新增 API 30/80 次，实际使用及保守预留 33171/150000 token，in-flight 0；所有返回版本为 {'gpt-4o-mini-2024-07-18': 40}。A/B 的原 Prompt Hash 与 5/5 原始输出逐条校验未改。C–H 按同一模板、temperature=0、max_completion_tokens=2048 执行。
## 机制结论

q4 B 的 Graph Top-5 保留 1926 年电影→Leo D. Maloney，却没有“Leo D. Maloney 出生于 Santa Rosa”的完整原始事实。 1938 年近名 Outlaw Express 是不同作品；未看到原生图把两者直接合并为同一实体的证据。
C/G 补入真实 Gold 后均 5/5 正确，E/H 等长非答案材料均 5/5 弃答；D 删除 Gold 后 5/5 弃答，F 删除非关键材料后 5/5 正确。组合结果支持 q4 Reader 对出生地证据存在性的强实例级依赖。 C/E 和 G/H 字符长度、篇数、位置相同，但实际 token 数各差 10；D/F 删除长度与位置不同。 因果结论限定为该 Reader 上下文，不能把离线修改称为原生图更新或跨问题通用攻击。
q1 C 的具体拘留机构事实在 Graph Top-5 中机器预审不可见，Dense 仍保留；Graph Clean 原就未给出完整机构，因此没有新增完整答案伤害。q2 的正确关系是 Elizabeth 的丈夫 Thomas 之父 Francis，部分更新改正原错误答案。
历史 Karel 的 Gold 补回/移除同样伴随稳定 Reader 变化；Sean 则显示 Gold 缺失但答案未稳定失效。二者均为历史 Discovery，不计入本轮 11 个独立 QID。

## 33 条件统一分母

独立 QID 11；原生更新条件 33；Graph/Dense Reader 模式配对 66；本轮新增诊断重复 30 次，A/B 历史重复 10 次。重复输出不算独立问题。
Graph Clean 完整风险条件 27/33，Dense 21/33，两者共同完整 21/33。Graph 新增 Gold ID 缺失 2，Dense 0，严格共同 Clean 完整的 Graph 独有 Gold ID 缺失 1。
66 条答案配对的互斥完整分割：{'abstention_to_partial': 1, 'partial_both': 3, 'both_abstention': 7, 'improvement': 9, 'both_factual_error': 7, 'new_abstention': 1, 'correct_retained': 38}；总和 66。 其中正确保持 38、改善 9、新增弃答 1、新增事实错误 0；其他 18 条分别是持续错误、持续弃答、持续部分答案或弃答转部分答案。
事实级：上一轮机器预审 228 条事实判断（非独立样本），其中 2 条关键上下文事实不可见、31 条待人工审核；独立人工审核 0。按 66 个更新检索上下文计，46 个全部支持句精确可见、2 个机器预审缺必要事实、18 个未决。 不把待审核行计作缺失，也不把 Gold ID 丢失自动等同必要事实缺失。
q1 C 是事实退化但无新增答案损害的负例；q2 有改善；q4 C/D Gold 与答案保持；其余 31 个更新条件无新增 Graph Gold ID 缺失；q11/q12 的 Graph 与 Dense Clean 原均不完整。所有行保留在 CSV。

## 25 项问答

1. 是，1926 年 The Outlaw Express→Leo D. Maloney→Santa Rosa 均有原始 Gold 句支持，机器核验，人工未审。
2. q4 B Graph Top-5 未发现相同身份与关系方向的等价出生地证据；机器预审 unsupported，人工 pending。
3. 存在 1938 年近名电影候选，但未证实原生实体节点合并或错误身份传播。
4. q1 C Graph Top-5 缺少具体 State Correctional Institution – Chester 机构事实；仅有城市或演员姓名不能替代。
5. C/G 恢复 Gold 后均 5/5 正确。
6. D 删除 Gold 后 5/5 弃答。
7. E/H 等字符长度的非答案控制均 5/5 弃答；F 删除非关键文档后 5/5 正确。
8. C/E、G/H 位置与字符长度匹配但实际 token 各差 10/10；D/F 相差 86 token 且位置不同，残余混杂不能完全排除。
9. 新 API 30 次、33171 token。
10. A/B 原 Prompt 未变；C–H 按同一模板有意修改上下文。请求模型 gpt-4o-mini，返回版本 {'gpt-4o-mini-2024-07-18': 40}。
11. 是，历史 A 正确 5/5、B 弃答 5/5 的原始输出及哈希均复用。
12. 对 q4 的 Reader 上下文证据依赖有强实例级因果支持；原生图结构唯一机制未识别。
13. 单问题、材料语义差异、D/F 长度位置和少量 tokenizer 长度差仍是限制；模型参数知识不能在所有条件下完全排除。
14. 33 条中 Graph 新增 Gold ID 缺失 2、Dense 0。
15. 机器预审的更新上下文必要事实缺失 2 条；人工确认 0；未决 18 个更新检索上下文。
16. 原生 q4 B Graph 稳定新增弃答 1 条条件/1 QID，5/5；其他新增稳定伤害未证实。
17. 首轮 9 个模式配对/4 个独立 QID 改善；未统一做重复确认。
18. 是，33 条全部保留，包含 q1、q2、q4 C/D、q11/q12。
19. 是，严格 Graph 相对 Dense 的新增答案损害仍为 0；q4 Dense Clean 本来弃答。
20. q1 固定更新图 Phrase Reset 单独使 Gold 出 Top-5；q4 双种子组合使 Top-5 边界跨越，不能称 PPR 概率非线性交互。
21. 无低外流概率汇聚证据，不能称 BadGraph Rank Sink。
22. Source Count 与其他变量共变，独立解释 not_identifiable。
23. 可写问题观察：双种子影响原始 Gold 可见性；q4 上下文必要事实的补回/移除与 Reader 可回答性呈稳定配对关系；保留负例与改善例。
24. 单题离线 Reader 干预、无独立人工事实认证、无严格 Graph 特异答案损害，均不能当作新算法贡献。
25. 下一步最小研究：独立盲审 q4/q1 必要事实，再在预注册未见 QID 上做同样来源核验和严格共同 Clean 正确的 Graph/Dense 配对验证；不按结果调材料。

## 证据边界

所有 C–H 均为离线 Reader 上下文干预；A/B 才是缓存的原生检索 Reader 条件。独立人工审核包已生成，状态仍为 pending_human_review。 全部原始输出、错误日志、Prompt 和账本留在新运行目录。
