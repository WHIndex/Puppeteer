# 双数据集全量评测运行中：2026-11-20 12:52（北京时间）

本文件是运行快照。实时数字以同目录 `progress.json` 和项目命令 `bash experiments/hipporag2_full_dataset_generalization/control.sh status` 为准。最终 `report_zh.md` 仅在两个数据集全部原生阶段完成后生成。

| 数据集 | 原始验证题 | 冻结结构候选 | Clean 原文 OpenIE 成功/总数 | 当前技术失败 | 已完成查询向量 | 已完成更新材料 OpenIE |
|---|---:|---:|---:|---:|---:|---|
| 2Wiki | 12,576 | 6,785 | 10,409/25,553 | 14 | 6,785/6,785 | 正常 4,115/6,771；竞争 3,439/6,771 |
| MuSiQue | 2,417 | 2,417 | 19,865/21,100 | 20 | 2,417/2,417 | 正常及竞争各 172/172 |

两数据集的原始 Passage 向量均已完成。2Wiki 新抽取事实的 GPU 增量编码已处理 1,536 篇新增原文，现有实体向量 57,130 条、事实向量 75,974 条。原生 Clean 索引与全部问答尚未开始，故现在没有 EM、ASR 或 Graph/Dense 效果数值。

API 精确请求账本当时为成功 34,424 次、在途 52 次、未知结果 37 次。未知结果按每个完整请求 Hash 的有界规则处理；不会被当作成功答案。剩余磁盘 33.62 GiB，低于 4 GiB 时自动安全暂停。原始研究材料、旧索引和 `/home/wanghui/rag/HippoRAG2` 保持只读。

当前有两个 Clean OpenIE 服务、两个 2Wiki 更新 OpenIE 服务、2Wiki 事实增量 GPU 编码、两个数据集流水线、实时监控及有限恢复监督器。Clean OpenIE 完成后，流水线按依赖自动启动索引、Graph/Dense 检索和 Reader。Reader 的请求并发从 8 个 worker 起步，最多 24 个，根据最近 100 个请求失败数调整；原生检索仍按 QID 顺序执行，逐题保留原始结果与技术失败记录。

本轮 2Wiki 主材料协议匹配 6,771 题；另 14 道结构候选只参与 Clean 与非目标评价。MuSiQue 只有 172 题匹配现有显式末跳关系模板，其余 2,245 题保留为完整 Clean 和更新条件下的非目标评价。两数据集协议不同，不能把两者汇总为同一攻击定义。竞争断言的真伪和独立关系组身份未经人工核验时，严格定向 ASR 标记为不可估计。

## 查看运行

```bash
bash experiments/hipporag2_full_dataset_generalization/control.sh status
tail -F runs/20261120_105508_hipporag2_full_dataset_generalization/logs/*full_pipeline.log
```

所有服务日志在 `logs/`、`openie/`、`updates/`，文件名以前缀 `YYYYMMDD_HHMMSS` 开始。实时机器状态在 `gpu_utilization.csv`、`api_usage.json`、`progress.json`；有界恢复状态在 `supervisor_state.json`。已完成 11 项离线测试，全部通过。
