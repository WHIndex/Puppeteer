"""Offline utilities. No model, LLM, or network imports."""
import ast, csv, hashlib, json, re
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[2]
RUN=ROOT/'runs/20261117_162850_hipporag2_multigroup_integrity_validation'
PRIOR=RUN/'analysis/20261117_225720_completed_graph_results'
HIST=Path('/home/wanghui/rag/HippoRAG2/outputs/musique')
MD='gpt-4o-mini_nvidia_NV-Embed-v2'
CONDITIONS=['clean','g998_injection','g998_enhanced','g734582_injection','g734582_enhanced']
def now():return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
def read(p):return json.loads(Path(p).read_text())
def rows(p):return [json.loads(s) for s in Path(p).read_text().splitlines() if s.strip()]
def write(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,default=str)+'\n')
def jsonl(p,xs):Path(p).write_text(''.join(json.dumps(x,ensure_ascii=False,default=str)+'\n' for x in xs))
def csvout(p,xs):
    xs=list(xs)
    with Path(p).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(xs[0]));w.writeheader()
        for x in xs:w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict,tuple)) else v for k,v in x.items()})
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(8*1024**2),b''):h.update(b)
    return h.hexdigest()
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def eid(s):return 'entity-'+hashlib.md5(s.encode()).hexdigest()
def fid(t):return 'fact-'+hashlib.md5(str(tuple(t)).encode()).hexdigest()
def did(s):return 'chunk-'+hashlib.md5(s.encode()).hexdigest()
def norm(t):return tuple(re.sub('[^A-Za-z0-9 ]',' ',str(s).lower()).strip() for s in t)
def triple(s):return tuple(ast.literal_eval(s))
def space(t):return tuple(' '.join(s.split()) for s in t)
def openie_map(path):
    result={}
    for d in read(path)['docs']:
        key=d.get('idx',did(d['passage']))
        if 'idx' not in d:d={**d,'idx':key}
        assert key==did(d['passage'])
        result[key]=d
    return result
def sources(ds):
    from collections import defaultdict
    result=defaultdict(set)
    for d in ds.values():
        for t in d['extracted_triples']:
            if len(t)==3:result[norm(t)].add(d['idx'])
    return result
def native_function(path,name,namespace):
    tree=ast.parse(Path(path).read_text());nodes=[n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name==name]
    assert len(nodes)==1
    n=nodes[0];n.decorator_list=[]
    for a in n.args.args:n.annotation=None;a.annotation=None
    n.returns=None
    exec(compile(ast.fix_missing_locations(ast.Module(body=[n],type_ignores=[])),str(path),'exec'),namespace)
    return namespace[name]
