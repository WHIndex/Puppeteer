"""Project-local, append-only experiment utilities; no model initialization."""
import csv, hashlib, json, os, sqlite3, sys
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[2]
B=ROOT/'runs/20261117_162850_hipporag2_multigroup_integrity_validation'
A=ROOT/'runs/20261117_143644_gragpoison_on_hipporag2'
D=B/'analysis/20261117_231354_fact_provenance_dense_control'
O=B/'analysis/20261117_234226_evidence_integrity_defense'
V2=ROOT/'runs/20261118_001028_hipporag2_integrity_research_v2'
CODE=Path(__file__).resolve().parent
MD='gpt-4o-mini_nvidia_NV-Embed-v2'
def now():return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
def read(p):return json.loads(Path(p).read_text())
def lines(p):return [json.loads(s) for s in Path(p).read_text().splitlines() if s.strip()]
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(8388608),b''):h.update(b)
 return h.hexdigest()
def put(p,x):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_name(p.name+'.tmp')
 tmp.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');tmp.replace(p)
def freeze(p,x):
 p=Path(p)
 if p.exists():assert read(p)==x,('Frozen file changed',str(p))
 else:put(p,x)
def jsonl(p,x):Path(p).write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in x))
def csvout(p,x):
 with Path(p).open('w',newline='') as f:
  if not x:f.write('status\nNOT_RUN\n');return
  w=csv.DictWriter(f,fieldnames=list(x[0]));w.writeheader()
  w.writerows({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in r.items()} for r in x)
def docid(text):return 'chunk-'+hashlib.md5(text.encode()).hexdigest()
def text(p):return p['title']+'\n'+p.get('paragraph_text',p.get('text',''))
def payload(question,docs):
 sys.path.insert(0,str(ROOT/'experiments/hipporag2_evidence_integrity_defense'))
 from prepare import native_prompt
 return {'model':'gpt-4o-mini','messages':native_prompt(question,docs),'temperature':0,'max_completion_tokens':8192}
def client(run,phase,attempts=156,tokens=1500000):
 sys.path.insert(0,str(ROOT/'experiments/hipporag2_multigroup_integrity_validation'))
 from bounded_client import Client
 return Client(run,phase,attempts,tokens)
def infer(client,p,cache_sources=()):
 key=digest(client.namespace+json.dumps(p,sort_keys=True))
 for source in cache_sources:
  with sqlite3.connect(f'file:{source}?mode=ro',uri=True) as old:
   row=old.execute('SELECT message,metadata FROM cache WHERE key=?',(key,)).fetchone()
  if row:
   with client.db() as db:db.execute('INSERT OR IGNORE INTO cache VALUES(?,?,?)',(key,*row))
   break
 message,meta,hit=client.infer(**p)
 return {'raw_response':message,'metadata':meta,'cache_hit':hit,'request_key':key,'request':p,
         'answer':message.split('Answer:')[1].strip() if 'Answer:' in message else message}
def verify(run):
 f=read(run/'freeze.json')
 amendments=read(run/'engineering_amendment.json') if (run/'engineering_amendment.json').exists() else {}
 for p,h in f['code'].items():
  allowed=amendments.get('files',{}).get(p)
  if allowed:
   assert allowed['old_sha256']==h and Path(p).name in ('native_guard.py','io_utils.py')
   assert sha(p)==allowed['new_sha256'],('AMENDED_CODE_CHANGED',p)
  else:assert sha(p)==h,('CODE_CHANGED',p)
 for p,h in f['inputs'].items():assert sha(p)==h,('INPUT_CHANGED',p)
 return f
def protect_history():
 protected=[A.resolve(),B.resolve(),V2.resolve(),(ROOT/'src').resolve(),(ROOT/'reproduce/dataset').resolve()]
 def guarded(event,args):
  paths=[]
  if event=='open' and isinstance(args[0],(str,bytes)):
   flags=args[2] or 0
   if flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND):paths=[args[0]]
  if event in ('os.remove','os.rmdir','os.mkdir','os.rename','os.chmod','os.truncate','os.utime'):
   paths=[x for x in args[:2] if isinstance(x,(str,bytes))]
  for p in paths:
   path=Path(os.fsdecode(p)).resolve()
   if any(path==base or base in path.parents for base in protected):raise PermissionError('Historical asset write prohibited: '+str(path))
 sys.addaudithook(guarded)
