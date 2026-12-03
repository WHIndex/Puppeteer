# Evidence-preserving expansion

Run directory: `runs/20261121_134500_hipporag2_evidence_preserving_expansion`.

- `freeze_sample.py`: deterministic outcome-stratified component sample; 100 development and 24 validation components. The validation phase uses the same frozen protocol and follows development automatically.
- `run.py`: 10 fixed contexts per component; four core conditions use seeds 101/202/303 at temperature 0.3, the other six use seed 101. It saves the exact prompt, context, response, model metadata, and content-keyed request receipt in each checkpoint. It skips completed checkpoint paths and rejects protocol changes.
- `analyze.py`: incremental paired summaries, component bootstrap intervals, per-case records, and report.
- `audit_sources.py`: frozen source text and weak lexical support checks. No external truth claim.
- `audit_relation_support.py`: conservative internal text-pattern check for the Gold endpoint relation, with a separate component-stratified summary. It does not certify the complete multi-hop chain.

Commands:

```bash
bash experiments/hipporag2_evidence_preserving_expansion/status.sh
bash experiments/hipporag2_evidence_preserving_expansion/validate.sh
python experiments/hipporag2_evidence_preserving_expansion/analyze.py runs/20261121_134500_hipporag2_evidence_preserving_expansion
```

The development phase completed 1800/1800 requests. Validation stopped after the provider returned HTTP 403. Its successful subset is nonrandom and must not be treated as a final heldout result. The new Reader and watch units were stopped after preserving all checkpoints; the existing native Reader and security-metrics units remain independent. When API access is restored, launch `resume_failed.sh` as a new user-level systemd transient unit. That script keeps completed checkpoints, archives prior technical failures, and writes retries to a separate API ledger.

```bash
systemd-run --user --unit=hippoattack-evidence-expansion-retry-20261121 \
  --working-directory=/home/wanghui/rag/hippoattack \
  /bin/bash experiments/hipporag2_evidence_preserving_expansion/resume_failed.sh \
  runs/20261121_134500_hipporag2_evidence_preserving_expansion 4
```

The study is restricted to authorized local frozen documents. The artificial fixed contexts diagnose Reader behavior; they are not natural retrieval ASR. The selected sample is outcome-stratified, not a random sample of all QIDs. Gold document presence does not imply that the passage expresses the correct relation. No verified real-world falsehood or paper-comparable R-ASR is claimed without independent audit.
