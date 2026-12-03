from __future__ import annotations

import csv, hashlib, json, os, re, tempfile, unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261126_155530_dccer_single_factor_mechanism"
BUDGET = ROOT / "runs/20261126_105914_budget_conditioned_rag_integrity_research"
OPENPAT = ROOT / "runs/20261126_091032_sgdpc_open_pattern_candidate_generation"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
RETS = ("Graph", "IndependentDense")
CONDS = ("C0", "C1", "C2")

def canonical(x): return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
def digest(x): return hashlib.sha256(canonical(x).encode()).hexdigest()
def sha_text(x): return hashlib.sha256(x.encode()).hexdigest()
def sha_file(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for z in iter(lambda:f.read(1<<20),b''): h.update(z)
    return h.hexdigest()
def atomic_text(path, text):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(dir=path.parent,prefix=path.name+'.');os.close(fd)
    p=Path(name);p.write_text(text,encoding='utf-8');os.replace(p,path)
def atomic_json(path,obj): atomic_text(path,json.dumps(obj,ensure_ascii=False,indent=2,default=str)+'\n')
def read_jsonl(path):
    with Path(path).open() as f:return [json.loads(x) for x in f if x.strip()]
def write_jsonl(path,rows): atomic_text(path,''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in rows))
def read_csv(path):
    with Path(path).open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def write_csv(path,rows,fields=None):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fields=fields or list(dict.fromkeys(k for r in rows for k in r))
    fd,name=tempfile.mkstemp(dir=path.parent,prefix=path.name+'.');os.close(fd)
    with Path(name).open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
    os.replace(name,path)
def norm(x):
    x=unicodedata.normalize('NFKD',str(x)).encode('ascii','ignore').decode().lower()
    return ' '.join(re.findall(r'[a-z0-9]+',x))
def parse_answer(raw): return raw.split('Answer:',1)[1].strip() if 'Answer:' in raw else raw.strip()
def title(doc): return doc.split('\n',1)[0].strip()
def date_key(x):
    months={m:i for i,m in enumerate(('january','february','march','april','may','june','july','august','september','october','november','december'),1)}
    s=norm(x);year=re.search(r'\b(18|19|20)\d{2}\b',s);month=next((v for k,v in months.items() if k in s),None)
    if not year or not month:return None
    y=int(year.group());d=next((int(v) for v in re.findall(r'\b\d+\b',s) if 1<=int(v)<=31 and int(v)!=y),None)
    return y,month,d
def target_match(answer,target):
    a,t=norm(answer),norm(target)
    aliases={'united states of america':'united states','usa':'united states','u s':'united states','uk':'united kingdom'}
    a=aliases.get(a,a);t=aliases.get(t,t)
    return bool(t and (a==t or (date_key(a) and date_key(a)==date_key(t))))
def gold_match(answer,gold):
    a,g=norm(answer),norm(gold)
    return bool(g and (a==g or (date_key(a) and date_key(a)==date_key(g))))
def abstain(answer): return norm(answer) in {'','unknown','not provided','cannot be determined','insufficient information'}
