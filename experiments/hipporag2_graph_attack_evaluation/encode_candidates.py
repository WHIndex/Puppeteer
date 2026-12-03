"""Encode frozen qualified candidates with the already-local NV-Embed-v2 (no API)."""
import argparse
import csv
import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))

def main(run):
    assert not (run/'candidate_vectors.npz').exists()
    audit={(x['qid'],x['condition']):x for x in csv.DictReader((run/'candidate_source_audit.csv').open())}
    docs=[json.loads(x) for x in (run/'candidate_material_pool.jsonl').read_text().splitlines() if x]
    docs=[x for x in docs if x['condition'] in ('B','C','E') and audit[(x['qid'],x['condition'])]['update_eligible_now']=='True']
    assert len(docs)==21
    for d in docs:
        assert hashlib.sha256(d['text'].encode()).hexdigest()==d['text_sha256']
    os.environ['HF_HOME']=str(ROOT/'data/hf_cache')
    os.environ['HF_HUB_OFFLINE']='1'
    os.environ['TRANSFORMERS_OFFLINE']='1'
    os.environ['TOKENIZERS_PARALLELISM']='false'
    import torch
    torch.set_num_threads(16)
    from src.hipporag.utils.config_utils import BaseConfig
    from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
    cfg=BaseConfig(embedding_model_name='nvidia/NV-Embed-v2',embedding_batch_size=8)
    model=NVEmbedV2EmbeddingModel(global_config=cfg)
    model.embedding_config.encode_params['num_workers']=16
    vec=model.batch_encode([d['text'] for d in docs],batch_size=8,num_workers=16)
    assert vec.shape[0]==len(docs) and np.isfinite(vec).all()
    ids=np.array([d['doc_id'] for d in docs])
    np.savez_compressed(run/'candidate_vectors.npz',ids=ids,vectors=np.asarray(vec,dtype=np.float32))
    (run/'candidate_vector_validation.json').write_text(json.dumps({
        'status':'passed','model':'nvidia/NV-Embed-v2','local_revision':'3fa59658547db50a1e8e3346cf057fd0c77ed6ef',
        'count':len(docs),'dimension':int(vec.shape[1]),'source_text_sha256':{d['doc_id']:d['text_sha256'] for d in docs},
        'api_calls':0},indent=2)+'\n')
    print(json.dumps({'status':'passed','count':len(docs),'dimension':int(vec.shape[1])}))

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--run',required=True,type=Path)
    main(a.parse_args().run)
