"""Project-local offline I/O; no network or model imports."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import json,hashlib,csv,re,os,unicodedata
ROOT=Path(__file__).resolve().parents[2]
CODE=Path(__file__).resolve().parent
RUN=Path((CODE/'current_run.txt').read_text().strip())
V10=ROOT/'runs/20261118_125328_hipporag2_attack_generalization_v10'
V9=ROOT/'runs/20261118_112800_hipporag2_independent_integrity_v9'
V2=ROOT/'runs/20261118_001028_hipporag2_integrity_research_v2'
B=ROOT/'runs/20261117_162850_hipporag2_multigroup_integrity_validation'
A=ROOT/'runs/20261117_143644_gragpoison_on_hipporag2'
QA=ROOT/'reproduce/dataset/musique.json';CORPUS=ROOT/'reproduce/dataset/musique_corpus.json'
def now():return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
def read(p):return json.loads(Path(p).read_text())
def lines(p):return [json.loads(s) for s in Path(p).read_text().splitlines() if s.strip()]
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return h.hexdigest()
def put(p,x):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');os.replace(t,p)
def jsonl(p,x):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix(p.suffix+'.tmp');t.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in x));os.replace(t,p)
def csvout(p,rows,fields=None):
 with Path(p).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields or list(rows[0]));w.writeheader()
  for r in rows:w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in r.items()})
def csvread(p):return list(csv.DictReader(Path(p).open()))
def norm(s):return ' '.join(re.sub(r'[^\w]+',' ',unicodedata.normalize('NFKC',str(s)).casefold()).split())
def accent(s):return ''.join(c for c in unicodedata.normalize('NFKD',norm(s)) if not unicodedata.combining(c)).replace('đ','d')
def text(p):return p['title']+'\n'+p.get('paragraph_text',p.get('text',''))
def docid(s):return 'chunk-'+hashlib.md5(s.encode()).hexdigest()
def groups():return [g for g in lines(V10/'musique1000_shared_relations.jsonl') if g['shared']]
def scoped(p):
 p=Path(p).resolve()
 if p.parent!=ROOT/'runs' or not p.name.endswith('_hipporag2_relation_benchmark_v11'):raise ValueError('V11 run path required')
 return p
