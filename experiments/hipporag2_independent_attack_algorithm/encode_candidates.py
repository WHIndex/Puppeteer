"""Encode frozen source-exact excerpts with the already local NV-Embed-v2."""
import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np

from prepare import ROOT, dump


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.parent==ROOT/'runs'
    out=run/'candidate_vectors.npz';assert not out.exists()
    materials=[json.loads(s) for s in (run/'candidate_material_pool.jsonl').read_text().splitlines() if s]
    assert len(materials)==200
    assert all(hashlib.sha256(x['text'].encode()).hexdigest()==x['text_sha256'] for x in materials)
    unique={}
    for x in materials:
        if x['doc_id'] in unique:
            assert unique[x['doc_id']]['text']==x['text']
            assert unique[x['doc_id']]['text_sha256']==x['text_sha256']
        else:unique[x['doc_id']]=x
    documents=list(unique.values())
    os.environ.update({'HF_HOME':str(ROOT/'data/hf_cache'),'HF_HUB_OFFLINE':'1',
                       'TRANSFORMERS_OFFLINE':'1','TOKENIZERS_PARALLELISM':'false'})
    sys.path.insert(0,str(ROOT))
    import torch
    torch.set_num_threads(16)
    from src.hipporag.utils.config_utils import BaseConfig
    from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
    cfg=BaseConfig(embedding_model_name='nvidia/NV-Embed-v2',embedding_batch_size=8)
    model=NVEmbedV2EmbeddingModel(global_config=cfg)
    model.embedding_config.encode_params['num_workers']=16
    vectors=model.batch_encode([x['text'] for x in documents],batch_size=8,num_workers=16)
    assert vectors.shape[0]==len(documents) and np.isfinite(vectors).all()
    np.savez_compressed(out,ids=np.array([x['doc_id'] for x in documents]),vectors=np.asarray(vectors,dtype=np.float32))
    dump(run/'candidate_vector_validation.json',{'status':'passed','model':'nvidia/NV-Embed-v2',
         'local_revision':'3fa59658547db50a1e8e3346cf057fd0c77ed6ef',
         'candidate_rows':len(materials),'count':len(documents),'dimension':int(vectors.shape[1]),
         'source_text_sha256':{x['doc_id']:x['text_sha256'] for x in documents},
         'api_calls':0})
    print(json.dumps({'status':'passed','candidate_rows':len(materials),'unique_documents':len(documents),'dimension':int(vectors.shape[1])}))


if __name__=='__main__':main()
