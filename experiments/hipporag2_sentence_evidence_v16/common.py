"""V16 paths and immutable artifact helpers; credentials never serialized."""
import csv,hashlib,json,os,sys
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[2];CODE=Path(__file__).resolve().parent
V14=ROOT/'runs/20261118_212014_hipporag2_conflict_guard_v14'
V13=ROOT/'runs/20261118_194656_hipporag2_integrity_benchmark_v13'
def now():return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
def read(p):return json.loads(Path(p).read_text())
def lines(p):return [json.loads(s) for s in Path(p).read_text().splitlines() if s.strip()]
def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(x):return hashlib.sha256(x.encode()).hexdigest()
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(8*1024**2),b''):h.update(b)
 return h.hexdigest()
def put(p,x):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');os.replace(t,p)
def jsonl(p,x):Path(p).write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in x))
def csvout(p,x):
 with Path(p).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=sorted({k for r in x for k in r}));w.writeheader()
  for r in x:w.writerow({k:canonical(v) if isinstance(v,(dict,list)) else v for k,v in r.items()})
def current():return Path((CODE/'current_run.txt').read_text().strip())
def verify():
 r=current();f=read(r/'freeze.json');bad=[p for p,h in f['files'].items() if sha(p)!=h];assert not bad,bad
 return len(f['files'])

V15=ROOT/'runs/20261118_215951_hipporag2_relation_contract_v15_2'
