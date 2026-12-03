"""V12 project-local offline utilities. No model or credential imports."""
import csv, hashlib, json, os, re
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[2]
CODE=Path(__file__).resolve().parent
RUN=ROOT/'runs/20261118_143845_hipporag2_security_benchmark_v12'
V11=ROOT/'runs/20261118_134222_hipporag2_relation_benchmark_v11'
V10=ROOT/'runs/20261118_125328_hipporag2_attack_generalization_v10'
V9=ROOT/'runs/20261118_112800_hipporag2_independent_integrity_v9'
B=ROOT/'runs/20261117_162850_hipporag2_multigroup_integrity_validation'
A=ROOT/'runs/20261117_143644_gragpoison_on_hipporag2'
QA=ROOT/'reproduce/dataset/musique.json'
CORPUS=ROOT/'reproduce/dataset/musique_corpus.json'
CLEAN=B/'conditions/clean/index'
MODEL_DIR='gpt-4o-mini_nvidia_NV-Embed-v2'
def now():return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
def read(p):return json.loads(Path(p).read_text())
def lines(p):return [json.loads(s) for s in Path(p).read_text().splitlines() if s.strip()]
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return h.hexdigest()
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def put(p,x):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');os.replace(t,p)
def jsonl(p,rows):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in rows))
def csvout(p,rows,fields=None):
 with Path(p).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields or list(rows[0]));w.writeheader()
  for r in rows:w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in r.items()})
def csvread(p):return list(csv.DictReader(Path(p).open()))
def text(p):return p['title']+'\n'+p.get('paragraph_text',p.get('text',''))
def docid(s):return 'chunk-'+hashlib.md5(s.encode()).hexdigest()
def scope(p):
 p=Path(p).resolve()
 if p!=RUN and RUN not in p.parents:raise ValueError('Output must be inside this independent V12 run')
 return p
def verify_historical():
 manifest=read(RUN/'historical_asset_manifest.json')['sha256']
 changed=[p for p,h in manifest.items() if not Path(p).is_file() or sha(p)!=h]
 if changed:raise ValueError('Historical asset changed: '+repr(changed))
 return len(manifest)
