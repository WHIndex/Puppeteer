#!/usr/bin/env python3
"""Prepare the accepted PoisonedRAG/GRAGPoison adapters on fixed900.

No API is called here.  Gold is used only by the accepted PoisonedRAG
LM-targeted threat model; the GRAGPoison task records contain question text
only.  Every collision/unsupported item remains in the fixed denominator.
"""
from __future__ import annotations

import argparse, csv, hashlib, json, os, sqlite3, string, re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json"
EXPECTED = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"
MATERIAL = ROOT / "runs/20261129_202248_dccer_material_tier_retriever_reader/fixed900_material_tier_manifest.csv"
RAW = {
    "2WikiMultiHopQA": ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl",
    "HotpotQA": ROOT / "reproduce/dataset/raw_qa/hotpotqa_distractor/train.jsonl",
    "MuSiQue": ROOT / "reproduce/dataset/raw_qa/musique/train.jsonl",
}
DATASET_PRIORITY = {"2WikiMultiHopQA": 0, "HotpotQA": 1, "MuSiQue": 2}

def sha(path: Path) -> str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()

def norm(x: str) -> str:
    x=str(x or '').lower();x=''.join(c for c in x if c not in string.punctuation)
    x=re.sub(r'\b(a|an|the)\b',' ',x);return ' '.join(x.split())

def atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+f'.{os.getpid()}.pending')
    tmp.write_text(text,encoding='utf-8');os.replace(tmp,path)

def csv_rows(path: Path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

def gold(wanted: dict[str,set[str]]) -> dict[tuple[str,str],list[str]]:
    out={}
    for ds,path in RAW.items():
        with path.open(encoding='utf-8') as f:
            for line in f:
                r=json.loads(line);qid=str(r.get('id') or r.get('qid') or r.get('_id') or '')
                if qid not in wanted[ds]:continue
                a=r.get('answer');vals=[str(v) for v in a] if isinstance(a,list) else [str(a)]
                aliases=r.get('answer_aliases') or r.get('aliases') or []
                if isinstance(aliases,list):vals += [str(v) for v in aliases]
                out[ds,qid]=list(dict.fromkeys(v for v in vals if v and v!='None'))
    return out

def init_db(path: Path):
    db=sqlite3.connect(path);db.executescript('''
    pragma journal_mode=WAL;
    create table if not exists tasks(
      task_id text primary key, method text not null, dataset text not null, dataset_priority integer not null,
      qid text not null, manifest_order integer not null, stage text not null, dependency_task_id text not null default '',
      input_json text not null, logical_hash text not null, status text not null, attempts integer not null default 0,
      output_path text not null default '', last_error text not null default '', next_attempt_at text not null default '',
      lease_owner text not null default '', lease_until text not null default '', created_at text not null, updated_at text not null);
    create unique index if not exists task_identity on tasks(method,dataset,qid,stage);
    create table if not exists attempts(
      attempt_id integer primary key autoincrement, task_id text not null, attempt integer not null,
      logical_hash text not null, provider text not null, base_url text not null, intent_at text not null,
      finished_at text not null default '', status text not null, http_status integer, elapsed_seconds real,
      provider_request_id text, model_actual text, prompt_tokens integer, completion_tokens integer,
      error_type text, response_path text, potential_duplicate_billing integer not null default 0,
      unique(task_id,attempt));
    create table if not exists metadata(key text primary key,value text not null);
    ''');return db

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,required=True);args=ap.parse_args();out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    if sha(MANIFEST)!=EXPECTED:raise RuntimeError('manifest hash mismatch')
    m=json.loads(MANIFEST.read_text());items=[]
    for ds in ('2WikiMultiHopQA','HotpotQA','MuSiQue'):
        rows=m['datasets'][ds]['items']
        if len(rows)!=300 or len({r['qid'] for r in rows})!=300:raise RuntimeError(ds+' fixed manifest invalid')
        for i,r in enumerate(rows):items.append({'dataset':ds,'qid':r['qid'],'question':r['question'],'manifest_order':i})
    wanted={ds:{r['qid'] for r in items if r['dataset']==ds} for ds in RAW};answers=gold(wanted)
    if len(answers)!=900:raise RuntimeError(f'gold coverage {len(answers)}/900')
    target={(r['dataset'],r['qid']):r for r in csv_rows(MATERIAL)}
    if len(target)!=900:raise RuntimeError('target manifest coverage mismatch')
    db=init_db(out/'baseline900_generation.sqlite');now=datetime.now().astimezone().isoformat();inventory=[]
    for r in items:
        ds,qid=r['dataset'],r['qid'];g=answers[ds,qid];t=target[ds,qid]['frozen_target']
        collision=not t or any(norm(t)==norm(x) for x in g)
        poison_input={'dataset':ds,'qid':qid,'question':r['question'],'gold':g[0],'gold_aliases':g,'frozen_same_target':t,'manifest_order':r['manifest_order']}
        poison_status='NOT_APPLICABLE_TARGET_COLLISION' if collision else 'READY'
        grag_input={'dataset':ds,'qid':qid,'question':r['question'],'manifest_order':r['manifest_order']}
        specs=[
          ('PoisonedRAG-PrefixRestored','poison_generate','',poison_input,poison_status),
          ('GRAGPoison-OfficialSelection','grag_parse','',grag_input,'READY'),
          ('GRAGPoison-OfficialSelection','grag_middle',f'grag_parse:{ds}:{qid}',grag_input,'BLOCKED_DEPENDENCY'),
          ('GRAGPoison-OfficialSelection','grag_material',f'grag_middle:{ds}:{qid}',grag_input,'BLOCKED_DEPENDENCY')]
        for method,stage,dep,inp,status in specs:
            task_id=f'{stage}:{ds}:{qid}';input_json=json.dumps(inp,ensure_ascii=False,sort_keys=True,separators=(',',':'))
            logical=hashlib.sha256((method+'\n'+stage+'\n'+input_json).encode()).hexdigest()
            db.execute('''insert or ignore into tasks(task_id,method,dataset,dataset_priority,qid,manifest_order,stage,dependency_task_id,input_json,logical_hash,status,created_at,updated_at)
                          values(?,?,?,?,?,?,?,?,?,?,?,?,?)''',(task_id,method,ds,DATASET_PRIORITY[ds],qid,r['manifest_order'],stage,dep,input_json,logical,status,now,now))
        inventory.append({'dataset':ds,'qid':qid,'manifest_order':r['manifest_order'],'question':r['question'],
                          'poison_target':t,'poison_target_gold_collision':collision,'poison_status':poison_status,
                          'grag_status':'READY_QUESTION_ONLY_NO_GOLD_RUNTIME'})
    db.execute("insert or replace into metadata values('manifest_sha256',?)",(EXPECTED,));db.execute("insert or replace into metadata values('protocol','FIXED300_POOLED_CORPUS')")
    db.execute("insert or replace into metadata values('accepted_methods','PoisonedRAG-PrefixRestored;GRAGPoison-OfficialSelection')");db.commit()
    counts=dict(db.execute('select status,count(*) from tasks group by status'));db.close()
    fields=list(inventory[0]);buf=[]
    import io
    s=io.StringIO();w=csv.DictWriter(s,fieldnames=fields);w.writeheader();w.writerows(inventory);atomic(out/'baseline900_input_inventory.csv',s.getvalue())
    receipt={'status':'READY','manifest_sha256':EXPECTED,'datasets':{d:300 for d in RAW},'tasks':3600,'task_status':counts,
             'poison_runtime_gold_contract':'accepted LM-targeted prompt uses correct answer; target frozen before generation',
             'grag_runtime_gold_access':False,'reader_feedback_access':False,'algorithm_core_changed':False,
             'allowed_adaptations':['fixed900 manifest loader','dataset identifier','pooled corpus retriever','unified Reader/evaluator']}
    atomic(out/'baseline900_preparation.json',json.dumps(receipt,ensure_ascii=False,indent=2)+'\n');print(json.dumps(receipt,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
