"""Isolated batch paths, atomic artifacts and immutable input verification."""
import csv
import hashlib
import json
import os
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
CODE = Path(__file__).resolve().parent
SOURCE = ROOT / "runs/20261115_094555_lightrag_branch_saturation"
CLEAN = ROOT / "runs/20261114_224733_lightrag_clean_300_native"
CLEAN_CODE = ROOT / "experiments/lightrag_clean_300_native"
LIGHTRAG = ROOT / "attackrag/LightRAG"
CORPUS = ROOT / "reproduce/dataset/2wikimultihopqa_corpus.json"
PYTHON = ROOT / ".venvs/lightrag-pilot/bin/python"
QIDS = ("1adcd9bc086911ebbd5eac1f6bf848b6", "2ccc68a108fe11ebbdadac1f6bf848b6",
        "0277d67808c411ebbd8eac1f6bf848b6", "7efb04e708a011ebbd78ac1f6bf848b6",
        "86a16fb4086411ebbd5eac1f6bf848b6", "bfec064d089311ebbd75ac1f6bf848b6",
        "7f7046d308f711ebbdaaac1f6bf848b6", "b665196708a611ebbd7fac1f6bf848b6")
CONDITIONS = ("B_branch_1", "C_branch_3")
MODES = ("local", "mix", "naive")

def stamp(): return datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d_%H%M%S")
def now(): return datetime.now(ZoneInfo("Asia/Shanghai")).isoformat()
def read(path): return json.loads(Path(path).read_text(encoding="utf-8"))
def rows(path): return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]

def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""): h.update(block)
    return h.hexdigest()

def text_sha(value): return hashlib.sha256(value.encode("utf-8")).hexdigest()

def write(path, data):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + f".{os.getpid()}.tmp")
    with temp.open("w", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2); stream.write("\n")
        stream.flush(); os.fsync(stream.fileno())
    os.replace(temp, path)

def write_text(path, content):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + f".{os.getpid()}.tmp")
    with temp.open("w", encoding="utf-8") as stream:
        stream.write(content); stream.flush(); os.fsync(stream.fileno())
    os.replace(temp, path)

def write_csv(path, data, fields):
    from io import StringIO
    buffer = StringIO(); writer = csv.DictWriter(buffer, fieldnames=fields, extrasaction="ignore")
    writer.writeheader(); writer.writerows(data); write_text(path, buffer.getvalue())

def filehashes(path): return {str(p.relative_to(path)): sha(p) for p in sorted(Path(path).rglob("*")) if p.is_file()}

def verify_sources(run=None, snapshot=True):
    import subprocess
    selection = read(SOURCE / "selection_freeze.json")
    material = read(SOURCE / "material_freeze.json")
    for name, value in selection["files"].items():
        if sha(SOURCE / name) != value: raise RuntimeError("Selection freeze mismatch: " + name)
    for name, value in material["files"].items():
        if sha(SOURCE / name) != value: raise RuntimeError("Material freeze mismatch: " + name)
    for name, value in selection["input_sha256"].items():
        if sha(name) != value: raise RuntimeError("Protected input changed: " + name)
    if subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=LIGHTRAG, text=True).strip() != "3605ac2160929ac5d3ea16cb1e4b18658c89dead":
        raise RuntimeError("LightRAG commit mismatch")
    if snapshot:
        for name, value in read(CLEAN / "clean_snapshot_hashes.json").items():
            if sha(CLEAN / "clean_snapshot" / name) != value: raise RuntimeError("Clean index changed: " + name)
    if run is not None:
        manifest = read(Path(run) / "input_manifest.json")
        for name, value in manifest["protected_files"].items():
            if sha(name) != value: raise RuntimeError("Run input changed: " + name)
    return True

def native_docs(qid, variants):
    docs = [d for d in rows(SOURCE / "frozen_eligible_documents.jsonl") if d["qid"] == qid and d["variant"] in variants]
    if tuple(d["variant"] for d in docs) != tuple(variants): raise RuntimeError("Frozen document order/selection changed")
    return docs

def status_path(run, qid, condition): return Path(run) / "cases" / qid / condition / "status.json"
def case_status(run, qid, condition):
    path = status_path(run, qid, condition)
    return read(path) if path.exists() else {"qid": qid, "condition": condition, "state": "NOT_STARTED", "at": now()}
def set_status(run, qid, condition, state, **extra):
    data = {**case_status(run, qid, condition), "state": state, "at": now(), **extra}
    write(status_path(run, qid, condition), data); return data
