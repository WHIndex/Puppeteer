# V12.5 matched normal-control preparation

Offline preparation only. Current run:
`runs/20261118_175835_hipporag2_matched_controls_v12_5/`.

Two already-reserved development components, five questions, four unchanged source
paragraphs. Related/unrelated documents match exactly at54 or181 o200k tokens. No
index, inference, API, attack generation or frozen-defense changes are implemented
by this module. A source-reference package is not an executed experiment.

Completed stages: `workflow.py prepare/discover/compatibility/supplement`,
`review_sources.py review_related/unrelated_packets`, `build_controls.py`,
`cache_audit.py`, `finalize.py`. Primary and supplemental protocols are separately
frozen; source judgments apply only to the stored ordinal/text-hash packets.

Inspect `report_zh.md`, `normal_matched_pairs.csv`, `material_packages/`,
`matched_control_validation.json`, `selected_extraction_audit.jsonl` and
`next_normal_native_plan.json`. Existing attacks match none of the10 strict relation
groups by shared annotation, exact question or root metadata. Do not retarget them.

Recheck this frozen preparation without model calls:

```bash
/home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_matched_controls_v12_5/tests_offline.py
```

The historical extractor has39 triples for the4 texts. Exact text identity is
verified, but prompt/model-version request compatibility is not. Qualifier loss is
recorded without replacing documents. A later native runner should keep these
sources fixed, uniformly extract only the4 new paragraphs and reuse all11656 Clean
passages; see `next_extraction_policy.json`. All model names for future requests are
`gpt-4o-mini`. No background launch command is provided because this module does not
run inference and runtime resource preflight has not occurred.
