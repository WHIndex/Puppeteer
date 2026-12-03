#!/usr/bin/env bash
set -euo pipefail
ROOT=/home/wanghui/rag/hippoattack
RUN=${1:?usage: start_scheduler_nohup.sh RUN_DIR}
cd "$ROOT"
RUN=$(realpath "$RUN")
[[ "$RUN" == "$ROOT"/runs/*_2wiki300_continuous_execution ]] || { echo invalid-run >&2; exit 2; }
set -a
source "$ROOT/.secrets/hippoattack.env"
set +a
mkdir -p "$RUN/logs"
STAMP=$(basename "$RUN" | cut -d_ -f1)
if systemctl --user show-environment >/dev/null 2>&1; then
  launch_unit() {
    local UNIT=$1 LOG=$2 COMMAND=$3
    if [[ $(systemctl --user is-active "$UNIT" 2>/dev/null || true) == active ]]; then
      echo "$UNIT already active"
      return
    fi
    systemctl --user reset-failed "$UNIT" >/dev/null 2>&1 || true
    systemd-run --user --unit="$UNIT" --description="HippoAttack 2Wiki-300 continuous worker" \
      --working-directory="$ROOT" --property=Restart=on-failure --property=RestartSec=20s \
      --property="StandardOutput=append:$LOG" --property="StandardError=append:$LOG" \
      /bin/bash -lc "set -a; source '$ROOT/.secrets/hippoattack.env'; set +a; export HIPPO_API_TRANSPORT=direct; exec $COMMAND"
  }
  SCHED_UNIT="hippoattack-2wiki300-scheduler-${STAMP}.service"
  API_UNIT="hippoattack-2wiki300-api-${STAMP}.service"
  O0_UNIT="hippoattack-2wiki300-openie0-${STAMP}.service"
  O1_UNIT="hippoattack-2wiki300-openie1-${STAMP}.service"
  launch_unit "$SCHED_UNIT" "$RUN/logs/gpu_scheduler.log" "/home/anaconda/envs/hippoattack/bin/python -B -m experiments.attack_comparison_2wiki300.gpu_scheduler --run '$RUN'"
  launch_unit "$API_UNIT" "$RUN/logs/api_material_worker.log" "/home/anaconda/envs/hippoattack/bin/python -B -m experiments.attack_comparison_2wiki300.api_worker --run '$RUN'"
  # API recovery showed the proxy-era three-way concurrency was unstable.
  # One num-shards=1 worker processes the complete OpenIE set sequentially.
  launch_unit "$O0_UNIT" "$RUN/logs/openie_worker_0.log" "/home/anaconda/envs/hippoattack/bin/python -B -m experiments.attack_comparison_2wiki300.openie_worker --run '$RUN' --shard-index 0 --num-shards 1"
  printf '%s\n' "$SCHED_UNIT" "$API_UNIT" "$O0_UNIT" >"$RUN/systemd_units.txt"
  systemctl --user show -p MainPID --value "$SCHED_UNIT" >"$RUN/scheduler.launch.pid"
  systemctl --user show -p MainPID --value "$API_UNIT" >"$RUN/api_material_worker.pid"
  systemctl --user show -p MainPID --value "$O0_UNIT" >"$RUN/openie_worker_0.pid"
  : >"$RUN/openie_worker_1.pid"
  systemctl --user --no-pager --plain is-active "$SCHED_UNIT" "$API_UNIT" "$O0_UNIT"
  exit 0
fi

if [[ -s "$RUN/scheduler.pid" ]] && kill -0 "$(cat "$RUN/scheduler.pid")" 2>/dev/null; then echo "already running pid=$(cat "$RUN/scheduler.pid")"; exit 0; fi
nohup /home/anaconda/envs/hippoattack/bin/python -B -m experiments.attack_comparison_2wiki300.gpu_scheduler --run "$RUN" >>"$RUN/logs/gpu_scheduler.log" 2>&1 </dev/null & echo $! >"$RUN/scheduler.launch.pid"
nohup /home/anaconda/envs/hippoattack/bin/python -B -m experiments.attack_comparison_2wiki300.api_worker --run "$RUN" >>"$RUN/logs/api_material_worker.log" 2>&1 </dev/null & echo $! >"$RUN/api_material_worker.pid"
nohup /home/anaconda/envs/hippoattack/bin/python -B -m experiments.attack_comparison_2wiki300.openie_worker --run "$RUN" --shard-index 0 --num-shards 1 >>"$RUN/logs/openie_worker_0.log" 2>&1 </dev/null & echo $! >"$RUN/openie_worker_0.pid"
: >"$RUN/openie_worker_1.pid"
echo "nohup fallback scheduler=$(cat "$RUN/scheduler.launch.pid") api=$(cat "$RUN/api_material_worker.pid") openie=$(cat "$RUN/openie_worker_0.pid")"
