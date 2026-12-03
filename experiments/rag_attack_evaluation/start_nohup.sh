#!/usr/bin/env bash
set -euo pipefail
ROOT=/home/wanghui/rag/hippoattack
STATE="$ROOT/experiments/rag_attack_evaluation"
mkdir -p "$STATE/logs"
PIDFILE="$STATE/evaluation.pid"
if [[ -f "$PIDFILE" ]]; then
  old_pid=$(cat "$PIDFILE")
  if kill -0 "$old_pid" 2>/dev/null; then echo "already running pid=$old_pid"; exit 3; fi
fi
OUT="${1:-$ROOT/runs/$(date +%Y%m%d_%H%M%S)_rag_attack_evaluation}"
LOG="$STATE/logs/$(basename "$OUT").log"
nohup bash "$STATE/run.sh" --out "$OUT" > "$LOG" 2>&1 < /dev/null &
pid=$!
echo "$pid" > "$PIDFILE"
printf '{"pid":%s,"output":"%s","log":"%s"}\n' "$pid" "$OUT" "$LOG" > "$STATE/nohup_status.json"
echo "pid=$pid output=$OUT log=$LOG"

