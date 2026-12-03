# Shared-relation cross-query influence study

This study uses the frozen Split A from the full relation census. It reviews
benchmark support text for a balanced 46-group cohort, freezes relation-level
C0/C1/C2 prompts where prior material exactly matches, and separates actual
controlled Reader labels from historical native QA-level proxies.

Run from the repository root:

```bash
bash experiments/hipporag2_shared_relation_influence/run.sh
```

The default run directory is
`runs/20261121_161900_hipporag2_shared_relation_influence/`. Pass another
output directory as the first argument. Existing audit and condition files
are skipped. `FORCE=1` rebuilds offline stages, but refuses to overwrite any
completed controlled Reader rows. The model, analysis, report and validation
are regenerated from current inputs each time.

The saved preflight returned HTTP 403 (`BudgetStop`), so all 315 controlled
condition rows are `NOT_RUN`. The runner
`experiments/hipporag2_shared_relation_influence/conditions_run.py` sends
zero requests while preflight status is not `AVAILABLE`. After service access
is restored, explicitly run a new one-shot preflight, then resume a small
batch with:

```bash
python -B experiments/hipporag2_shared_relation_influence/conditions_preflight.py runs/20261121_161900_hipporag2_shared_relation_influence --new-epoch restored_1
RUN_READER=1 MAX_READER_REQUESTS=12 bash experiments/hipporag2_shared_relation_influence/run.sh
```

Never relabel old
native Clean/Normal/Attack outputs as C0/C1/C2: historical materials differ
by QA and the new prompts contain only the verbatim shared relation sentence.

`audit_decisions.csv` is the assistant's recorded review of saved benchmark
support excerpts. It has no independent second annotator or external fact
verification. `audit_review.py` validates each decision against frozen QA
and support IDs. The 21 accepted groups include all 52 of their QA members;
failed and uncertain cases remain in the cohort as controls.

`model_influence.py` computes primary metrics only from completed, paired
C0/C1/C2 rows with full Gold in all prompts. It writes `NOT_RUN` rather than
estimated scores when labels are unavailable. A separate exploratory table
uses saved native QA-level change proxies. Its scores are observational and
cannot establish same-relation causal transfer.
