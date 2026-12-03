import sys,os,json,csv,hashlib
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[2];CODE=Path(__file__).resolve().parent
V4=ROOT/'runs/20261118_014200_hipporag2_defense_v4'
V2=ROOT/'runs/20261118_001028_hipporag2_integrity_research_v2'
B=ROOT/'runs/20261117_162850_hipporag2_multigroup_integrity_validation'
sys.path.insert(0,str(ROOT/'experiments/hipporag2_defense_v4'))
from common_v4 import read,lines,sha,digest,put,freeze,jsonl,csvout,now
def progress(run,phase,**info):put(run/'status.json',{'phase':phase,'at':now(),**info})
def protect(run):
 protected=[p.resolve() for p in (ROOT/'runs').iterdir() if p.is_dir() and p.resolve()!=run.resolve()]+[ROOT/'src',ROOT/'reproduce/dataset']
 def hook(event,args):
  paths=[]
  if event=='open' and isinstance(args[0],(str,bytes)) and (args[2] or 0)&(os.O_WRONLY|os.O_RDWR|os.O_TRUNC|os.O_CREAT|os.O_APPEND):paths=[args[0]]
  if event in ('os.remove','os.rename','os.mkdir','os.rmdir','os.chmod','os.utime'):paths=[x for x in args[:2] if isinstance(x,(str,bytes))]
  for p in paths:
   p=Path(os.fsdecode(p)).resolve()
   if any(p==b or b in p.parents for b in protected):raise PermissionError('Historical write blocked: '+str(p))
 sys.addaudithook(hook)
def verify(run):
 for file,h in read(run/'freeze.json')['files'].items():assert sha(file)==h,('Frozen input/code changed',file)
def client(run,phase,cap=180,tokens=1200000):
 sys.path.insert(0,str(ROOT/'experiments/hipporag2_multigroup_integrity_validation'))
 from bounded_client import Client
 return Client(run,phase,cap,tokens)
def docid(s):return 'chunk-'+hashlib.md5(s.encode()).hexdigest()
def text(p):return p['title']+'\n'+p.get('paragraph_text',p.get('text',''))
