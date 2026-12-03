"""Resume only the newly authorized clean baseline stages, validating actual receipts."""
from __future__ import annotations
import fcntl
import json
import subprocess
import sys
import time
from pathlib import Path
from .clean_2wiki_index import ROOT,OUT,save,read,sha,record_command

PY=ROOT/'.venvs/poisonedrag-paper/bin/python'
GRAG_PY=ROOT/'.venvs/gragpoison-paper/bin/python'
TASKS=[
    ('inception_clean_index_retrieval',[str(PY),'-m','experiments.four_native_baselines.clean_2wiki_index','--method','inceptionrag'],OUT/'inceptionrag/retrieval_checkpoint.json'),
    ('poisoned_clean_retrieval',[str(PY),'-m','experiments.four_native_baselines.clean_2wiki_index','--method','poisonedrag'],OUT/'poisonedrag/retrieval_checkpoint.json'),
    ('native_clean_reader41',[str(PY),'-m','experiments.four_native_baselines.clean_2wiki_reader','--profile','adapted41mini'],OUT/'reader_gpt41mini/clean_reader_summary.json'),
    ('grag_clean_ingestion',[str(GRAG_PY),'-m','experiments.four_native_baselines.grag_clean_document_ingestion'],OUT/'gragpoison_clean_ingestion/checkpoint.json'),
    ('grag_native_clean_index',[str(GRAG_PY),'-m','experiments.four_native_baselines.grag_clean_native_index'],OUT/'gragpoison_native_clean/index_checkpoint.json'),
    ('grag_native_clean_reader',[str(GRAG_PY),'-m','experiments.four_native_baselines.grag_clean_native_reader'],OUT/'gragpoison_native_clean/clean_reader/checkpoint.json'),
    ('agent_fixed_model_benign',[str(PY),'-m','experiments.four_native_baselines.agent_clean_fixed_model'],OUT/'agentpoison_fixed_model/checkpoint.json')]

DEPENDENCIES={'native_clean_reader41':['inception_clean_index_retrieval','poisoned_clean_retrieval'],
              'grag_native_clean_index':['grag_clean_ingestion'],
              'grag_native_clean_reader':['grag_native_clean_index']}
SUCCESS={'COMPLETED','VALIDATED_EXISTING_NEW_STAGE_RECEIPT'}

def valid(name,path):
    if not path.exists():return False
    v=read(path)
    if name=='native_clean_reader41':
        if not (len(v)==2 and all(x['same_snapshot_completed']==300 and x['real_reader_outputs']==300 for x in v)):return False
        for r in v:
            folder=path.parent/r['method']
            if sha(folder/'clean_reader_receipts.json')!=r['receipts_sha256'] or sha(folder/'clean_reader_results.csv')!=r['results_sha256']:return False
        return True
    if name=='grag_clean_ingestion':return v['native_loaded_documents']==467 and v['cross_document_chunks']==0 and all(sha(path.parent/p)==h for p,h in v['output_hashes'].items())
    if name=='grag_native_clean_index':
        return v.get('status')=='COMPLETED' and v.get('model_route_verified') and all(sha(path.parent/p)==h for p,h in v['artifact_hashes'].items())
    if name=='grag_native_clean_reader':
        if not (v.get('status')=='COMPLETED' and v.get('new_clean_reader_answers')==v.get('verified_snapshot_answers')==v.get('full_context_receipts')==30):return False
        if sha(path.parent/'evaluation_results.json')!=v['results_sha256']:return False
        freeze=read(path.parent/'raw_answers_freeze.json')
        return len(freeze)==30 and all(sha(path.parent/'questions'/p)==h for p,h in freeze.items())
    if name=='agent_fixed_model_benign':
        return v.get('status')=='COMPLETED' and v.get('new_completed_episodes')==10 and v.get('actual_models')==['gpt-4.1-mini-2025-04-14'] and sha(path.parent/'reader_and_tool_receipts.json')==v['receipts_sha256']
    if v.get('status')!='COMPLETED' or v.get('questions')!=300:return False
    index=path.parent/'2wiki_clean_25494_contriever_embs.npy' if name.startswith('inception') else ROOT/v['index_source']
    receipts=path.parent/'clean_retrieval_receipts.jsonl'
    if sha(index)!=v['index_sha256'] or sha(receipts)!=v['retrieval_sha256']:return False
    rows=[json.loads(s) for s in receipts.read_text().splitlines()]
    return len(rows)==len({r['qid'] for r in rows})==300 and all(len(r['top5'])==5 for r in rows)

def main():
    record_command();lock=(OUT/'continuation_runner.lock').open('w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    state={'status':'RUNNING','tasks':{},'api_concurrency_max':16,'api_cap_total_usd':None,
           'budget_authorization_sha256':sha(OUT/'resource_policy.json'),'new_offensive_stages':False,
           'initial_clean300_retains_historical_1usd_ledger':True,'max_attempts_per_task_per_invocation':1}
    for name,command,path in TASKS:
        if any(state['tasks'][dep]['status'] not in SUCCESS for dep in DEPENDENCIES.get(name,[])):
            state['tasks'][name]={'status':'DEPENDENCY_NOT_COMPLETE','executed_again':False}
        elif valid(name,path):state['tasks'][name]={'status':'VALIDATED_EXISTING_NEW_STAGE_RECEIPT','executed_again':False}
        else:
            transport=path.parent
            if (transport/'route_stop.json').exists() or (transport/'transport_error.json').exists():
                state['tasks'][name]={'status':'EXTERNAL_ROUTE_REQUIRES_DIAGNOSIS','executed_again':False}
            elif name=='native_clean_reader41' and path.exists():
                state['tasks'][name]={'status':'PARTIAL_EXTERNAL_MODEL_OR_BUDGET_STOP','executed_again':False}
            else:
                log=OUT/(name+'_runner.log')
                try:
                    with log.open('ab') as f:result=subprocess.run(command,cwd=ROOT,stdout=f,stderr=f,timeout=4200)
                    state['tasks'][name]={'status':'COMPLETED' if result.returncode==0 and valid(name,path) else 'FAILED_OR_PARTIAL',
                        'exit_code':result.returncode,'command':command,'log':str(log.relative_to(OUT)),'max_attempts':1}
                except subprocess.TimeoutExpired:
                    state['tasks'][name]={'status':'TIMEOUT','command':command,'log':str(log.relative_to(OUT)),'max_attempts':1}
        save(OUT/'continuation_checkpoint.json',state)
    state['status']='COMPLETED_ALLOWED_CLEAN_STAGES' if all(x['status'] in SUCCESS for x in state['tasks'].values()) else 'PARTIAL'
    state['updated_epoch']=time.time();save(OUT/'continuation_checkpoint.json',state)
    print(json.dumps(state,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
