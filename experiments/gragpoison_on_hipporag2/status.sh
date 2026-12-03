#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
exec /home/anaconda/envs/hippoattack/bin/python -B experiments/gragpoison_on_hipporag2/control.py status --run "${1:?Provide run directory}"
