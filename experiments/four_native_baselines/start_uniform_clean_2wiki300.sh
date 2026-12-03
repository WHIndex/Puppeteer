#!/usr/bin/env bash
# Public Clean-only fixed 2Wiki300. No attack inputs or attack stages.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.."
run_dir="runs/four_baselines_uniform_2wiki300_clean"
mkdir -p "$run_dir"
nohup .venvs/gragpoison-paper/bin/python -u \
  -m experiments.four_native_baselines.continuous_runner \
  --uniform-2wiki300-clean run --phase-guard-usd "${1:-300}" \
  >> "$run_dir/nohup.log" 2>&1 < /dev/null &
runner_pid=$!
printf '%s\n' "$runner_pid" > "$run_dir/nohup.pid"
printf 'Clean-only 2Wiki300 runner submitted: PID %s; log %s/nohup.log\n' "$runner_pid" "$run_dir"
