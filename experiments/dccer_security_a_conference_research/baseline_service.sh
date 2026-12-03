#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
set -a
source .secrets/hippoattack.env
set +a
export OPENAI_BASE_URL=https://api.key77qiqi.xyz/v1
exec /home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_security_a_conference_research.baseline_follow --watch
