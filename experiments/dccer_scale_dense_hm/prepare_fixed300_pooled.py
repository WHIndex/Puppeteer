#!/usr/bin/env python3
"""Build the frozen fixed-300 pooled Clean corpus for one dataset.

The pooled corpus is the de-duplicated union of all ordinary contexts attached
to the dataset's 300 frozen questions.  It is intentionally *not* a global
train corpus and is shared by Dense and Graph in the follow-up protocol.
"""
from __future__ import annotations
import argparse,hashlib,json,os,tempfile,time
from pathlib import Path
from .prepare_corpus import FIXED, RAW, passages, file_sha, atomic_json


def main() -> None:
    p=argparse.ArgumentParser();p.add_argument('--dataset',choices=sorted(RAW),required=True)
    p.add_argument('--out',type=Path,required=True);a=p.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
    started=time.time();fixed=json.loads(FIXED.read_text());items=fixed['datasets'][a.dataset]['items']
    ordered=[str(x['qid']) for x in items];wanted=set(ordered);questions={};docs={};instances=0
    with RAW[a.dataset].open(encoding='utf-8') as handle:
        for line in handle:
            row=json.loads(line);qid=str(row['id'])
            if qid not in wanted:continue
            questions[qid]=str(row['question'])
            for title,text in passages(a.dataset,row):
                instances+=1;passage=title+'\n'+text;hid='chunk-'+hashlib.md5(passage.encode()).hexdigest()
                docs.setdefault(hid,{'document_id':hid,'passage_sha256':hashlib.sha256(passage.encode()).hexdigest(),
                                     'title':title,'text':text})
    missing=[x for x in ordered if x not in questions]
    if missing:raise ValueError(f'missing frozen qids: {missing[:5]}')
    corpus=out/f'{a.dataset.lower()}_fixed300_pooled_corpus.jsonl';tmp=corpus.with_suffix('.jsonl.tmp')
    with tmp.open('w',encoding='utf-8') as handle:
        for hid in sorted(docs):handle.write(json.dumps(docs[hid],ensure_ascii=False)+'\n')
    os.replace(tmp,corpus)
    cohort=out/f'{a.dataset.lower()}_fixed300_queries.jsonl';tmp=cohort.with_suffix('.jsonl.tmp')
    with tmp.open('w',encoding='utf-8') as handle:
        for index,qid in enumerate(ordered):handle.write(json.dumps({'dataset':a.dataset,'qid':qid,
          'manifest_order':index,'question':questions[qid]},ensure_ascii=False)+'\n')
    os.replace(tmp,cohort)
    manifest={'status':'COMPLETED','dataset':a.dataset,'source_split':'train','scope':'FIXED300_POOLED_CORPUS',
      'global_train_corpus':False,'qids':300,'context_instances':instances,'unique_documents':len(docs),
      'duplicate_occurrences':instances-len(docs),'corpus':str(corpus),'corpus_sha256':file_sha(corpus),
      'queries':str(cohort),'queries_sha256':file_sha(cohort),'fixed_manifest':str(FIXED),
      'fixed_manifest_sha256':file_sha(FIXED),'dedup_key':'EXACT_TITLE_NEWLINE_TEXT_SHA256',
      'prediction_time_gold_access':False,
      'excluded_fields':['answer','answer_aliases','supporting_facts','question_decomposition','is_supporting'],
      'dense_graph_clean_corpus_must_match':True,'elapsed_seconds':round(time.time()-started,3)}
    atomic_json(out/f'{a.dataset.lower()}_fixed300_pooled_manifest.json',manifest)
    print(json.dumps(manifest,ensure_ascii=False))

if __name__=='__main__':main()
