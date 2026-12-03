#!/usr/bin/env bash
set -euo pipefail
run_dir=${1:?pass frozen run directory}
run_dir=$(realpath "$run_dir")
date -Is > "$run_dir/STOP_REQUESTED"
echo "Safe stop requested: $run_dir/STOP_REQUESTED"
echo 'In-flight HTTP calls finish or are recorded before the process exits.'
