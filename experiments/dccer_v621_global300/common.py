from __future__ import annotations

import csv
import hashlib
import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/20261130_dccer_v621_global300"
SOURCE = ROOT / "runs/20261130_153500_dccer_v6_2_1/fixed300_predictions_frozen_before_gold.jsonl"
CONFIRMATION = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json"
GLOBAL_SOURCE = ROOT / "runs/20261127_163039_dccer_corpus_and_dependency_recovery"
GLOBAL_RUN = ROOT / "runs/20261127_165700_dccer_global_clean_index"
GLOBAL_CORPUS = GLOBAL_SOURCE / "global_clean_corpus.jsonl"
POOLED = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution/pooled_corpora/2WikiMultiHopQA/clean_documents.jsonl"
FORMAL = ROOT / "runs/20261130_163357_dccer_v621_final_validation"
EXPECTED_CONFIRMATION_SHA = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"
EXPECTED_CORPUS_SHA = "5735041e62893b1c8e9e53265fe46cab4a2d4a392b5010fa42f00d02a8e19017"


def read_jsonl(path: Path):
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def sha(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 << 20), b""):
            value.update(block)
    return value.hexdigest()


def sha_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".",
                                     delete=False, encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, default=str)
        handle.write("\n")
        tmp = Path(handle.name)
    os.replace(tmp, path)


def atomic_jsonl(path: Path, rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".",
                                     delete=False, encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
        tmp = Path(handle.name)
    os.replace(tmp, path)


def atomic_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".",
                                     delete=False, encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)
        tmp = Path(handle.name)
    os.replace(tmp, path)


def frozen_rows() -> list[dict]:
    rows = list(read_jsonl(SOURCE))
    if len(rows) != 300 or len({row["qid"] for row in rows}) != 300:
        raise RuntimeError("frozen prediction file is not exactly 300 unique QIDs")
    return sorted(rows, key=lambda row: int(row["order"]))
