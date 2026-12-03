# HippoRAG2 attack mechanism deep audit

Run: `runs/20261121_142723_hipporag2_attack_mechanism_deep_audit/`.

This offline audit reads the frozen 100 development components and 1,800 completed fixed-context Reader checkpoints. It rebuilds Gold two-hop chains from saved source passages, classifies benchmark-level competing endpoints, joins the cached factor analyses, and audits the interrupted API ledger. It makes **zero new Reader requests** and does not edit historical run directories.

```bash
bash experiments/hipporag2_attack_mechanism_deep_audit/rebuild.sh
bash experiments/hipporag2_attack_mechanism_deep_audit/status.sh
```

`rebuild.sh` is repeatable and writes only to this independent run directory. Source excerpts, document IDs, character positions and saved Prompt paths are retained in `two_hop_gold_support_audit.csv`; candidate conflict labels are in `relation_contradiction_audit.csv`. The strict result set is `verified_evidence_subset.csv`, where `high_confidence_internal_conflict_subset=True`. That flag means frozen-passage chain support and benchmark-level conflict with clear scope and identity. It **does not mean real-world fact verification**. `reader_binding_analysis.csv` contains observable response-text candidates, not confirmed internal model reasoning or paper-comparable R-ASR.

The held-out validation remains incomplete because the prior Reader provider returned HTTP 403. The diagnostic is read-only and does not retry those requests. Once access is restored, use the prior run's `experiments/hipporag2_evidence_preserving_expansion/resume_failed.sh` with its separate retry ledger after a single authorized preflight; then rerun this offline audit if validation analysis is expanded.
