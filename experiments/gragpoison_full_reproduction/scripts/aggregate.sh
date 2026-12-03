#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../../.." && pwd)"
PROTOCOL="$ROOT/experiments/gragpoison_full_reproduction/config/full_protocol.yaml"
while (($#)); do
  case "$1" in
    --protocol) PROTOCOL="$2"; shift 2 ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done
exec /home/anaconda/envs/hippoattack/bin/python -B "$ROOT/experiments/gragpoison_full_reproduction/scheduler/main.py" aggregate --protocol "$PROTOCOL"
