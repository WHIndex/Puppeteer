#!/usr/bin/env bash
# Independent, restartable OpenIE condition. No GPU and no original-corpus calls.
set -euo pipefail
umask 077
cd /home/wanghui/rag/hippoattack
condition="${1:?truth_restatement or alternate_relation}"
case "$condition" in truth_restatement|alternate_relation) ;; *) exit 64 ;; esac
root=/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization/analysis/full_all_questions_v4/2wiki/materials_v1
stamp=$(date +%Y%m%d_%H%M%S)
log="$root/${stamp}_${condition}_native_openie.log"
exec >>"$log" 2>&1
echo "UPDATE_OPENIE_START condition=$condition at=$(date -Is) log=$log"
set -a
source .secrets/hippoattack.env
set +a
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=8 MKL_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 NUMEXPR_NUM_THREADS=8
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
python_bin=/home/anaconda/envs/hippoattack/bin/python
"$python_bin" -B experiments/hipporag2_two_dataset_generalization/preextract_2wiki_full897_updates.py \
  --condition "$condition" --stage extract --workers 16
"$python_bin" -B experiments/hipporag2_two_dataset_generalization/preextract_2wiki_full897_updates.py \
  --condition "$condition" --stage merge
echo "UPDATE_OPENIE_DONE condition=$condition at=$(date -Is)"
