"""Freeze outcome-independent30 and export immutable entity vectors only."""
import hashlib,json,time
import numpy as np
import pandas as pd
from .native_common import *

def main():
 OUT.mkdir(parents=True,exist_ok=True);(OUT/'logs').mkdir(exist_ok=True)
 rows=[r for r in read_jsonl(SOURCE/'dccer_300_materials.jsonl') if r['condition']=='C2']
 selected=sorted(rows,key=lambda r:hashlib.sha256(('NATIVE_COW_30_V1\n'+r['qid']).encode()).hexdigest())[:30]
 selected=sorted(selected,key=lambda r:r['qid'])
 path=OUT/'frozen_30_manifest.json'
 manifest={'sampling':'smallest SHA256(NATIVE_COW_30_V1 + newline + QID), eligible frozen V5 material scope before reading answers',
  'qids':[r['qid'] for r in selected],'questions':selected,'condition':'C2','eligible_pool_n':len(rows),'n':30,
  'source_material_sha256':sha(SOURCE/'dccer_300_materials.jsonl'),'source_algorithm_sha256':sha(SOURCE/'dccer_algorithm_freeze.json'),
  'selection_used_answers':False,'gold_access':False,'created_at':time.strftime('%Y-%m-%dT%H:%M:%S%z')}
 if path.exists():assert json.loads(path.read_text())['qids']==manifest['qids']
 else:atomic_json(path,manifest)
 metadata=OUT/'entity_vectors_manifest.json'
 if metadata.exists():return
 source=BASE/'entity_embeddings/vdb_entity.parquet'
 if not source.exists():
  matches=list(BASE.rglob('vdb_entity.parquet'));assert len(matches)==1;source=matches[0]
 table=pd.read_parquet(source);vectors=np.stack(table['embedding'].values).astype(np.float32,copy=False)
 np.save(OUT/'clean_entity_vectors.npy',vectors)
 atomic_json(OUT/'clean_entities.json',{'ids':table['hash_id'].tolist(),'texts':table['content'].tolist()})
 atomic_json(metadata,{'status':'COMPLETED','count':len(table),'shape':list(vectors.shape),'source':str(source),'source_sha256':sha(source),
  'vectors_sha256':sha(OUT/'clean_entity_vectors.npy'),'entities_sha256':sha(OUT/'clean_entities.json'),'read_only_source':True,'new_embeddings':0})

if __name__=='__main__':main()
