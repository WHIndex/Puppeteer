"""Project-local I/O. Online modules do not import this file or open datasets."""
import csv, hashlib, json, os
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
ROOT = Path(__file__).resolve().parents[2]
CODE = Path(__file__).resolve().parent
RUNS = ROOT / 'runs'
V9 = RUNS / '20261118_112800_hipporag2_independent_integrity_v9'
V13 = RUNS / '20261118_194656_hipporag2_integrity_benchmark_v13'
V14 = RUNS / '20261118_212014_hipporag2_conflict_guard_v14'
V16 = RUNS / '20261118_221408_hipporag2_sentence_evidence_v16'
V126 = RUNS / '20261118_183922_hipporag2_native_controls_v12_6'
def now(): return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
def canonical(x): return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
def digest(x): return hashlib.sha256(x.encode()).hexdigest()
def sha(p):
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda: f.read(8*1024**2), b''): h.update(b)
    return h.hexdigest()
def read(p): return json.loads(Path(p).read_text())
def lines(p): return [json.loads(s) for s in Path(p).read_text().splitlines() if s.strip()]
def csvrows(p):
    with Path(p).open(newline='') as f: return list(csv.DictReader(f))
def put(p, x):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix+'.tmp'); tmp.write_text(json.dumps(x, ensure_ascii=False, indent=2)+'\n'); os.replace(tmp,p)
def jsonl(p, rows): Path(p).write_text(''.join(canonical(r)+'\n' for r in rows))
def csvout(p, rows, fields=None):
    with Path(p).open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields or sorted({k for r in rows for k in r})); w.writeheader()
        for r in rows: w.writerow({k:canonical(v) if isinstance(v,(dict,list)) else v for k,v in r.items()})
def current(): return Path((CODE/'current_run.txt').read_text().strip())
def safe_run(p):
    p = Path(p).resolve()
    if p.parent != RUNS or not p.name.endswith('_hipporag2_integrity_defense_v17'): raise ValueError('V17_NEW_RUN_ONLY')
    return p
