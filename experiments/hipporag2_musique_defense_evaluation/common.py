from __future__ import annotations

import csv
import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FULL_RUN = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization"
CONDITIONS = ("clean", "truth_restatement", "alternate_relation")
RETRIEVERS = ("Graph", "IndependentDense")


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def sha_text(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(pending, path)


def csv_write(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fields is None:
        fields = list(rows[0]) if rows else []
    pending = path.with_suffix(path.suffix + ".pending")
    with pending.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    os.replace(pending, path)


def read_record(path: Path) -> dict:
    if path.suffix == ".zst":
        return json.loads(subprocess.check_output(["/opt/miniconda3/bin/zstd", "-q", "-dc", str(path)]))
    return json.loads(path.read_text())


def result_path(full_run: Path, condition: str, retriever: str, qid: str) -> Path | None:
    root = full_run / ("native_clean_results" if condition == "clean" else "native_update_results")
    base = root / condition / "musique" / retriever / f"{qid}.json"
    if base.exists():
        return base
    archive = base.with_suffix(base.suffix + ".zst")
    return archive if archive.exists() else None


def load_questions(full_run: Path) -> dict[str, dict]:
    path = full_run / "clean_inputs/musique/questions.jsonl"
    return {x["qid"]: x for x in (json.loads(line) for line in path.open())}


def load_openie(full_run: Path, condition: str) -> dict[str, dict]:
    root = full_run / ("clean_indexes" if condition == "clean" else f"{condition}_indexes")
    path = root / "musique/openie_results_ner_gpt-4o-mini.json"
    docs = json.loads(path.read_text())["docs"]
    result = {x["idx"]: x for x in docs}
    if len(result) != len(docs):
        raise ValueError(f"duplicate OpenIE document IDs: {condition}")
    return result


def ranked(record: dict) -> tuple[list[str], list[float]]:
    trace = record["trace"]
    part = trace.get("ppr", trace)
    ids = part.get("ranked_doc_ids", trace.get("doc_ids", []))
    scores = part.get("ranked_scores", part.get("scores", trace.get("scores", [])))
    if len(ids) != len(scores) or len(ids) != len(set(ids)):
        raise ValueError("saved ranking malformed")
    return ids[:30], [float(x) for x in scores[:30]]


def gpu_snapshot() -> list[dict]:
    command = ["nvidia-smi", "--query-gpu=index,name,memory.used,memory.free,memory.total,utilization.gpu",
               "--format=csv,noheader,nounits"]
    output = subprocess.check_output(command, text=True, timeout=15)
    rows = []
    for line in output.splitlines():
        index, name, used, free, total, util = [x.strip() for x in line.split(",")]
        rows.append({"gpu": int(index), "name": name, "used_mib": int(used), "free_mib": int(free),
                     "total_mib": int(total), "utilization_percent": int(util)})
    return rows
