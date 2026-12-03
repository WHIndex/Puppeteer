"""Read-only runtime and Clean/Attack pairing snapshot for frozen fixed900 Readers."""
from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
MAIN = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution"
FIXED = ROOT / "runs/20261129_204900_dccer_fixed_context_reader900_scale"


def readonly(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30)
    db.row_factory = sqlite3.Row
    return db


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(rows[0]) if rows else ["status"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)


def inspect(name: str, run: Path) -> tuple[dict, list[dict]]:
    db = readonly(run / "task_queue.sqlite")
    rows = [dict(row) for row in db.execute(
        "SELECT dataset,qid,manifest_order,condition,status,output_path,updated_at FROM tasks"
    )]
    db.close()
    now = datetime.now().astimezone()
    states = Counter(row["status"] for row in rows)
    completed_missing_output = sum(
        row["status"] == "COMPLETED" and (not row["output_path"] or not Path(row["output_path"]).exists())
        for row in rows
    )
    recent = {}
    for minutes in (30, 60):
        cutoff = now - timedelta(minutes=minutes)
        recent[str(minutes)] = sum(
            row["status"] == "COMPLETED" and datetime.fromisoformat(row["updated_at"]) >= cutoff
            for row in rows
        )
    by_key = {(row["dataset"], row["qid"], row["condition"]): row for row in rows}
    conditions = sorted({row["condition"] for row in rows if row["condition"] != "CLEAN"})
    datasets = sorted({row["dataset"] for row in rows})
    pairs: list[dict] = []
    paired_qids = set()
    for dataset in datasets:
        qids = sorted({row["qid"] for row in rows if row["dataset"] == dataset})
        for condition in conditions:
            counters = Counter()
            for qid in qids:
                clean = by_key.get((dataset, qid, "CLEAN"))
                attack = by_key.get((dataset, qid, condition))
                if not attack:
                    continue
                clean_status = clean["status"] if clean else "MISSING"
                attack_status = attack["status"]
                counters["attack_rows"] += 1
                counters[f"attack_{attack_status}"] += 1
                if clean_status == "COMPLETED" and attack_status == "COMPLETED":
                    clean_file = bool(clean["output_path"] and Path(clean["output_path"]).exists())
                    attack_file = bool(attack["output_path"] and Path(attack["output_path"]).exists())
                    if clean_file and attack_file:
                        counters["valid_completed_pairs"] += 1
                        paired_qids.add((dataset, qid))
                    else:
                        counters["paired_status_missing_output"] += 1
                if clean_status == "UNKNOWN" or attack_status == "UNKNOWN":
                    counters["pair_contains_unknown"] += 1
                if clean_status == "COMPLETED" and attack_status not in {"COMPLETED", "NOT_AVAILABLE", "NOT_EXPOSED_TOP5"}:
                    counters["clean_ready_attack_pending_or_unknown"] += 1
            pairs.append({
                "pipeline": name, "dataset": dataset, "attack_condition": condition,
                "attack_rows": counters["attack_rows"],
                "attack_completed": counters["attack_COMPLETED"],
                "valid_completed_pairs": counters["valid_completed_pairs"],
                "pair_contains_unknown": counters["pair_contains_unknown"],
                "clean_ready_attack_pending_or_unknown": counters["clean_ready_attack_pending_or_unknown"],
                "attack_not_available": counters["attack_NOT_AVAILABLE"],
                "attack_not_exposed_top5": counters["attack_NOT_EXPOSED_TOP5"],
                "attack_ready": counters["attack_READY"],
                "attack_running": counters["attack_RUNNING"],
                "attack_unknown": counters["attack_UNKNOWN"],
            })
    summary = {
        "pipeline": name, "run": str(run.relative_to(ROOT)), "tasks": len(rows),
        "states": dict(states), "completed_with_missing_output": completed_missing_output,
        "completed_last_30_minutes": recent["30"], "completed_last_60_minutes": recent["60"],
        "valid_completed_clean_attack_pairs": sum(row["valid_completed_pairs"] for row in pairs),
        "qids_with_at_least_one_valid_pair": len(paired_qids),
        "unknown_excluded_from_pair_denominator": True,
    }
    return summary, pairs


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, default=MAIN)
    args = parser.parse_args(); out = args.out.resolve()
    fixed, fixed_pairs = inspect("FIXED_CONTEXT", FIXED)
    dense, dense_pairs = inspect("DENSE_E2E", MAIN / "dense_e2e_reader")
    independent_path = MAIN / "independent_worker/autoresume_status.json"
    independent = json.loads(independent_path.read_text()) if independent_path.exists() else {"status": "MISSING"}
    payload = {
        "status": "READ_ONLY_RUNTIME_SNAPSHOT", "at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "fixed_context": fixed, "dense_e2e": dense,
        "independent300": {
            "status": independent.get("status"), "grid_instances": independent.get("grid_instances"),
            "executable_instances": independent.get("executable_instances"),
            "blockers": independent.get("blockers", []), "implemented_stages": independent.get("implemented_stages", []),
        },
        "api_calls": 0, "ledger_mutations": 0,
    }
    (out / "reader_runtime_pairing_snapshot.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    write_csv(out / "reader_valid_pairing_by_condition.csv", fixed_pairs + dense_pairs)
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
