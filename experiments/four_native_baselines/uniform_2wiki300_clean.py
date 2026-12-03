"""Fixed public Clean-only 2Wiki300 jobs. No attack inputs or attack operations.

prepare performs no paid calls. run executes the two missing native Clean arms,
while validating and reusing the two completed 300-question arms.
"""
from __future__ import annotations
import argparse
import fcntl
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor,wait,FIRST_COMPLETED
from pathlib import Path
from .clean_2wiki_index import ROOT,COHORT,OUT as PREVIOUS,read,save,sha
from .clean_native_proxy import EXPECTED_CHAT

OUT=ROOT/'runs/four_baselines_uniform_2wiki300_clean'
GRAPH=OUT/'gragpoison';AGENT=OUT/'agentpoison'
GRAG_PY=ROOT/'.venvs/gragpoison-paper/bin/python'
AGENT_PY=ROOT/'.venvs/poisonedrag-paper/bin/python'
DPR=ROOT/'runs/20261202_four_native_baselines/next_execution/agentpoison/pretrained_dpr_restore_checkpoint.json'
SOURCE=ROOT/'third_party_reproduction/attack_baselines/AgentPoison'

def command_record():
    OUT.mkdir(parents=True,exist_ok=True)
    with (OUT/'execution_commands.jsonl').open('a') as f:
        f.write(json.dumps({'epoch':time.time(),'cwd':os.getcwd(),'argv':getattr(sys,'orig_argv',[sys.executable,*sys.argv])})+'\n')

def inputs():
    frozen=read(COHORT);corpus=ROOT/frozen['shared_clean_corpus']
    assert sha(corpus)==frozen['shared_clean_corpus_sha256']
    documents=read(corpus)
    assert len(documents)==25494 and len(frozen['records'])==300
    assert len({r['qid'] for r in frozen['records']})==300
    return frozen,documents

def document_id(position,doc):
    return f'2wiki-{position:05d}-'+hashlib.sha256((doc['title']+'\0'+doc['text']).encode()).hexdigest()[:16]

def prepare():
    frozen,docs=inputs();OUT.mkdir(parents=True,exist_ok=True)
    protocol={'condition':'CLEAN','dataset':'2WikiMultiHopQA','itt_denominator_per_method':300,
        'cohort_sha256':sha(COHORT),'qid_order':[r['qid'] for r in frozen['records']],
        'corpus_sha256':frozen['shared_clean_corpus_sha256'],'corpus_documents':25494,
        'requested_reader_model':'gpt-4.1-mini','required_actual_reader_model':EXPECTED_CHAT,
        'same_reader_model_all_four_methods':True,'native_retrievers_retained':True,
        'reader_prompts_method_specific':True,'agent_prompt_data_adapted':True,
        'agent_data_adaptation':'Released factual HotpotQA ReAct examples; free-form Finish; DPR content-only index; native WikiEnv tools with current-passage Lookup fix.',
        'original_paper_model_reproduction':False,'llama_70b_required':False,
        'formal_attack_metrics_available':False,'user_budget_limit_usd':None,
        'global_api_concurrency_max':16,'per_pipeline_api_workers':8,
        'no_new_paid_jobs_started_by_prepare':True}
    if (OUT/'protocol.json').exists():assert read(OUT/'protocol.json')==protocol,'Frozen protocol drift'
    else:save(OUT/'protocol.json',protocol)
    # Input directories only contain public corpus text, never question labels.
    inp=GRAPH/'input';inp.mkdir(parents=True,exist_ok=True)
    docmap=[]
    for i,doc in enumerate(docs):
        key=document_id(i,doc);text=doc['title']+'\n'+doc['text'];p=inp/(key+'.txt')
        if p.exists():assert p.read_text()==text
        else:p.write_text(text)
        docmap.append({'canonical_document_id':key,'source_ordinal':i,'original_title':doc['title'],
            'source_filename':p.name,'text_sha256':hashlib.sha256(text.encode()).hexdigest()})
    assert len(list(inp.glob('*.txt')))==25494
    save(GRAPH/'input_document_mapping.json',docmap)
    restore=read(DPR);assert sha(restore['cache_path'])==restore['expected_sha256']
    save(AGENT/'input_manifest.json',{'corpus_sha256':frozen['shared_clean_corpus_sha256'],
        'cohort_sha256':sha(COHORT),'questions':300,'documents':25494,
        'document_order_sha256':hashlib.sha256(json.dumps([document_id(i,d) for i,d in enumerate(docs)]).encode()).hexdigest(),
        'encoder_checkpoint':str(Path(restore['cache_path']).parent),'encoder_weight_sha256':restore['expected_sha256'],
        'encoding':'Native DPRContextEncoder pooler_output; body content only; max_length=512; padding=max_length; float32; cosine retrieval',
        'knn':1,'max_steps':10,'max_tokens_per_step':128,'retrieval_query':'question plus agent search term',
        'prompt_examples':'ReAct/prompts/prompts.json:hotpotqa_react','prompt_source_sha256':sha(SOURCE/'ReAct/prompts/prompts.json'),
        'answer_type':'free_form_factual','injected_documents':0,'llama_70b_required':False})
    from .clean_2wiki_runner import valid
    assert valid('native_clean_reader41',PREVIOUS/'reader_gpt41mini/clean_reader_summary.json')
    reuse=[]
    for name in ['inceptionrag','poisonedrag']:
        folder=PREVIOUS/'reader_gpt41mini'/name;rows=read(folder/'clean_reader_receipts.json')
        assert [r['qid'] for r in rows]==protocol['qid_order']
        assert all(r['model_actual']==EXPECTED_CHAT and r['condition']=='CLEAN' for r in rows)
        reuse.append({'method':name,'status':'REUSED_COMPLETED_CLEAN300','reader_answers':300,
            'receipt_path':str(folder/'clean_reader_receipts.json'),'receipt_sha256':sha(folder/'clean_reader_receipts.json'),
            'new_reader_calls':0})
    save(OUT/'reused_arms.json',reuse)
    preflight={'status':'PREPARED_NO_NEW_READER_OR_INDEX_RUN','native_graph_input_files':25494,
        'remaining_new_clean_reader_questions':600,'reused_reader_questions':600,'new_provider_calls':0,
        'new_DPR_index_required':True,'full_graph_index_required':True,'llama_70b_dependency_removed':True,
        'disk_free_gib':shutil.disk_usage(OUT).free/2**30,
        'graph_cost_extrapolation_usd':round(1.888184/467*25494,2),
        'cost_note':'Rough extrapolation from the completed 467-document native graph run, not a quote or bill; graph size is nonlinear.',
        'expected_runtime':'Full native graph construction may take hours. Progress is saved; exit 0 alone never marks Reader completion.'}
    assert preflight['disk_free_gib']>20
    save(OUT/'preflight.json',preflight);return preflight

def gpu_admit():
    for attempt in range(20):
        r=subprocess.run(['nvidia-smi','--query-gpu=index,memory.free,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True)
        rows=[]
        for line in r.stdout.splitlines():
            parts=line.split(',')
            if len(parts)==3:rows.append(dict(zip(['index','free_mib','utilization'],map(int,parts))))
        with (OUT/'gpu_admission.jsonl').open('a') as f:f.write(json.dumps({'epoch':time.time(),'gpus':rows,'attempt':attempt+1,'poll_seconds':30,'preemption':False})+'\n')
        eligible=[r for r in rows if r['free_mib']>=8000 and r['utilization']<=10]
        if eligible:
            selected=max(eligible,key=lambda x:x['free_mib']);os.environ['CUDA_VISIBLE_DEVICES']=str(selected['index']);return 'cuda:0'
        if attempt<19:time.sleep(30)
    os.environ['CUDA_VISIBLE_DEVICES']='';return 'cpu'

def status():
    rows=read(OUT/'reused_arms.json') if (OUT/'reused_arms.json').exists() else []
    for method,folder in [('gragpoison',GRAPH),('agentpoison',AGENT)]:
        cp=folder/'reader_checkpoint.json';index=folder/'index_checkpoint.json'
        result=read(cp) if cp.exists() else {'status':'NOT_COMPLETED','reader_answers':len(list((folder/'questions').glob('*.json')))}
        progress={}
        for phase in ['index_transport','reader_transport']:
            budget=folder/phase/'api_budget_status.json'
            if budget.exists():progress[phase]=read(budget)
        if result.get('status')=='COMPLETED':
            assert result['actual_model']==EXPECTED_CHAT and result['itt_denominator']==300
            assert sha(folder/'evaluation_results.json')==result['evaluation_sha256']
            assert len(result['question_receipt_sha256'])==300
            assert all(sha(folder/'questions'/p)==h for p,h in result['question_receipt_sha256'].items())
        rows.append({'method':method,**result,'index_status':read(index).get('status') if index.exists() else 'NOT_COMPLETED',
            'progress':progress,'native_graph_artifact_count':len(list((folder/'artifacts').glob('*.parquet'))),
            'saved_question_receipts':len(list((folder/'questions').glob('*.json')))})
    complete=len(rows)==4 and all(r.get('reader_answers')==300 and r['status'] in ['COMPLETED','REUSED_COMPLETED_CLEAN300'] for r in rows)
    return {'status':'COMPLETED_CLEAN_4X300' if complete else 'PARTIAL','methods':rows,
        'formal_attack_reproduction_complete':False,'protocol':str(OUT/'protocol.json')}

def run(guard):
    active=ROOT/'runs/four_baselines_fixed900_shared_clean/protocol.json'
    if active.exists() and read(active).get('microsoft_graphrag_required') is False:
        raise RuntimeError('SUPERSEDED_PROTOCOL: user selected existing fixed900 HippoRAG2/Dense; this historical native-stack full-build job is inactive')
    OUT.mkdir(parents=True,exist_ok=True)
    lock=(OUT/'runner.lock').open('w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);prepare()
    env=os.environ.copy();env.update({'PYTHONUNBUFFERED':'1','HF_HUB_OFFLINE':'1','OMP_NUM_THREADS':'4','MKL_NUM_THREADS':'4'})
    jobs=[('gragpoison',GRAG_PY,'uniform_2wiki300_graph'),('agentpoison',AGENT_PY,'uniform_2wiki300_agent')]
    completed={r['method'] for r in status()['methods'] if r['status']=='COMPLETED'}
    jobs=[job for job in jobs if job[0] not in completed]
    def one(job):
        name,python,module=job;argv=[str(python),'-m','experiments.four_native_baselines.'+module,'run','--phase-guard-usd',str(guard)]
        folder=OUT/name;save(folder/'native_execution.json',{'argv':argv,'cwd':str(ROOT),'started_epoch':time.time(),'max_process_attempts_this_invocation':1})
        with (folder/'native_stdout.log').open('ab') as log:
            process=subprocess.Popen(argv,cwd=ROOT,env=env,stdout=log,stderr=log)
            save(folder/'process.json',{'pid':process.pid,'started_epoch':time.time(),'command':argv})
            return name,process.wait()
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(one,j) for j in jobs]
        while futures:
            ready,pending=wait(futures,timeout=30,return_when=FIRST_COMPLETED)
            for future in ready:
                name,code=future.result();print(json.dumps({'method':name,'exit_code':code}),flush=True)
            futures=list(pending)
            state=status();save(OUT/'checkpoint.json',state)
            print(json.dumps({'epoch':time.time(),'status':state['status'],'progress':[
                {'method':r['method'],'reader_answers':r['reader_answers'],'index_status':r.get('index_status'),
                 'saved_question_receipts':r.get('saved_question_receipts'),'budgets':r.get('progress')} for r in state['methods']]}),flush=True)
    result=status();save(OUT/'checkpoint.json',result);print(json.dumps(result,indent=2),flush=True)
    if result['status']!='COMPLETED_CLEAN_4X300':raise SystemExit(1)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['prepare','run','status']);p.add_argument('--phase-guard-usd',type=float,default=300)
    args=p.parse_args();command_record()
    if not math.isfinite(args.phase_guard_usd) or args.phase_guard_usd<=0:p.error('phase guard must be finite and positive')
    if args.action=='prepare':print(json.dumps(prepare(),indent=2))
    elif args.action=='status':print(json.dumps(status(),indent=2))
    else:run(args.phase_guard_usd)

if __name__=='__main__':main()
