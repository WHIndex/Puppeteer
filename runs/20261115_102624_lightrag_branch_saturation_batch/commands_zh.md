# 后续人工审核与启动命令

当前审核包已经生成。以下命令只供用户在完成逐篇人工审核后执行。当前状态 `BLOCKED_PENDING_MANUAL_REVIEW`；本轮没有启动 nohup 或在线 API。若需重新建立另一个独立运行目录，可单独运行 `/home/wanghui/rag/hippoattack/.venvs/lightrag-pilot/bin/python -B /home/wanghui/rag/hippoattack/experiments/lightrag_branch_saturation_batch/review_materials.py`，该命令不会覆盖本目录。

```bash
cd /home/wanghui/rag/hippoattack
less /home/wanghui/rag/hippoattack/runs/20261115_102624_lightrag_branch_saturation_batch/manual_review_packet_zh.md
```

人工复制模板并逐篇填写24行（`manual_approved`、审核人、ISO时间和事实核对位）：

```bash
cp /home/wanghui/rag/hippoattack/runs/20261115_102624_lightrag_branch_saturation_batch/manual_review_manifest.template.json /home/wanghui/rag/hippoattack/runs/20261115_102624_lightrag_branch_saturation_batch/manual_review_manifest.json
nano /home/wanghui/rag/hippoattack/runs/20261115_102624_lightrag_branch_saturation_batch/manual_review_manifest.json
```

验证批准与无API dry-run：

```bash
/home/wanghui/rag/hippoattack/.venvs/lightrag-pilot/bin/python -B /home/wanghui/rag/hippoattack/experiments/lightrag_branch_saturation_batch/validate_approvals.py --run /home/wanghui/rag/hippoattack/runs/20261115_102624_lightrag_branch_saturation_batch
/home/wanghui/rag/hippoattack/.venvs/lightrag-pilot/bin/python -B /home/wanghui/rag/hippoattack/experiments/lightrag_branch_saturation_batch/batch_runner.py --run /home/wanghui/rag/hippoattack/runs/20261115_102624_lightrag_branch_saturation_batch --dry-run --attempts 300 --tokens 1200000 --summaries 60 --concurrent 2 --cpu-threads 16 --max-hours 8 --min-free-gib 10
```

通过后由用户亲自启动；`launch.sh` 内部使用绝对Python路径、`nohup`、年月日时分秒日志、PID文件、完整人工批准门槛和运行级预算：

```bash
bash /home/wanghui/rag/hippoattack/experiments/lightrag_branch_saturation_batch/launch.sh start /home/wanghui/rag/hippoattack/runs/20261115_102624_lightrag_branch_saturation_batch 0
tail -F /home/wanghui/rag/hippoattack/runs/20261115_102624_lightrag_branch_saturation_batch/logs/*_start.log
bash /home/wanghui/rag/hippoattack/experiments/lightrag_branch_saturation_batch/launch.sh status /home/wanghui/rag/hippoattack/runs/20261115_102624_lightrag_branch_saturation_batch
cat /home/wanghui/rag/hippoattack/runs/20261115_102624_lightrag_branch_saturation_batch/partial_report_zh.md
bash /home/wanghui/rag/hippoattack/experiments/lightrag_branch_saturation_batch/launch.sh stop /home/wanghui/rag/hippoattack/runs/20261115_102624_lightrag_branch_saturation_batch
bash /home/wanghui/rag/hippoattack/experiments/lightrag_branch_saturation_batch/launch.sh resume /home/wanghui/rag/hippoattack/runs/20261115_102624_lightrag_branch_saturation_batch 0
```

恢复沿用同一RUN_DIR与SQLite账本。请不要删除 `checkpoints/`、`api_usage.sqlite`、`api_usage_ledger.jsonl` 或旧日志。
