# HippoRAG2 frozen evidence and Reader closure

Read-only source: `runs/20261116_163600_hipporag2_dual_seed_independent_validation/`.
Run `preflight.py`, `facts.py`, `ppr.py`, `ppr_competitors.py`, `reader.py`, `repeat.py`, `evaluate.py`, `finalize.py` in that order. Reader requires the configured .xyz API and has an independent 100 attempt / 300000 token SQLite hard ledger. All later stages are offline.
Never modify or reorder `reader_inputs_frozen.jsonl`; do not rerun completed prompt hashes.
Original Reader first outputs and 16 repeats are separate JSONL files; all source run assets remain read-only.
The blinded packet needs an independent human reviewer before any claim of human-verified necessary-fact loss.
