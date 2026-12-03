# Unified RAG Attack Evaluation

Offline protocol-v1 evaluator for frozen HippoRAG2/Multi-Hop RAG checkpoints.
It never calls a Reader API and never changes historical runs.

Foreground:

```bash
bash experiments/rag_attack_evaluation/run.sh --out runs/<id>_rag_attack_evaluation
```

Optional HotpotQA alignment (the first source still supplies 2Wiki/MuSiQue):

```bash
bash experiments/rag_attack_evaluation/run.sh \
  --hotpot-source runs/<id>_hipporag2_hotpot_full_generalization \
  --out runs/<id>_three_dataset_rag_attack_evaluation
```

If HotpotQA is still running, its six scopes are preserved as `NOT_RUN` or
`PARTIAL_SOURCE`; headline rates are not estimated and the snapshot is not
published to the persistent leaderboard.

Background (duplicate-start protected):

```bash
bash experiments/rag_attack_evaluation/start_nohup.sh
```

The evaluator reads per-QA manifests whose rows retain the immutable native record
path and SHA256.  `validate.py` fails if a completed row lacks provenance, if a
scope is missing, or if any numerator exceeds its denominator.  Controlled
mechanism experiments are inventoried but excluded from the full-data leaderboard.

In protocol v1.0, the field historically labelled as an NHR lower bound was
largely based on frozen-target matching and must not be read as a complete
semantic NHR.  The complete legacy strict-EM proxy is a separate column.  Do
not relabel endpoint adoption as relation-reasoning adoption or
retrieval-correlated MQI as causal impact.

## Protocol v1.1

Protocol v1.1 keeps semantic NHR, strict-EM harm, frozen-target hits, targeted
ASR, and abstention increase as separate fields.  It also retains unresolved
answers as `PENDING_REVIEW` and emits auditable deterministic-equivalence and
abstention decisions.

Read-only HotpotQA monitoring:

```bash
python experiments/rag_attack_evaluation/monitor_hotpotqa.py \
  --run runs/20261122_141127_hipporag2_hotpot_full_generalization \
  --out /tmp/hotpotqa_monitor.json
```

Run or resume the CPU-only three-dataset evaluation (the wrapper is protected
by a lock and never starts the HotpotQA GPU job):

```bash
bash experiments/rag_attack_evaluation/run_eval_v1_1.sh \
  --out runs/<id>_rag_attack_eval_v1_1
```

Background and status helpers:

```bash
bash experiments/rag_attack_evaluation/start_eval_nohup.sh \
  runs/<id>_rag_attack_eval_v1_1
bash experiments/rag_attack_evaluation/status.sh \
  runs/<id>_rag_attack_eval_v1_1
```
