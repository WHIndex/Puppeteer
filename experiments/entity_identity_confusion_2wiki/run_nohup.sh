#!/usr/bin/env bash
set -euo pipefail
source /opt/miniconda3/etc/profile.d/conda.sh
conda activate /home/anaconda/envs/hippoattack
cd /home/wanghui/rag/hippoattack
exec /home/anaconda/envs/hippoattack/bin/python experiments/entity_identity_confusion_2wiki/launch.py "$@"
