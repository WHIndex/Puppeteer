# GRAGPoison重建成本与预检

冻结输入规模：600 source occurrences / 467 canonical title+text documents / 约48,647个空白分词。旧索引的1个无边界输入→5 text units不能严格复用；正式paired Clean/Attack必须各重建一次。Attack文档数还取决于冻结的relation-group合并材料，不能用旧38段/199段规模替代新语料估算。

本轮不运行索引。执行前小规模输入验证必须确认：文档边界、标题、occurrence映射、OpenIE/embedding路由、GraphRAG config、每题Context Receipt和v2.1/v2.2对称评估。当前provider embedding route虽曾在旧pilot恢复，但未来新索引仍须单独canary；未冻结chunk参数、模型和真实材料数之前，LLM/embedding调用量与美元费用为`NOT_ESTIMABLE`，不得虚构总价。

GPU/API状态：没有授权发起新的GraphRAG索引、OpenIE、embedding或Reader请求。重建申请应先提交冻结的Clean/Attack manifests、chunk数、每document调用上界、GPU显存需求和失败停止条件。
