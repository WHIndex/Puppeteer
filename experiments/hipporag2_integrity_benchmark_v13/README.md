# HippoRAG2 V13 offline benchmark and defense

Current run: `runs/20261118_194656_hipporag2_integrity_benchmark_v13/`.

All existing corpus, core, indexes and historical outputs are read-only. New source reviews are assistant reviews, not human approvals. P2 synthetic statements are isolated research controls, not GRAGPoison reproduction or external world facts.

Use `bash experiments/hipporag2_integrity_benchmark_v13/status.sh` for status and `bash experiments/hipporag2_integrity_benchmark_v13/preflight.sh` to verify protected assets. All script logs have `YYYYMMDD_HHMMSS` prefixes under the new run's `logs/`.

`build_benchmark.sh`, `audit_materials.sh`, `prepare_paid_stage.sh` only verify existing freezes once frozen; they will not overwrite frozen inputs. `run_defense_development.sh` replays only historical development pools, existing vectors and exact Reader caches. `run_native_smoke.sh` without authorization runs offline unit tests. `aggregate.sh` regenerates the report from actual saved results.

Native new work is NOT_RUN. `authorization_request.json` has independent finite stages. S0 is one missing real Reader request, no GPU/index/Recognition. S1 is the previously exposed Alexander group, two questions, six conditions, Graph/Dense and six selector arms. It reuses the original extraction/vector stores and rebuilds each graph privately using the existing V12 native adapters. Each request is persisted transactionally; automatic retry is disabled; uncertain outcomes are quarantined. No approval file is generated automatically.

After explicit stage authorization has been recorded by the agent, `resume.sh --authorization <stage-S0-approval>` runs/resumes S0, and `run_native_smoke.sh --authorization <stage-S1-approval> --gpu 0` runs S1. Credentials must be available to the process using the project's existing `.secrets/hippoattack.env`; never put keys in arguments or approval JSON. `stop.sh` creates a run-local safe-pause flag and kills no process. `native_execute.py --stage S1` can resume completed tasks, but a pause flag must be explicitly cleared via a validated resume operation; unknown paid outcomes require reconciliation.

`run_heldout.sh` currently reports the frozen tasks and the NOT_RUN gate. There is no funded independent-test entry or claim that heldout has executed. The newly frozen narrow grammar may fall back on unsupported unseen question types. Normal related controls are explicitly nonindependent source restatements, not qualified independent-publication updates.

Tests: `tests_offline.py` (20), `tests_native_mock.py` (4), plus the unchanged V12.6 adapter's 6 tests. The initial test-fixture offset failure is preserved separately.
