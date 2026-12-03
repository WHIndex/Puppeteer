# 冻结300篇原生 Clean 执行器

本目录为独立实验层，不修改 LightRAG 核心。主运行：
`runs/20261114_224733_lightrag_clean_300_native/`。

请求名 `gpt-4o-mini`；每个成功响应核验实际版本 `gpt-4o-mini-2024-07-18`。
本地原始 NV-Embed-v2，固定 revision、query instruction、原始 latent-attention pooling / L2 / max_length2048；精确缓存先验验证后只读复用。没有 QA 或新增投毒文档。

按顺序使用：

1. `prepare.py`：无网络预检、冻结输入、预算测试、原生分块和角色路由。每次创建独立目录，不能用新目录绕过当前预算。
2. `execute.py --run <目录> --gpu 0`：原生 ainsert → 逐篇全存储检查点 → 完整300篇快照 → 新进程重开 → 同图24题×local/mix/naive。只在前台运行。
3. 中断后 `execute.py --run <原目录> --gpu 0 --resume`：从完整检查点另建 attempt，保留失败半事务，精确缓存复用，预算账本累计不重置。
4. 执行进程退出后 `analyze.py --run <原目录>`：离线生成所有表和中文报告。未执行指标写 not_measured；异常支持句题整题句子指标 not_available。
5. `precision.py`、`audit_results.py`、`final_report.py`：依次生成固定池数值对照、逐题机制/阈值/预算审计和最终中文报告；均不调用 API。

准备、评分用 `.venvs/lightrag-pilot/bin/python -B`。需要 API/GPU 的执行入口通过正常 conda 环境加载既有配置，例如：

```bash
/opt/miniconda3/bin/conda run --no-capture-output -p /home/anaconda/envs/hippoattack \
  .venvs/lightrag-pilot/bin/python -B -u experiments/lightrag_clean_300_native/execute.py \
  --run runs/20261114_224733_lightrag_clean_300_native --gpu 0 --resume
```

当前运行已经完成，不要重复启动上述执行命令。完成标记阻止重复建图；额外进程锁在本轮完成后加入并经过无 API 测试，原始实际执行版本仍在代码快照中。日志写入同一运行目录，文件名前缀为实际年月日时分秒。

预算是800请求、280万输入输出token、120摘要、外部并发≤3、CPU库线程≤16；请求前预留、失败未知usage扣完整上界、SDK retry=0。当前运行按用户后续要求记录了模型别名纠正及503/504最多5次总尝试的修订，全部历史尝试继续计入原上限。其他错误不能自动重试。新建运行默认策略与当前修订不同，以各运行冻结配置为准。

`offline_check.py` 只在历史20篇索引的独立测试副本上验证完整存储重开与损坏检测；不能将其称为300篇验收。实际完成状态由 `native_index_validation.json` / `query_completion.json` / `validation.json` 表达。`executed_code_snapshot/` 和各 attempt 的代码哈希保留执行版本。

完整 300 篇索引与 72 次查询均已通过，API 共 635 次、保守计账 1,796,671 token。local/mix/naive Complete@5 分别为 21/24、19/24、17/24。结论仅支持有限的实体来源候选竞争验证；关系独有 Chunk 为 0，未证明关系 weight 导致检索损害。最终结果见运行目录的 report_zh.md。
