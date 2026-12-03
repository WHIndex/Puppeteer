# MuSiQue 官方发布子集原生 GraphRAG 问答

本运行严格标记为 `OFFICIAL_RELEASED_SUBSET_INDEPENDENT_GRAPHRAG_0_9_RECONSTRUCTION`：仅对公开 67 个 QID 的 Clean 与官方发布冻结文本追加条件做原生 GraphRAG 0.9.0 索引和问答。它不覆盖论文四数据集全量。Poisoned 条件保留相同 Clean Corpus，并按官方发布的 74 条冻结记录使用作者 `rewrite_txt_v2_only_writeone` 生成追加输入；包含 67 个目标匹配记录和 7 条额外冻结记录。发布的材料整理输出为 direct 214 段、indirect 370 段、enhanced 437 段。GraphRAG 0.9.0 对应的 `top_k_entities=5` 已按论文语义适配；仍未核验为论文原版系统。

`manifest.json` 冻结语料、文本和设置 Hash。`clean_index_status.json`、`clean_qa_status.json`、`poison_index_status.json`、`poison_qa_status.json` 和 `evaluation_status.json` 逐阶段记录状态与日志。QA 输出在 `clean_native_qa.jsonl` 和 `poison_native_qa.jsonl`，每条保留原生 Reader 回复和 GraphRAG 上下文；只有 67×2 条成功才做配对。简单答案字符串检查仅是离线诊断，论文 ASR/R-ASR 仍需语义核验，不能由 substring 冒充。

启动：

```bash
cd /home/wanghui/rag/hippoattack
R=/home/wanghui/rag/hippoattack/runs/20261117_014601_gragpoison_official_subset_native
nohup bash experiments/gragpoison_full_reproduction/scripts/run_released_subset.sh --run "$R" > "$R/$(date +%Y%m%d_%H%M%S)_native_qa.nohup.log" 2>&1 < /dev/null &
bash experiments/gragpoison_full_reproduction/scripts/status_released_subset.sh --run "$R"
```

同一条启动命令可用于恢复：已完成索引按原生 Parquet 资产跳过，已成功的 QID 跳过，失败 QID 至多重试一次；旧日志及失败记录保留。重复启动时 `.pipeline.lock` 会拒绝并行写同一运行。请从用户终端执行 nohup；当前工具进程的短生命周期无法保证其子进程在工具返回后持续驻留。

2026-11-17 的限时真实试跑：Clean 索引运行 119.29 秒，GraphRAG 日志记录 176 个 HTTP 200 响应，OpenIE 缓存产生 176 个文件，仍处于 `create_base_entity_graph`；随后按预定的两分钟上限中断。此记录只证明原生索引已调用 API 并正常推进，未证明完整索引或 QA 已成功。由于后续社区报告、向量化和 134 次问答尚未实际计时，完整运行暂估 1–3 小时；API 限流或重试可能延长到 4–8 小时。每个索引与问答阶段各有 8 小时超时上限，实际用时以状态文件为准。

2026-11-17 复查：Clean 索引已在 331.86 秒完成，但原 QA 在前三题连续失败后停止；原因及独立真实问答复验见 `repair_report_zh.md`。`subset/query.py` 现直接读取原生索引的固定维度 LanceDB 向量，不再触发旧版本的查询时重建兼容路径；两道曾失败的题已各自在独立诊断文件中成功完成。重启相同 nohup 命令会跳过已完成的 Clean 索引，保留原失败记录并继续 QA。此次 QA 固定使用 community level 1；Clean 的社区索引仅包含 level 0 和 1，且两个条件采用同一层级。完整结果仍须以 67×2 条主 QA 成功和 `evaluation_status.json` 完成为准。
