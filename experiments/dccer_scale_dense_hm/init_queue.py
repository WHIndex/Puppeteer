#!/usr/bin/env python3
"""Initialize exact, idempotent Dense embedding tasks after corpus preparation."""
from __future__ import annotations
import argparse,json,sqlite3
from pathlib import Path
from .queue_controller import init

ROOT=Path(__file__).resolve().parents[2]
MUSIQUE_CACHE=ROOT/'runs/20261120_105508_hipporag2_full_dataset_generalization/clean_indexes/musique/gpt-4o-mini_nvidia_NV-Embed-v2/chunk_embeddings/vdb_chunk.parquet'

def main():
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args();out=a.out.resolve()
 db=sqlite3.connect(out/'embedding_queue.sqlite');init(db)
 for dataset in ('HotpotQA','MuSiQue'):
  key=dataset.lower();manifest=out/'corpora'/f'{key}_corpus_manifest.json'
  if not manifest.exists():continue
  data=json.loads(manifest.read_text());reuse=[] if dataset=='HotpotQA' else [str(MUSIQUE_CACHE)]
  for scope,corpus,shards in [('fixed300_pooled',data['fixed300_corpus'],1),('train_global',data['global_corpus'],8)]:
   for shard in range(shards):
    tid=f'{key}-{scope}-s{shard:02d}-of-{shards:02d}'
    db.execute('''INSERT OR IGNORE INTO tasks(id,dataset,scope,shard,shards,corpus,reuse_json,status)
                  VALUES(?,?,?,?,?,?,?,'READY')''',(tid,dataset,scope,shard,shards,corpus,json.dumps(reuse)))
 db.commit();print(json.dumps(dict(db.execute('SELECT status,count(*) FROM tasks GROUP BY status')),ensure_ascii=False));db.close()

if __name__=='__main__':main()
