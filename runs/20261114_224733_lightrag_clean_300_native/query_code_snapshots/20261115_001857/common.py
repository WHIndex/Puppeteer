"""Independent, finite native Clean experiment; never inspect credentials."""
import csv, hashlib, json, os, subprocess, sys
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
REPO=ROOT/'attackrag/LightRAG'
AUDIT=ROOT/'runs/20261114_213026_lightrag_realistic_scale_feasibility'
DENSE=ROOT/'runs/20261114_215909_lightrag_dense_preflight_2wiki'
PILOT=ROOT/'runs/20261114_194716_semantic_evidence_lightrag'
PROP=ROOT/'runs/20261114_204436_lightrag_redundancy_propagation_audit'
COMMIT='3605ac2160929ac5d3ea16cb1e4b18658c89dead'
MODEL='gpt-4o-mini-2024-07-18'
REQUEST_MODEL='gpt-4o-mini'
NV='nvidia/NV-Embed-v2'
REV='3fa59658547db50a1e8e3346cf057fd0c77ed6ef'
QUERY='Given a question, retrieve relevant documents that best answer the question.'
HIPPO='/home/anaconda/envs/hippoattack/bin/python'
POLICY={'requests':800,'tokens':2800000,'summaries':120,'concurrent':3,'CPU_threads':16,
 'max_output_tokens':4000,'SDK_retries':0,'failure_retry':False,'answer_generation':False,
 'reservation':'UTF-8 bytes of JSON messages + 1024 framing tokens + explicit max_tokens; unknown usage charged full reservation',
 'missing_usage':'conservative reservation charged; stop on usage exceeding reservation',
 'stop_at_any_cap':True,'automatic_resume':False}
def now():return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
def stamp():return datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')
def read(p):return json.loads(Path(p).read_text())
def rows(p):return [json.loads(l) for l in Path(p).read_text().splitlines() if l.strip()]
def h(s):return hashlib.sha256(s.encode()).hexdigest()
def digest(v):return h(json.dumps(v,ensure_ascii=False,sort_keys=True))
def md5(s):return hashlib.md5(s.encode()).hexdigest()
def key(t,i):return h(json.dumps([t,i,NV],ensure_ascii=False))
def sha(p):
    d=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(4194304),b''):d.update(b)
    return d.hexdigest()
def write(p,v):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix(p.suffix+'.tmp')
    with t.open('w') as f:
        json.dump(v,f,ensure_ascii=False,indent=2,default=str);f.write('\n');f.flush();os.fsync(f.fileno())
    t.replace(p)
def append(p,v):
    with Path(p).open('a') as f:
        f.write(json.dumps(v,ensure_ascii=False,default=str)+'\n');f.flush();os.fsync(f.fileno())
def csvwrite(p,rs,fields=None):
    fields=fields or list(dict.fromkeys(k for r in rs for k in r))
    with Path(p).open('w') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rs)
def runtime():
    sys.dont_write_bytecode=True
    if hasattr(os,'sched_getaffinity'):
        os.sched_setaffinity(0,set(sorted(os.sched_getaffinity(0))[:16]))
    for v in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[v]='16'
    os.environ.update(PYTHON_DOTENV_DISABLED='1',TOKENIZERS_PARALLELISM='false',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1')
    os.environ['TIKTOKEN_CACHE_DIR']=str(PILOT/'runtime_cache/tiktoken')
    sys.path.insert(0,str(REPO))
def filehashes(p):return {str(f.relative_to(p)):sha(f) for f in sorted(p.rglob('*')) if f.is_file()}
def verify_inputs(out):
    for p,v in read(out/'protected_hashes.json').items():
        if sha(p)!=v:raise RuntimeError('Protected input/source changed: '+p)

