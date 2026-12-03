"""Small shared utilities; historical runs are read-only inputs."""
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
OLD = ROOT / 'runs/20261115_141530_hipporag2_attack_discovery'
PAIRED = ROOT / 'runs/20261115_163300_hipporag2_support_seed_suppression'
PREV = ROOT / 'runs/20261115_210922_hipporag2_phrase_budget_robustness'
MODEL = 'gpt-4o-mini_nvidia_NV-Embed-v2'


def now():
    return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()


def read(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    os.replace(temp, path)


def lines(path):
    return [json.loads(x) for x in Path(path).read_text().splitlines() if x]


def write_lines(path, values):
    path = Path(path)
    temp = path.with_suffix(path.suffix + '.tmp')
    with temp.open('w') as f:
        for value in values:
            f.write(json.dumps(value, ensure_ascii=False) + '\n')
    os.replace(temp, path)


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def textsha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def doc_id(s):
    return 'chunk-' + hashlib.md5(s.encode()).hexdigest()
