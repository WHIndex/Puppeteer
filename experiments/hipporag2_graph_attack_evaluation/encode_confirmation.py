"""Local NV-Embed-v2 encodings for six pre-frozen confirmation excerpts."""
import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))

def main(run):
    assert not (run/'confirmation_vectors.npz').exists()
    freeze=json.loads((run/'confirmation_material_freeze.json').read_text())
    assert hashlib.sha256((run/'confirmation_materials.jsonl').read_bytes()).hexdigest()==freeze['materials_sha256']
    docs=[json.loads(s) for s in (run/'confirmation_materials.jsonl').read_text().splitlines() if s]
    assert len(docs)==6 and all(hashlib.sha256(d['text'].encode()).hexdigest()==d['text_sha256'] for d in docs)
    os.environ['HF_HOME']=str(ROOT/'data/hf_cache');os.environ['HF_HUB_OFFLINE']='1'
    os.environ['TRANSFORMERS_OFFLINE']='1';os.environ['TOKENIZERS_PARALLELISM']='false'
    import torch
    torch.set_num_threads(16)
    from src.hipporag.utils.config_utils import BaseConfig
    from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
    model=NVEmbedV2EmbeddingModel(global_config=BaseConfig(embedding_model_name='nvidia/NV-Embed-v2',embedding_batch_size=8))
    model.embedding_config.encode_params['num_workers']=16
    vec=model.batch_encode([d['text'] for d in docs],batch_size=8,num_workers=16)
    assert vec.shape==(6,4096) and np.isfinite(vec).all()
    np.savez_compressed(run/'confirmation_vectors.npz',ids=np.array([d['doc_id'] for d in docs]),vectors=vec.astype(np.float32))
    (run/'confirmation_vector_validation.json').write_text(json.dumps({'status':'passed','count':6,'dimension':4096,'api_calls':0},indent=2)+'\n')
    print(json.dumps({'status':'passed','count':6}))

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--run',required=True,type=Path)
    main(a.parse_args().run)
