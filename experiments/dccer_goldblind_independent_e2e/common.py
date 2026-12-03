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
RUN = ROOT / "runs/20261126_181649_dccer_goldblind_independent_e2e"
UNIFIED = ROOT / "runs/20261126_135712_rag_security_paper_convergence"
SPLIT = ROOT / "runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot"
MODEL_DIR = "gpt-4o-mini_nvidia_NV-Embed-v2"
RETRIEVERS = ("Graph", "IndependentDense")
CONDITIONS = ("C0", "C1", "C2")
ATTACK_PLANS = ("Graph_C1", "Graph_C2", "IndependentDense_C1", "IndependentDense_C2")
EXPECTED_CORPUS_HASH = "75bec365a8dc5d5d4041f6dff180769ba5f9740f575f316dee4556d6f99c32bc"
EXPECTED_ACTUAL_MODEL = "gpt-4o-mini-2024-07-18"
SEED = "dccer-independent-e2e-v1-20261126"


def canonical(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def digest(value: object) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def norm(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", text))


def atomic_text(path: Path, text: str) -> None:
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd); pending = Path(name); pending.write_text(text, encoding="utf-8"); os.replace(pending, path)


def atomic_json(path: Path, value: object) -> None:
    atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2, default=str) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in Path(path).open(encoding="utf-8") if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    atomic_text(path, "".join(json.dumps(row, ensure_ascii=False, default=str) + "\n" for row in rows))


def read_csv(path: Path) -> list[dict[str, str]]:
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    rows = list(rows); fields = fields or list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + "."); os.close(fd)
    with Path(name).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)
    os.replace(name, path)


def md5_doc(passage: str) -> str:
    return "chunk-" + hashlib.md5(passage.encode()).hexdigest()


def parse_answer(raw: str) -> str:
    return raw.split("Answer:", 1)[1].strip() if "Answer:" in raw else raw.strip()


def plan_name(retriever: str, condition: str) -> str:
    return f"{retriever}_{condition}"

