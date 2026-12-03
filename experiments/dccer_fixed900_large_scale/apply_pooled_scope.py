from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from pathlib import Path

from .initialize import atomic_json, now_iso, sha256_path


def write_status(path: Path, status: str, detail: str) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["status", "detail", "updated_at", "corpus_protocol"])
        writer.writeheader()
        writer.writerow(
            {
                "status": status,
                "detail": detail,
                "updated_at": now_iso(),
                "corpus_protocol": "FIXED300_POOLED_CORPUS",
            }
        )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    pooled = json.loads((out / "pooled_corpora/manifest.json").read_text(encoding="utf-8"))
    protocol_path = out / "experiment_protocol.json"
    protocol = json.loads(protocol_path.read_text(encoding="utf-8"))
    old_retrieval = protocol.get("retrieval", {}).copy()
    protocol["retrieval"].update(
        {
            "corpus_protocol": "FIXED300_POOLED_CORPUS",
            "clean_corpus": "all original contexts of the fixed 300 QIDs, exact-deduplicated per dataset",
            "graph_dense_same_clean_corpus": True,
            "attack_overlay": "exactly one document for the current QID and condition",
            "simultaneous_attack_documents": False,
            "claims_fullwiki_or_global_natural_retrieval": False,
        }
    )
    protocol["full_global_397053_is_prerequisite"] = False
    protocol["scope_updated_at"] = now_iso()
    atomic_json(protocol_path, protocol)

    db = sqlite3.connect(out / "task_queue.sqlite")
    stamp = now_iso()
    updates = {
        "B-2wiki-dense-overlay": ("READY", "2Wiki FIXED300_POOLED_CORPUS Dense; 2016 clean docs; one-QID overlay"),
        "C-hotpot-dense-base": ("READY", "HotpotQA FIXED300_POOLED_CORPUS Dense; 2954 clean docs; one-QID overlay"),
        "D-musique-dense-base": ("READY", "MuSiQue FIXED300_POOLED_CORPUS Dense; 5215 clean docs; one-QID overlay"),
        "E-2wiki-graph-openie": ("READY", "2Wiki FIXED300_POOLED_CORPUS Graph; independent of legacy 397053 pipeline"),
        "F-hotpot-graph-base": ("READY", "HotpotQA FIXED300_POOLED_CORPUS Graph; same clean docs as Dense"),
        "F-musique-graph-base": ("READY", "MuSiQue FIXED300_POOLED_CORPUS Graph; same clean docs as Dense"),
    }
    for task_id, (status, detail) in updates.items():
        old = db.execute("SELECT status FROM tasks WHERE task_id=?", (task_id,)).fetchone()
        db.execute(
            "UPDATE tasks SET status=?,detail=?,updated_at=? WHERE task_id=?",
            (status, detail, stamp, task_id),
        )
        db.execute(
            "INSERT INTO events(task_id,old_status,new_status,detail,created_at) VALUES (?,?,?,?,?)",
            (task_id, old[0] if old else None, status, "User-authorized scope switch to pooled corpus", stamp),
        )
    db.commit()
    db.close()

    write_status(out / "dense_2wiki_300_results.csv", "RUNNING", "Pooled Dense worker is preparing/claiming a safe GPU")
    write_status(out / "dense_hotpot_300_results.csv", "RUNNING", "Pooled Dense worker is preparing/claiming a safe GPU")
    write_status(out / "dense_musique_300_results.csv", "RUNNING", "Pooled Dense worker is preparing/claiming a safe GPU")
    write_status(out / "graph_2wiki_300_results.csv", "READY", "Pooled Graph OpenIE/index task ready; no global dependency")
    write_status(out / "graph_hotpot_300_results.csv", "READY", "Pooled Graph OpenIE/index task ready")
    write_status(out / "graph_musique_300_results.csv", "READY", "Pooled Graph OpenIE/index task ready")

    status_path = out / "experiment_status.json"
    status = json.loads(status_path.read_text(encoding="utf-8"))
    status.update(
        {
            "updated_at": now_iso(),
            "corpus_protocol": "FIXED300_POOLED_CORPUS",
            "full_global_397053_is_prerequisite": False,
            "legacy_global_pipeline_action": "READ_ONLY_OBSERVATION; NOT_PART_OF_THIS_DAG; NOT_STOPPED",
            "pooled_corpus_manifests": {
                dataset: {
                    "unique_clean_documents": item["unique_clean_documents"],
                    "clean_documents_sha256": item["clean_documents_sha256"],
                }
                for dataset, item in pooled["per_dataset"].items()
            },
        }
    )
    atomic_json(status_path, status)
    atomic_json(
        out / "corpus_scope_transition.json",
        {
            "status": "APPLIED_BEFORE_RETRIEVAL_EXECUTION",
            "updated_at": now_iso(),
            "old_retrieval_protocol": old_retrieval,
            "new_retrieval_protocol": protocol["retrieval"],
            "pooled_manifest_sha256": sha256_path(out / "pooled_corpora/manifest.json"),
            "legacy_397053_pipeline_was_started_by_this_run": False,
            "legacy_397053_pipeline_was_stopped": False,
            "reason_not_stopped": "It predates this run and may belong to another experiment; preserve checkpoints and ownership.",
        },
    )
    print(json.dumps({"status": "APPLIED", "protocol": protocol["retrieval"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
