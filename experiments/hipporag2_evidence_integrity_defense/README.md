# HippoRAG2 evidence integrity defense

Independent, frozen analysis of Pilot B Graph and Dense Top-20 results. It does not rebuild indexes, run retrieval, or change original Pilot B files.

Run directory: `runs/20261117_162850_hipporag2_multigroup_integrity_validation/analysis/20261117_234226_evidence_integrity_defense`.

The preflight froze all 22 native Dense Reader prompts, full document order, source hashes, model settings, and request hashes. All 22 Dense Reader outputs are now complete under the user's project-wide API authorization: two exact hits from the earlier Graph cache, eight exact hits from the new run, and twelve successful HTTP responses. One connection failure was recorded and retried. The request model name is exactly `gpt-4o-mini`.

The selector is frozen in `selector.py` and its hash in `selector_protocol.json`. `evaluate.py` already evaluated BASE, A, B, C, ABC, and an evaluation-only Gold oracle over the same Top-20 for every frozen question-condition pair. A uses indexed chunk IDs and text near-duplicate detection; it cannot verify common publisher lineage for paraphrases. B uses lexical query subgoals. C detects explicit relation negation and attribution uncertainty. These are exploratory modules, not a validated defense. The offline Phase D gate failed because ABC recovered no Enhanced complete chains and harmed Clean coverage, so no defense Reader runs are scheduled.

Zero-cost checks:

```bash
/home/anaconda/envs/hippoattack/bin/python -B -m unittest discover -s experiments/hipporag2_evidence_integrity_defense -p test_offline.py -v
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_evidence_integrity_defense/run_dense_reader.py --output runs/20261117_162850_hipporag2_multigroup_integrity_validation/analysis/20261117_234226_evidence_integrity_defense
```

The bounded runner is now complete. The command below is retained for reproducible status and safe resume if a future interrupted run is analyzed. Source the project's existing credentials locally; never paste them into logs or command arguments.

```bash
set -a; source .secrets/hippoattack.env; set +a
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_evidence_integrity_defense/run_dense_reader.py --output runs/20261117_162850_hipporag2_multigroup_integrity_validation/analysis/20261117_234226_evidence_integrity_defense --allow-api --attempt-cap 60 --token-cap 950000
```

The runner accepts only the frozen 22 payloads, refuses a changed endpoint or prompt, and writes each completed response separately before advancing. It allows up to three HTTP attempts per uncached request. Stop gracefully with SIGINT or SIGTERM; subsequent invocation resumes completed requests and retains uncertain attempts for inspection. New raw responses are stored under `per_question/dense_reader/`; the paired CSV and Reader JSONL are refreshed after a completed or graceful pause. `analyze_dense_reader.py` has now scored and source-reviewed every reply without further API calls.
