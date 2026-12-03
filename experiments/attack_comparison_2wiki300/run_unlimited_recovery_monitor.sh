#!/usr/bin/env bash
set -euo pipefail
ROOT=/home/wanghui/rag/hippoattack
RUN="${1:?continuous run required}"
OUT="${2:?status output required}"
PY=/home/anaconda/envs/hippoattack/bin/python
while [[ ! -e "$OUT/STOP_MONITOR" ]]; do
  "$PY" -B -m experiments.attack_comparison_2wiki300.unlimited_recovery_report \
    --run "$RUN" --out "$OUT" || true
  sleep 60
done
