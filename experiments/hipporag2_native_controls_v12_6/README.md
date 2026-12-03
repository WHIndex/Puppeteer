# V12.6 native normal-update validation

Frozen V12.5 materials, two development source components and five questions.
Clean plus one related and one unrelated original paragraph per group. Four private
native index rebuilds reuse all11,656 Clean extractions and original vectors.
Graph and independent Dense use local NV-Embed-v2, Top30 candidates, five final
documents, and `gpt-4o-mini` with the unchanged native MuSiQue Reader prompt.

Current run:
`runs/20261118_183922_hipporag2_native_controls_v12_6/`.

```bash
bash experiments/hipporag2_native_controls_v12_6/run.sh status runs/20261118_183922_hipporag2_native_controls_v12_6
```

The executor resumes completed task/request hashes; it never silently retries an
unreconciled crashed request. Transport-only retries are recorded individually,
at most three attempts including the initial request. SDK retries are disabled.
`STOP_REQUESTED` inside the run pauses at the next safe boundary; it does not kill
an in-flight model request. Do not edit code or materials while a run is active.

Only NATIVE, V9_FROZEN and V10_FROZEN are evaluated. V10_FROZEN is a descriptive
label for the unchanged prior V10 candidate algorithm, not a newly validated
defense. A parity test confirms these three outputs match the original five-arm
selector with the same inputs. Relevance/MMR are outside the frozen V12.5 scope.

`analyze.py RUN` joins Gold after inference. Review all unique visible responses in
`response_review_packets.jsonl`, bind source-grounded semantic judgments to exact
request/response hashes in `semantic_review.json`, then use `finalize.py RUN`.
PARTIAL is distinct from failure. Native Graph's legitimate empty-Recognition Dense
fallback is retained and explicitly separated from PPR evidence. NaN warnings must
be assessed using saved final reset and PPR values, not suppressed or assumed safe.

This is normal-development evaluation, not an independent attack test. No new
attack material, heldout tuning, core-code change or old-result overwrite occurs.
