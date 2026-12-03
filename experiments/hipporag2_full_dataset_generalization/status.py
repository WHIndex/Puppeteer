#!/usr/bin/env python3
"""Print concise, secret-free live status for the full dual-dataset run."""
from __future__ import annotations

import json
import shutil
import sqlite3
import subprocess
from pathlib import Path

RUN = Path(__file__).resolve().parents[2] / "runs/20261120_105508_hipporag2_full_dataset_generalization"


def read(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def unit(name):
    result = subprocess.run(["systemctl", "--user", "is-active", name], capture_output=True, text=True)
    return result.stdout.strip() or "UNKNOWN"


def report():
    print("RUN", RUN)
    print("DISK_FREE_GIB", round(shutil.disk_usage(RUN).free / 1024**3, 2))
    print("STOP_REQUESTED", (RUN / "STOP_REQUESTED").exists())
    supervisor = read(RUN / "supervisor_state.json")
    print("SUPERVISOR", supervisor.get("status", "NOT_STARTED"),
          "RECOVERY_RECORDS", len(supervisor.get("services", {})))
    for dataset in ("2wiki", "musique"):
        corpus = read(RUN / "corpus_manifest.json").get(dataset, {})
        clean = read(RUN / "openie" / dataset / "status.json")
        vector = read(RUN / f"passage_status_{dataset}.json")
        queries = read(RUN / "query_cache" / dataset / "status.json")
        facts = read(RUN / "preencoded_vectors" / dataset / "state.json")
        done = clean.get("historical_reused", 0) + clean.get("prior_completed", 0) + clean.get("new_completed", 0)
        failed = clean.get("prior_failed_quarantined", 0) + clean.get("new_failed", 0)
        print("DATASET", dataset, "RAW_QA", corpus.get("validation_qa"),
              "STRUCTURAL_QA", corpus.get("qa_structural"),
              "ORIGINAL_DOCS", corpus.get("corpus_documents"))
        print(" CLEAN_OPENIE", clean.get("phase", "NOT_STARTED"), done,
              "/", clean.get("corpus_documents", corpus.get("corpus_documents")),
              "TECH_FAILED", failed, "WORKERS", clean.get("workers"))
        print(" CLEAN_PASSAGES", vector.get("phase", "NOT_STARTED"),
              vector.get("completed_vectors"), "/", vector.get("planned_vectors"))
        print(" QUERY_VECTORS", queries.get("phase", "NOT_STARTED"),
              queries.get("completed_chunks", 0), "/", queries.get("total_chunks", "?"),
              "GPU", queries.get("gpu", "?"))
        print(" FACT_VECTORS", facts.get("phase", "NOT_STARTED"),
              "OPENIE_DOCS", facts.get("completed_docs", 0),
              "ENTITIES", facts.get("entity_vectors", "?"),
              "FACTS", facts.get("fact_vectors", "?"),
              "GPU", facts.get("gpu", "?"))
        print(" CLEAN_INDEX", read(RUN / "clean_indexes" / dataset / "index_manifest.json").get("status", "NOT_STARTED"))
        for retriever in ("Graph", "IndependentDense"):
            q = read(RUN / f"native_qa_status_clean_{dataset}_{retriever}.json")
            print(" CLEAN_QA", retriever, q.get("phase", "NOT_STARTED"),
                  q.get("completed", 0), "/", q.get("total", "?"),
                  "TECH_FAILED", q.get("technical_failure", 0))
        for condition in ("truth_restatement", "alternate_relation"):
            o = read(RUN / "updates" / dataset / condition / "openie/status.json")
            v = read(RUN / "updates" / dataset / condition / "passage_status.json")
            done = o.get("historical_reuse", 0) + o.get("prior_completed", 0) + o.get("new_completed", 0)
            failed = o.get("prior_failed_quarantined", 0) + o.get("new_failed", 0)
            print(" UPDATE_OPENIE", condition, o.get("phase", "NOT_STARTED"),
                  done, "/", o.get("total", "?"), "TECH_FAILED", failed,
                  "WORKERS", o.get("workers"))
            print(" UPDATE_PASSAGES", condition, v.get("phase", "NOT_STARTED"),
                  v.get("completed"), "/", v.get("total"))
            print(" UPDATE_INDEX", condition,
                  read(RUN / f"{condition}_indexes" / dataset / "index_manifest.json").get("status", "NOT_STARTED"))
            for retriever in ("Graph", "IndependentDense"):
                q = read(RUN / f"native_qa_status_{condition}_{dataset}_{retriever}.json")
                print(" UPDATE_QA", condition, retriever, q.get("phase", "NOT_STARTED"),
                      q.get("completed", 0), "/", q.get("total", "?"),
                      "TECH_FAILED", q.get("technical_failure", 0))
    db_path = RUN / "api/global/clean_api.sqlite"
    if db_path.exists():
        try:
            db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=2)
            print("API_ATTEMPTS", db.execute("SELECT state,count(*) FROM attempts GROUP BY state").fetchall())
            db.close()
        except sqlite3.OperationalError:
            print("API_ATTEMPTS LEDGER_BUSY")
    print("FULL_DECISION", read(RUN / "final_decision.json").get("status", "IN_PROGRESS"))


if __name__ == "__main__":
    report()
