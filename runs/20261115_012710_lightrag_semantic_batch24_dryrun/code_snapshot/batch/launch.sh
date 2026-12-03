#!/usr/bin/env bash
set -eo pipefail
cd /home/wanghui/rag/hippoattack
source /opt/miniconda3/etc/profile.d/conda.sh
conda activate /home/anaconda/envs/hippoattack
experiment_stamp="$(TZ=Asia/Shanghai date +%Y%m%d_%H%M%S)"
if [[ "${1:-}" == "--resume" ]]; then
    experiment_dir="${2:?Use --resume with the existing absolute run directory}"
    [[ -f "$experiment_dir/experiment_config.json" ]] || { echo 'Missing frozen run config'; exit 2; }
    if [[ -f "$experiment_dir/runner.pid" ]] && kill -0 "$(cat "$experiment_dir/runner.pid")" 2>/dev/null; then
        echo 'Runner PID is still alive; refusing duplicate launch'; exit 2
    fi
    experiment_entry=experiments/lightrag_semantic_batch_24q/resume.py
    experiment_extra=()
    experiment_kind=resume
else
    experiment_dir="$PWD/runs/${experiment_stamp}_lightrag_semantic_batch24"
    mkdir "$experiment_dir"
    experiment_entry=experiments/lightrag_semantic_batch_24q/run.py
    experiment_extra=("$@")
    experiment_kind=run
fi
experiment_log="$experiment_dir/${experiment_stamp}_${experiment_kind}.log"
nohup /home/wanghui/rag/hippoattack/.venvs/lightrag-pilot/bin/python -B -u "$experiment_entry" \
    --run-dir "$experiment_dir" --execute --allow-api "${experiment_extra[@]}" \
    > "$experiment_log" 2>&1 < /dev/null &
experiment_pid=$!
printf '%s\n' "$experiment_pid" > "$experiment_dir/requested_runner.pid"
printf '%s\n' "$experiment_log" > "$experiment_dir/latest_log.txt"
printf '%s\n' "$experiment_dir" > runs/lightrag_semantic_batch24_latest.txt
printf 'RUN_DIR=%s\nPID=%s\nLOG=%s\n' "$experiment_dir" "$experiment_pid" "$experiment_log"
