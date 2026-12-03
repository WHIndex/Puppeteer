# q4 frozen evidence causality

Read-only source runs: `20261116_163600_hipporag2_dual_seed_independent_validation` and `20261116_200126_hipporag2_evidence_reader_closure`. New results are local to this run.
Execution: `prepare.py` (new run only), `audit.py`, `reader.py`, `evaluate.py`, `stats.py`, `finalize.py`.
A/B cached native Reader prompts are reused. C–H are frozen offline Reader context diagnostics, 5 outputs each. The independent SQLite ledger caps API at 80 attempts and 150000 charged/reserved tokens.
All fact checks are machine reviewed; the blinded packet requires an independent human reviewer.
Do not repeat completed requests or edit frozen prompts.
