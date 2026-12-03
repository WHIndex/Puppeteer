# HippoRAG2 full shared-relation census

This pipeline reads the original 2Wiki and MuSiQue validation QA, original
supporting text, cached OpenIE output, and previously saved native Reader
results. It does not call Reader or alter older experiment directories.

Run from the repository root:

```bash
bash experiments/hipporag2_shared_relation_mining/run.sh
```

The default output is `runs/20261121_153500_hipporag2_shared_relation_mining/`.
Pass another output directory as the first argument. Completed stages are
skipped when their outputs exist; set `FORCE=1` to rebuild all stages from the
original inputs. The final stage checks counts and split leakage and writes
`validation.json`.

Stages: `extract_2wiki.py`, `extract_musique.py`, `integrate.py`,
`build_graph.py`, `align_outcomes.py`, `analyze_alignment.py`,
`make_splits.py`, `finalize.py`.

The exact relation key is dataset, normalized subject, predicate, object,
direction, and stated scope. It identifies a repeated **benchmark annotation**.
It does not verify real-world entity identity or predicate entailment.
`manual_spot_reviews.json` records six narrow support-text reviews, including
two relation groups with two complete benchmark Gold chains each and one
false text-anchor example. `L2` alias promotion was withheld because there is
no trusted alias registry. The `L3` candidate file is a lexical pre-screen,
not a semantic-model decision. Neither L2 nor L3 contributes to strict counts.

Split A intentionally shares a relation across development and validation
queries. Every included group also shares its target evidence document, so it
measures query-path transfer, not independent-document transfer. Split B keeps
complete relation, document ID, source title, and duplicate-question connected components on
one side; see `data_feasibility_analysis.md`.
