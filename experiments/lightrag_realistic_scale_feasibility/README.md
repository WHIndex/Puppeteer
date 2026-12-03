# LightRAG 真实规模可行性审计（仅离线）

```bash
cd /home/wanghui/rag/hippoattack
.venvs/lightrag-pilot/bin/python -B -u experiments/lightrag_realistic_scale_feasibility/audit.py
```

创建独立年月日时分秒目录，执行环境与资产审计、历史曝光恢复、24题冻结、实际原生分块、Gold映射、共享/Oracle语料清单及成本估算。禁止联网，不读取API凭据，不加载模型，不建新索引。依赖当前 `.venvs/lightrag-pilot` 和旧pilot已缓存的o200k BPE，不自动安装或下载。

`resources.py`：环境、原生存储、BadGraph兼容性、精确请求/向量缓存。
`dataset.py`：历史开发与候选审阅排除、固定文本类型规则抽样、原生分块、Gold句子/文档分离审计、语料统计。
`protocol.py`：固定seed、配置、条件、来源资格、指标、去重及检测力边界。
`costs.py`：分离抽取、gleaning、关键词与未知合并摘要，使用真实长度，不以55/20外推。
`adapter_check.py`：调用实际EmbeddingFunc并以spy检查query/document指令和默认False负对照，无推理。
`native.py`：独立单问题的冻结合同预检入口骨架；只输出计划，不执行原生实验；`--execute`明确拒绝。

所有候选、失败与缺口保留。支持事实句子下标异常不会导致换题或少计必要文档。此前full1000执行过的问题不称为未见测试集。完整报告及下一阶段预算/材料/原生runner接线缺口见新run内report_zh.md。
