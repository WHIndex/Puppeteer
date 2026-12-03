#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
source /opt/miniconda3/etc/profile.d/conda.sh
conda activate /home/anaconda/envs/hippoattack
cd "$ROOT_DIR"
exec /home/anaconda/envs/hippoattack/bin/python scripts/launch_2wiki.py "$@"
