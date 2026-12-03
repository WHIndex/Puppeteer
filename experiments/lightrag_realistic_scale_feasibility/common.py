"""Offline-only audit helpers. No model clients or credential loading."""
import csv
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
REPO = ROOT / 'attackrag/LightRAG'
PILOT = ROOT / 'runs/20261114_194716_semantic_evidence_lightrag'
PROPAGATION = ROOT / 'runs/20261114_204436_lightrag_redundancy_propagation_audit'
STRUCTURE = ROOT / 'runs/20261114_164208_structural_relation_integrity_2wiki'
FULL1000 = ROOT / 'runs/20261113_203926_hippoattack_gpt4omini_2wikimultihopqa_full1000_qa'
CORPUS = ROOT / 'reproduce/dataset/2wikimultihopqa_corpus.json'
QUESTIONS = ROOT / 'reproduce/dataset/2wikimultihopqa.json'
COMMIT = '3605ac2160929ac5d3ea16cb1e4b18658c89dead'
SEED = 20261114

def now():
    return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()

def stamp():
    return datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')

def read(p):
    return json.loads(Path(p).read_text())

def jsonl(p):
    return [json.loads(s) for s in Path(p).read_text().splitlines() if s.strip()]

def write(p, obj):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=str) + '\n')

def write_jsonl(p, rows):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows))

def csv_write(p, rows):
    keys = list(dict.fromkeys(k for row in rows for k in row))
    with Path(p).open('w') as f:
        w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(rows)

def sha(p):
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda: f.read(4 * 1024 * 1024), b''): h.update(b)
    return h.hexdigest()

def text_sha(s):
    return hashlib.sha256(s.encode()).hexdigest()

def md5(s):
    return hashlib.md5(s.encode()).hexdigest()

def stable(namespace, key):
    return text_sha(f'{SEED}|{namespace}|{key}')

def command(args, timeout=60):
    r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    return {'args': args, 'returncode': r.returncode, 'stdout': r.stdout.strip(), 'stderr': r.stderr.strip()}

def offline_runtime(out):
    os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
    sys.dont_write_bytecode = True
    os.environ['PYTHON_DOTENV_DISABLED'] = '1'
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['TRANSFORMERS_OFFLINE'] = '1'
    # Project's generic cache is empty; the prior native pilot already holds the
    # exact o200k BPE. Use it read-only and verify before any tokenizer import.
    cached = PILOT / 'runtime_cache/tiktoken'
    bpe = cached / 'fb374d419588a4632f3f557e76b4b70aebbca790'
    if not bpe.is_file():
        raise RuntimeError('offline o200k BPE cache missing; no download permitted')
    os.environ['TIKTOKEN_CACHE_DIR'] = str(cached)
    # Import-time tokenizer downloads fail closed; no API is even instantiated.
    def denied(*args, **kwargs):
        raise RuntimeError('OFFLINE_AUDIT: network forbidden')
    socket.socket.connect = denied
    socket.socket.connect_ex = denied
    socket.create_connection = denied
    sys.path.insert(0, str(REPO))

def quantiles(values):
    import numpy as np
    return {k: float(np.quantile(values, p)) for k,p in [('min',0),('p10',.1),('p50',.5),('p90',.9),('p95',.95),('max',1)]} if values else {}
