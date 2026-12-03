#!/usr/bin/env bash
set -euo pipefail
out="${1:?usage: run.sh RUN_DIR}"
python_bin=/home/anaconda/envs/hippoattack/bin/python
"$python_bin" -m unittest -v experiments.qdpv_security_algorithm.test_qdpv
"$python_bin" -m experiments.qdpv_security_algorithm.prepare_predictions --out "$out"
"$python_bin" -m experiments.qdpv_security_algorithm.failure_audit --out "$out"
/home/anaconda/envs/ToG-2/bin/python -m experiments.qdpv_security_algorithm.run_nli --out "$out" --batch 16
"$python_bin" -m experiments.qdpv_security_algorithm.evaluate --out "$out"
