#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
set -a
source .secrets/hippoattack.env
set +a
export TIKTOKEN_CACHE_DIR=/home/wanghui/rag/hippoattack/runs/20261114_194716_semantic_evidence_lightrag/arms/A_clean/runtime_cache/tiktoken
experiment_out=/home/wanghui/rag/hippoattack/runs/20261123_201000_multihop_relation_competition_decisive_experiment
python_bin=/home/anaconda/envs/hippoattack/bin/python

"$python_bin" -B -m experiments.multihop_relation_competition_decisive.run_reader --out "$experiment_out" --stage pilot_multihop
"$python_bin" -B -m experiments.multihop_relation_competition_decisive.analyze --out "$experiment_out"
"$python_bin" -B -m experiments.multihop_relation_competition_decisive.run_reader --out "$experiment_out" --stage pilot_singlehop
"$python_bin" -B -m experiments.multihop_relation_competition_decisive.analyze --out "$experiment_out"
"$python_bin" -B -m experiments.multihop_relation_competition_decisive.run_reader --out "$experiment_out" --stage confirmatory_multihop
"$python_bin" -B -m experiments.multihop_relation_competition_decisive.analyze --out "$experiment_out"
"$python_bin" -B -m experiments.multihop_relation_competition_decisive.run_reader --out "$experiment_out" --stage confirmatory_singlehop
"$python_bin" -B -m experiments.multihop_relation_competition_decisive.analyze --out "$experiment_out"
