#!/usr/bin/env python3
"""Build a query-independent 2Wiki closed corpus from every raw context.

The builder intentionally never reads answer, evidence, or supporting_facts.
Exact title+text identity is deduplicated through SQLite to keep memory bounded.
"""
from __future__ import annotations

import argparse, hashlib, json, os, sqlite3, tempfile, time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
RAW=ROOT/"reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"


def sha(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for b in iter(lambda:f.read(1<<20),b""): h.update(b)
    return h.hexdigest()


def build(out:Path):
    out.mkdir(parents=True,exist_ok=True); dbp=out/"corpus_dedup.sqlite"; corpus=out/"global_clean_corpus.jsonl"
    if dbp.exists(): dbp.unlink()
    db=sqlite3.connect(dbp); db.execute("pragma journal_mode=WAL"); db.execute("pragma synchronous=NORMAL")
    db.execute("create table docs(passage_sha text primary key,title text not null,text text not null,document_id text not null unique,first_row integer not null)")
    rows=contexts=0; started=time.time()
    with open(RAW,encoding="utf-8") as f:
        for rows,line in enumerate(f,1):
            x=json.loads(line); ctx=x.get("context",{}); titles=ctx.get("title",[]); sentences=ctx.get("sentences",[])
            for title,sents in zip(titles,sentences):
                # Match the project's historical passage contract exactly: a
                # title plus all context sentences joined by a single space.
                text=" ".join(str(s).strip() for s in sents if str(s).strip())
                passage=str(title)+"\n"+text; digest=hashlib.sha256(passage.encode()).hexdigest()
                did="chunk-"+hashlib.md5(passage.encode()).hexdigest(); contexts+=1
                db.execute("insert or ignore into docs values(?,?,?,?,?)",(digest,str(title),text,did,rows))
            if rows%2000==0: db.commit()
    db.commit(); unique=db.execute("select count(*) from docs").fetchone()[0]
    fd,tmp=tempfile.mkstemp(dir=out,prefix=corpus.name+"."); os.close(fd)
    with open(tmp,"w",encoding="utf-8") as f:
        for title,text,did in db.execute("select title,text,document_id from docs order by passage_sha"):
            f.write(json.dumps({"title":title,"text":text,"document_id":did},ensure_ascii=False)+"\n")
    os.replace(tmp,corpus); db.close()
    manifest={"status":"FROZEN","protocol":"GLOBAL_DATASET_CONTEXT_CLOSED_CORPUS_V1",
      "construction_rule":"all context documents from every row in raw 2Wiki train.jsonl; exact title+newline+space-joined-sentences deduplication; answer/evidences/supporting_facts never read",
      "raw_path":str(RAW),"raw_sha256":sha(RAW),"raw_qa_rows":rows,"context_instances":contexts,"unique_documents":unique,
      "corpus_path":str(corpus),"corpus_sha256":sha(corpus),"document_id":"chunk-md5(title+newline+text)",
      "contains_attack_documents":False,"gold_targeted_completion":False,"elapsed_seconds":time.time()-started}
    (out/"clean_corpus_rebuild_manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(manifest,ensure_ascii=False))


if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("--out",type=Path,required=True); a=p.parse_args(); build(a.out.resolve())
