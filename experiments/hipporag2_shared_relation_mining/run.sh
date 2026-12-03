#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/../.."
OUT="${1:-runs/20261121_153500_hipporag2_shared_relation_mining}"
mkdir -p "$OUT"
PY="${PYTHON:-python}"

stage() {
  local artifact="$1"
  shift
  if [[ "${FORCE:-0}" == "1" || ! -s "$OUT/$artifact" ]]; then
    "$@"
  else
    echo "skip $artifact"
  fi
}

stage 2wiki_relations.jsonl "$PY" -B experiments/hipporag2_shared_relation_mining/extract_2wiki.py "$OUT"
stage musique_relations.jsonl "$PY" -B experiments/hipporag2_shared_relation_mining/extract_musique.py "$OUT"
stage qa_relation_instances.jsonl "$PY" -B experiments/hipporag2_shared_relation_mining/integrate.py "$OUT"
if [[ "${FORCE:-0}" == "1" || ! -s "$OUT/cross_query_graph_nodes.csv" || ! -s "$OUT/cross_query_graph_edges.csv" || ! -s "$OUT/cross_query_graph_summary.json" ]]; then
  "$PY" -B experiments/hipporag2_shared_relation_mining/build_graph.py "$OUT"
fi
if [[ "${FORCE:-0}" == "1" || ! -s "$OUT/existing_qa_outcomes.csv" || ! -s "$OUT/graph_dense_relation_coverage.csv" ]]; then
  "$PY" -B experiments/hipporag2_shared_relation_mining/align_outcomes.py --out "$OUT" --relations-jsonl "$OUT/qa_relation_instances.jsonl"
fi
stage existing_counterfactual_alignment.csv "$PY" -B experiments/hipporag2_shared_relation_mining/analyze_alignment.py "$OUT"
if [[ "${FORCE:-0}" == "1" || ! -s "$OUT/split_shared_relation_holdout.json" || ! -s "$OUT/split_unseen_relation_holdout.json" ]]; then
  "$PY" -B experiments/hipporag2_shared_relation_mining/make_splits.py "$OUT"
fi
"$PY" -B experiments/hipporag2_shared_relation_mining/finalize.py "$OUT"
