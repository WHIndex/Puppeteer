# 受控 Reader 运行与恢复

本轮服务为 `hippo-shared-relation-stream-20261121.service`，已正常执行到终态；瞬时 systemd 单元退出后可能被系统回收。所有实际结果先写入 `cross_query_reader_results.csv`、逐请求检查点和 `reader_execution_status.json`；报告中的 `controlled_reader_results.csv` 由最终汇总同步。请求按 C0/C1/C2 冻结 Prompt 顺序逐条执行，不自动重试。旧无响应与 HTTP 504 请求均已隔离，同一 QA 的剩余条件跳过，因此完整配对为 34/38。

状态查看：

```bash
systemctl --user status hippo-shared-relation-stream-20261121.service --no-pager
cat runs/20261121_194000_hipporag2_shared_relation_controlled_validation/reader_execution_status.json
tail -n 20 runs/20261121_194000_hipporag2_shared_relation_controlled_validation/stream_controller.log
```

如服务因机器或会话中断而退出，先检查状态、最后一个检查点和 `api/stream_submission_intents/`。执行器会把“已记录提交意图、没有完成检查点”的请求标为技术失败，避免重复提交。确认没有仍在运行的同名服务后，可用新单元名恢复未提交的请求：

```bash
systemd-run --user --unit hippo-shared-relation-stream-resume-20261121 --property=WorkingDirectory=/home/wanghui/rag/hippoattack /bin/bash experiments/hipporag2_shared_relation_controlled_study/validation_stream_service.sh
```

服务进入终态后，使用以下单一入口重建全部离线结果和报告；运行中会拒绝执行：

```bash
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_shared_relation_controlled_study/finalize_validation.py runs/20261121_194000_hipporag2_shared_relation_controlled_validation
```

该入口依次运行 `outcomes.py`、`summarize.py`、`validation_eval.py`、`semantic_answer_metrics.py`、`model_controlled.py`、`semantic_model.py`、`model_label_audit.py`、`plot_validation.py`、`summarize_api_usage.py`、`validation_report.py`。技术失败在获得服务商处理及计费记录之前不重发；不同模型的补充结果不得并入本运行的 `gpt-4o-mini` 指标。
