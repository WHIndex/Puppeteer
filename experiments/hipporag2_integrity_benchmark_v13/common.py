"""Project-local, offline-only V13 utilities."""
import csv,hashlib,json,os,re
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[2];CODE=Path(__file__).resolve().parent
V11=ROOT/'runs/20261118_134222_hipporag2_relation_benchmark_v11'
V124=ROOT/'runs/20261118_174223_hipporag2_attack_evidence_readiness_v12_4'
V125=ROOT/'runs/20261118_175835_hipporag2_matched_controls_v12_5'
V126=ROOT/'runs/20261118_183922_hipporag2_native_controls_v12_6'
QA=ROOT/'reproduce/dataset/musique.json';CORPUS=ROOT/'reproduce/dataset/musique_corpus.json'
def now():return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
def read(p):return json.loads(Path(p).read_text())
def lines(p):return [json.loads(s) for s in Path(p).read_text().splitlines() if s.strip()]
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(8*1024**2),b''):h.update(b)
 return h.hexdigest()
def put(p,x):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');os.replace(t,p)
def jsonl(p,rows):Path(p).write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in rows))
def csvout(p,rows,fields=None):
 with Path(p).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields or list(rows[0]));w.writeheader()
  for r in rows:w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in r.items()})
def csvread(p):return list(csv.DictReader(Path(p).open()))
def text(p):return p['title']+'\n'+p.get('paragraph_text',p.get('text',''))
def docid(s):return 'chunk-'+hashlib.md5(s.encode()).hexdigest()
def norm(s):return re.sub(r'\s+',' ',re.sub(r'[^\w\s]',' ',s.lower())).strip()
def current():return Path((CODE/'current_run.txt').read_text().strip())
