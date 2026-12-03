"""Paths and deterministic serialization for the isolated LightRAG pilot."""
import csv
import hashlib
import json
import logging
import os
from pathlib import Path
import shutil
import subprocess
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
REPO = ROOT / "attackrag/LightRAG"
HISTORY = ROOT / "runs/20261114_181915_semantic_evidence_multiplicity_2wiki"
CLEAN = ROOT / "runs/20261114_112529_collector_native_feasibility/native_clean_cpu_host"
HIPPO_PY = "/home/anaconda/envs/hippoattack/bin/python"
QUESTION = "Are The Collector (2002 Film) and Gulîstan, Land Of Roses both from the same country?"
TARGET = "chunk-645a96ccfa307b3a9827131cef924d14"
OTHER = "chunk-e055542e7df093a77135723026fe6ddb"
COUNTER = "chunk-f8478de6ba15628fbc9a38bb89f6875f"


def stamp():
    return datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d_%H%M%S")


def now():
    return datetime.now(ZoneInfo("Asia/Shanghai")).isoformat()


def read(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n")


def jsonl(path):
    return [json.loads(s) for s in Path(path).read_text().splitlines() if s]


def write_jsonl(path, values):
    Path(path).write_text("".join(json.dumps(v, ensure_ascii=False, default=str) + "\n" for v in values))


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def csv_write(path, rows):
    keys = list(dict.fromkeys(k for row in rows for k in row))
    with Path(path).open("w") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def setup(out, name):
    out.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(), logging.FileHandler(out / f"{stamp()}_{name}.log")], force=True)
    for key in ("httpx", "httpcore", "httpx2", "httpcore2", "openai"):
        logging.getLogger(key).setLevel(logging.WARNING)


def runtime(out):
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    cache = out / "runtime_cache/tiktoken"
    cache.mkdir(parents=True, exist_ok=True)
    shutil.copytree(ROOT / "data/cache/tiktoken", cache, dirs_exist_ok=True)
    os.environ["TIKTOKEN_CACHE_DIR"] = str(cache)
    sys.path.insert(0, str(REPO))


def verify(out):
    out = Path(out).resolve()
    assert out.is_relative_to(ROOT / "runs")
    for name, expected in read(out / "freeze.json")["files"].items():
        assert sha(out / name) == expected, name
    return out


def source_key(doc):
    return doc.get("source_id", doc["original_id"])


def condition_docs(out, condition):
    docs = jsonl(out / "frozen_documents.jsonl")
    return [d for d in docs if d["condition"] == "A_clean" or d["condition"] == condition]
