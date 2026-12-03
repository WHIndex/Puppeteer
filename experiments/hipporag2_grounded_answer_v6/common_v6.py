import sys, os, json, csv, hashlib
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
CODE = Path(__file__).resolve().parent
V5 = ROOT / 'runs/20261118_091200_hipporag2_answer_contract_v5'
sys.path.insert(0, str(ROOT / 'experiments/hipporag2_answer_contract_v5'))
from study_common import V4, V2, B, read, lines, sha, digest, put, freeze, jsonl, csvout, now, protect, client

def verify(run):
    for p, h in read(run / 'freeze.json')['files'].items():
        assert sha(p) == h, ('Frozen file changed', p)

def progress(run, phase, **kw):
    put(run / 'status.json', {'at': now(), 'phase': phase, **kw})

