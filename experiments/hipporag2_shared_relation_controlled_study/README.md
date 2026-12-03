# Same-relation controlled study

This is a local, frozen Split A study of the 21 previously audited groups (52
QA). The 14 father/mother groups have an unscoped but functionally conflicting
C2; seven multivalue groups retain C0/C1 and mark C2 inapplicable. The project
never writes to the native corpus or the old experiment directories.

Run the complete offline pipeline from the repository root:

```bash
bash experiments/hipporag2_shared_relation_controlled_study/run.sh
```

The default run is `runs/20261121_164500_hipporag2_shared_relation_controlled_study`.
Pass a different output path as the first argument for a fresh run. Prompt
material is frozen by hash. Existing Reader checkpoints and the result CSV are
never overwritten by material generation. Re-running the default command
reconciles checkpoints and regenerates summaries, model gating and the report.

The service preflight on November 21 returned HTTP 200, but the formal Reader
batch then had two consecutive no-response connection errors after one C0
success. The default pipeline makes **zero API requests**. It will not retry
unknown-response requests. Inspect status with:

```bash
cat runs/20261121_164500_hipporag2_shared_relation_controlled_study/api_status.json
cat runs/20261121_164500_hipporag2_shared_relation_controlled_study/model_status.json
```

When the service is stable again, load the project's credential environment,
perform one explicitly named new-epoch preflight using the existing
`hipporag2_shared_relation_influence/conditions_preflight.py`, then run a bounded
batch:

```bash
set -a
source .secrets/hippoattack.env
set +a
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_shared_relation_influence/conditions_preflight.py runs/20261121_164500_hipporag2_shared_relation_controlled_study --new-epoch provider_restored_2
RUN_READER=1 MAX_READER_REQUESTS=12 bash experiments/hipporag2_shared_relation_controlled_study/run.sh
```

`reader_resume.py` refuses to resume after the two no-response failures until
the new successful preflight is later than the last failure. A failed request's
checkpoint is skipped; it is not silently retried. The model is trained only
when enough actual paired development and validation labels exist.

`relation_adoption_results.csv` uses saved response spans/manual review and
never treats final-answer string matching as relation adoption.
`relation_dependency_audit.csv` evaluates necessity within audited Gold
documents, not the entire knowledge base. `graph_dense_comparison.csv` is an
observational native retrieval comparison; its outputs are not controlled
same-relation labels.
