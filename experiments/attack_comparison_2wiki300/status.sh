#!/usr/bin/env bash
set -euo pipefail
ROOT=/home/wanghui/rag/hippoattack
RUN=${1:?usage: status.sh RUN_DIR}
cd "$ROOT"
/home/anaconda/envs/hippoattack/bin/python -B -m experiments.attack_comparison_2wiki300.monitor_eta --run "$RUN"
/home/anaconda/envs/hippoattack/bin/python -B -m experiments.attack_comparison_2wiki300.status --run "$RUN"
