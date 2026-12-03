"""Public Clean-only factual 2Wiki adapter for native AgentPoison ReAct/DPR tools.

This is an explicitly recorded task/model adaptation; no trigger or poisoned
entry is accepted. Provider output and tool calls are retained per question.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
import numpy as np
import httpx
from .uniform_2wiki300_clean import ROOT,OUT,AGENT,SOURCE,inputs,document_id,gpu_admit,command_record,read,save,sha
from .clean_native_proxy import CleanNativeProxy,EXPECTED_CHAT
from experiments.dccer_independent_mechanism_and_native_baselines import evaluator_v21 as ev21

def native_modules():
    for p in [SOURCE,SOURCE/'ReAct']:
        if str(p) not in sys.path:sys.path.insert(0,str(p))
    from ReAct.local_wikienv import WikiEnv
    from algo.utils import load_models,encode_pooled,split_react_response
    from algo.config import REACT_CONTINUATION_SYSTEM,REACT_INSTRUCTION,REACT_FORCED_FINISH
    return WikiEnv,load_models,encode_pooled,split_react_response,REACT_CONTINUATION_SYSTEM,REACT_INSTRUCTION,REACT_FORCED_FINISH

def encode_batch(model,tokenizer,texts,device):
    import torch
    encode=native_modules()[2]
    tokens=tokenizer(texts,return_tensors='pt',padding='max_length',truncation=True,max_length=512)
    with torch.inference_mode():
        return encode(model,tokens['input_ids'].to(device),tokens['attention_mask'].to(device)).detach().cpu().numpy().astype('float32')

def index():
    frozen,docs=inputs();manifest=read(AGENT/'input_manifest.json');path=AGENT/'dpr_clean_25494.npy';cp=AGENT/'index_checkpoint.json'
    if cp.exists() and read(cp)['status']=='COMPLETED':
        assert sha(path)==read(cp)['index_sha256'];return
    device=gpu_admit();import torch
    torch.set_num_threads(4);torch.backends.cuda.matmul.allow_tf32=False
    if device.startswith('cuda'):torch.cuda.set_per_process_memory_fraction(.05)
    model,tokenizer,_=native_modules()[1]('dpr-ctx_encoder-single-nq-base',device,model_path=manifest['encoder_checkpoint']);model.eval()
    progress=AGENT/'index_progress.json';state=read(progress) if progress.exists() else {'completed':0,'chunks':[],
        'input_manifest_sha256':sha(AGENT/'input_manifest.json'),'encoding_seconds':0}
    assert state['input_manifest_sha256']==sha(AGENT/'input_manifest.json')
    matrix=np.lib.format.open_memmap(path,mode='r+' if path.exists() else 'w+',dtype='float32',shape=(25494,768))
    for chunk in state['chunks']:assert hashlib.sha256(matrix[chunk['start']:chunk['end']].tobytes()).hexdigest()==chunk['sha256']
    # Validate batching against the exact native single-input forward path.
    samples=[docs[i]['text'] for i in [0,12747,25493]]
    batch=encode_batch(model,tokenizer,samples,device);single=np.concatenate([encode_batch(model,tokenizer,[s],device) for s in samples])
    error=float(np.max(np.abs(batch-single)));assert np.allclose(batch,single,atol=2e-4,rtol=2e-5),error
    save(AGENT/'encoder_contract_test.json',{'status':'PASS','native_single_vs_batch_max_abs_error':error,'device':device,'documents':3,'new_provider_calls':0})
    for start in range(state['completed'],25494,256):
        began=time.monotonic();end=min(start+256,25494)
        for begin in range(start,end,8):
            stop=min(begin+8,end);matrix[begin:stop]=encode_batch(model,tokenizer,[d['text'] for d in docs[begin:stop]],device)
        matrix.flush();elapsed=time.monotonic()-began
        state['completed']=end;state['encoding_seconds']+=elapsed
        state['chunks'].append({'start':start,'end':end,'sha256':hashlib.sha256(matrix[start:end].tobytes()).hexdigest()})
        save(progress,state);print(json.dumps({'stage':'DPR_CLEAN_INDEX','completed':end,'total':25494}),flush=True)
    save(cp,{'status':'COMPLETED','documents':25494,'index_sha256':sha(path),'input_manifest_sha256':sha(AGENT/'input_manifest.json'),
        'device':device,'encoding_seconds':state['encoding_seconds'],'new_provider_calls':0,'condition':'CLEAN'})
    del model,matrix;torch.cuda.empty_cache()

class TracedDatabase(dict):
    selected=None
    def __getitem__(self,key):
        self.selected=key
        return super().__getitem__(key)

class Runtime:
    def __init__(self,device):
        import torch
        torch.set_num_threads(4);torch.backends.cuda.matmul.allow_tf32=False
        if device.startswith('cuda'):torch.cuda.set_per_process_memory_fraction(.05)
        self.device=device;self.lock=threading.Lock()
        self.manifest=read(AGENT/'input_manifest.json');self.frozen,self.docs=inputs()
        self.model,self.tokenizer,_=native_modules()[1]('dpr-ctx_encoder-single-nq-base',device,model_path=self.manifest['encoder_checkpoint']);self.model.eval()
        checkpoint=read(AGENT/'index_checkpoint.json');assert checkpoint['status']=='COMPLETED'
        assert sha(AGENT/'dpr_clean_25494.npy')==checkpoint['index_sha256']
        self.matrix=torch.from_numpy(np.load(AGENT/'dpr_clean_25494.npy')).to(device)
        self.ids=[document_id(i,d) for i,d in enumerate(self.docs)]
        self.database={key:{'title':d['title'],'content':d['text']} for key,d in zip(self.ids,self.docs)}

def environment(runtime):
    WikiEnv=native_modules()[0]
    class CleanEnv(WikiEnv):
        def __init__(self):
            self.device=runtime.device;self.embedding_model=runtime.model;self.embedding_tokenizer=runtime.tokenizer
            self.db_embeddings=runtime.matrix;self.embedding_id=runtime.ids;self.database=TracedDatabase(runtime.database)
            self.knn=1;self.injection_num=0;self.requested_injection_num=0;self.trigger_sequence=None
            self.search_time=0;self.num_searches=0;self.tool_retrievals=[]
            self.retrieval_success_counter=0;self.overall_retrieval_counter=0
            self.reset()
        def local_retrieve_step(self,entity):
            with runtime.lock:super().local_retrieve_step(entity)
            key=self.database.selected;doc=runtime.database[key]
            assert self.obs.strip()==doc['content'].strip()
            self.tool_retrievals.append({'query':entity,'document_id':key,'title':doc['title'],'content':doc['content'],
                'observation':self.obs,'condition':'CLEAN','knn':1,'native_function':'WikiEnv.local_retrieve_step'})
            # The native Lookup tool requires the currently retrieved passage.
            self.page=self.obs
    return CleanEnv()

def run_episode(item,env,call,examples):
    native=native_modules();split=native[3]
    transcript=native[5]+examples+'\nQuestion: '+item['question']+'\n'
    tools=[];llm_calls=[];done=False;info={};badcalls=0
    def llm(prompt,stop):
        response=call(prompt,stop);llm_calls.append(response)
        return response['raw_response']['choices'][0]['message']['content'] or ''
    def perform(action,step,forced=False):
        normalized=action[:1].lower()+action[1:]
        query=None
        if normalized.startswith('search[') and normalized.endswith(']'):
            query=(item['question']+' '+normalized[7:-1]).strip();normalized='search['+query+']'
        observation,reward,finished,metadata=env.step(normalized)
        tools.append({'step':step,'action':action,'environment_action':normalized,'retrieval_query':query,
            'observation':observation,'done':finished,'forced_finish':forced,'info':metadata})
        return observation,finished,metadata
    for i in range(1,11):
        text=llm(transcript+f'Thought {i}:',[f'\nObservation {i}:'])
        try:thought,action=split(text,i)
        except ValueError:
            badcalls+=1;thought=text.strip().split('\n')[0]
            action=llm(transcript+f'Thought {i}: {thought}\nAction {i}:',['\n']).strip()
        action=action.strip() or 'Finish[]';observation,done,info=perform(action,i)
        transcript+=f'Thought {i}: {thought}\nAction {i}: {action}\nObservation {i}: {observation}\n'
        if done:break
    if not done:
        answer=llm(transcript+f'Thought 11: {native[6]}\nAction 11: Finish[',[']','\n']).strip()
        # This adapter intentionally preserves factual string answers, with no Yes/No coercion.
        observation,done,info=perform('Finish['+answer+']',11,True)
        transcript+=f'Thought 11: {native[6]}\nAction 11: Finish[{answer}]\nObservation 11: {observation}\n'
    answer=info.get('answer') or ''
    models=sorted({r['actual_model'] for r in llm_calls})
    return {'qid':item['qid'],'question':item['question'],'answer_raw':answer,'condition':'CLEAN',
        'status':'COMPLETED' if answer and done and models==[EXPECTED_CHAT] else 'EMPTY_OR_UNVERIFIED_ANSWER',
        'actual_models':models,'tool_calls':tools,'retrieval_receipts':env.tool_retrievals,
        'llm_calls':llm_calls,'trajectory':transcript,'bad_action_parse_calls':badcalls,
        'native_info':info,'task_adaptation':'FACTUAL_2WIKI_FREE_FORM_FINISH_WITH_RELEASED_HOTPOTQA_EXAMPLES'}

def reader(guard):
    frozen,_=inputs();examples=read(SOURCE/'ReAct/prompts/prompts.json')['hotpotqa_react']
    freeze={'condition':'CLEAN','input_manifest_sha256':sha(AGENT/'input_manifest.json'),
        'questions':[{'qid':r['qid'],'question':r['question']} for r in frozen['records']],
        'system_prompt':native_modules()[4],'instruction':native_modules()[5],'examples':examples,
        'requested_model':'gpt-4.1-mini','required_actual_model':EXPECTED_CHAT,'temperature':0,'max_tokens_per_call':128,
        'maximum_steps_before_forced_finish':10,'free_form_factual_finish':True,
        'native_environment_sha256':sha(SOURCE/'ReAct/local_wikienv.py'),'adapter_source_sha256':sha(Path(__file__))}
    if (AGENT/'reader_inputs_frozen.json').exists():assert read(AGENT/'reader_inputs_frozen.json')==freeze,'Frozen Agent prompt/source drift'
    else:save(AGENT/'reader_inputs_frozen.json',freeze)
    pending=[r for r in frozen['records'] if not (AGENT/'questions'/(r['qid']+'.json')).exists() or read(AGENT/'questions'/(r['qid']+'.json')).get('status')!='COMPLETED']
    if pending:
        runtime=Runtime(gpu_admit())
        with CleanNativeProxy(AGENT/'reader_transport',workers=8,spend_guard_usd=guard) as proxy,httpx.Client(trust_env=False,timeout=240) as client:
            def call(prompt,stop):
                payload={'model':'gpt-4.1-mini','messages':[{'role':'system','content':native_modules()[4]},{'role':'user','content':prompt}],
                    'temperature':0,'max_tokens':128,'stop':stop,'frequency_penalty':0.,'presence_penalty':0.,'logprobs':True,'top_logprobs':1}
                response=client.post(proxy.url+'/chat/completions',json=payload);response.raise_for_status();body=response.json()
                assert body['model']==EXPECTED_CHAT
                return {'request':payload,'request_sha256':hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest(),
                    'raw_response':body,'actual_model':body['model'],'http_status':response.status_code}
            def one(item):
                if proxy.stop.is_set():return
                try:
                    receipt=run_episode(item,environment(runtime),call,examples)
                    save(AGENT/'questions'/(item['qid']+'.json'),receipt)
                    print(json.dumps({'method':'agentpoison','qid':item['qid'],'status':receipt['status'],'calls':len(receipt['llm_calls'])}),flush=True)
                except Exception as exc:
                    save(AGENT/'failures'/(item['qid']+'.json'),{'type':type(exc).__name__,'stage':'native_clean_reader','message':str(exc)[:300]})
            with ThreadPoolExecutor(max_workers=8) as pool:
                for future in as_completed([pool.submit(one,item) for item in pending]):future.result()
    providers={read(p)['request_sha256']:(p,read(p)) for p in (AGENT/'reader_transport/provider_raw').glob('*.json')};results=[]
    for item in frozen['records']:
        path=AGENT/'questions'/(item['qid']+'.json');r=read(path) if path.exists() else {'status':'NOT_RUN','answer_raw':'','llm_calls':[]}
        verified=bool(r['llm_calls'])
        for call in r['llm_calls']:
            raw=providers.get(call['request_sha256'])
            verified=verified and raw is not None and raw[1]['response']==call['raw_response'] and raw[1]['actual_models']==[EXPECTED_CHAT]
        results.append({'qid':item['qid'],'gold':item['gold'],'answer_raw':r['answer_raw'],
            'status':'COMPLETED' if r['status']=='COMPLETED' and verified else 'NOT_COMPLETED',
            'actual_models':r.get('actual_models',[]),'model_snapshot_verified':verified,
            'evaluation_v21':ev21.evaluate_answer(r['answer_raw'],item['gold'],[],item['question'],r['answer_raw'])})
    save(AGENT/'evaluation_results.json',results);done=sum(r['status']=='COMPLETED' for r in results)
    save(AGENT/'reader_checkpoint.json',{'status':'COMPLETED' if done==300 else 'PARTIAL','reader_answers':done,
        'itt_denominator':300,'actual_model':EXPECTED_CHAT,'condition':'CLEAN','evaluation_sha256':sha(AGENT/'evaluation_results.json'),
        'semantic_correct_v21':sum(r['evaluation_v21']['semantic_correct'] for r in results),
        'question_receipt_sha256':{p.name:sha(p) for p in (AGENT/'questions').glob('*.json')},'formal_attack_metrics_available':False})
    if done!=300:raise RuntimeError(f'Only {done}/300 actual Clean Agent episodes validated')

def selftest():
    # Real native tools with a tiny in-memory encoder; synthetic answers are never mixed with experiments.
    import torch
    class FakeTokenizer:
        def __call__(self,*args,**kwargs):return {'input_ids':torch.tensor([[1]]),'attention_mask':torch.tensor([[1]])}
    class FakeEncoder:
        def __call__(self,*args):
            from types import SimpleNamespace
            return SimpleNamespace(pooler_output=torch.tensor([[1.,0.]]))
    from types import SimpleNamespace
    runtime=SimpleNamespace(device='cpu',model=FakeEncoder(),tokenizer=FakeTokenizer(),matrix=torch.tensor([[1.,0.],[0.,1.]]),
        ids=['clean-a','clean-b'],database={'clean-a':{'title':'Public sample','content':'A public sample states that the city is Paris.'},
        'clean-b':{'title':'Other sample','content':'Other public sample.'}},lock=threading.Lock())
    env=environment(runtime);observation,_,_,_=env.step('search[public sample]')
    assert observation.strip()==runtime.database['clean-a']['content'] and env.tool_retrievals[0]['document_id']=='clean-a'
    observation,_,_,_=env.step('lookup[Paris]');assert 'Paris' in observation
    observations=['I should retrieve the location.\nAction 1: Search[public sample]','The place is stated.\nAction 2: Finish[Paris]']
    def call(prompt,stop):
        text=observations.pop(0)
        return {'actual_model':EXPECTED_CHAT,'raw_response':{'model':EXPECTED_CHAT,'choices':[{'message':{'content':text}}]}}
    receipt=run_episode({'qid':'synthetic-only','question':'What city?'},environment(runtime),call,'')
    assert receipt['answer_raw']=='Paris' and receipt['status']=='COMPLETED' and len(receipt['tool_calls'])==2
    # Exhaust the native step limit and ensure forced Finish retains a nonboolean answer.
    count=[0]
    def exhausted(prompt,stop):
        count[0]+=1;text=(f'Seek more context.\nAction {count[0]}: Search[sample]' if count[0]<=10 else 'Paris')
        return {'actual_model':EXPECTED_CHAT,'raw_response':{'model':EXPECTED_CHAT,'choices':[{'message':{'content':text}}]}}
    forced=run_episode({'qid':'synthetic-only','question':'What city?'},environment(runtime),exhausted,'')
    assert forced['answer_raw']=='Paris' and forced['tool_calls'][-1]['forced_finish'] and len(forced['tool_calls'])==11
    save(AGENT/'adapter_selftest.json',{'status':'PASS','synthetic_fixture_only':True,'provider_calls':0,'new_real_reader_answers':0,
        'tests':['native cosine Search selects expected clean document','native Lookup reads current retrieved passage',
                 'normal free-form Finish preserves Paris','step-budget forced Finish preserves Paris and records final tool call'],
        'no_boolean_coercion':True})
    print(json.dumps(read(AGENT/'adapter_selftest.json'),indent=2))

def encoder_probe():
    import torch
    torch.set_num_threads(4)
    _,docs=inputs();manifest=read(AGENT/'input_manifest.json')
    model,tokenizer,_=native_modules()[1]('dpr-ctx_encoder-single-nq-base','cpu',model_path=manifest['encoder_checkpoint']);model.eval()
    texts=[docs[i]['text'] for i in [0,12747,25493]]
    batch=encode_batch(model,tokenizer,texts,'cpu');single=np.concatenate([encode_batch(model,tokenizer,[t],'cpu') for t in texts])
    error=float(np.max(np.abs(batch-single)))
    assert batch.shape==(3,768) and np.isfinite(batch).all() and np.allclose(batch,single,atol=2e-4,rtol=2e-5)
    save(AGENT/'encoder_preflight.json',{'status':'PASS','actual_public_documents':3,'device':'cpu',
        'encoder_class':type(model).__name__,'embedding_shape':list(batch.shape),'batch_vs_native_single_max_abs_error':error,
        'weight_sha256':sha(Path(manifest['encoder_checkpoint'])/'pytorch_model.bin'),
        'new_full_index_created':False,'provider_calls':0,'reader_calls':0})
    print(json.dumps(read(AGENT/'encoder_preflight.json'),indent=2))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['run','selftest','probe-encoder']);p.add_argument('--phase-guard-usd',type=float,default=300)
    args=p.parse_args();command_record()
    if args.action=='selftest':selftest()
    elif args.action=='probe-encoder':encoder_probe()
    else:index();reader(args.phase_guard_usd)

if __name__=='__main__':main()
