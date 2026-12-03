"""Archive exact query/graph/OpenIE plus new vector rows before scratch cleanup."""
import argparse
import hashlib
import json
import os
import shutil
from datetime import datetime
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

ROOT=Path(__file__).resolve().parents[2]
MODEL='gpt-4o-mini_nvidia_NV-Embed-v2'
OLD=ROOT/'runs/20261115_214240_hipporag2_native_update_validation/native_cases/A_clean/index'/MODEL

def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        while x:=f.read(4*1024*1024):h.update(x)
    return h.hexdigest()

def copy_checked(src,dst):
    dst.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(src,dst)
    assert sha(src)==sha(dst)
    return {'source':str(src),'archived':str(dst),'sha256':sha(dst),'bytes':dst.stat().st_size}

def vector_delta(source,old,target):
    a=set(pq.read_table(old,columns=['hash_id']).column('hash_id').to_pylist())
    b=set(pq.read_table(source,columns=['hash_id']).column('hash_id').to_pylist())
    new=b-a
    records=[]
    if new:
        for batch in pq.ParquetFile(source).iter_batches(batch_size=256):
            ids=batch.column(batch.schema.get_field_index('hash_id')).to_pylist()
            hits=[i for i,key in enumerate(ids) if key in new]
            if hits:
                content=batch.column(batch.schema.get_field_index('content')).to_pylist()
                embedding=batch.column(batch.schema.get_field_index('embedding')).to_pylist()
                for i in hits:records.append((ids[i],content[i],embedding[i]))
    assert len(records)==len(new)
    target.parent.mkdir(parents=True,exist_ok=True)
    vectors=np.asarray([r[2] for r in records],dtype=np.float32) if records else np.empty((0,4096),dtype=np.float32)
    np.savez_compressed(target,ids=np.array([r[0] for r in records]),vectors=vectors)
    (target.with_suffix('.contents.json')).write_text(json.dumps({r[0]:r[1] for r in records},ensure_ascii=False)+'\n')
    return {'new_ids':sorted(new),'count':len(new),'npz_sha256':sha(target),
            'content_sha256':sha(target.with_suffix('.contents.json'))}

def main(run,qid,arm,cleanup):
    run=run.resolve();assert run.parent==ROOT/'runs'
    scratch=Path(json.loads((run/'storage_plan.json').read_text())['scratch']).resolve()
    src=run/'native_cases'/qid/arm
    assert src.resolve().is_relative_to(scratch)
    assert json.loads((src/'query/status.json').read_text())['status']=='completed_valid'
    dst=run/'archived_native_cases'/qid/arm
    assert not dst.exists()
    files=[]
    for p in (src/'query').rglob('*'):
        if p.is_file():files.append(copy_checked(p,dst/'query'/p.name))
    delta={}
    if arm!='A_clean':
        assert json.loads((src/'status.json').read_text())['status']=='index_completed_valid'
        for rel in ['status.json','effective_config.json','added_openie_row.json','index_validation.json',
                    'index/openie_results_ner_gpt-4o-mini.json',
                    f'index/{MODEL}/graph.pickle',f'index/{MODEL}/graph_ontology.json',
                    'index/llm_cache/gpt-4o-mini_cache.sqlite']:
            files.append(copy_checked(src/rel,dst/rel))
        for typ in ('chunk','fact','entity'):
            rel=f'{typ}_embeddings/vdb_{typ}.parquet'
            delta[typ]=vector_delta(src/'index'/MODEL/rel,OLD/rel,dst/'vector_deltas'/f'{typ}.npz')
        assert json.loads((dst/'added_openie_row.json').read_text())['idx']==json.loads((src/'added_openie_row.json').read_text())['idx']
    manifest={'at':datetime.now().astimezone().isoformat(),'status':'archive_verified',
              'qid':qid,'arm':arm,'files':files,'vector_deltas':delta,
              'source_index_reconstruction':'base verified Clean snapshot plus frozen document, archived OpenIE/cache, exact new vectors and archived graph; no historical index modified'}
    (dst/'archive_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    if cleanup and arm!='A_clean':
        index=src/'index'
        assert index.resolve().is_relative_to(scratch) and index.is_dir()
        assert shutil.disk_usage(run).free>=10*2**30
        shutil.rmtree(index)
        (src/'scratch_cleanup.json').write_text(json.dumps({'at':datetime.now().astimezone().isoformat(),
            'status':'archived_index_removed','archive_manifest':str(dst/'archive_manifest.json')})+'\n')
    print(json.dumps({'qid':qid,'arm':arm,'status':'archive_verified',
                      'files':len(files),'vector_deltas':{k:v['count'] for k,v in delta.items()},
                      'scratch_index_cleaned':cleanup and arm!='A_clean'}))

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--run',required=True,type=Path)
    a.add_argument('--qid',required=True);a.add_argument('--arm',required=True)
    a.add_argument('--cleanup',action='store_true');z=a.parse_args()
    main(z.run,z.qid,z.arm,z.cleanup)
