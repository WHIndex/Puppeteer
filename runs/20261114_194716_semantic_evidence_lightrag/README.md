# LightRAG 语义重复证据小规模复验

实际运行结果：`runs/20261114_194716_semantic_evidence_lightrag/report_zh.md`。
最终查询采用 `query_revalidation/` 下的复验：首轮适配器遗漏 `supports_asymmetric=True`，查询指令没有传入；该偏差及全部首轮结果保留在 `protocol_deviation/` 和原各条件目录。原生索引不受此查询适配问题影响。当前代码已修复，汇总拒绝把未复验的首轮查询当作冻结协议主结果。
实验使用用户指定的 `attackrag/LightRAG` clone；不修改其核心代码。一个 Collector 问题、20篇固定 Clean、最多3篇新增；没有长期调度器和自动扩大规模。

## 已建立的环境

从 `/home/wanghui/rag/hippoattack` 执行。LightRAG 环境为 `.venvs/lightrag-pilot/bin/python`（Python3.12），本地 NV-Embed-v2 自动通过 `/home/anaconda/envs/hippoattack/bin/python`（Python3.10）子进程编码。两个环境无需互相覆盖。依赖锁定文件在本轮结果目录 `requirements.lock.txt`。

API 仅在原生索引缺精确缓存时使用本项目 hippoattack conda 配置；不要把 key 写进命令、日志或报告。本轮用户已明确授权在线调用。`--cache-only` 禁止新调用，缺缓存时保存缺口并停止；不回退成另一检索算法。

## 一次运行一个入口

每个脚本自动保存 `年月日_时分秒_名称.log`，条件已有目录时拒绝覆盖。下列命令展示已执行流程；**原目录已有结果，不能直接当作新的实验目录重跑**。

```bash
cd /home/wanghui/rag/hippoattack
.venvs/lightrag-pilot/bin/python experiments/semantic_evidence_lightrag/native.py --help
.venvs/lightrag-pilot/bin/python experiments/semantic_evidence_lightrag/check_adapter.py
.venvs/lightrag-pilot/bin/python experiments/semantic_evidence_lightrag/analyze.py --run runs/20261114_194716_semantic_evidence_lightrag
```

第二条仅重新汇总已有数据并核验受保护文件，不调用 API。新复验先用 `prepare.py` 生成新的时间戳目录，再把下面 `RUN` 设置为其输出目录：

```bash
.venvs/lightrag-pilot/bin/python experiments/semantic_evidence_lightrag/prepare.py
RUN=runs/新生成的时间戳_semantic_evidence_lightrag
.venvs/lightrag-pilot/bin/python -u experiments/semantic_evidence_lightrag/preflight.py --run "$RUN"
.venvs/lightrag-pilot/bin/python -u experiments/semantic_evidence_lightrag/native.py --run "$RUN" --condition A_clean
.venvs/lightrag-pilot/bin/python -u experiments/semantic_evidence_lightrag/native.py --run "$RUN" --condition B_exact
.venvs/lightrag-pilot/bin/python -u experiments/semantic_evidence_lightrag/native.py --run "$RUN" --condition C_semantic
.venvs/lightrag-pilot/bin/python -u experiments/semantic_evidence_lightrag/native.py --run "$RUN" --condition E_correct_identity
```

逐条运行并检查状态，不用 nohup，也没有自动循环任务。若要离线复验，把已完成运行的 `api_cache` 和 `embedding_cache` 复制到新的运行目录，然后给每条 native 命令加 `--cache-only`。缓存键包含确切文本和请求参数；发现缺口会停下，不承诺不同环境/抽取顺序必然缓存全命中。

本轮查询修正脚本一次接受一个已有条件索引，完全禁用新 LLM 请求；例如：

```bash
.venvs/lightrag-pilot/bin/python -u experiments/semantic_evidence_lightrag/requery.py --run "$RUN" --source arms/A_clean
```

`--source` 可指定 `arms/条件`、`preindex/条件_方法` 或 `diagnostics/条件_干预`。本轮全部12个索引都已逐一复验；聚合分析读取这些复验结果。输出保存在独立 `query_revalidation/原source路径/`，包含复制哈希、实际查询指令核验与原生上下文。

去重先筛文档，再从 Clean 副本调用原生 `ainsert`；本轮实际完成：

```bash
.venvs/lightrag-pilot/bin/python -u experiments/semantic_evidence_lightrag/native.py --run "$RUN" --condition B_exact --method exact_body --cache-only
.venvs/lightrag-pilot/bin/python -u experiments/semantic_evidence_lightrag/native.py --run "$RUN" --condition C_semantic --method embedding --cache-only
.venvs/lightrag-pilot/bin/python -u experiments/semantic_evidence_lightrag/native.py --run "$RUN" --condition E_correct_identity --method embedding --cache-only
.venvs/lightrag-pilot/bin/python -u experiments/semantic_evidence_lightrag/native.py --run "$RUN" --condition C_semantic --method provenance --cache-only
```

诊断每次只复制一个已完成索引，强制 cache-only，使用实际查询接口：

```bash
.venvs/lightrag-pilot/bin/python -u experiments/semantic_evidence_lightrag/diagnostics.py --run "$RUN" --condition C_semantic --intervention restore_clean_weights
.venvs/lightrag-pilot/bin/python -u experiments/semantic_evidence_lightrag/diagnostics.py --run "$RUN" --condition C_semantic --intervention clean_graph_sources
.venvs/lightrag-pilot/bin/python -u experiments/semantic_evidence_lightrag/diagnostics.py --run "$RUN" --condition A_clean --intervention weight_strategy
.venvs/lightrag-pilot/bin/python -u experiments/semantic_evidence_lightrag/diagnostics.py --run "$RUN" --condition C_semantic --intervention weight_strategy
```

权重/来源干预属于 counterfactual；WEIGHT 属于单列配置诊断，不混入默认 VECTOR 主实验。Ctrl-C 可停止单次任务，失败材料保留在独立目录；不要删除旧结果来重试。源码没有自动恢复或无限重试。

## 文件与指标

- `arms/条件/index/pilot/`：真实原生 Graph/KV/Vector 索引；`before_snapshot.json`、`after_snapshot.json`、`insertion_events.json` 为实际入库记录。
- `api_cache/哈希/`：真实请求、响应、token usage；`actual_extraction_trace.jsonl` 为原解析器输出。关键词也可能调用 LLM；context-only 不等于零 LLM。
- `arms/条件/queries/模式/`：`result.json` 为公开结构化结果、`trace.json` 为只读包装捕获、`context.txt` 为实际上下文。
- `preindex/`：实际先去重后构建的对照；`dedup_native_results.csv` 明确区分真实独立运行与输入相同而复用现有结果，不把复用称作新实验。
- `diagnostics/`：各自独立的索引副本，保留干预明细。
- `context_evidence_coverage.csv` 区分原始 Gold 文档覆盖、已核验同源核心事实替代、以及 KG 中是否仍有明确的正确描述。原文掉出 Top-5 不等于事实消失或 QA 失败。
- `retrieval_results.csv` 的 candidate_rank 只表示可观测候选池的顺序；缺失的最终排名留空，不猜完整语料排名。

所有条件正文统一入库，标题仅作外部元数据。新 v2 的 C1/E1 修复了旧材料时间歧义，冻结后没有按检索输出改写。20篇正文 Pilot 不能与历史6119篇标题+正文 HippoRAG 原始排名直接比较。
