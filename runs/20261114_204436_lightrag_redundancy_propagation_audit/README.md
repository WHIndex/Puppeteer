# LightRAG 关系支持传导离线审计

输入固定为 `/home/wanghui/rag/hippoattack/runs/20261114_194716_semantic_evidence_lightrag`，有效查询只读取其中的 `query_revalidation/`。完整结论见同目录 `report_zh.md`。

## 复现命令

```bash
cd /home/wanghui/rag/hippoattack
.venvs/lightrag-pilot/bin/python -B experiments/lightrag_redundancy_propagation_audit/audit.py
```

程序前台运行，每次生成新的 `runs/年月日_时分秒_lightrag_redundancy_propagation_audit/`；日志同样使用年月日时分秒前缀。不需要API凭据、GPU、环境安装或nohup。

也可通过 `--output runs/一个尚不存在的新目录` 指定输出。目录已存在时拒绝运行，失败状态和日志会保留。不要把旧原生实验目录作为输出。

程序解析GraphML、KV、VDB、查询NPY和历史trace；不导入LightRAG模块，不初始化模型或存储，不调用原生查询。仅从当前源码AST提取三个纯函数以保持余弦/配额算法一致。Python审计钩子拒绝网络连接、凭据文件访问和新输出目录之外的写操作。`-B`防止写入共享模块的pycache。

## 输出含义

- `retrieval_stage_trace.json`：每个条件/模式从关键词到最终ID序列，保留原证据文件路径。
- `candidate_provenance.csv`：每个Chunk关联实体、关系、weight、source IDs、occurrence、首次归属及真正合并来源。
- `relation_to_chunk_trace.csv`：每条关系到Chunk的路径，尤其标记实体路已选导致的排除。
- `chunk_selection_trace.csv`、`vector_scores.csv`：原始query/body余弦、KG压缩向量公式复算、naive矩阵复算、各阶段序位及淘汰原因。标量未在旧日志记录，因此标记离线复算，不能冒充历史逐分日志。
- `relation_weight_analysis.csv`、`causal_stage_changes.csv`：关系权重、关系位置、候选集合、向量分数、Gold覆盖分开统计。
- `source_candidate_diff.csv`、`source_intervention_analysis.md`：来源池及最终列表差分、干预范围。
- `vector_weight_comparison.csv`、`weight_group_allocation.csv`：固定策略下的逐候选差异和组配额；不搜索新参数。
- `mode_comparison.csv`：KG、直接向量、合并候选和最终顺序分别比较。
- `budget_audit.csv`、`topk_bound_checks.csv`、`topk_sensitivity_audit.md`：真实截断边界与纯插入上界前提核验。
- `source_trace.md`、`source_function_catalog.json`：当前clone实际函数、行号、输入、返回和排序规则。
- `intervention_integrity.json`：既有反事实实际改变了哪些字段，哪些存储保持不变。
- `input_manifest.json`、`validation.json`：实际读取文件SHA256、旧资产未变化、图快照一致及24份轨迹精确重放核验。

本轮重放24份**已有**轨迹，不是新运行24次原生查询。LLM/Embedding调用、索引重建、语料修改和参数调整均为0。首轮缺查询指令的结果排除在主分析之外。

报告模板针对此固定commit、输入与协议；算法每次会重新验证历史有序结果及文件完整性。它不是用于任意新语料的通用自动研究结论生成器。
