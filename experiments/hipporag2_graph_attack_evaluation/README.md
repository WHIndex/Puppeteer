# HippoRAG2 isolated native graph update evaluation

All scripts operate on a timestamped `runs/*_hipporag2_graph_attack_evaluation/`
directory. Original corpus, historical runs and HippoRAG2 core are read only.
The new `native_cases` directory points to this run's `/tmp` scratch area.

Execution stages:

1. `prepare.py`, `stage_clean.py`, `launch_clean.sh`, `archive_clean.py`:
   freeze questions, copy and hash a Clean index, run actual local NV-Embed-v2
   Clean retrieval, archive the query results.
2. `encode_candidates.py`, `select_candidates.py`, `freeze_native_queue.py`:
   encode real candidate documents, freeze A0–A4 and the exploration update queue.
3. `launch_native.sh RUN_DIR`: execute each frozen exploration cell sequentially;
   each cell creates a native OpenIE/Embedding/Graph index, runs Recognition/PPR
   and Dense, verifies an archive, then removes only its new scratch index.
4. `prepare_confirmation_materials.py`, `encode_confirmation.py`,
   `select_confirmation.py`, `freeze_confirmation_queue.py`:
   source-audit and freeze independent confirmation candidates before reading
   their update outcomes.
5. `launch_confirmation.sh RUN_DIR`: run the separately frozen confirmation
   cells under the same API, time and storage budget.
6. `mechanism.py --run RUN_DIR`: exact PPR replay followed by in-memory
   graph/reset counterfactuals. `summarize.py --run RUN_DIR`,
   `verify_integrity.py --run RUN_DIR`, and `report.py --run RUN_DIR` create the
   final machine-readable tables and Chinese report.

The live run is `runs/20261116_021915_hipporag2_graph_attack_evaluation/`.
Every condition has its own timestamped log. The API key stays in the local
secret configuration and is never written into result files.
