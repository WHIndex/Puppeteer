import csv,hashlib,json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
A=ROOT/'runs/20261117_143644_gragpoison_on_hipporag2'
B=ROOT/'runs/20261117_162850_hipporag2_multigroup_integrity_validation'
PRIOR=A/'analysis/20261117_154014_causal_validity_preregistration'
D=B/'analysis/20261117_231354_fact_provenance_dense_control'
OLD=B/'analysis/20261117_234226_evidence_integrity_defense'
def read(p):return json.loads(Path(p).read_text())
def lines(p):return [json.loads(l) for l in Path(p).read_text().splitlines() if l.strip()]
def dump(p,x):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def jsonl(p,x):Path(p).write_text(''.join(json.dumps(v,ensure_ascii=False)+'\n' for v in x))
def csvout(p,rows):
 with Path(p).open('w',newline='') as f:
  if not rows:f.write('status\nNOT_RUN\n');return
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows([{k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in r.items()} for r in rows])
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(8388608),b''):h.update(b)
 return h.hexdigest()
def digest(x):return hashlib.sha256(x.encode()).hexdigest()
def norm(x):return ' '.join(re.sub(r'[^\w]+',' ',str(x).lower()).split())
def docid(t):return 'chunk-'+hashlib.md5(t.encode()).hexdigest()
def text(p):return p['title']+'\n'+p.get('paragraph_text',p.get('text',''))
