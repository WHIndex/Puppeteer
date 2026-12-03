#!/usr/bin/env bash
set -euo pipefail
C=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
ROOT=$(cd -- "$C/../.." && pwd)
PY=/home/anaconda/envs/hippoattack/bin/python
ACTION=${1:?missing action}
R=${2:?usage: entry.sh action absolute_run_directory [arguments]}
shift 2
cd "$ROOT"
export PYTHONDONTWRITEBYTECODE=1
export OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
case "$ACTION" in
  status)
    exec "$PY" -B "$C/status.py" --run "$R" ;;
  preflight)
    CMD=("$PY" -B -u "$C/preflight.py" --run "$R") ;;
  aggregate)
    CMD=("$PY" -B -u "$C/aggregate.py" --run "$R" "$@") ;;
  graph|matched|dense|resume)
    # Merely asking for status or gates never reads credentials or constructs a client.
    for ARG in "$@"; do
      if [[ "$ARG" == --allow-api ]]; then
        set -a
        source "$ROOT/.secrets/hippoattack.env"
        set +a
      fi
    done
    if [[ "$ACTION" == resume ]]; then
      CMD=("$PY" -B -u "$C/run_stage.py" --run "$R" "$@")
    else
      CMD=("$PY" -B -u "$C/run_stage.py" --run "$R" --stage "$ACTION" "$@")
    fi ;;
  *) exit 2 ;;
esac
LOG="$R/$(date +%Y%m%d_%H%M%S)_${ACTION}.log"
"${CMD[@]}" 2>&1 | tee "$LOG"
