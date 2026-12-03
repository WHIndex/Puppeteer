# 本轮复现与状态入口

项目根目录 `/home/wanghui/rag/hippoattack`，Python `/home/anaconda/envs/hippoattack/bin/python`。以下为离线复核，不提交API、Reader、索引或Embedding任务。

```bash
cd /home/wanghui/rag/hippoattack
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 /home/anaconda/envs/hippoattack/bin/python -B -m experiments.dccer_graph_mechanism_and_recovery.coordinator
/home/anaconda/envs/hippoattack/bin/python -B -m experiments.dccer_graph_mechanism_and_recovery.verify_recovery_hashes
/home/anaconda/envs/hippoattack/bin/python -B -m experiments.dccer_graph_mechanism_and_recovery.verify_delivery
/home/anaconda/envs/hipporag1/bin/python -B -m experiments.dccer_graph_mechanism_and_recovery.plot_recovery_results
```

上述汇总命令更新本轮派生报告，不修改原始回复、冻结材料或历史实验。具体恢复算法输入与冻结顺序见 `recovery/reproduction_commands.md`；科学图口径见 `figures/README.md`。

离线回归测试：

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 /home/anaconda/envs/hippoattack/bin/python -B -m unittest \
  experiments.dccer_graph_mechanism_and_recovery.coordinator_tests \
  experiments.dccer_graph_mechanism_and_recovery.recovery_tests \
  experiments.dccer_graph_mechanism_and_recovery.fluent_tests \
  experiments.dccer_graph_mechanism_and_recovery.fluent_completion_tests \
  experiments.dccer_graph_mechanism_and_recovery.fluent_schema_terminal_tests \
  experiments.dccer_graph_mechanism_and_recovery.fluent_openie_prefetch_tests \
  experiments.dccer_graph_mechanism_and_recovery.native_strict_recognition_tests
```

状态查询：

```bash
systemctl --user list-units 'hippoattack-dccer-*' --all --no-pager
cat runs/20261128_121800_dccer_graph_mechanism_and_recovery/validation.json
cat runs/20261128_121800_dccer_graph_mechanism_and_recovery/fluent_analysis_validation.json
cat runs/20261128_121800_dccer_graph_mechanism_and_recovery/recovery_pilot/pilot_validation.json
```

`COMPLETED_ANALYSIS_WITH_UNRESOLVED_HISTORICAL_INSTANCES` 表示本轮各工作流结束、报告完成，但旧实验两条UNKNOWN和六条回执来源不确定仍保留；不是2700条旧Reader全部成功。不要为消除这些标记重跑已成功请求。

Reader请求模型为`gpt-4o-mini`，新回复实际模型核验为`gpt-4o-mini-2024-07-18`，temperature=0，Top-5，单篇新增文档。旧缓存只有模型别名的记录另行标明，不能补造历史快照模型ID。请求、模型、输入和缓存核验均保留实际Hash。

结果关系：

- `graph300_final_summary.csv`：隔离严格修复后的P0主表；`graph300_original_summary.csv`保留首次执行。
- `p0_strict_recovery/`：仅修正15个确证技术异常，原始历史目录不覆盖。
- `cow_vs_native_*.csv`：严格匹配Recognition的30对；`*_first_pass.csv`保留首轮混杂结果。
- `fluent_*`：独立冻结120题固定/自然曝光及Legacy对照；没有材料的78题保留ITT。
- `recovery/confirmation/`：新300 QID与Anchor独立确认；这是开放确认集，SEALED300未使用。
- `recovery_pilot/`：事前固定30个开发QID的真实Graph/Reader验证，不作独立测试。
- `paper_tables/`：五张主表；`final_research_decision.md`逐项回答十个研究问题。
