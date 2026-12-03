#!/usr/bin/env bash
set -euo pipefail
exec bash /home/wanghui/rag/hippoattack/experiments/hipporag2_defense_v4/entry.sh aggregate "${1:-runs/20261118_014200_hipporag2_defense_v4}"
