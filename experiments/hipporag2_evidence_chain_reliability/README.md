# Evidence-chain reliability, frozen HippoRAG2 development set

This analysis reads the 100 frozen development components, their source-passage
audits and 1,800 saved Reader checkpoints. It creates a provenance-aware
relation graph and analyzes existing answer contrasts. It does not generate
documents, call a model, write an index, or optimize an attack.

```bash
bash experiments/hipporag2_evidence_chain_reliability/run.sh
```

Output: `runs/20261121_151138_hipporag2_evidence_chain_reliability/`.

`evidence_chain_graph.jsonl` has one record per QID. Every edge has a subject,
predicate, object, hop, support label, source document ID/title, source excerpt,
character offsets, Prompt position and scope label. The 4-hop MuSiQue item is
marked as a partial candidate graph. `component_level_results.csv` and
`answer_transitions.csv` contain component-level and seed-matched responses.
`counterfactual_contrasts.csv` contains cluster-bootstrap summaries.
`visualization.html` is self-contained and works offline.

The strict subset indicates internally supported Gold chains and clear
benchmark conflicts. It is not externally verified truth. Existing conditions
do not contain hop-deletion experiments, so hop support associations are
descriptive; the normal-to-competing contrast changes only the second endpoint
in the saved relation note. Correctness uses the existing alias/string metric.
