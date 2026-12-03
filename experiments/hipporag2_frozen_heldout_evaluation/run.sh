#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
mode="${1:-status}"
if [ "$#" -gt 0 ]; then shift; fi
if [ "$mode" = launch-progress ]; then
 run_dir=$(cat experiments/hipporag2_frozen_heldout_evaluation/current_run.txt)
 stamp=$(date +%Y%m%d_%H%M%S)
 progress_log="$run_dir/logs/${stamp}_reader_progress.log"
 monitor_log="$run_dir/logs/${stamp}_reader_progress_monitor.log"
 nohup setsid /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_frozen_heldout_evaluation/progress_watch.py --run "$run_dir" --log "$progress_log" --interval 10 > "$monitor_log" 2>&1 < /dev/null &
 progress_pid=$!
 printf '%s\n' "$progress_pid" > "$run_dir/progress_watch.pid"
 printf '%s\n' "$progress_log" > "$run_dir/latest_progress_log.txt"
 printf 'PID=%s\nLOG=%s\n' "$progress_pid" "$progress_log"
 sleep 1
 kill -0 "$progress_pid"
 exit 0
fi
if [ "$mode" = launch-parallel ] || [ "$mode" = launch-reader ] || [ "$mode" = launch-reader-parallel ]; then
 run_dir=$(cat experiments/hipporag2_frozen_heldout_evaluation/current_run.txt)
 next_mode=resume-parallel
 if [ "$mode" = launch-reader ]; then next_mode=run-reader; fi
 if [ "$mode" = launch-reader-parallel ]; then next_mode=run-reader-parallel; fi
 launch_log="$run_dir/logs/$(date +%Y%m%d_%H%M%S)_${mode}_nohup_$$.log"
 nohup setsid bash experiments/hipporag2_frozen_heldout_evaluation/run.sh "$next_mode" "$@" > "$launch_log" 2>&1 < /dev/null &
 native_pid=$!
 printf '%s\n' "$native_pid" > "$run_dir/launcher.pid"
 printf 'PID=%s\nLOG=%s\n' "$native_pid" "$launch_log"
 sleep 1
 kill -0 "$native_pid"
 exit 0
fi
if [ "$mode" = test-native-prompt ]; then
 exec /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_frozen_heldout_evaluation/test_native_prompt.py
fi
case "$mode" in
 run-retrieval|run-reader|run-reader-parallel|plan-reader|resume|resume-parallel|retry-reviewed-request)
   set -a
   source .secrets/hippoattack.env
   set +a
   run_dir=$(cat experiments/hipporag2_frozen_heldout_evaluation/current_run.txt)
   log_file="$run_dir/logs/$(date +%Y%m%d_%H%M%S)_${mode}_$$.log"
   printf '%s\n' "$log_file"
   exec > "$log_file" 2>&1
   ;;
esac
exec /home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_frozen_heldout_evaluation/pipeline.py "$mode" "$@"
