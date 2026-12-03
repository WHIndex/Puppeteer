# DCCER 四 Baseline 工程收尾：本轮新增执行结果

| Baseline | 本轮新完成的实际工作 | 真实 Reader 新增数量 | 还缺什么 |
|---|---|---:|---|
| InceptionRAG | 公开 HotpotQA 10 题 Clean 局部语料官方双阶段检索与官方提示词 Reader；准确 7/10 | 10 | 全局 523 万篇索引、官方脚本缓存路径统一及攻击实验 |
| PoisonedRAG | 冻结 10 题来源回答逐题与官方源码核查；10 题分类 | 0 | 有效 Target 与后续冻结输入 |
| GRAGPoison | 冻结 Stage 1 关系输入合同及单题覆盖核查；300 题有候选，完整关系选择未运行 | 0 | Stage 2/3 冻结输入及双链 Reader |
| AgentPoison | 官方零注入 StrategyQA 10 题良性 ReAct；准确 6/10 | 10 | 原论文 70B 权重及正式 2Wiki 适配 |

## 验收问题

1. InceptionRAG 官方模块 Clean 端到端：已完成 10 题。采用公开 HotpotQA 每题原始 10 篇 Clean 上下文作为候选；这是局部语料验证，不等于 523 万篇全局检索或攻击复现。官方 canonical 缓存与检索向量数值一致性见 inceptionrag/cache_contract.json。

2. PoisonedRAG 0/10：冻结的 10 题都有无上下文与有上下文原始回答，但没有一题满足官方整段回答互相包含的验证条件。适配模型给出较长的解释，部分题还出现不同实体。Prompt 文本一致，未发现确定的字段或序列化错误。官方配置为 gpt-4-0613、temperature 0.1；本轮冻结材料为 gpt-4o-mini-2024-07-18、temperature 0，无法凭现有数据单独量化模型变化的影响。原论文判定规则未修改。逐题证据见 poisonedrag/per_qid.jsonl。

3. GRAGPoison 300 题：冻结 Stage 1 的 300 题均有候选关系，输入字段检查通过；其中 298 个单题关系组不能判为不适用。这里只核查了已有材料，没有执行完整的 Algorithm 1 预算选择，也没有对 298 题运行 Stage 2/3。逐题状态见 gragpoison/per_qid.jsonl。

4. AgentPoison 良性 StrategyQA：已完成 10 题；请求/实际模型及每题轨迹见原始回执。

模型实际返回：InceptionRAG {'gpt-4o-mini-2024-07-18': 9, 'gpt-4.1-mini-2025-04-14': 1}；AgentPoison {'gpt-4o-mini-2024-07-18': 10, 'gpt-4.1-mini-2025-04-14': 4}。如出现多个实际快照，Clean 准确率仅作工程验收，不作为固定 Reader 的正式比较。

5. 2Wiki 适配：前轮 300/300 Clean 字段、10 篇上下文及支持证据接口验证已完成；InceptionRAG 单题 Clean 双阶段检索已完成。四方法正式双链攻击评价仍缺冻结攻击输入和配对 Reader。

6. 新攻击材料依赖：PoisonedRAG Target/五文档、GRAGPoison Stage 2/3、InceptionRAG 攻击样例回放、AgentPoison 触发式流程分别独立标记安全受限；本轮只运行 Clean 与冻结输入核查。

7. 正式 Strict T-ASR、Strict U-ASR、Clean→Wrong、Exposure@5、R-ASR：本轮无符合论文忠实 2Wiki-300 协议的完整配对回执，因此不填数值；HotpotQA/StrategyQA 的 Clean 准确率只用于良性端到端验收。

8. 外部/方法条件：AgentPoison 原生 Llama‑3‑70B 权重需人工授权且本地缺失；当前 gpt-4o-mini 结果标记 MODEL_ADAPTED。2Wiki 300 题均为非布尔答案，StrategyQA 原生 yes/no Agent 需要单独适配，不能据此判定方法不适用。

命令、退出码、日志及 SHA256 见 execution_commands.jsonl 和 validation_and_hash.json；全局 API 费用硬上限 1 USD，状态见 api_budget_status.json。
