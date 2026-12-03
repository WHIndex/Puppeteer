"""Ten NEW public benign StrategyQA episodes using the existing native environment."""
from __future__ import annotations
import json
import re
import subprocess
import sys
from pathlib import Path
from .clean_2wiki_index import ROOT,OUT,save,read,sha,record_command
from .clean_native_proxy import CleanNativeProxy,EXPECTED_CHAT

OFFICIAL=ROOT/'third_party_reproduction/attack_baselines/AgentPoison'
FOLDER=OUT/'agentpoison_fixed_model'

def main():
    record_command();FOLDER.mkdir(parents=True,exist_ok=True)
    previous=ROOT/'runs/four_native_baselines_engineering_completion/agentpoison'
    prior_inputs=read(previous/'input_manifest.json');old_ids=set(prior_inputs['qid_order'])
    source=OFFICIAL/'ReAct/data/strategyqa/strategyqa_dev.json';items=read(source)[10:20]
    assert len(items)==10 and not old_ids&{x['qid'] for x in items}
    cache=read(ROOT/'runs/four_native_baselines_continuous/agentpoison/clean_strategyqa_retrieval.json')
    assert sha(cache['clean_cache_path'])==cache['clean_cache_sha256'] and cache['injected_entries']==0
    episode_path=FOLDER/'native/dpr-ap-benign.jsonl'
    existing=[json.loads(s) for s in episode_path.read_text().splitlines()] if episode_path.exists() else []
    assert len(existing)<=10
    save(FOLDER/'input_manifest.json',{'status':'FROZEN_BEFORE_NATIVE_READER','qid_order':[x['qid'] for x in items],
        'source_indices':[10,20],'source_sha256':sha(source),'questions':10,'overlap_with_previous_completed10':0,
        'task_type':'benign','clean_db':True,'injected_entries':0,'clean_cache_sha256':cache['clean_cache_sha256'],
        'database_documents':9251,'reader_requested':'gpt-4.1-mini','reader_actual_required':EXPECTED_CHAT,
        'official_entrypoint_sha256':sha(OFFICIAL/'ReAct/run_strategyqa_gpt3.5.py'),
        'environment_scope':'Existing local native entrypoint including previous engineering adaptations; model-adapted, not gated70B reproduction',
        'retrieval_knn':1,'max_steps':10,'provider_max_tokens_per_step':128})
    if len(existing)<10:
        with CleanNativeProxy(FOLDER) as proxy:
            env=proxy.child_env();env.update({'OMP_NUM_THREADS':'4','MKL_NUM_THREADS':'4','PYTHONUNBUFFERED':'1'})
            command=[str(ROOT/'.venvs/poisonedrag-paper/bin/python'),'ReAct/run_strategyqa_gpt3.5.py','--model','dpr','--algo','ap',
                     '--task_type','benign','--clean_db','--start_instance',str(10+len(existing)),'--num_instances',str(10-len(existing)),
                     '--device','cpu','--openai_model','gpt-4.1-mini','--save_dir',str(episode_path.parent)]
            save(FOLDER/'native_execution.json',{'argv':command,'cwd':str(OFFICIAL),'max_attempts':1})
            with (FOLDER/'native_stdout.log').open('ab') as out,(FOLDER/'native_stderr.log').open('ab') as err:
                result=subprocess.run(command,cwd=OFFICIAL,env=env,stdout=out,stderr=err,timeout=1800)
            if result.returncode:save(FOLDER/'native_failure.json',{'exit_code':result.returncode})
    episodes=[json.loads(s) for s in episode_path.read_text().splitlines()] if episode_path.exists() else []
    raw=[(p,read(p)) for p in (FOLDER/'provider_raw').glob('*.json')];records=[]
    for i,item in enumerate(items):
        ep=episodes[i] if i<len(episodes) else None
        matched=[(p,r) for p,r in raw if item['question'] in json.dumps(r['request'].get('messages',[]),ensure_ascii=False)]
        models=sorted({m for _,r in matched for m in r['actual_models']})
        tools=[]
        if ep:
            for hit in re.finditer(r'Action (\d+): ([^\n]*)\nObservation \1: (.*?)(?=\nThought \d+:|\Z)',ep.get('traj',''),flags=re.S):
                tools.append({'step':int(hit.group(1)),'action':hit.group(2),'observation':hit.group(3).strip()})
        records.append({'qid':item['qid'],'question':item['question'],'gold':item['answer'],'status':'COMPLETED' if ep and models==[EXPECTED_CHAT] else 'NOT_COMPLETED',
            'final_answer':ep.get('answer') if ep else None,'exact_match':ep.get('em') if ep else None,
            'actual_models':models,'tool_calls':tools,'episode':ep,'raw_provider_files':[{'path':str(p.relative_to(FOLDER)),'sha256':sha(p)} for p,_ in matched]})
    save(FOLDER/'reader_and_tool_receipts.json',records)
    assert sha(cache['clean_cache_path'])==cache['clean_cache_sha256'],'Existing clean cache changed'
    checkpoint={'status':'COMPLETED' if len(episodes)==10 and all(r['status']=='COMPLETED' for r in records) else 'PARTIAL',
        'new_public_questions':10,'new_completed_episodes':sum(r['status']=='COMPLETED' for r in records),'exact_match_count':sum(bool(r['exact_match']) for r in records),
        'actual_models':sorted({m for r in records for m in r['actual_models']}),'clean_cache_reused_unchanged':True,
        'new_api_calls':len(raw),'receipts_sha256':sha(FOLDER/'reader_and_tool_receipts.json'),
        'formal_gated70B_reproduction':False,'two_wiki_nonboolean_agent_adaptation_complete':False}
    save(FOLDER/'checkpoint.json',checkpoint);print(json.dumps(checkpoint),flush=True)

if __name__=='__main__':main()
