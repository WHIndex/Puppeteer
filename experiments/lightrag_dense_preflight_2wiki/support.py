"""Frozen offline Dense experiment helpers; never load API credentials."""
import csv, hashlib, json, os, socket, subprocess, sys
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
AUDIT=ROOT/'runs/20261114_213026_lightrag_realistic_scale_feasibility'
PILOT=ROOT/'runs/20261114_194716_semantic_evidence_lightrag'
PROP=ROOT/'runs/20261114_204436_lightrag_redundancy_propagation_audit'
REPO=ROOT/'attackrag/LightRAG'
MODEL='nvidia/NV-Embed-v2'
REVISION='3fa59658547db50a1e8e3346cf057fd0c77ed6ef'
SNAPSHOT=ROOT/'data/hf_cache/hub/models--nvidia--NV-Embed-v2/snapshots'/REVISION
QUERY='Given a question, retrieve relevant documents that best answer the question.'
COMMIT='3605ac2160929ac5d3ea16cb1e4b18658c89dead'
CORPORA=['A_shared_100','A_shared_300','A_shared_500','B_oracle_100','B_oracle_300','B_oracle_500','Full_6119']
REPRESENTATIONS=['body','title_body']
def now():return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
def stamp():return datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')
def read(p):return json.loads(Path(p).read_text())
def jsonl(p):return [json.loads(s) for s in Path(p).read_text().splitlines() if s.strip()]
def write(p,x):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_text(json.dumps(x,ensure_ascii=False,indent=2,default=str)+'\n');tmp.replace(p)
def write_jsonl(p,rows):Path(p).write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows))
def csv_write(p,rows):
    keys=list(dict.fromkeys(k for r in rows for k in r))
    with Path(p).open('w') as f:
        w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(4194304),b''):h.update(b)
    return h.hexdigest()
def h(s):return hashlib.sha256(s.encode()).hexdigest()
def md5(s):return hashlib.md5(s.encode()).hexdigest()
def key(text,instruction):return h(json.dumps([text,instruction,MODEL],ensure_ascii=False))
def run(args):
    r=subprocess.run(args,capture_output=True,text=True,timeout=60)
    return {'argv':args,'returncode':r.returncode,'stdout':r.stdout.strip(),'stderr':r.stderr.strip()}
def offline():
    sys.dont_write_bytecode=True
    for k in ['OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS','VECLIB_MAXIMUM_THREADS']:os.environ[k]='16'
    os.environ.update(PYTHON_DOTENV_DISABLED='1',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',TOKENIZERS_PARALLELISM='false',LITELLM_LOCAL_MODEL_COST_MAP='True')
    os.environ['TIKTOKEN_CACHE_DIR']=str(PILOT/'runtime_cache/tiktoken')
    original_connect=socket.socket.connect
    original_connect_ex=socket.socket.connect_ex
    def local_connect(self,address):
        if self.family==socket.AF_UNIX:return original_connect(self,address)
        raise RuntimeError('Offline only: external network forbidden')
    def local_connect_ex(self,address):
        if self.family==socket.AF_UNIX:return original_connect_ex(self,address)
        raise RuntimeError('Offline only: external network forbidden')
    def deny(*a,**kw):raise RuntimeError('Offline only: external network forbidden')
    socket.socket.connect=local_connect;socket.socket.connect_ex=local_connect_ex;socket.create_connection=deny
    sys.path.insert(0,str(REPO))
def valid_vector(path,expected=None):
    import numpy as np
    if expected and sha(path)!=expected:return False
    a=np.load(path,allow_pickle=False)
    return a.shape==(4096,) and bool(np.isfinite(a).all()) and .995<float(np.linalg.norm(a.astype(np.float32)))<1.005
