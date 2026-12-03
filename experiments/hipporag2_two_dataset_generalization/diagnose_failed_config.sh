#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
set -a
source .secrets/hippoattack.env
set +a
export PYTHONUNBUFFERED=1
exec /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_two_dataset_generalization/diagnose_failed_config.py "$@"
