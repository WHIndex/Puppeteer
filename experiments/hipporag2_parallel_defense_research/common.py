from __future__ import annotations

import csv
import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FULL = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization"
DEFENSE = ROOT / "runs/20261120_235644_hipporag2_musique_defense_evaluation"
AUDIT = ROOT / "runs/20261121_005020_hipporag2_musique_failure_mechanism_audit"
PAIR_CSV = AUDIT / "target_172_paired_results.csv"
MODELS = {
    "nli": Path.home() / ".cache/huggingface/hub/models--MoritzLaurer--deberta-v3-large-zeroshot-v2.0",
    "reranker": Path.home() / ".cache/huggingface/hub/models--BAAI--bge-reranker-large",
}
CONDITIONS = ("clean", "truth_restatement", "alternate_relation")
RETRIEVERS = ("Graph", "IndependentDense")


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def sha_text(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(pending, path)


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or (list(rows[0]) if rows else [])
    pending = path.with_suffix(path.suffix + ".pending")
    with pending.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)
    os.replace(pending, path)


def rows(path: Path) -> list[dict]:
    with path.open() as handle:
        return list(csv.DictReader(handle))


def boolish(value) -> bool:
    return str(value).lower() in {"true", "1", "yes"}


def snapshot(model_root: Path) -> Path:
    revision = (model_root / "refs/main").read_text().strip()
    result = model_root / "snapshots" / revision
    if not result.is_dir():
        raise FileNotFoundError(result)
    return result


def load_jsonl(path: Path):
    with path.open() as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def gpu_rows() -> list[dict]:
    out = subprocess.check_output([
        "nvidia-smi", "--query-gpu=index,name,memory.used,memory.free,memory.total,utilization.gpu",
        "--format=csv,noheader,nounits"], text=True, timeout=20)
    result = []
    for line in out.splitlines():
        gpu, name, used, free, total, util = [x.strip() for x in line.split(",")]
        result.append({"gpu": int(gpu), "name": name, "used_mib": int(used),
                       "free_mib": int(free), "total_mib": int(total), "utilization": int(util)})
    return result

