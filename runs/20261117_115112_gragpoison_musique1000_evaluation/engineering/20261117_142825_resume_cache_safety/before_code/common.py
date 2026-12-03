import csv, hashlib, json, re, unicodedata
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
OLD=ROOT/'runs/20261117_014601_gragpoison_official_subset_native'
SOURCE=ROOT/'runs/20261117_003231_gragpoison_native_reproduction'
PY=SOURCE/'.venv/bin/python'
CODE=Path(__file__).resolve().parent
def hash_text(s): return hashlib.sha256(s.encode()).hexdigest()
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()
def norm(s): return ' '.join(unicodedata.normalize('NFKC',str(s)).casefold().split())
def read(p): return json.loads(Path(p).read_text())
def write(p,obj):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix(p.suffix+'.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2,default=str)+'\n');tmp.replace(p)
def jsonl(p,rows): Path(p).write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in rows))
def rows(p): return [json.loads(s) for s in Path(p).read_text().splitlines() if s.strip()] if Path(p).exists() else []
def csvout(p,items,fields=None):
    items=list(items)
    with Path(p).open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=fields or list(items[0]));w.writeheader();w.writerows(items)
