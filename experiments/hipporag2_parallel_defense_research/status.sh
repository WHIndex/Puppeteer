#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
code=experiments/hipporag2_parallel_defense_research
task_run="${1:-$(cat "$code/latest_run.txt")}"
echo "RUN $task_run"
for f in pipeline_A_status.json pipeline_A_nli_status.json pipeline_A_reranker_status.json pipeline_B_status.json pipeline_C_status.json gpu_scheduler.json validation.json; do
  if [[ -s "$task_run/$f" ]]; then echo "--- $f"; jq -c . "$task_run/$f"; else echo "--- $f NOT_RUN"; fi
done
echo "--- processes"
for p in "$task_run"/pids/*.pid; do [[ -e "$p" ]] || continue; pid=$(cat "$p"); ps -p "$pid" -o pid,etime,%cpu,rss,stat,args --no-headers || true; done
echo "--- gpu"
nvidia-smi --query-gpu=index,memory.used,memory.free,utilization.gpu --format=csv,noheader,nounits

