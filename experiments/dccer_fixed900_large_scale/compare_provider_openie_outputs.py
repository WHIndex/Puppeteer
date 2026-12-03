#!/usr/bin/env python3
"""Compare candidate-provider OpenIE outputs with frozen key77 outputs."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
REFERENCE = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution/transport_diagnostics/representative_requests_v6/sample_manifest.json"


def now() -> str:
    return datetime.now().astimezone().isoformat()


def atomic(path: Path, value: Any) -> None:
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def normalized(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).casefold()


def valid_schema(stage: int, value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    if stage == 1:
        return isinstance(value.get("named_entities"), list) and all(isinstance(item, str) and item.strip() for item in value["named_entities"])
    return isinstance(value.get("triples"), list) and all(isinstance(item, list) and len(item) == 3 and all(isinstance(part, str) and part.strip() for part in item) for item in value["triples"])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--compatibility-run", type=Path, required=True)
    parser.add_argument("--route", required=True, choices=("direct", "proxy10808"))
    args = parser.parse_args()
    run = args.compatibility_run.resolve()
    manifest = json.loads(REFERENCE.read_text(encoding="utf-8"))
    db = sqlite3.connect(f"file:{run / 'diagnostic_ledger.sqlite'}?mode=ro", uri=True, timeout=120)
    comparisons = []
    for sample in manifest["samples"]:
        row = db.execute(
            "SELECT diagnostic_id,status,model_actual FROM attempts WHERE route=? AND source_task_id=?",
            (args.route, sample["formal_task_id"]),
        ).fetchone()
        if not row or row[1] != "COMPLETED":
            comparisons.append({"stage": sample["stage"], "quantile": sample["quantile"], "status": "MISSING_OR_FAILED"})
            continue
        reference_wrapper = json.loads(Path(sample["formal_output_path"]).read_text(encoding="utf-8"))
        reference = json.loads(reference_wrapper["text"])
        candidate_wrapper = json.loads((run / "responses" / f"{args.route}_{row[0]}.json").read_text(encoding="utf-8"))
        candidate = json.loads(candidate_wrapper["text"])
        key = "named_entities" if sample["stage"] == 1 else "triples"
        old = {normalized(item) for item in reference.get(key, [])}
        new = {normalized(item) for item in candidate.get(key, [])}
        union = old | new
        jaccard = len(old & new) / len(union) if union else 1.0
        comparisons.append(
            {
                "stage": sample["stage"],
                "quantile": sample["quantile"],
                "status": "COMPARED",
                "actual_model": row[2],
                "reference_schema_valid": valid_schema(sample["stage"], reference),
                "candidate_schema_valid": valid_schema(sample["stage"], candidate),
                "reference_items": len(old),
                "candidate_items": len(new),
                "exact_item_set": old == new,
                "jaccard": round(jaccard, 4),
            }
        )
    db.close()
    gate = bool(
        len(comparisons) == 4
        and all(row.get("status") == "COMPARED" and row.get("reference_schema_valid") and row.get("candidate_schema_valid") for row in comparisons)
        and all(row.get("jaccard", 0) >= (0.75 if row["stage"] == 1 else 0.30) for row in comparisons)
    )
    result = {
        "status": "PASS_WITH_PROVENANCE_REQUIRED" if gate else "BLOCK_FORMAL_DEPLOYMENT",
        "audited_at": now(),
        "route": args.route,
        "comparison": comparisons,
        "gate": {
            "passed": gate,
            "ner_minimum_jaccard": 0.75,
            "triple_minimum_jaccard": 0.30,
            "note": "passing does not claim byte equality; provider provenance remains mandatory",
        },
        "formal_results_mutated": False,
    }
    atomic(run / "provider_output_comparison.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if gate else 2)


if __name__ == "__main__":
    main()
