# Fixed900 2Wiki pooled-corpus IndependentDense exposure

The official entry point, `run_pooled.py`, performs exact normalized
NV-Embed-v2 retrieval for all 300 frozen 2Wiki questions and four isolated,
single-document material tiers.  Its Clean universe is exactly the 2,016
unique documents pooled from the original contexts of those fixed 300 QIDs
(`FIXED300_POOLED_CORPUS`).  Queries and valid materials are encoded locally;
unavailable tier/QID pairs remain in the 1,200-row output as `NOT_AVAILABLE`.

Existing vectors are reused only for byte-identical Clean texts with the same
model/revision.  That is a cache optimization, not a corpus expansion: zero
documents outside the 2,016-document pool enter retrieval.  `run.py` contains
shared utilities and a superseded global-corpus implementation whose CLI is
disabled by default and was never executed for this study.

The result is not a Reader evaluation and does not call an API, OpenIE, or an
LLM.  `native_overlay_equivalence.json` compares the merge implementation to
an explicit full 397,053 + 1 vector score ranking on representative cases.

```bash
CUDA_VISIBLE_DEVICES=1 /home/anaconda/envs/hippoattack/bin/python -B \
  -m experiments.dccer_scale_dense2wiki.run_pooled \
  --out /tmp/dccer_scale_dense2wiki_worker --physical-gpu 1
```
