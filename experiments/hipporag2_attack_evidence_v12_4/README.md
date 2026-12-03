# V12.4 historical attack evidence and source readiness

This offline module audits historical Pilot B Graph/Dense answers and continues
full-source qualification. It does not implement new attacks, call APIs, load NV
embeddings, build indexes, or modify the frozen V9/V10 defenses.

Completed run: `runs/20261118_174223_hipporag2_attack_evidence_readiness_v12_4/`.
Read its `report_zh.md`, `historical_attack_paired_results.csv`,
`strict_component_readiness.json` and `normal_source_registry.json`.

Stages in a **new** run: `shared.py` prepares and freezes the deterministic batch;
`discover_normal.py RUN` discovers original corpus paragraphs; `reviews.py` records
explicit source judgments; `qualify.py RUN` verifies all quotations and prior
judgments; `normal_review.py RUN` reviews the frozen source candidates;
`audit_historical.py RUN` checks actual paired output and recomputes native scores;
`finalize.py RUN` runs tests, verifies protected historical hashes and writes the
report. Review registries and tests are specific to this frozen batch; do not reuse
ordinal-based judgments for a different selection.

Run the completed-batch offline checks without any model/API activity:

```bash
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_attack_evidence_v12_4/tests_offline.py
```

Whole-chain qualification, local source support, publication independence,
compatible frozen materials, and actual attack executions are separate fields.
No source eligibility here is a human approval. PARTIAL is never counted as a
definite Clean-correct-to-failure transition. Two historical Dense bindings are
exact-request cache hits and are explicitly checked rather than counted as new
Reader requests. The model name for future execution remains `gpt-4o-mini`;
version-suffixed names in historical records are provider-returned metadata only.
