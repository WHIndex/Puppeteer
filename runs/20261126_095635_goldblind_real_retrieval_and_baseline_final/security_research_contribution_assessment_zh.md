# 安全研究贡献评估

## 已经成立的贡献

1. 新候选模块是可复现的Gold-blind算法：运行接口只接收Question与Clean trace，预测先Hash冻结，之后Evaluator才读取Holdout标签。
2. 本轮把离线dataset-context扩展到了真实HippoRAG2 Graph/Dense Top-5/10，明确拆分了`Evidence Not Retrieved`、关系抽取失败、候选生成失败与排序失败。
3. 新版公开Baseline已经完成同一冻结300题、同一`gpt-4o-mini` Reader、同一Graph/Dense协议的G9对照；共同直接资格为295题。

## 尚不能声称的贡献

- Holdout100使用的是2Wiki派生闭集Clean语料，不是开放世界知识库。
- 自动目标合同不是人工语义审核；盲审包已生成但状态仍为`PENDING`。
- 本轮没有运行新的攻击Reader，因此不能从候选覆盖直接推导ASR提升。
- GRAGPoison为多间接终点/共享材料威胁模型，其目标命中代理不能与Native/PoisonedRAG单一同目标ASR混为一个数字。

## 当前论文判断

算法的独立性主要来自“查询关系假设 + 有向证据路径绑定 + 来源约束”，而非文本改写。真实检索结果中，新算法Graph5 Top-1为9/100（旧3/100），Dense5为8/100（旧4/100）。这说明新增模块是否有端到端价值取决于真实Top-k是否带回可绑定关系；下一决定性证据必须是已预注册paired pilot，而不是继续在dataset-context上提高覆盖。
