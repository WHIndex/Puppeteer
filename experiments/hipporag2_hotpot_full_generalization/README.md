# HotpotQA full generalization orchestration

This directory adds HotpotQA as a third, isolated evaluation dataset.  It does
not mutate the frozen 2Wiki/MuSiQue run.  The intended split is the local
HotpotQA distractor validation set (7,405 raw QA), not the older 1,000-QA
compatibility asset.

## Resource policy

`resource_gate.py` requires both persistent disk headroom and genuinely free
GPU memory.  It only calls `nvidia-smi`; it never kills, signals, or reconfigures
another process.  A stage remains `WAITING_RESOURCES` while the H100 memory is
held by existing Ollama/vLLM services.  The default thresholds are 20 GiB disk
and 20,480 MiB free memory per selected GPU.  Workers default to the existing
HippoRAG per-process cap at 16 GiB, leaving a safety margin below that gate.

The historical two-dataset run occupies about 70 GB, while the project volume
currently has about 25 GB free.  Therefore Hotpot workers must save compact
Top-k/Gold-rank/Reader records and compact completed shards immediately.  Do
not copy the historical full PPR trace layout unchanged.

## Preparation and stages

First freeze the CPU artifacts (the preparation script owns this step):

```bash
/home/anaconda/envs/hippoattack/bin/python -B \
  experiments/hipporag2_hotpot_full_generalization/prepare.py \
  --run runs/<timestamp>_hipporag2_hotpot_full_generalization
```

The GPU launcher expects a frozen `gpu_worker.py` adapter with this interface:

```text
gpu_worker.py RUN --stage STAGE --gpu GPU --shard-index I --num-shards N [...]
```

Until that adapter is present, a launch exits safely with
`WAITING_IMPLEMENTATION`.  This prevents an old two-dataset entrypoint from
silently treating HotpotQA as 2Wiki.

Once frozen, a stage can wait in the background for resources:

```bash
bash experiments/hipporag2_hotpot_full_generalization/start_nohup.sh \
  runs/<timestamp>_hipporag2_hotpot_full_generalization passages
```

Candidate stages are `passages`, `queries`, three index stages, and six
condition/retriever QA stages.  When multiple GPUs pass the gate, workers get
disjoint deterministic shard identities.  The worker must assign QA using
`sha256(qid) % num_shards == shard_index`, matching the existing native shard
protocol.

Useful status commands:

```bash
/home/anaconda/envs/hippoattack/bin/python -B \
  experiments/hipporag2_hotpot_full_generalization/status.py RUN

cat RUN/resource_status.json
tail -f RUN/logs/controller_<stage>.log
```

When GPU0 has at least 46,000 MiB free and GPU1 has at least 18,000 MiB free,
the frozen standard-1000 run may use three deterministic shards (GPU map
`0,0,1`) without changing prompts, model parameters, or QID order:

```bash
bash experiments/hipporag2_hotpot_full_generalization/run_pipeline_3way.sh RUN
```

The two GPU0 processes are independently memory bounded. All QA output paths
are keyed by QID, so a resumed stage skips completed records rather than
submitting them again.

To request a recoverable stop, create `RUN/STOP_REQUESTED`; do not terminate
unrelated GPU processes.

## Incremental aggregation

The offline aggregator may be run while QA workers are active. It reads only
atomic per-QID checkpoints and writes an aligned snapshot under
`RUN/analysis/hotpotqa/`:

```bash
/home/anaconda/envs/hippoattack/bin/python -B \
  experiments/hipporag2_hotpot_full_generalization/aggregate.py RUN
```

`scope_results.csv` always contains all 6,000 expected
condition/retriever/QID rows. Missing work is `NOT_RUN`, retryable failures are
`TECHNICAL_FAILURE_RETRYABLE`, and a later successful checkpoint is counted as
`COMPLETED` without erasing its failure receipt. `coverage.csv` and
`aggregation_status.json` report the corresponding explicit denominators.
