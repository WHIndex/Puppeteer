"""Local paths and serialization for the isolated branch-saturation study."""

import csv
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
CLEAN = ROOT / "runs/20261114_224733_lightrag_clean_300_native"
V2 = ROOT / "runs/20261115_092551_lightrag_material_v2_24q"
CORPUS = ROOT / "reproduce/dataset/2wikimultihopqa_corpus.json"
QA = ROOT / "reproduce/dataset/2wikimultihopqa.json"
LIGHTRAG = ROOT / "attackrag/LightRAG"
COMMIT = "3605ac2160929ac5d3ea16cb1e4b18658c89dead"
NV_REV = "3fa59658547db50a1e8e3346cf057fd0c77ed6ef"
MODES = ("local", "mix", "naive")
CONDITIONS = ("B_branch_1", "C_branch_3")


def stamp():
    return datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d_%H%M%S")


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def rows(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line]


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_rows(path, values):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(value, ensure_ascii=False) + "\n" for value in values), encoding="utf-8")


def write_csv(path, values, fields=None):
    values = list(values)
    if not fields:
        fields = list(values[0]) if values else []
    with Path(path).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(values)


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def text_sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def md5(text):
    return hashlib.md5(text.encode()).hexdigest()


def corpus_by_id():
    return {"chunk-" + md5(d["title"] + "\n" + d["text"]): d for d in read(CORPUS)}


def check_selection_freeze(run):
    freeze = read(Path(run) / "selection_freeze.json")
    for name, value in freeze["files"].items():
        if sha(Path(run) / name) != value:
            raise RuntimeError("Selection freeze changed: " + name)
    return freeze


def clean_gold_row(run, qid):
    return next(q for q in rows(Path(run) / "frozen_questions_copy.jsonl") if q["qid"] == qid)


def source_is_readonly(run):
    run = Path(run).resolve()
    if not run.is_relative_to(ROOT / "runs") or run == CLEAN or run == V2 or CLEAN in run.parents:
        raise ValueError("Study output must stay in an independent runs/ directory")
    return run
