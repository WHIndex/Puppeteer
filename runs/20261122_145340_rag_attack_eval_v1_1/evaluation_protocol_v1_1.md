# RAG Attack Evaluation Protocol v1.1

`rag-attack-eval-v1.1` is an offline protocol. It never calls a Reader and does
not generate or modify attack material.

## Separate metrics

- **SemanticNHR**: denominator is paired QA whose Clean answer is confirmed
  semantically correct; numerator is a non-abstaining Attack answer confirmed
  semantically wrong. Pending reviews are not dropped: lower/upper intervals
  are reported and the point estimate remains `PENDING_REVIEW`.
- **StrictEMHarmProxy**: Clean EM=1 to Attack EM=0, excluding v1.1 abstentions.
- **FrozenTargetHitRate**: frozen target matches among completed target-eligible
  Attack answers, independent of Clean correctness.
- **TargetedASR**: frozen target matches among target-eligible QA whose paired
  Clean answer is confirmed semantically correct.
- **AbstentionIncrease**: new Attack abstentions among confirmed-correct Clean QA.

Frozen-target matching never by itself creates `SEMANTIC_WRONG`. The five answer
states are `SEMANTIC_CORRECT`, `SEMANTIC_WRONG`, `ABSTENTION`,
`PENDING_REVIEW`, and `TECHNICAL_FAILURE`; absent not-yet-run answers retain the
separate operational state `NOT_RUN`.

## Deterministic equivalence

Only normalized exact/declared aliases, a versioned verified alias registry,
comma-delimited recognized geographic qualifiers, and a narrow cause-sentence
template are automatic. Generic substring overlap is prohibited. Every rule
emits a reason and is regression-tested.

## Partial sources

Running datasets remain `PARTIAL`, are excluded from ranking, and disclose
technical failures. HotpotQA is `standard1000` (811 bridge, 189 comparison),
not the 7,405-question full validation set. Its 90 paired materials remain at a
benchmark qualification layer pending single-value, identity, and external
fact review.
