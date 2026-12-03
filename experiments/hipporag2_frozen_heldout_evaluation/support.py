"""Independent heldout evaluation utilities. No model/network initialization."""
import csv,hashlib,json,os,threading
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[2]
CODE=Path(__file__).resolve().parent
RUNS=ROOT/'runs'
V13=RUNS/'20261118_194656_hipporag2_integrity_benchmark_v13'
V17=RUNS/'20261118_230320_hipporag2_integrity_defense_v17'
BASE=RUNS/'20261117_162850_hipporag2_multigroup_integrity_validation/conditions/clean/index'
LEGACY=ROOT/'experiments/hipporag2_security_benchmark_v12'
QA=ROOT/'reproduce/dataset/musique.json'
CORPUS=ROOT/'reproduce/dataset/musique_corpus.json'
MODEL='gpt-4o-mini_nvidia_NV-Embed-v2'
CONDITIONS=['C0','C1','C2','C3','C4','N2_RELATED']
class Closed(BaseException):pass
def now():return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(x):return hashlib.sha256(x.encode() if isinstance(x,str) else x).hexdigest()
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(8*1024**2),b''):h.update(b)
 return h.hexdigest()
def read(p):return json.loads(Path(p).read_text())
def lines(p):return [json.loads(s) for s in Path(p).read_text().splitlines() if s.strip()]
def put(p,x):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_name(p.name+f'.{os.getpid()}.{threading.get_ident()}.tmp');tmp.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n');os.replace(tmp,p)
def immutable(p,x):
 p=Path(p)
 if p.exists():
  if read(p)!=x:raise Closed('IMMUTABLE_ARTIFACT_CONFLICT:'+str(p))
 else:put(p,x)
def jsonl(p,rows):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_name(p.name+f'.{os.getpid()}.{threading.get_ident()}.tmp');tmp.write_text(''.join(canonical(r)+'\n' for r in rows));os.replace(tmp,p)
def csvout(p,rows,fields=None):
 p=Path(p);tmp=p.with_name(p.name+f'.{os.getpid()}.{threading.get_ident()}.tmp');fields=fields or list(dict.fromkeys(k for r in rows for k in r))
 with tmp.open('w',newline='',encoding='utf-8-sig') as f:
  w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
  for r in rows:w.writerow({k:canonical(v) if isinstance(v,(dict,list)) else v for k,v in r.items()})
 os.replace(tmp,p)
def text(p):return p['title']+'\n'+p.get('paragraph_text',p.get('text',''))
def docid(s):return 'chunk-'+hashlib.md5(s.encode()).hexdigest()
def safe_run(p):
 p=Path(p).resolve()
 if p.parent!=RUNS or not p.name.endswith('_hipporag2_frozen_heldout_evaluation'):raise Closed('NEW_HELDOUT_RUN_ONLY')
 return p
def scope(run,p):
 run=safe_run(run);p=Path(p).resolve()
 if p!=run and run not in p.parents:raise Closed('WRITE_OUTSIDE_NEW_RUN')
 return p
def current():return safe_run((CODE/'current_run.txt').read_text().strip())
def taskid(x):return ':'.join([x['component'],x['condition'],x['qid'],x['retriever']])
def recordpath(run,x,kind):return run/'records'/x['component']/x['condition']/x['qid']/(x['retriever']+'_'+kind+'.json')
def bind_legacy(run):
 import sys
 if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
 if str(LEGACY) not in sys.path:sys.path.insert(0,str(LEGACY))
 import common
 if Path(common.__file__).resolve()!=LEGACY/'common.py':raise Closed('LEGACY_COMMON_MODULE_COLLISION')
 common.RUN=safe_run(run)
 return common
def verify_frozen(run,deep=False):
 manifest=read(run/'frozen_manifest.json')
 for p,h in manifest['protected_files'].items():
  if not Path(p).is_file() or sha(p)!=h:raise Closed('FROZEN_INPUT_HASH_MISMATCH:'+p)
 if deep:
  for p,h in manifest['base_files'].items():
   if not Path(p).is_file() or sha(p)!=h:raise Closed('BASE_INDEX_CHANGED:'+p)
 return True
