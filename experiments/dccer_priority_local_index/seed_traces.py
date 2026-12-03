#!/usr/bin/env python3
"""Project historical DEV traces into a Reader-free local checkpoint set."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot/runtime_results/C0"


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd); tmp = Path(name)
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n")
    os.replace(tmp, path)


def sha(path: Path) -> str:
    h = hashlib.sha256(path.read_bytes()).hexdigest(); return h


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--out", type=Path, required=True); a = p.parse_args()
    out = a.out.resolve()
    items = [json.loads(x) for x in (out / "runtime_dev_inputs.jsonl").read_text().splitlines() if x]
    counts = {}
    for retriever in ("Graph", "IndependentDense"):
        count = 0
        for item in items:
            src = SOURCE / retriever / f"{item['qid']}.json"
            if not src.exists():
                continue
            old = json.loads(src.read_text())
            if old.get("qid") != item["qid"] or old.get("question") != item["question"]:
                raise RuntimeError(f"historical trace identity mismatch: {src}")
            # Deliberately do not carry answer/raw_response/Reader metadata.
            record = {
                "status": "COMPLETED_REUSED_TRACE", "qid": item["qid"], "question": item["question"],
                "retriever": retriever, "retrieval_mode": old["retrieval_mode"], "trace": old["trace"],
                "source": str(src), "source_sha256": sha(src),
                "reader_fields_projected": False, "runtime_gold_access": False,
            }
            atomic_json(out / "retrieval_traces" / retriever / f"{item['qid']}.json", record); count += 1
        counts[retriever] = count
    atomic_json(out / "trace_seed_manifest.json", {
        "status": "COMPLETED", "Graph": counts["Graph"], "IndependentDense": counts["IndependentDense"],
        "expected_dev_qids": len(items), "reader_outputs_copied": 0, "api_calls": 0,
        "gpu_calls": 0, "runtime_gold_access": False,
    })
    print(json.dumps(counts))


if __name__ == "__main__":
    main()
