# Frozen HippoRAG2 counterfactual chain influence

Run from `/home/wanghui/rag/hippoattack`:

```bash
bash experiments/hipporag2_counterfactual_influence/run.sh
```

Output: `runs/20261121_152346_hipporag2_counterfactual_influence/`.

This pipeline reads only the 100 existing development components, audited
evidence passages and saved Reader results. It writes a provenance-aware chain
graph, development/validation split, leave-one-component-out influence priors,
frozen candidate rankings, baseline and ablation metrics, diagnostics, a Chinese
report, and validation checks. It makes no Reader requests and modifies no
historical run.

The fixed configuration and split appear in `config.json` and
`split_manifest.csv`. Validation Reader outcomes never appear in
`candidate_selection.csv` or `counterfactual_influence.csv`; the latter withholds
observed deltas for validation rows. The 2Wiki held-out evaluation is small,
and the single strict MuSiQue component is reported separately.
