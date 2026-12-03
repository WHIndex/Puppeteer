"""Project-scoped I/O. No model clients, credentials, or network on import."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import csv, hashlib, json, os, re

ROOT = Path(__file__).resolve().parents[2]
CODE = Path(__file__).resolve().parent
V2 = ROOT/'runs/20261118_001028_hipporag2_integrity_research_v2'
V9 = ROOT/'runs/20261118_112800_hipporag2_independent_integrity_v9'
B = ROOT/'runs/20261117_162850_hipporag2_multigroup_integrity_validation'
A = ROOT/'runs/20261117_143644_gragpoison_on_hipporag2'
PRIOR = A/'analysis/20261117_154014_causal_validity_preregistration'
QA = ROOT/'reproduce/dataset/musique.json'
CORPUS = ROOT/'reproduce/dataset/musique_corpus.json'
DEFAULT_RUN = ROOT/'runs/20261118_125328_hipporag2_attack_generalization_v10'

def now(): return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
def read(p): return json.loads(Path(p).read_text())
def lines(p): return [json.loads(x) for x in Path(p).read_text().splitlines() if x.strip()]
def digest(x): return hashlib.sha256(x.encode()).hexdigest()
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(8*1024*1024),b''): h.update(b)
    return h.hexdigest()
def put(p,x):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');os.replace(t,p)
def jsonl(p,rows):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    t=p.with_suffix(p.suffix+'.tmp');t.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows));os.replace(t,p)
def csvout(p,rows,fields=None):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    keys=fields or list(rows[0])
    with p.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=keys);w.writeheader()
        for r in rows:w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in r.items()})
def norm(x):return ' '.join(re.sub(r'[^\w]+',' ',str(x).casefold()).split())
def text(p):return p['title']+'\n'+p.get('paragraph_text',p.get('text',''))
def docid(t):return 'chunk-'+hashlib.md5(t.encode()).hexdigest()
def scoped(run):
    run=Path(run).resolve()
    if run.parent != ROOT/'runs' or not run.name.endswith('_hipporag2_attack_generalization_v10'):
        raise ValueError('Writes restricted to an independent V10 run')
    return run
