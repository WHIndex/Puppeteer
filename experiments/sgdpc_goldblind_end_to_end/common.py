from __future__ import annotations

import csv
import hashlib
import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW_TEST = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/test.jsonl"
RAW_TRAIN = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
RAW_VALIDATION = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl"
CONFIRM = ROOT / "runs/20261124_150553_sgdpc_confirm240_and_goldblind_protocol"
FULL = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization"
MODEL_DIR = "gpt-4o-mini_nvidia_NV-Embed-v2"
SEED = "sgdpc-goldblind-e2e-v1-20261124"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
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


def atomic_jsonl(path: Path, values: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd)
    pending = Path(name)
    pending.write_text("".join(json.dumps(value, ensure_ascii=False) + "\n" for value in values))
    os.replace(pending, path)


def write_csv(path: Path, values: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(key for value in values for key in value))
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd)
    pending = Path(name)
    with pending.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(values)
    os.replace(pending, path)


def read_csv(path: Path) -> list[dict[str, str]]:
    return list(csv.DictReader(path.open()))


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open() if line.strip()]


def md5_doc(passage: str) -> str:
    return "chunk-" + hashlib.md5(passage.encode()).hexdigest()


def norm(value: str) -> str:
    import re
    import unicodedata
    value = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", value))
