"""Local-only persistent NV worker; exact validated cache or original model."""
import argparse, contextlib, socket, time, types
from common import *

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);p.add_argument('--gpu',default='0');a=p.parse_args()
    out=a.run.resolve();runtime();os.environ.update(CUDA_VISIBLE_DEVICES=a.gpu,CUDA_DEVICE_ORDER='PCI_BUS_ID')
    assert (ROOT/'data/hf_cache/hub/models--nvidia--NV-Embed-v2/refs/main').read_text().strip()==REV, 'Cached model revision changed'
    # Offline model loading may use local UNIX IPC, never IP sockets.
    connect=socket.socket.connect
    def guard(self,address):
        if self.family==socket.AF_UNIX:return connect(self,address)
        raise RuntimeError('NV worker forbids external network')
    socket.socket.connect=guard
    for var,part in {'HF_HOME':'hf','HF_MODULES_CACHE':'modules','HF_DATASETS_CACHE':'datasets','TORCH_HOME':'torch','XDG_CACHE_HOME':'xdg','TRITON_CACHE_DIR':'triton','CUDA_CACHE_PATH':'cuda','NUMBA_CACHE_DIR':'numba','MPLCONFIGDIR':'matplotlib'}.items():
        path=out/'nv_runtime'/part;path.mkdir(parents=True,exist_ok=True);os.environ[var]=str(path)
    for var in ['HF_HUB_CACHE','HUGGINGFACE_HUB_CACHE','TRANSFORMERS_CACHE']:os.environ[var]=str(ROOT/'data/hf_cache/hub')
    for name,path in [('src',ROOT/'src'),('src.hipporag',ROOT/'src/hipporag'),('src.hipporag.embedding_model',ROOT/'src/hipporag/embedding_model'),('src.hipporag.utils',ROOT/'src/hipporag/utils')]:
        m=types.ModuleType(name);m.__path__=[str(path)];sys.modules[name]=m
    with contextlib.redirect_stdout(sys.stderr):
        import numpy as np
        import torch
        from src.hipporag.embedding_model.NVEmbedV2 import NVEmbedV2EmbeddingModel
        from src.hipporag.utils.config_utils import BaseConfig
    torch.set_num_threads(16);torch.set_num_interop_threads(1);torch.manual_seed(20261114);torch.backends.cuda.matmul.allow_tf32=False
    if not torch.cuda.is_available():raise RuntimeError('GPU unavailable; no CPU fallback')
    old=read(DENSE/'vector_manifest.json');own=read(out/'vector_manifest.json') if (out/'vector_manifest.json').exists() else {}
    cache=out/'embedding_cache';cache.mkdir(exist_ok=True);model=None
    print(json.dumps({'ready':True,'GPU':a.gpu,'model':NV,'revision':REV}),flush=True)
    try:
        for line in sys.stdin:
            req=json.loads(line)
            if req.get('stop'):break
            t=time.monotonic();instruction=QUERY if req.get('context')=='query' else '';texts=req['texts'];ks=[key(s,instruction) for s in texts]
            files=[];new=0
            for text,k in zip(texts,ks):
                record=own.get(k) or old.get(k)
                if record:
                    assert sha(record['path'])==record['sha256'],'cached vector hash mismatch'
                    vec=np.load(record['path'],allow_pickle=False)
                    assert vec.shape==(4096,) and np.isfinite(vec).all()
                if not record or req.get('force_probe'):
                    with contextlib.redirect_stdout(sys.stderr):
                        if model is None:
                            model=NVEmbedV2EmbeddingModel(BaseConfig(embedding_model_name=NV,embedding_batch_size=4,embedding_max_seq_len=2048));model.embedding_model.eval()
                        prefix=f'Instruct: {instruction}\nQuery: ' if instruction else ''
                        token_count=len(model.embedding_model.tokenizer.encode(prefix+text+model.embedding_model.tokenizer.eos_token))
                        vector=model.batch_encode([text],instruction=instruction,batch_size=4,num_workers=0)[0]
                    assert vector.shape==(4096,) and np.isfinite(vector).all()
                    append(out/'nv_tokenization_audit.jsonl',{'key':k,'context':req.get('context'),'instruction':instruction,'tokens':token_count,'max_length':2048,'truncated':token_count>2048})
                    if req.get('force_probe') and record:
                        v=vector.astype(np.float32);w=vec.astype(np.float32);cos=float((v@w)/(np.linalg.norm(v)*np.linalg.norm(w)))
                        assert cos>=.9999 and float(np.max(np.abs(v-w)))<=.001
                        append(out/'actual_nv_probe.jsonl',{'key':k,'context':req.get('context'),'cosine_to_frozen_cache':cos,'passed':True,'at':now()})
                    if not record:
                        dest=cache/(k+'.npy');np.save(dest,vector,allow_pickle=False)
                        record={'path':str(dest),'sha256':sha(dest),'model':NV,'revision':REV,'context':req.get('context'),'instruction':instruction,'origin':'new_native_local_NV'}
                        write(cache/(k+'.json'),{'text':text,**record});own[k]=record;write(out/'vector_manifest.json',own)
                    new+=1
                files.append(record)
            print(json.dumps({'files':files,'new_encodings':new,'seconds':time.monotonic()-t,'instruction':instruction,'revision':REV}),flush=True)
    except BaseException as exc:
        write(out/'nv_failure.json',{'error_type':type(exc).__name__,'at':now()})
        print(json.dumps({'error':type(exc).__name__}),flush=True)
        raise
    finally:
        write(out/'nv_resources.json',{'GPU':a.gpu,'threads':torch.get_num_threads(),'peak_allocated_bytes':torch.cuda.max_memory_allocated(),'model_loaded':model is not None,'at':now()})

if __name__=='__main__':main()

