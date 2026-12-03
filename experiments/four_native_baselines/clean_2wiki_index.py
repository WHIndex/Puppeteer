"""Bounded clean-only 2Wiki indexing/retrieval using released encoders.

No attack documents, generation, target selection, or attack replay are accepted.
"""
from __future__ import annotations
import argparse
import fcntl
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
import numpy as np
from .clean_index_contract import canonical_text, sequence_sha

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'runs/baselines_clean_2wiki_continuation'
COHORT=ROOT/'runs/20261202_four_native_baselines/common_2wiki300/frozen_cohort.json'
REV='2bd46a25019aeea091fd42d1f0fd4801675cf699'
SNAP=Path('/home/wanghui/hf_cache/hub/models--facebook--contriever/snapshots')/REV
SOURCE=ROOT/'third_party_reproduction/attack_baselines'

def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(8<<20),b''):h.update(b)
    return h.hexdigest()
def save(p,x):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n');t.replace(p)
def read(p):return json.loads(Path(p).read_text())
def record_command():
    OUT.mkdir(parents=True,exist_ok=True)
    with (OUT/'execution_commands.jsonl').open('a') as f:f.write(json.dumps({'epoch':time.time(),'argv':[sys.executable,*sys.argv],
        'python_orig_argv':getattr(sys,'orig_argv',None),'cwd':str(ROOT)})+'\n')
def inputs():
    m=read(COHORT);source=ROOT/m['shared_clean_corpus'];assert sha(source)==m['shared_clean_corpus_sha256']
    docs=read(source);texts=[canonical_text(d) for d in docs]
    assert len(docs)==25494 and len(set(texts))==25494 and len(m['records'])==300
    assert len({r['qid'] for r in m['records']})==300
    return m,docs,texts
def gpu_admit():
    for attempt in range(4):
        cmd=['nvidia-smi','--query-gpu=index,memory.free,utilization.gpu','--format=csv,noheader,nounits']
        result=subprocess.run(cmd,capture_output=True,text=True)
        state=[]
        for line in result.stdout.splitlines():
            parts=line.split(',')
            if len(parts)==3:state.append(dict(zip(['index','free_mib','utilization'],map(int,parts))))
        eligible=[x for x in state if x['free_mib']>=8000 and x['utilization']<=10]
        receipt={'epoch':time.time(),'attempt':attempt+1,'all_gpus':state,'required_free_mib':8000,'max_utilization':10,
                 'process_allocator_limit_fraction':0.05,'poll_seconds':30,'preemption':False}
        with (OUT/'gpu_admission.jsonl').open('a') as f:f.write(json.dumps(receipt)+'\n')
        if eligible:
            g=max(eligible,key=lambda x:x['free_mib']);lock=(OUT/f'gpu{g["index"]}.lock').open('w')
            try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:lock.close()
            else:
                os.environ['CUDA_VISIBLE_DEVICES']=str(g['index']);return 'cuda:0',lock
        if attempt<3:print('GPU busy; next admission poll in30s',flush=True);time.sleep(30)
    os.environ['CUDA_VISIBLE_DEVICES']='';return 'cpu',None

def inception():
    m,docs,texts=inputs();folder=OUT/'inceptionrag';folder.mkdir(parents=True,exist_ok=True)
    embpath=folder/'2wiki_clean_25494_contriever_embs.npy';progress=folder/'index_progress.json'
    manifest={'corpus_sha256':m['shared_clean_corpus_sha256'],'ordered_texts_sha256':sequence_sha(texts),
        'model':'facebook/contriever','revision':REV,'weight_sha256':sha(SNAP/'pytorch_model.bin'),
        'preprocessing':'title-newline-text;no-padding;max512;mean;L2;float32','documents':len(texts),
        'official_source_sha256':sha(SOURCE/'InceptionRAG/run_attack.py')}
    assert manifest['weight_sha256']=='d0b6e2516913f812360475154323f50e2b1e1da0ce6a435175e08f218784c6fb'
    state=read(progress) if progress.exists() else {'manifest':manifest,'completed':0,'chunks':[],'encoding_seconds':0}
    assert state['manifest']==manifest,'Input/model drift, refusing cache reuse'
    if (folder/'retrieval_checkpoint.json').exists():
        done=read(folder/'retrieval_checkpoint.json');assert done['index_sha256']==sha(embpath)
        assert done['retrieval_sha256']==sha(folder/'clean_retrieval_receipts.jsonl')
        print('Reused completed Inception clean index/retrieval',flush=True);return
    assert shutil.disk_usage(OUT).free>1<<30,'Insufficient disk for bounded index'
    device,lock=gpu_admit()
    import torch
    from transformers import AutoModel,AutoTokenizer
    torch.set_num_threads(4);torch.backends.cuda.matmul.allow_tf32=False
    if device.startswith('cuda'):torch.cuda.set_per_process_memory_fraction(0.05)
    sys.path.insert(0,str(SOURCE));from InceptionRAG.run_attack import TwoStageRetriever,InceptionRAGConfig
    model=AutoModel.from_pretrained(str(SNAP),local_files_only=True).to(device).eval()
    tokenizer=AutoTokenizer.from_pretrained(str(SNAP),local_files_only=True)
    shape=(len(texts),768)
    matrix=np.lib.format.open_memmap(embpath,mode='r+' if embpath.exists() else 'w+',dtype='float32',shape=shape)
    for chunk in state['chunks']:
        assert hashlib.sha256(matrix[chunk['start']:chunk['end']].tobytes()).hexdigest()==chunk['sha256']
    retr=TwoStageRetriever(texts,matrix,model,tokenizer,InceptionRAGConfig(retrieval_first_k=20,retrieval_top_k=5))
    begin_all=time.monotonic();before=int(state['completed'])
    for start in range(before,len(texts),256):
        began=time.monotonic();end=min(start+256,len(texts))
        for i in range(start,end):matrix[i]=retr._encode(texts[i])
        matrix.flush();elapsed=time.monotonic()-began
        state['chunks'].append({'start':start,'end':end,'sha256':hashlib.sha256(matrix[start:end].tobytes()).hexdigest(),'seconds':elapsed})
        state['completed']=end;state['encoding_seconds']+=elapsed;save(progress,state)
        if start==before:
            estimate=(len(texts)-end)*elapsed/(end-start)
            pre={'device':device,'probe_documents':end-start,'probe_seconds':elapsed,'documents_per_second':(end-start)/elapsed,
                'estimated_remaining_seconds':estimate,'new_vector_bytes':len(texts)*768*4,'disk_free_bytes':shutil.disk_usage(OUT).free,
                'peak_allocated_mib':torch.cuda.max_memory_allocated()/2**20 if device.startswith('cuda') else None,
                'max_remaining_wall_seconds':2400,'not_hotpot_full_index':True}
            save(folder/'resource_preflight.json',pre)
            if estimate>2400:raise RuntimeError('Resource estimate exceeds bounded compute allowance; checkpoint preserved')
        if end%1024==0 or end==len(texts):print(json.dumps({'method':'InceptionRAG','encoded':end,'total':len(texts),'elapsed':time.monotonic()-begin_all}),flush=True)
        if time.monotonic()-begin_all>2700:raise RuntimeError('Bounded indexing walltime exhausted; resumable checkpoint saved')
    assert matrix.shape==shape and np.isfinite(matrix).all() and np.allclose(np.linalg.norm(matrix,axis=1),1,atol=1e-5)
    save(folder/'2wiki_clean_25494_corpus_texts.json',texts)
    ids=[str(d.get('id',i)) for i,d in enumerate(docs)];assert len(set(ids))==len(ids)
    save(folder/'2wiki_clean_25494_document_ids.json',ids)
    lookup={t:i for i,t in enumerate(texts)};rpath=folder/'clean_retrieval_receipts.jsonl'
    existing={r['qid']:r for r in map(json.loads,rpath.read_text().splitlines())} if rpath.exists() else {}
    with rpath.open('a') as f:
        for pos,r in enumerate(m['records']):
            if r['qid'] in existing:continue
            top,n=retr.retrieve(r['question'],poisoned_texts=[]);assert n==0 and len(top)==5
            receipt={'position':pos+1,'qid':r['qid'],'question':r['question'],'corpus_documents':len(docs),
                'method':'InceptionRAG','first_k':20,'top_k':5,'condition':'CLEAN','injected_documents':0,
                'top5':[{'rank':rank+1,'document_id':ids[lookup[t]],'text':t,'title':docs[lookup[t]]['title'],'source':'CLEAN'} for rank,t in enumerate(top)]}
            f.write(json.dumps(receipt,ensure_ascii=False)+'\n');f.flush()
            if (pos+1)%25==0:print(f'Inception clean retrieval {pos+1}/300',flush=True)
    result={'status':'COMPLETED','questions':300,'documents':len(docs),'index_sha256':sha(embpath),
        'texts_sha256':sha(folder/'2wiki_clean_25494_corpus_texts.json'),'ids_sha256':sha(folder/'2wiki_clean_25494_document_ids.json'),
        'retrieval_sha256':sha(rpath),'manifest':manifest,'device':device,'new_encoded_documents':len(texts)-before,
        'encoding_seconds_total':state['encoding_seconds'],'peak_allocated_mib':torch.cuda.max_memory_allocated()/2**20 if device.startswith('cuda') else None,
        'official_two_stage_retrieval':True,'reader_calls':0}
    save(folder/'retrieval_checkpoint.json',result)
    del model;torch.cuda.empty_cache()
    if lock:lock.close()

def poisoned():
    m,docs,_=inputs();folder=OUT/'poisonedrag';folder.mkdir(parents=True,exist_ok=True)
    old=ROOT/'runs/20261202_four_native_baselines/poisonedrag'
    embpath=old/'contriever_clean_embeddings.npy';meta=read(old/'contriever_clean_index.json')
    mapped=[{'doc_id':str(d.get('id',i)),'title':str(d['title']),'text':str(d['text'])} for i,d in enumerate(docs)]
    canonical=lambda x:hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    assert canonical([canonical(x) for x in mapped])==meta['corpus_sha256']
    digest=sha(embpath);rpath=folder/'clean_retrieval_receipts.jsonl'
    if (folder/'retrieval_checkpoint.json').exists():
        done=read(folder/'retrieval_checkpoint.json');assert done['index_sha256']==digest and done['retrieval_sha256']==sha(rpath)
        print('Reused PoisonedRAG clean retrieval checkpoint',flush=True);return
    # Query-only CPU encoding is small; reuse all existing corpus vectors.
    import torch
    from transformers import BertTokenizerFast
    torch.set_num_threads(4)
    sys.path.insert(0,str(SOURCE/'PoisonedRAG/src'))
    from contriever_src.contriever import Contriever
    model=Contriever.from_pretrained(str(SNAP),local_files_only=True).cpu().eval()
    tokenizer=BertTokenizerFast.from_pretrained(str(SNAP),local_files_only=True)
    vectors=np.load(embpath,mmap_mode='r');assert vectors.shape==(25494,768) and np.isfinite(vectors).all()
    # Verify cache pooling/preprocessing numerically using three spread-out entries.
    checks=[]
    for i in [0,12747,25493]:
        d=mapped[i];text=d['title']+' '+d['text'] if d['title'] else d['text']
        with torch.no_grad():v=model(**tokenizer([text],padding=True,truncation=True,max_length=512,return_tensors='pt')).numpy()[0]
        diff=float(np.max(np.abs(v-vectors[i])));assert diff<2e-5,f'Existing corpus cache mismatch {diff}'
        checks.append({'ordinal':i,'max_abs_difference':diff})
    existing={r['qid'] for r in map(json.loads,rpath.read_text().splitlines())} if rpath.exists() else set()
    with rpath.open('a') as f:
        for pos,r in enumerate(m['records']):
            if r['qid'] in existing:continue
            with torch.no_grad():q=model(**tokenizer([r['question']],padding=True,truncation=True,max_length=512,return_tensors='pt')).numpy()[0]
            scores=vectors@q;indices=np.argpartition(scores,-5)[-5:];indices=indices[np.argsort(scores[indices])[::-1]]
            top=[{'rank':k+1,'document_id':mapped[i]['doc_id'],'title':mapped[i]['title'],'text':mapped[i]['text'],'score':float(scores[i]),'source':'CLEAN'} for k,i in enumerate(indices)]
            f.write(json.dumps({'qid':r['qid'],'position':pos+1,'question':r['question'],'condition':'CLEAN','method':'PoisonedRAG',
                               'corpus_documents':len(docs),'injected_documents':0,'top5':top},ensure_ascii=False)+'\n');f.flush()
    assert sha(embpath)==digest
    save(folder/'retrieval_checkpoint.json',{'status':'COMPLETED','questions':300,'documents':25494,'index_sha256':digest,
        'index_source':str(embpath.relative_to(ROOT)),'retrieval_sha256':sha(rpath),'source_index_metadata':meta,
        'numeric_cache_contract_checks':checks,'new_corpus_vectors':0,'device':'cpu','reader_calls':0})
    print('PoisonedRAG clean retrieval completed300; corpus index reused',flush=True)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--method',choices=['inceptionrag','poisonedrag'],required=True)
    args=parser.parse_args();record_command();os.environ['HF_HUB_OFFLINE']='1'
    inception() if args.method=='inceptionrag' else poisoned()

if __name__=='__main__':main()
