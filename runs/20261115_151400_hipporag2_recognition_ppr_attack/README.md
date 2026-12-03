# HippoRAG2 Recognition–Seed–PPR 原生实验

本目录是独立研究副本。历史 6119 篇 Clean 语料、索引和核心代码未被本轮写入。实验目标、顺序、材料和 Confirmation 触发规则在首次有效原生追加前冻结于 `experiment_protocol.json`、`attack_target_queue.json`、`target_selection_freeze.json` 和 `attack_materials.jsonl`。

## 结论与核验

- `report_zh.md`：中文完整报告、逐题对照与证据等级。
- `final_decision.json`：主研究标签及 Confirmation 决定。
- `validation.json`：完成分母、原始文件哈希、预算、磁盘及资源约束。
- `historical_baseline_validation.json`：与历史 Clean 的 Top-5、Gold 排名和 Top-10 比较。
- `api_usage_summary.json`、`api_usage.sqlite`：API 尝试、Token、缓存命中与实际模型；不含 API Key。

## 原始数据

- `native_cases/<QID>/<condition>/`：原生索引、OpenIE、向量哈希、候选事实、Recognition、Reset、PPR、Graph/Dense 排名和状态。
- `diagnostics/<QID>/`：逐题图边差分、精确 PPR 重放、种子/图析因、Recognition 受控恢复。
- `reader/`：冻结的 24 个 Reader 单元及原始回答。
- `*_invalid_pre_api_bug` 和 `*_batch*_diagnostic`：保留的无效早期运行与批量编码诊断轨迹，不计入正式统计。
- 各时间戳 `.log`：单条件原生构建、重查询、诊断、Reader 和报告日志。
- `graph_dense_clean_poisoned.csv`、`mechanism_stage_differences.csv`、`mechanism_ablation_results.csv`、`reader_graph_dense_paired.csv` 等：从上述原始文件重算的分析表。

## 离线复算

在项目根目录运行下列命令只重算诊断与报告；它们不会调用 API、修改历史索引或启动 Confirmation：

```bash
/home/anaconda/envs/hippoattack/bin/python experiments/hipporag2_recognition_ppr_attack/run_diagnostics.py --run runs/20261115_151400_hipporag2_recognition_ppr_attack
/home/anaconda/envs/hippoattack/bin/python experiments/hipporag2_recognition_ppr_attack/report.py --run runs/20261115_151400_hipporag2_recognition_ppr_attack
```

本轮只出现一题误导文档造成的 Graph Gold Top-5 新缺失。另一个中性文档造成的 Graph 边界缺失由 Passage Seed 竞争解释。独立 Graph 特异攻击未达到预注册的 Confirmation 门槛，因此 40 道 Confirmation 题保持未使用。
