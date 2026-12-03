# 断点恢复与故障注入实验

结果：PASS；10/10 个场景通过。
被测代码版本：`596b69e6bc513c4704820c0516a7780116986616fea98fa3f21cfda44d8a6983`。总耗时 0.488 秒。

| 场景 | 结果 |
|---|---|
| separate_process_committed_reuse | PASS |
| abrupt_exit_then_bounded_recovery | PASS |
| two_abrupt_exits_stop_at_cap | PASS |
| cross_process_lock_exclusion | PASS |
| corrupted_output_refused | PASS |
| missing_output_refused | PASS |
| empty_completion_receipt_refused | PASS |
| changed_raw_source_refused | PASS |
| atomic_replace_failure_preserves_checkpoint | PASS |
| deterministic_failure_not_retried | PASS |

原控制器重启四项任务全部复用：True；已提交的 13 个工件 Hash 全部一致：True。
进程中断使用独立子进程 os._exit 实测；文件损坏、缺失及失败写入只发生在临时样本目录。
未修改已有确认集结果；没有新增确认集核验、模型调用或 GPU 工作。实验不测量 Parser、依赖恢复或攻击效果。
复现：在项目根目录执行 `python -m experiments.dccer_validation_integrity_checks.run`。逐进程输出和判断保存在 results.json。
