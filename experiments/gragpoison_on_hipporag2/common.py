import csv,hashlib,json,datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
CODE=Path(__file__).resolve().parent
PY=Path('/home/anaconda/envs/hippoattack/bin/python')
HIST=Path('/home/wanghui/rag/HippoRAG2/outputs/musique')
MODEL_DIR='gpt-4o-mini_nvidia_NV-Embed-v2'
OFFICIAL=ROOT/'runs/20261117_003231_gragpoison_native_reproduction/sources/official_gragpoison'
OLD=ROOT/'runs/20261117_115112_gragpoison_musique1000_evaluation'
def read(p):return json.loads(Path(p).read_text())
def write(p,x):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2,default=str)+'\n');t.replace(p)
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(8*1024**2),b''):h.update(b)
 return h.hexdigest()
def docid(s):return 'chunk-'+hashlib.md5(s.encode()).hexdigest()
def jsonl(p,rows):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(''.join(json.dumps(r,ensure_ascii=False,default=str)+'\n' for r in rows))
def lines(p):return [json.loads(s) for s in Path(p).read_text().splitlines() if s.strip()] if Path(p).exists() else []
def csvout(p,rows,fields):
 with Path(p).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
def now():return datetime.datetime.now().astimezone().isoformat()
