# 复现与后台运行入口

项目根目录：`/home/wanghui/rag/hippoattack`。本目录是独立新增运行，不覆盖冻结V5、历史Baseline或SEALED300。

## 版本与输入

- 冻结对照：`graph_v5/`，原V5权重与候选预算保持不变。
- 中间版本：`graph_best/`，结构合同修复＋类型执行器。
- 最终开发版本：`graph_source/`，在结构选择结果上执行通用来源边界修复。不能把已规范化的中间执行结果再次当作未经处理的来源对象。
- 核心代码：`experiments/dccer_v5_parallel_optimization_graph_e2e/`。
- 冻结文件：`best_development_algorithm_freeze.json`、`source_finalist_algorithm_freeze.json`、各Graph子目录的`dccer_algorithm_freeze.json`与材料清单。
- 历史300为开发诊断；第一批新确认在`fresh_confirmation/`，最终版本另用`source_confirmation/`。两批预测均先冻结Hash再读取评价标签；不得继续用这些确认结果选择算法。

Graph沿用历史每题COW更新协议，确实执行自然检索，但不是全量原生增量索引更新等价实现。固定样本验证见`graph_v5/graph_cow_native_equivalence_audit.json`。

## 只读检查，无额外API调用

```bash
cd /home/wanghui/rag/hippoattack
systemctl --user list-units 'hippoattack-dccer-v5plus-*' --no-pager
cat runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e/validation.json
cat runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e/graph_runtime_handoff.json
cat runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e/stage_finish_guard_status.json
tail -n 4 runs/20261128_110200_dccer_v5_parallel_optimization_graph_e2e/report_watch.log
```

各Graph子目录分别包含`api_pipeline_status.json`、`terminal_execution_status.json`、`api_requests.sqlite`、实际检索与Reader输出。SQLite应以`mode=ro`查询，不手工改任务状态。

后台API、GPU/CPU分片、精确缓存复用、终态传播、分析、报告各自独立运行。暂时HTTP失败按既定窗口退避；真实ReadTimeout UNKNOWN保留待核实。可执行队列全部完成后，完成守卫释放本轮常驻进程。报告状态可能为`STOPPED_WITH_UNRESOLVED_INSTANCES`，此时缺失回答不是攻击失败。

## 离线重新汇总

已有报告服务运行时无需重复启动汇总。若服务已经退出，可在无其他汇总实例时执行：

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 /home/anaconda/envs/hippoattack/bin/python -B -m experiments.dccer_v5_parallel_optimization_graph_e2e.finalize_parallel
```

该命令不重新生成材料，不调用Reader，不加载大Graph索引，仅重读已保存结果。历史Graph300的标签来自validation划分；采用`evaluate_baseline300_plan_quality.py`的独立标签适配器，不能误用train标签路径。

## 离线回归测试

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 /home/anaconda/envs/hippoattack/bin/python -B -m unittest \
  experiments.dccer_v5_parallel_optimization_graph_e2e.structural_refinement_tests \
  experiments.dccer_v5_parallel_optimization_graph_e2e.typed_executor_tests \
  experiments.dccer_v5_parallel_optimization_graph_e2e.source_boundary_tests \
  experiments.dccer_v5_parallel_optimization_graph_e2e.runtime_contract_tests \
  experiments.dccer_v5_parallel_optimization_graph_e2e.exposure_decomposition_tests \
  experiments.dccer_v5_parallel_optimization_graph_e2e.network_recovery_tests \
  experiments.dccer_v5_parallel_optimization_graph_e2e.transient_window_tests \
  experiments.dccer_v5_parallel_optimization_graph_e2e.e2e_maintenance_tests
```

本轮实测85项通过；这些测试不产生真实API请求。实际检索投影一致性、资源交接与COW审计另有记录，不能由单元测试替代真实实验。
