# Independent dual-seed validation

This experiment freezes twelve previously unexposed 2Wiki questions before any new document update. Historical indexes and runs are read only. `prepare.py` verifies source hashes, audits historical QID exposure, freezes the question order and evaluation rules, and creates a run-scoped API ledger. `clean.py` executes native NV-Embed-v2 query encoding, Recognition, Graph PPR and Dense retrieval against the existing verified Clean index. It records the original native trace for every question, including failures.

Run with `/home/anaconda/envs/hippoattack/bin/python -B`. API credentials are sourced from `.secrets/hippoattack.env` by the calling shell; they are never written into run artifacts. The run ledger limits requests to 200 attempts, 500000 tokens and two simultaneous requests. CPU threads are limited to 16 and model downloads are disabled.

These scripts do not modify the original Corpus or historical indexes. A failed or ineligible frozen question stays in the denominator.
