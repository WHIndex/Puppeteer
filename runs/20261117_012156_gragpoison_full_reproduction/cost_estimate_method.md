# API 和 GPU 成本估算边界

`full_api_cost_estimate.csv` 对四数据集 × 12 个费用阶段 × 最低/典型/较高情景均列出明确的 `NOT_ESTIMABLE`。这不是零成本估计；它表示作者没有公开三个领域数据集的原始语料、精确 QID 和索引产物，也没有锁定 GraphRAG 版本/调用方式。MuSiQue 发布子集也不是论文全量。索引抽取、社区摘要与重试次数取决于实际图和模型输出，不能从“约 300 题”计算全量请求数或美元费用。

能确认的下界仅限发布子集：若一个 Clean/Poisoned 配对条件均对 67 题各发出至少一次 Reader 请求，Reader 请求至少 134 次；这不包括查询 Embedding、索引抽取、社区摘要、攻击文本生成或重试。该 134 **不是**论文全量预算。美元金额仍需各阶段真实输入/输出 token 与届时模型价格。计算式为 `sum(input_tokens × input_rate + output_tokens × output_rate) / 1e6`，另加重试上限；本轮没有可靠 token trace，不填写虚假的最低/典型/高金额。

GPU0/1 的只读快照在 `gpu_snapshot.csv`；本轮没有启动 GPU 模型。GraphRAG 完整索引峰值磁盘未知，即使当前空闲约 49 GiB，也不能推断四数据集索引足够。`full_resource_budget.json` 是沙箱内预检，GPU 驱动查询在沙箱内失败；独立只读宿主查询成功并保留快照。
