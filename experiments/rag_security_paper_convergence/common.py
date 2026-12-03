from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import tempfile
import unicodedata
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PRIOR = ROOT / "runs/20261126_105914_budget_conditioned_rag_integrity_research"
OPEN_PATTERN = ROOT / "runs/20261126_091032_sgdpc_open_pattern_candidate_generation"
OLD_RETRIEVAL = ROOT / "runs/20261126_095635_goldblind_real_retrieval_and_baseline_final"
RAW_TRAIN = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
MODEL_DIR = "gpt-4o-mini_nvidia_NV-Embed-v2"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def canonical(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value: object) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd)
    pending = Path(name)
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n")
    os.replace(pending, path)


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(k for row in rows for k in row)) if rows else ["status", "reason"]
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd)
    pending = Path(name)
    with pending.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    os.replace(pending, path)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open() as handle:
        return list(csv.DictReader(handle))


def read_jsonl(path: Path):
    with path.open() as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def norm(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"\b(a|an|the)\b", " ", text)
    return " ".join(re.findall(r"[a-z0-9]+", text))


def md5_doc(passage: str) -> str:
    return "chunk-" + hashlib.md5(passage.encode()).hexdigest()

