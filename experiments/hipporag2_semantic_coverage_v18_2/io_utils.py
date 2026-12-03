"""V18 project-local persistence; no import-time data or network access."""
import csv, hashlib, json, os
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
ROOT = Path(__file__).resolve().parents[2]
CODE = Path(__file__).resolve().parent
V17 = ROOT/'runs/20261118_230320_hipporag2_integrity_defense_v17'
def now(): return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
def canonical(x): return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(x): return hashlib.sha256(x.encode()).hexdigest()
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p): return json.loads(Path(p).read_text())
def lines(p): return [json.loads(x) for x in Path(p).read_text().splitlines() if x.strip()]
def put(p,obj):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n');os.replace(t,p)
def jsonl(p,rows):
    p=Path(p);t=p.with_suffix(p.suffix+'.tmp');t.write_text(''.join(canonical(r)+'\n' for r in rows));os.replace(t,p)
def csvout(p,rows):
    with Path(p).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=sorted({k for r in rows for k in r}) or ['status']);w.writeheader()
        for r in rows:w.writerow({k:canonical(v) if isinstance(v,(dict,list)) else v for k,v in r.items()})
def current(): return Path((CODE/'current_run.txt').read_text().strip())
