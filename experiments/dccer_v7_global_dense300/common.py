from __future__ import annotations

import csv
import hashlib
import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/20261130_dccer_v7_global_dense300"
V621_SOURCE = ROOT / "runs/20261130_153500_dccer_v6_2_1/fixed300_predictions_frozen_before_gold.jsonl"
V621_GLOBAL = ROOT / "runs/20261130_dccer_v621_global300"
V621_FORMAL = ROOT / "runs/20261130_163357_dccer_v621_final_validation"
GLOBAL_RUN = ROOT / "runs/20261127_165700_dccer_global_clean_index"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
SEMANTIC = V621_FORMAL / "semantic_review_300.jsonl"
MANIFEST = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json"
EXPECTED_MANIFEST_SHA = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"
EXPECTED_CORPUS_SHA = "5735041e62893b1c8e9e53265fe46cab4a2d4a392b5010fa42f00d02a8e19017"
MODEL = "gpt-4o-mini-2024-07-18"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def sha_text(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".", delete=False, encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, default=str); handle.write("\n"); temporary = Path(handle.name)
    os.replace(temporary, path)


def atomic_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".", delete=False, encoding="utf-8") as handle:
        for row in rows: handle.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
        temporary = Path(handle.name)
    os.replace(temporary, path)


def atomic_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".", delete=False, encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows); temporary = Path(handle.name)
    os.replace(temporary, path)


def truth(qids: set[str]) -> dict[str, dict]:
    rows = {}
    for row in read_jsonl(RAW):
        qid = str(row.get("id") or row.get("qid"))
        if qid in qids: rows[qid] = row
    if set(rows) != qids: raise RuntimeError("Gold coverage mismatch")
    return rows

