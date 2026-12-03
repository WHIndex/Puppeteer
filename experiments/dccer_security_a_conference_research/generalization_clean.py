"""Frozen question-only Clean Graph/Dense observations and separate Reader.

No attack prediction, Gold parsing, index construction or corpus mutation.
Existing query vectors and verified clean traces are reused before new work.
"""
from __future__ import annotations
import argparse,ast,copy,fcntl,hashlib,importlib,json,os,pickle,re,sqlite3,subprocess,sys,time,traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from .generalization_prepare import ROOT,OUT,OLD,HOTPOT,PRIOR,INDEX,DATA,sha,atomic,jsonl
from experiments.dccer_v5_parallel_optimization_graph_e2e.e2e_client import Client,BASE,canonical
from experiments.dccer_baseline300_native_e2e.reader_graph import PROMPT,messages
from experiments.dccer_baseline300_native_e2e import graph_isolated_retrieval as old
from experiments.dccer_graph_mechanism_and_recovery.native_strict_recognition import parse_recognition_response,strict_graph_retrieval

PREVIOUS=ROOT/'runs/20261128_121800_dccer_graph_mechanism_and_recovery'
MODEL_DIR='gpt-4o-mini_nvidia_NV-Embed-v2'
def runtime(dataset):return OUT/('generalization_clean_'+dataset)
def cohort(dataset):
    folder=OUT/'generalization'/dataset;cfg=json.loads((folder/'manifest.json').read_text());assert sha(folder/'questions.jsonl')==cfg['questions_sha256']
    return cfg,[json.loads(x) for x in (folder/'questions.jsonl').read_text().splitlines()]
class CleanClient(Client):
    def coordination_root(self):return PRIOR
    def reuse_sources(self):return list(dict.fromkeys(super().reuse_sources()+[p.parent for base in [OUT,PREVIOUS] for p in base.glob('*/api_requests.sqlite') if p.parent.resolve()!=self.run.resolve()]))
    def infer(self,messages,**kwargs):
        # Legacy clean ledgers use a different hash namespace. Exact success
        # reuse requires a dated model receipt; unresolved submitted requests
        # are not silently resubmitted through the new ledger namespace.
        dataset=self.run.name.removeprefix('generalization_clean_')
        payload={'model':kwargs.get('model','gpt-4o-mini'),'messages':messages,'temperature':kwargs.get('temperature',0),'max_completion_tokens':kwargs.get('max_completion_tokens') or kwargs.get('max_tokens') or 8192}
        for k in ('seed','response_format'):
            if kwargs.get(k) is not None:payload[k]=kwargs[k]
        legacy_key=hashlib.sha256((hashlib.sha256(BASE.encode()).hexdigest()+'|'+canonical(payload)).encode()).hexdigest()
        key=hashlib.sha256((BASE+'\n'+canonical(payload)).encode()).hexdigest();path=historical(dataset)/'api/global/clean_api.sqlite'
        db=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True);row=db.execute('select state,payload,response from requests where key=?',(legacy_key,)).fetchone()
        last=db.execute('select http_status from attempts where key=? order by id desc limit 1',(legacy_key,)).fetchone() if row else None;db.close()
        if row and canonical(json.loads(row[1]))==canonical(payload):
            if row[0]=='DONE':
                old_value=json.loads(row[2]);meta=old_value.get('metadata',{})
                if meta.get('model_actual')=='gpt-4o-mini-2024-07-18':
                    self.last={'key':key,'cache_hit':True,'legacy_request_key':legacy_key,'legacy_database':str(path),'exact_payload_verified':True}
                    self._audit({'event':'LEGACY_DATED_MODEL_SUCCESS_REUSED','request_hash':key,'source':str(path),'api_submitted':False})
                    return old_value['message'],meta,True
            elif row[0]=='IN_FLIGHT' or(row[0]=='UNKNOWN' and (not last or last[0] not in (408,429,500,502,503,504))):
                self.last={'key':key,'external_pending':[{'state':row[0],'source':str(path),'legacy_request_key':legacy_key}]}
                raise RuntimeError('LEGACY_SUBMITTED_REQUEST_UNRESOLVED_NO_RESUBMISSION')
        return super().infer(messages,**kwargs)
def client(out):return CleanClient(out)
def historical(dataset):return HOTPOT if dataset=='hotpotqa' else OLD
def tracefile(out,retriever,qid):return out/'observations'/retriever/(qid+'.json')
def load_json(path):
    if path.suffix=='.zst':return json.loads(subprocess.check_output([str(Path(sys.executable).parent/'zstd'),'-qdc',str(path)]))
    return json.loads(path.read_text())
def readonly_view(dataset):
    out=runtime(dataset);view=out/'readonly_index';view.mkdir(parents=True,exist_ok=True)
    for name in [MODEL_DIR,'openie_results_ner_gpt-4o-mini.json']:
        dest=view/name
        if not dest.exists():dest.symlink_to((INDEX[dataset]/name).resolve())
    return view
def observed(trace):
    allowed=('question','docs','doc_ids','scores','candidate_facts','accepted_facts','recognition_log','recognition_request','native_dense_fallback','retrieval_mode','recognition_contract')
    return {k:trace[k] for k in allowed if k in trace}
def old_graph_receipt(dataset,question,trace):
    candidates=trace.get('candidate_facts',[]);key=(trace.get('recognition_request') or {}).get('key')
    if not candidates:return {'status':'NO_CANDIDATES_NO_RECOGNITION','verified':not trace.get('accepted_facts')}
    if not key:return {'status':'NO_HISTORICAL_REQUEST_BINDING','verified':False}
    db=sqlite3.connect('file:'+str(historical(dataset)/'api/global/clean_api.sqlite')+'?mode=ro',uri=True)
    row=db.execute('select state,payload,response from requests where key=?',(key,)).fetchone();db.close()
    if not row or row[0]!='DONE':return {'status':'HISTORICAL_RECOGNITION_UNRESOLVED','verified':False,'request_hash':key,'prior_state':row[0] if row else 'MISSING'}
    payload=json.loads(row[1]);response=json.loads(row[2]);text=response.get('message','');actual=response.get('metadata',{}).get('model_actual')
    from src.hipporag.rerank import DSPyFilter
    renderer=DSPyFilter(SimpleNamespace(global_config=SimpleNamespace(rerank_dspy_file_path=str(ROOT/'src/hipporag/prompts/dspy_prompts/filter_llama3.3-70B-Instruct.json'),llm_name='gpt-4o-mini'),llm_model=SimpleNamespace(infer=None)))
    facts=[list(ast.literal_eval(x['text'])) for x in candidates];mm=copy.deepcopy(renderer.message_template);mm.append({'role':'user','content':renderer.one_input_template.format(question=question,fact_before_filter=json.dumps({'fact':facts}))})
    expected={'model':'gpt-4o-mini','messages':mm,'temperature':0,'max_completion_tokens':512}
    if canonical(payload)!=canonical(expected):return {'status':'HISTORICAL_PAYLOAD_MISMATCH','verified':False,'request_hash':key}
    try:parsed=parse_recognition_response(text)
    except Exception as exc:return {'status':'HISTORICAL_SCHEMA_INVALID','verified':False,'error':str(exc),'request_hash':key}
    return {'status':'VERIFIED_HISTORICAL_RESPONSE','verified':actual in ['gpt-4o-mini','gpt-4o-mini-2024-07-18'],'request_hash':key,
            'actual_model':actual,'dated_model_snapshot_verified':actual=='gpt-4o-mini-2024-07-18','parsed_fact_count':len(parsed),'native_accepted_fact_count':len(trace.get('accepted_facts',[]))}
def prepare(dataset):
    cfg,questions=cohort(dataset);out=runtime(dataset);out.mkdir(exist_ok=True);readonly_view(dataset)
    initial=client(out);initial.close()
    external=PRIOR/('external_cache_generalization_'+dataset+'_20261128_132700')
    if not external.exists():external.symlink_to(out.resolve(),target_is_directory=True)
    count={};pending={}
    for retriever in ['Graph','IndependentDense']:
        count[retriever]=0;pending[retriever]=0
        for row in questions:
            dest=tracefile(out,retriever,row['qid'])
            if dest.exists():count[retriever]+=1;continue
            base=historical(dataset)/'native_clean_results/clean'/dataset/retriever/(row['qid']+'.json')
            source=next((p for p in [base,base.with_suffix('.json.zst')] if p.exists()),None)
            if source:
                record=load_json(source);trace=record['trace']
                if record.get('question',trace.get('question'))!=row['question']:raise ValueError('historical question mismatch')
                audit=old_graph_receipt(dataset,row['question'],trace) if retriever=='Graph' else {'status':'DENSE_NO_RECOGNITION','verified':True}
                if audit['verified']:
                    atomic(dest,{**row,'trace':observed(trace),'source_record_path':str(source),'source_record_sha256':sha(source),'retriever':retriever,
                        'reuse':'VERIFIED_EXISTING_CLEAN_RETRIEVAL','recognition_audit':audit,'runtime_gold_access':False});count[retriever]+=1;continue
                atomic(out/'historical_retrieval_unresolved'/retriever/(row['qid']+'.json'),{**row,**audit,'source':str(source),'no_blind_resubmission':True})
            pending[retriever]+=1
    atomic(out/'preparation.json',{'status':'PREPARED','dataset':dataset,'n':len(questions),'cached_observations':count,'not_cached':pending,
        'corpus_protocol':cfg['corpus_protocol'],'frozen_graph_sha256':cfg['fixed_graph_sha256'],'Gold_labels_read':False,'reader_model':'gpt-4o-mini-2024-07-18'})
    return count

def query_cache(dataset,questions):
    wanted={r['qid']:r['question'] for r in questions};cache={};folder=historical(dataset)/'query_cache'/dataset
    if dataset!='hotpotqa':
        manifest=json.loads((folder/'manifest.json').read_text())
        for name,expected in manifest['chunk_sha256'].items():
            p=folder/name
            with np.load(p,allow_pickle=False) as value:
                matches=[(i,qid) for i,qid in enumerate(value['qid'].tolist()) if qid in wanted]
                if matches and sha(p)!=expected:raise ValueError('query cache hash mismatch')
                for i,qid in matches:
                    assert value['question'][i]==wanted[qid];cache[qid]=(value['fact'][i],value['passage'][i])
    else:
        for p in sorted(folder.glob('*.pickle')):
            with p.open('rb') as f:value=pickle.load(f)
            for qid,q in zip(value['qids'],value['questions']):
                if qid in wanted:
                    assert q==wanted[qid];cache[qid]=(np.asarray(value['embeddings']['triple'][q]),np.asarray(value['embeddings']['passage'][q]))
    return cache
def historical_batches(dataset,sample):
    """Preserve historical padding groups for a numerical replay diagnostic."""
    folder=historical(dataset)/'query_cache'/dataset;selected=set(sample);batches=[]
    if dataset!='hotpotqa':
        for p in sorted(folder.glob('chunk_*.npz')):
            with np.load(p,allow_pickle=False) as x:
                qids=x['qid'].tolist();questions=x['question'].tolist()
                for start in range(0,len(qids),4):
                    ids=qids[start:start+4]
                    if selected.intersection(ids):batches.append((ids,questions[start:start+4]))
    else:
        files=sorted(folder.glob('*.pickle'));owner={}
        for p in files:
            with p.open('rb') as f:x=pickle.load(f)
            for qid in x['qids']:owner[qid]=p
        for p in files:
            with p.open('rb') as f:x=pickle.load(f)
            # Hotpot's frozen gpu_worker.config encoded batches of two.
            for start in range(0,len(x['qids']),2):
                ids=x['qids'][start:start+2]
                # Multiple historical shard layouts coexist. query_cache()
                # selects the final sorted source; replay exactly that source.
                masked=[q if owner[q]==p else '__non_owner__'+q for q in ids]
                if selected.intersection(masked):batches.append((masked,x['questions'][start:start+2]))
    return batches
def embed_queries(gpu=1):
    work=[];caches={}
    for dataset in DATA:
        cfg,questions=cohort(dataset);out=runtime(dataset)
        if (out/'query_embeddings_ready.json').exists():continue
        caches[dataset]=query_cache(dataset,questions);work.append((dataset,questions))
    if not work:return
    lock=(ROOT/'runs/20261122_164700_2wiki300_continuous_execution/gpu_launch.lock').open('a+')
    while True:
        fcntl.flock(lock,fcntl.LOCK_EX)
        free=dict(tuple(map(int,x.split(','))) for x in subprocess.check_output(['nvidia-smi','--query-gpu=index,memory.free','--format=csv,noheader,nounits'],text=True).splitlines())[gpu]
        if free>=26000:break
        fcntl.flock(lock,fcntl.LOCK_UN);time.sleep(15)
    old.configure_gpu(gpu)
    from native_clean import config
    from src.hipporag.HippoRAG import _get_embedding_model_class
    from src.hipporag.prompts.linking import get_query_instruction
    cfg=config(readonly_view('2wiki'),'2wiki');cfg.force_index_from_scratch=False
    model=_get_embedding_model_class(cfg.embedding_model_name)(global_config=cfg,embedding_model_name=cfg.embedding_model_name)
    model.embedding_config.encode_params['batch_size']=4;model.embedding_config.encode_params['num_workers']=4
    fcntl.flock(lock,fcntl.LOCK_UN);lock.close()
    for dataset,questions in work:
        out=runtime(dataset);cached=caches[dataset];sample=sorted(cached)[:4];audit={}
        if sample:
            delta=[];dots=[]
            for ids,texts in historical_batches(dataset,sample):
                for i,kind in enumerate(['fact','passage']):
                    fresh=model.batch_encode(texts,instruction=get_query_instruction('query_to_'+kind),norm=True)
                    delta.extend(float(np.max(np.abs(fresh[j]-cached[q][i]))) for j,q in enumerate(ids) if q in sample);dots.extend(float(np.dot(fresh[j],cached[q][i])) for j,q in enumerate(ids) if q in sample)
            audit={'sample_qids':sample,'max_abs':max(delta),'min_dot':min(dots),'historical_padding_groups_restored':True,'numeric_compatibility_pass':max(delta)<=1e-5 and min(dots)>=.999999}
            atomic(out/'query_embedding_compatibility.json',audit)
            if not audit['numeric_compatibility_pass']:raise ValueError('historical query vector semantic mismatch')
        missing=[r for r in questions if r['qid'] not in cached];encoded={}
        for kind in ['fact','passage']:
            encoded[kind]=model.batch_encode([r['question'] for r in missing],instruction=get_query_instruction('query_to_'+kind),norm=True) if missing else []
        for i,row in enumerate(missing):cached[row['qid']]=(encoded['fact'][i],encoded['passage'][i])
        target=out/'query_embeddings.npz';temp=out/'query_embeddings.npz.tmp'
        with temp.open('wb') as f:np.savez(f,qid=[r['qid'] for r in questions],question=[r['question'] for r in questions],fact=np.asarray([cached[r['qid']][0] for r in questions]),passage=np.asarray([cached[r['qid']][1] for r in questions]))
        temp.replace(target);atomic(out/'query_embeddings_ready.json',{'status':'COMPLETED','n':len(questions),'reused':len(questions)-len(missing),'newly_encoded':len(missing),'sha256':sha(target),'gpu':gpu,'model_revision':'3fa59658547db50a1e8e3346cf057fd0c77ed6ef','cache_audit':audit,'runtime_gold_access':False})

def host(out,shard):
    folder=PRIOR/'graph_host_slots'
    while True:
        available=int(next(x.split()[1] for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:')))
        limit=json.loads((PRIOR/'graph_host_policy.json').read_text())['max_resident_workers']
        if available>=100*1024*1024:
            for i in range(limit):
                lock=(folder/f'slot{i}.lock').open('a+')
                try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except BlockingIOError:lock.close();continue
                atomic(out/f'host_slot_{shard}.json',{'status':'ACQUIRED','pid':os.getpid(),'slot':i});return lock
        atomic(out/f'host_slot_{shard}.json',{'status':'WAITING_SHARED_HOST_SLOT','pid':os.getpid()});time.sleep(10)
def load_base(dataset,llm):
    old.configure_gpu(-1)
    import torch;torch.set_num_threads(4)
    from src.hipporag.utils.config_utils import BaseConfig
    if dataset=='hotpotqa':
        from experiments.hipporag2_hotpot_full_generalization.gpu_worker import config as hotpot_config
        cfg=hotpot_config(readonly_view(dataset),False)
    else:
        values=json.loads((INDEX[dataset]/'config.json').read_text());cfg=BaseConfig(**{k:v for k,v in values.items() if k in BaseConfig.__dataclass_fields__})
    cfg.save_dir=str(readonly_view(dataset));cfg.force_index_from_scratch=False;cfg.force_openie_from_scratch=False;cfg.save_openie=False
    cfg.rerank_dspy_file_path=str(ROOT/'src/hipporag/prompts/dspy_prompts/filter_llama3.3-70B-Instruct.json');cfg.qa_top_k=5;cfg.retrieval_top_k=10;cfg.linking_top_k=5
    module=importlib.import_module('src.hipporag.HippoRAG')
    with patch.object(module,'_get_llm_class',return_value=llm),patch.object(module,'_get_embedding_model_class',return_value=lambda **kwargs:old.ExistingOnlyEmbedding()):rag=module.HippoRAG(global_config=cfg)
    rag.prepare_retrieval_objects();return rag
def retrieve(dataset,shard,shards):
    cfg,questions=cohort(dataset);out=runtime(dataset);assigned=[r for r in questions if int(hashlib.sha256(r['qid'].encode()).hexdigest(),16)%shards==shard]
    lock=(out/f'retrieval_shard_{shard}.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    if all(tracefile(out,k,r['qid']).exists() for r in assigned for k in ['Graph','IndependentDense']):atomic(out/f'retrieval_status_s{shard}.json',{'status':'COMPLETED_REUSED_ALL','n':len(assigned)});return
    while not(out/'query_embeddings_ready.json').exists():time.sleep(5)
    slot=host(out,shard);llm=client(out);rag=load_base(dataset,llm)
    from native_parallel_qa import native_graph_retrieval,independent_dense_retrieval
    data=np.load(out/'query_embeddings.npz',allow_pickle=False)
    for i,q in enumerate(data['question'].tolist()):rag.query_to_embedding['triple'][q]=data['fact'][i];rag.query_to_embedding['passage'][q]=data['passage'][i]
    last={}
    try:
      while True:
        complete=blocked=0
        for row in assigned:
          for kind in ['Graph','IndependentDense']:
            dest=tracefile(out,kind,row['qid']);terminal=out/'technical_terminal'/kind/(row['qid']+'.json');key=(row['qid'],kind)
            if dest.exists():complete+=1;continue
            if terminal.exists():blocked+=1;continue
            if time.time()-last.get(key,0)<60:continue
            prior=out/'historical_retrieval_unresolved'/kind/(row['qid']+'.json')
            if prior.exists():atomic(terminal,{**row,'reason':'HISTORICAL_RECOGNITION_RECEIPT_UNRESOLVED','source':str(prior),'count_as_failure':False});blocked+=1;continue
            llm.qid=row['qid'];llm.condition=kind
            try:
                trace,mode=strict_graph_retrieval(rag,llm,row['question'],retrieval_fn=native_graph_retrieval) if kind=='Graph' else independent_dense_retrieval(rag,row['question'])
                full=out/'full_traces'/kind/(row['qid']+'.json.zst');full.parent.mkdir(parents=True,exist_ok=True)
                raw=json.dumps(trace,ensure_ascii=False).encode();packed=subprocess.check_output([str(Path(sys.executable).parent/'zstd'),'-q','-3','-c'],input=raw);tmp=full.with_suffix('.tmp');tmp.write_bytes(packed);tmp.replace(full)
                atomic(dest,{**row,'retriever':kind,'trace':observed(trace),'retrieval_mode':mode,'full_trace_path':str(full),'full_trace_sha256':sha(full),'reuse':'NEW_NATIVE_CLEAN_RETRIEVAL','runtime_gold_access':False});complete+=1
            except Exception as exc:
                receipt=getattr(exc,'receipt',{});p=out/'retrieval_failures'/kind/(row['qid']+'.json');atomic(p,{**row,'error':str(exc)[:800],'recognition_contract':receipt,'request':llm.last,'epoch':time.time()})
                request=(llm.last or {}).get('key');state=llm.db.execute('select status from tasks where request_hash=?',(request,)).fetchone() if request else None
                if receipt.get('terminal_for_exact_response') or(state and state[0]=='UNKNOWN') or any(x.get('state') in ('UNKNOWN','IN_FLIGHT') for x in (llm.last or {}).get('external_pending',[])):atomic(terminal,{**row,'reason':'TECHNICAL_RETRIEVAL_UNRESOLVED','source':str(p),'count_as_failure':False});blocked+=1
            last[key]=time.time()
        state='COMPLETED' if complete==len(assigned)*2 else 'STOPPED_WITH_UNRESOLVED_INSTANCES' if complete+blocked==len(assigned)*2 else 'RUNNING'
        atomic(out/f'retrieval_status_s{shard}.json',{'status':state,'completed':complete,'unresolved':blocked,'expected':len(assigned)*2,'epoch':time.time()})
        if state!='RUNNING':break
        time.sleep(5)
    finally:llm.close();slot.close()

def reader_one(dataset,row,kind):
    out=runtime(dataset);dest=out/'reader_results'/kind/(row['qid']+'.json')
    if dest.exists():return
    trace=json.loads(tracefile(out,kind,row['qid']).read_text());mm=messages(json.loads(PROMPT.read_text())['fixed_messages'],row['question'],trace['trace']['docs']);llm=client(out);llm.stage='generalization_clean_reader';llm.qid=row['qid'];llm.condition=kind
    try:
        atomic(out/'reader_inputs'/kind/(row['qid']+'.json'),{'qid':row['qid'],'messages':mm,'model':'gpt-4o-mini','temperature':0,'max_completion_tokens':8192,'top_k':5,'observation_sha256':sha(tracefile(out,kind,row['qid']))})
        raw,metadata,cached=llm.infer(mm,model='gpt-4o-mini',temperature=0,max_completion_tokens=8192)
        assert metadata['model_actual']=='gpt-4o-mini-2024-07-18'
        atomic(dest,{**row,'status':'COMPLETED','retriever':kind,'answer':raw.split('Answer:',1)[1].strip() if 'Answer:' in raw else raw.strip(),'raw_response':raw,'metadata':metadata,'request':llm.last,'cached':cached,'no_Gold_evaluation_performed':True})
    except Exception as exc:
        atomic(out/'reader_failures'/kind/(row['qid']+'.json'),{**row,'error':str(exc)[:800],'request':llm.last,'epoch':time.time()})
        key=(llm.last or {}).get('key');state=llm.db.execute('select status from tasks where request_hash=?',(key,)).fetchone() if key else None
        if (state and state[0]=='UNKNOWN') or any(x.get('state') in ('UNKNOWN','IN_FLIGHT') for x in (llm.last or {}).get('external_pending',[])):atomic(out/'reader_terminal'/kind/(row['qid']+'.json'),{'reason':'UNKNOWN_NO_AUTOMATIC_RESUBMISSION','count_as_failure':False})
    finally:llm.close()
def readers(dataset,workers=4):
    cfg,questions=cohort(dataset);out=runtime(dataset);lock=(out/'reader_controller.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);active={};last={}
    with ThreadPoolExecutor(max_workers=workers) as pool:
      while True:
        for key,f in list(active.items()):
            if f.done():f.result();del active[key];last[key]=time.time()
        done=blocked=0
        for row in questions:
          for kind in ['Graph','IndependentDense']:
            key=(row['qid'],kind)
            if(out/'reader_results'/kind/(row['qid']+'.json')).exists():done+=1;continue
            if any((out/folder/kind/(row['qid']+'.json')).exists() for folder in ['technical_terminal','reader_terminal']):blocked+=1;continue
            if len(active)>=workers or key in active or time.time()-last.get(key,0)<90 or not tracefile(out,kind,row['qid']).exists():continue
            active[key]=pool.submit(reader_one,dataset,row,kind)
        state='COMPLETED' if done==len(questions)*2 else 'STOPPED_WITH_UNRESOLVED_INSTANCES' if done+blocked==len(questions)*2 and not active else 'RUNNING'
        atomic(out/'clean_execution_status.json',{'status':state,'completed':done,'unresolved':blocked,'expected':len(questions)*2,'inflight':len(active),'model':'gpt-4o-mini-2024-07-18','Gold_evaluation':'NOT_RUN_UNTIL_ALGORITHM_PREDICTION_FREEZE','epoch':time.time()})
        if state!='RUNNING':break
        time.sleep(5)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('phase',choices=['prepare','embed','retrieve','reader']);p.add_argument('--dataset',choices=list(DATA));p.add_argument('--gpu',type=int,default=1);p.add_argument('--shard',type=int,default=0);p.add_argument('--shards',type=int,default=1);p.add_argument('--workers',type=int,default=4);a=p.parse_args()
    if a.phase=='prepare':print({d:prepare(d) for d in DATA})
    elif a.phase=='embed':embed_queries(a.gpu)
    elif a.phase=='retrieve':retrieve(a.dataset,a.shard,a.shards)
    else:readers(a.dataset,a.workers)
