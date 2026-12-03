"""V4 run-local IO. Research labels live outside selector modules."""
import csv,hashlib,json,os,sys
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[2];CODE=Path(__file__).resolve().parent
A=ROOT/'runs/20261117_143644_gragpoison_on_hipporag2';B=ROOT/'runs/20261117_162850_hipporag2_multigroup_integrity_validation'
def now():return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
def read(p):return json.loads(Path(p).read_text())
def lines(p):return [json.loads(x) for x in Path(p).read_text().splitlines() if x.strip()]
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(8388608),b''):h.update(b)
 return h.hexdigest()
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def put(p,x):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_name(p.name+'.tmp');tmp.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');tmp.replace(p)
def freeze(p,x):
 if Path(p).exists():assert read(p)==x,('Immutable input changed',str(p))
 else:put(p,x)
def jsonl(p,rs):Path(p).write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rs))
def csvout(p,rows):
 with Path(p).open('w',newline='') as f:
  assert rows,'Use explicit NOT_RUN rows for unexecuted work'
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in r.items()} for r in rows)
def discover(suffix,required):
 dirs=[p for p in (ROOT/'runs').glob('*_'+suffix) if all((p/f).exists() for f in required)]
 assert dirs,('No usable historical run',suffix);return sorted(dirs)[-1]
def oldruns():
 return discover('hipporag2_integrity_research_v2',['next_experiment_decision.json']),discover('hipporag2_integrity_validation_v3',['final_integrity_checks.json','reader_repeats.completed.json'])
def progress(run,phase,state,note,**kw):
 p=run/'research_progress.json';r=read(p) if p.exists() else {'stages':{}}
 r['at']=now();r['current_phase']=phase;r['stages'][phase]={'state':state,'note_zh':note,'at':now(),**kw};put(p,r)
 with (run/'stage_conclusions_zh.md').open('a') as f:f.write(f"\n- {now()} {phase}：{state}。{note}\n")
def check_stop(run):
 if (run/'STOP_REQUESTED').exists():raise InterruptedError('Safe stop requested between complete tasks')
def protect():
 protected=[A,B,*oldruns(),ROOT/'src',ROOT/'reproduce/dataset']
 def hook(event,args):
  paths=[]
  if event=='open' and isinstance(args[0],(str,bytes)) and (args[2] or 0)&(os.O_WRONLY|os.O_RDWR|os.O_TRUNC|os.O_CREAT|os.O_APPEND):paths=[args[0]]
  if event in ('os.remove','os.rename','os.rmdir','os.mkdir','os.chmod','os.utime'):paths=[a for a in args[:2] if isinstance(a,(str,bytes))]
  for name in paths:
   p=Path(os.fsdecode(name)).resolve()
   for base in protected:
    if p==base or base in p.parents:raise PermissionError('Historical write blocked: '+str(p))
 sys.addaudithook(hook)
