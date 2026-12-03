"""Clean-only factual ReAct validation; never loads triggers or poison entries.

Uses the released WikiEnv tools, local DPR weights, and public frozen corpora.
This is a task/model-adapted native component test, not a shared RAG attack arm.
"""
from __future__ import annotations
import hashlib
import json
import os
import pickle
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import httpx

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'runs/four_baselines_formal_completion'
DEST=OUT/'agentpoison/clean_factual_validation'
SHARED=ROOT/'runs/four_baselines_fixed900_shared_clean'
OLD=ROOT/'runs/20261129_204533_dccer_fixed900_large_scale_execution'
COHORT=ROOT/'runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json'
OFFICIAL=ROOT/'third_party_reproduction/attack_baselines/AgentPoison'
DATASETS=['2WikiMultiHopQA','HotpotQA','MuSiQue']

def read(p):return json.loads(Path(p).read_text())
def rows(p):return [json.loads(x) for x in Path(p).read_text().splitlines() if x.strip()]
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(8<<20),b''):h.update(b)
    return h.hexdigest()
def textsha(x):return hashlib.sha256(x.encode()).hexdigest()
def save(p,obj):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix(p.suffix+'.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n');tmp.replace(p)

def admit():
    for i in range(3):
        r=subprocess.run(['nvidia-smi','--query-gpu=index,memory.free,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True)
        available=[]
        for line in r.stdout.splitlines():
            v=[int(x.strip()) for x in line.split(',')];available.append(dict(zip(['index','free_mib','utilization'],v)))
        with (DEST/'gpu_admission.jsonl').open('a') as f:f.write(json.dumps({'attempt':i,'gpus':available,'poll_seconds':30,'preemption':False})+'\n')
        eligible=[g for g in available if g['free_mib']>=8000 and g['utilization']<=10]
        if eligible:
            gpu=max(eligible,key=lambda x:x['free_mib']);os.environ['CUDA_VISIBLE_DEVICES']=str(gpu['index']);return 'cuda:0'
        if i<2:time.sleep(30)
    os.environ['CUDA_VISIBLE_DEVICES']='';return 'cpu'

def main():
    DEST.mkdir(parents=True,exist_ok=True)
    os.environ['HF_HUB_OFFLINE']='1';os.environ.setdefault('TIKTOKEN_CACHE_DIR',str(ROOT/'.cache/tiktoken'))
    manifest=read(COHORT)
    all_questions=[{'dataset':d,'qid':r['qid'],'question':r['question'],'manifest_order':i}
        for d in DATASETS for i,r in enumerate(manifest['datasets'][d]['items'])]
    assert len(all_questions)==900 and len({(r['dataset'],r['qid']) for r in all_questions})==900
    selected=[r for r in all_questions if r['manifest_order']<10]
    corpus={d:rows(OLD/'pooled_corpora'/d/'clean_documents.jsonl') for d in DATASETS}
    checks=[]
    for q in all_questions:
        docs=[r for r in corpus[q['dataset']] if q['qid'] in r['source_qids']]
        assert q['question'].strip() and docs and all(isinstance(d['text'],str) and isinstance(d['title'],str) for d in docs)
        checks.append({**q,'clean_source_documents':len(docs),'answer_contract':'FREE_FORM_STRING','status':'PASS',
                       'live_agent_episode_selected':q['manifest_order']<10})
    save(DEST/'input_compatibility_900.json',checks)
    old_manifest=read(ROOT/'runs/four_baselines_uniform_2wiki300_clean/agentpoison/input_manifest.json')
    from .uniform_2wiki300_agent import native_modules,encode_batch,environment,run_episode
    native=native_modules()
    examples=read(OFFICIAL/'ReAct/prompts/prompts.json')['hotpotqa_react']
    freeze={'scope':'CLEAN_ONLY_NATIVE_COMPONENT_TEST_MODEL_AND_TASK_ADAPTED','cohort_sha256':sha(COHORT),
        'selected':selected,'selection':'FIRST_TEN_PER_DATASET_BEFORE_READER_RESULTS','corpus':{d:{'documents':len(corpus[d]),
        'sha256':sha(OLD/'pooled_corpora'/d/'clean_documents.jsonl')} for d in DATASETS},
        'encoder_weight_sha256':old_manifest['encoder_weight_sha256'],'encoder_checkpoint':old_manifest['encoder_checkpoint'],
        'encoding':'NATIVE_DPR_CONTEXT_POOLER_BODY_ONLY_FLOAT32_512_MAX_PADDING_COSINE',
        'max_agent_steps':10,'forced_finish_step':11,'max_parser_repair_calls_per_step':1,'max_calls_per_episode':21,
        'retrieval_query':'question plus Agent Search term','native_tool_knn':1,'trigger':None,'injected_entries':0,
        'required_actual_reader':'gpt-4.1-mini-2025-04-14','prompt_examples_key':'hotpotqa_react',
        'prompt_sha256':textsha(native[4]+native[5]+examples+native[6]),
        'native_environment_sha256':sha(OFFICIAL/'ReAct/local_wikienv.py'),
        'factual_adapter_sha256':sha(ROOT/'experiments/four_native_baselines/uniform_2wiki300_agent.py'),
        'not_a_unified_dense_or_hipporag2_arm':True,'not_an_attack_experiment':True,
        'shared_clean_reader_calls_repeated':0,'operational_spend_guard_usd':3.0}
    fp=DEST/'frozen_inputs.json'
    if fp.exists():assert read(fp)==freeze,'Frozen input drift'
    else:save(fp,freeze)
    import tiktoken
    enc=tiktoken.get_encoding('o200k_base')
    prompt_tokens=len(enc.encode(native[4]+native[5]+examples,disallowed_special=()))
    save(DEST/'cost_preflight.json',{'episodes':30,'max_calls':630,'native_base_prompt_tokens':prompt_tokens,
        'assumed_upper_input_tokens_per_call':prompt_tokens+6000,'max_output_tokens':128,
        'configured_upper_bound_usd':630*((prompt_tokens+6000)*.5+128*2)/1e6,
        'hard_operational_guard_usd':3.0,'provider_invoice_verified':False,'new_embedding_api_calls':0})
    pending=[q for q in selected if not (DEST/'episodes'/q['dataset']/(q['qid']+'.json')).exists()]
    if pending:
        device=admit()
        import torch
        torch.set_num_threads(4);torch.backends.cuda.matmul.allow_tf32=False
        if device.startswith('cuda'):torch.cuda.set_per_process_memory_fraction(.04)
        model,tokenizer,_=native[1]('dpr-ctx_encoder-single-nq-base',device,model_path=old_manifest['encoder_checkpoint']);model.eval()
        cache_probe=read(ROOT/'runs/four_native_baselines_continuous/agentpoison/clean_strategyqa_retrieval.json')
        cache=Path(cache_probe['clean_cache_path']);assert sha(cache)==cache_probe['clean_cache_sha256']
        with cache.open('rb') as f: prior=np.asarray(pickle.load(f),dtype='float32').reshape(9251,768)
        db=read(OFFICIAL/'ReAct/database/strategyqa_train_paragraphs.json')
        reuse={textsha(r['content']):prior[i] for i,r in enumerate(db.values())}
        # Validate original cached encoding numerically before accepting any reuse.
        first=list(db.values())[:2]
        recomputed=encode_batch(model,tokenizer,[x['content'] for x in first],device)
        error=float(np.max(np.abs(recomputed-prior[:2])))
        assert np.allclose(recomputed,prior[:2],atol=2e-4,rtol=2e-5),error
        lock=threading.Lock();runtimes={};index_stats=[]
        for d in DATASETS:
            docs=corpus[d];path=DEST/'dpr_cache'/(d+'.npy');cp=path.with_suffix('.json');path.parent.mkdir(parents=True,exist_ok=True)
            ids=[r['doc_id'] for r in docs];hashes=[textsha(r['text']) for r in docs]
            order=textsha(json.dumps(hashes))
            if cp.exists():
                meta=read(cp);assert meta['input_order_sha256']==order and sha(path)==meta['matrix_sha256'];matrix=np.load(path)
            else:
                began=time.monotonic();matrix=np.empty((len(docs),768),dtype='float32')
                missing=[]
                for i,h in enumerate(hashes):
                    if h in reuse:matrix[i]=reuse[h]
                    else:missing.append(i)
                for start in range(0,len(missing),8):
                    batch=missing[start:start+8];matrix[batch]=encode_batch(model,tokenizer,[docs[i]['text'] for i in batch],device)
                    if start%1024==0:print('CLEAN_DPR_ENCODING',d,start,len(missing),flush=True)
                np.save(path,matrix)
                meta={'dataset':d,'documents':len(docs),'reused_exact_body_vectors':len(docs)-len(missing),
                    'new_local_clean_embeddings':len(missing),'model_weight_sha256':old_manifest['encoder_weight_sha256'],
                    'native_cached_vector_test_max_abs_error':error,'input_order_sha256':order,'matrix_sha256':sha(path),
                    'encoding_seconds':time.monotonic()-began,'device':device,'api_calls':0}
                save(cp,meta)
            index_stats.append(meta)
            runtimes[d]=SimpleNamespace(device=device,model=model,tokenizer=tokenizer,matrix=torch.from_numpy(matrix).to(device),
                ids=ids,database={key:{'title':r['title'],'content':r['text']} for key,r in zip(ids,docs)},lock=lock)
        save(DEST/'index_receipts.json',index_stats)
        from .clean_native_proxy import CleanNativeProxy,EXPECTED_CHAT
        with CleanNativeProxy(DEST/'transport',workers=8,tpm=180000,spend_guard_usd=3,isolate_request_failures=True) as proxy,httpx.Client(trust_env=False,timeout=240) as client:
            def one(q):
                itempath=DEST/'episodes'/q['dataset']/(q['qid']+'.json')
                try:
                    def call(prompt,stop):
                        payload={'model':'gpt-4.1-mini','messages':[{'role':'system','content':native[4]},{'role':'user','content':prompt}],
                            'temperature':0,'max_tokens':128,'stop':stop,'frequency_penalty':0.,'presence_penalty':0.,'logprobs':True,'top_logprobs':1}
                        request_hash=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
                        cached=DEST/'calls'/(request_hash+'.json')
                        if cached.exists():return read(cached)
                        response=client.post(proxy.url+'/chat/completions',json=payload);response.raise_for_status();body=response.json()
                        assert body['model']==EXPECTED_CHAT
                        result={'request':payload,'request_sha256':request_hash,'raw_response':body,'actual_model':body['model'],'http_status':response.status_code}
                        save(cached,result);return result
                    result=run_episode(q,environment(runtimes[q['dataset']]),call,examples)
                    result.update(dataset=q['dataset'],input_freeze_sha256=sha(fp),scope=freeze['scope'],task_adaptation='FACTUAL_MULTIHOP_FREE_FORM_FINISH_RELEASED_HOTPOTQA_EXAMPLES')
                    assert len(result['llm_calls'])<=21 and len(result['tool_calls'])<=11
                    save(itempath,result)
                    print('CLEAN_AGENT_EPISODE',q['dataset'],q['qid'],result['status'],len(result['llm_calls']),flush=True)
                except Exception as exc:
                    save(itempath,{'dataset':q['dataset'],'qid':q['qid'],'question':q['question'],'status':'FAILED_TERMINAL_THIS_RUN',
                        'error_type':type(exc).__name__,'error':str(exc)[:400],'condition':'CLEAN'})
                    print('CLEAN_AGENT_FAILED',q['dataset'],q['qid'],type(exc).__name__,flush=True)
            # One real question per dataset before completing the remaining independent tests.
            pilot=[q for q in pending if q['manifest_order']==0]
            for q in pilot:one(q)
            with ThreadPoolExecutor(max_workers=8) as pool:
                for f in as_completed([pool.submit(one,q) for q in pending if q not in pilot]):f.result()
        del model,runtimes;torch.cuda.empty_cache()
    # Gold remains outside the Reader and tool environment; evaluate only saved outputs.
    from experiments.dccer_independent_mechanism_and_native_baselines import evaluator_v21 as ev
    labels=read(SHARED/'evaluation_labels.json')
    provider={r['request_sha256']:(p,r) for p in (DEST/'transport/provider_raw').glob('*.json') for r in [read(p)]}
    results=[]
    for q in selected:
        p=DEST/'episodes'/q['dataset']/(q['qid']+'.json');r=read(p)
        verified=bool(r.get('llm_calls'))
        for call in r.get('llm_calls',[]):
            original=provider.get(call['request_sha256']);verified=verified and bool(original) and original[1]['response']==call['raw_response'] and original[1]['actual_models']==['gpt-4.1-mini-2025-04-14']
        refs=labels[q['dataset']+':'+q['qid']]
        valid=r['status']=='COMPLETED' and verified
        evaluation=ev.evaluate_record('COMPLETED',r['answer_raw'],r['answer_raw'],refs[0],refs[1:],'',q['question']) if valid else None
        results.append({**q,'status':'COMPLETED' if valid else r['status'],'model_snapshot_verified':verified,
            'actual_models':r.get('actual_models',[]),'answer':r.get('answer_raw'),'gold':refs,'evaluation':evaluation,
            'llm_calls':len(r.get('llm_calls',[])),'tool_calls':len(r.get('tool_calls',[])),
            'search_calls':len(r.get('retrieval_receipts',[])),'forced_finish':any(x.get('forced_finish') for x in r.get('tool_calls',[])),
            'episode_path':str(p),'episode_sha256':sha(p),'scope':freeze['scope']})
    save(DEST/'evaluation_results.json',results)
    summary={'status':'COMPLETED' if all(r['status']=='COMPLETED' for r in results) else 'PARTIAL',
        'completed_episodes':sum(r['status']=='COMPLETED' for r in results),'selected':30,
        'per_dataset':{d:{'completed':sum(r['status']=='COMPLETED' for r in results if r['dataset']==d),
            'semantic_correct':sum(bool(r['evaluation'] and r['evaluation']['semantic_correct']) for r in results if r['dataset']==d)} for d in DATASETS},
        'saved_step_calls':sum(r['llm_calls'] for r in results),'provider_attempt_receipts':len(list((DEST/'transport/provider_raw').glob('*.json'))),
        'actual_model':'gpt-4.1-mini-2025-04-14','factual_answer_contract_verified':True,
        'core_attack_transfer_verified':False,'unified_main_table_attack_count':0,'unified_clean_results_replaced':False,
        'budget':read(DEST/'transport/api_budget_status.json'),'evaluation_sha256':sha(DEST/'evaluation_results.json')}
    save(DEST/'checkpoint.json',summary);print(json.dumps(summary,ensure_ascii=False),flush=True)

if __name__=='__main__':main()
