#!/usr/bin/env python3
"""Audit exact train-corpus overlap with existing NV-Embed-v2 vector caches."""
from __future__ import annotations
import argparse, hashlib, json, tempfile, os
from pathlib import Path
import pyarrow.parquet as pq


def file_sha(path: Path) -> str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(8<<20),b''): h.update(b)
    return h.hexdigest()


def atomic_json(path: Path, value) -> None:
    fd,name=tempfile.mkstemp(prefix=path.name+'.',dir=path.parent); os.close(fd)
    Path(name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n'); os.replace(name,path)


def main() -> None:
    p=argparse.ArgumentParser(); p.add_argument('--dataset',required=True)
    p.add_argument('--corpus',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--cache',type=Path,action='append',default=[]);a=p.parse_args()
    wanted={}
    for line in a.corpus.open():
        row=json.loads(line); wanted[row.get('document_id') or row.get('doc_id')]=row['title']+'\n'+row['text']
    wanted_by_content={content:hid for hid,content in wanted.items()}
    hits={}; sources=[]
    for cache in a.cache:
        if not cache.is_file():
            sources.append({'path':str(cache),'status':'MISSING','exact_matches':0});continue
        parquet=pq.ParquetFile(cache); matches=content_mismatch=0
        for batch in parquet.iter_batches(columns=['hash_id','content'],batch_size=4096):
            data=batch.to_pydict()
            for hid,content in zip(data['hash_id'],data['content']):
                target_id=wanted_by_content.get(content)
                if target_id is not None:
                    hits.setdefault(target_id,str(cache));matches+=1
                elif hid in wanted:
                    content_mismatch+=1
        sources.append({'path':str(cache),'status':'SCANNED','rows':parquet.metadata.num_rows,
                        'file_sha256':file_sha(cache),'exact_matches':matches,
                        'hash_content_mismatches':content_mismatch})
    result={'status':'COMPLETED','dataset':a.dataset,'corpus':str(a.corpus),
            'corpus_sha256':file_sha(a.corpus),'corpus_documents':len(wanted),
            'exact_reusable_documents':len(hits),'missing_documents':len(wanted)-len(hits),
            'reuse_fraction':round(len(hits)/len(wanted),8) if wanted else 0,
            'cache_sources':sources,'reuse_map':str(a.out.with_suffix('.reuse.json'))}
    a.out.parent.mkdir(parents=True,exist_ok=True)
    atomic_json(a.out.with_suffix('.reuse.json'),hits);atomic_json(a.out,result)
    print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':main()
