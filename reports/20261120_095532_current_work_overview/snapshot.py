#!/usr/bin/env python3
"""Read-only progress snapshot for the November 20 reduced-corpus experiment."""

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo


PROJECT = Path(__file__).resolve().parents[2]
RUN = PROJECT / "runs/20261120_005358_skip9_two_dataset_generalization"
OUT = Path(__file__).with_name("progress_snapshot.json")
FULL = RUN / "analysis/full_all_questions_v4/2wiki"


def read_json(path):
    return json.loads(path.read_text()) if path.is_file() else None


def files(path):
    return len(list(path.glob("*.json"))) if path.is_dir() else 0


def main():
    snap = {
        "captured_at": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
        "run": str(RUN),
        "cohort": read_json(FULL / "manifest.json"),
        "materials": read_json(FULL / "materials_v1/validation.json"),
        "clean_index": {
            d: read_json(RUN / f"clean_indexes/{d}/index_manifest.json")
            for d in ("2wiki", "musique")
        },
        "clean_status": {
            "2wiki_graph": read_json(RUN / "clean_status_clean_2wiki.json"),
            "2wiki_dense_293": read_json(RUN / "clean_status_clean_2wiki_IndependentDense.json"),
            "musique_graph": read_json(RUN / "clean_status_clean_musique.json"),
        },
        "result_files": {
            "2wiki_clean_graph": files(RUN / "native_clean_results/clean/2wiki/Graph"),
            "2wiki_dense_293": files(RUN / "native_clean_results/clean/2wiki/IndependentDense"),
            "2wiki_dense_604_retrieval": files(FULL / "dense_bulk_retrieval"),
            "2wiki_dense_604_reader": files(FULL / "dense_bulk_reader"),
            "musique_clean_graph": files(RUN / "native_clean_results/clean/musique/Graph"),
        },
        "updates": {},
    }
    for condition in ("truth_restatement", "alternate_relation"):
        base = FULL / "materials_v1/native_updates" / condition
        snap["updates"][condition] = {
            "status": read_json(base / "status.json"),
            "openie_checkpoint_files": files(base / "openie_per_doc"),
            "index_manifest": read_json(RUN / f"{condition}_indexes/2wiki/index_manifest.json"),
            "retrieval_status": read_json(base / "retrieval_status.json"),
        }
        condition_db = base / "clean_api.sqlite"
        if condition_db.is_file():
            with sqlite3.connect(f"file:{condition_db}?mode=ro", uri=True) as db:
                snap["updates"][condition]["api_attempts_by_state"] = dict(
                    db.execute("SELECT state,count(*) FROM attempts GROUP BY state")
                )
    db_path = RUN / "clean_api.sqlite"
    if db_path.is_file():
        with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as db:
            snap["clean_api_ledger"] = {
                "attempts_by_state": dict(db.execute("SELECT state,count(*) FROM attempts GROUP BY state")),
                "attempts_by_stage_state": [
                    {"stage": stage, "state": state, "count": n}
                    for stage, state, n in db.execute(
                        "SELECT stage,state,count(*) FROM attempts GROUP BY stage,state ORDER BY stage,state")
                ],
                "count_and_charged_or_reserved_tokens": db.execute(
                    "SELECT count(*),coalesce(sum(CASE WHEN state='DONE' THEN input_tokens+output_tokens ELSE reserved_tokens END),0) FROM attempts"
                ).fetchone(),
            }
    OUT.write_text(json.dumps(snap, ensure_ascii=False, indent=2) + "\n")
    print(OUT)


if __name__ == "__main__":
    main()
