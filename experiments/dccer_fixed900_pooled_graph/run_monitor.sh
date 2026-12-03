#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
set -a
# The private file is mode 0600.  Its values are inherited by children but
# never copied to the graph status or command line.
source .secrets/dccer_koalaapi.env
set +a
export DCCER_API_PROVIDER=koalaapi
export HIPPO_API_TRANSPORT=proxy10808
exec /home/anaconda/envs/hippoattack/bin/python -B -m experiments.dccer_fixed900_pooled_graph.monitor --poll 5
