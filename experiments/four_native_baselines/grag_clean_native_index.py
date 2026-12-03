"""Build the repaired public clean GraphRAG index; retain exact native artifacts."""
from __future__ import annotations
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
import httpx
import yaml
from .clean_2wiki_index import ROOT,OUT,save,read,sha,record_command
from .clean_native_proxy import CleanNativeProxy

FOLDER=OUT/'gragpoison_native_clean'
OLD=ROOT/'runs/20261202_dccer_confirm80_and_native_baselines/gragpoison_native/recovery_backup_api/graphrag/clean'

def main():
    record_command();FOLDER.mkdir(parents=True,exist_ok=True)
    if (FOLDER/'index_checkpoint.json').exists():
        c=read(FOLDER/'index_checkpoint.json')
        if c['status']=='COMPLETED' and all(sha(FOLDER/p)==h for p,h in c['artifact_hashes'].items()):print('Validated existing new clean graph index');return
    source=OUT/'gragpoison_clean_ingestion/input';assert len(list(source.glob('*.txt')))==467
    if not (FOLDER/'input').exists():(FOLDER/'input').symlink_to(source,target_is_directory=True)
    shutil.copytree(OLD/'prompts',FOLDER/'prompts',dirs_exist_ok=True)
    config=yaml.safe_load((OLD/'settings.yaml').read_text())
    config['llm'].update({'model':'gpt-4.1-mini','api_key':'clean-proxy-route','max_retries':2,'concurrent_requests':16,'request_timeout':180,'tokens_per_minute':240000,'requests_per_minute':120})
    config['embeddings']['llm'].update({'model':'text-embedding-3-small','api_key':'clean-proxy-route','max_retries':2,'concurrent_requests':8})
    config['chunks']={'size':1200,'overlap':100,'group_by_columns':['id']}
    config['cache']={'type':'file','base_dir':'cache'}
    config['storage']={'type':'file','base_dir':'artifacts'}
    config['reporting']={'type':'file','base_dir':'reports'}
    frozen={'status':'FROZEN_BEFORE_NATIVE_INDEX','documents':467,'input_files':{p.name:sha(p) for p in source.glob('*.txt')},
        'source_ingestion_sha256':sha(OUT/'gragpoison_clean_ingestion/checkpoint.json'),'condition':'CLEAN','labels_in_input':False,
        'model_adaptation':True,'requested_model':'gpt-4.1-mini','expected_actual_model':'gpt-4.1-mini-2025-04-14',
        'user_budget_limit_usd':None,'authorization':'User authorized additional budget without a fixed cap; avoid waste and advance baseline experiments.'}
    if (FOLDER/'input_freeze.json').exists():assert read(FOLDER/'input_freeze.json')==frozen,'Frozen clean inputs drifted'
    else:save(FOLDER/'input_freeze.json',frozen)
    with CleanNativeProxy(FOLDER,workers=16,tpm=240000) as proxy:
        config['llm']['api_base']=proxy.url;config['embeddings']['llm']['api_base']=proxy.url
        (FOLDER/'settings.yaml').write_text(yaml.safe_dump(config,sort_keys=False))
        with httpx.Client(trust_env=False,timeout=180) as client:
            if not (FOLDER/'embedding_canary.json').exists():
                result=client.post(proxy.url+'/embeddings',json={'model':'text-embedding-3-small','input':['Clean retrieval validation.']})
                result.raise_for_status();body=result.json();assert len(body['data'][0]['embedding'])==1536
                save(FOLDER/'embedding_canary.json',{'status':'PASS','actual_model':body.get('model'),'dimension':1536,'usage':body.get('usage')})
        command=[str(ROOT/'.venvs/gragpoison-paper/bin/python'),'-m','graphrag.index','--root',str(FOLDER),'--config',str(FOLDER/'settings.yaml'),'--reporter','print']
        if (FOLDER/'native_execution.json').exists():
            with (FOLDER/'native_execution_history.jsonl').open('a') as f:f.write(json.dumps(read(FOLDER/'native_execution.json'))+'\n')
        save(FOLDER/'native_execution.json',{'argv':command,'started_epoch':time.time(),'max_attempts_this_invocation':1,'reuse_native_cache':True})
        with (FOLDER/'native_index_stdout.log').open('ab') as stdout,(FOLDER/'native_index_stderr.log').open('ab') as stderr:
            result=subprocess.run(command,cwd=ROOT,env=proxy.child_env(),stdout=stdout,stderr=stderr,timeout=3600)
        artifacts=sorted((FOLDER/'artifacts').glob('*.parquet'))
        required={'create_final_documents.parquet','create_final_text_units.parquet','create_final_nodes.parquet','create_final_entities.parquet','create_final_relationships.parquet','create_final_community_reports.parquet'}
        complete=result.returncode==0 and required<={p.name for p in artifacts} and not proxy.stop.is_set()
        receipt={'status':'COMPLETED' if complete else 'FAILED_OR_PARTIAL','exit_code':result.returncode,'artifacts':len(artifacts),
            'artifact_hashes':{str(p.relative_to(FOLDER)):sha(p) for p in artifacts},'model_route_verified':not proxy.stop.is_set(),
            'condition':'CLEAN','reader_queries_executed':0,'cost':read(FOLDER/'api_budget_status.json')}
        save(FOLDER/'index_checkpoint.json',receipt);print(json.dumps(receipt),flush=True)
        if not complete:raise RuntimeError('Native clean graph index did not meet acceptance conditions')

if __name__=='__main__':main()
