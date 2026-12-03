"""Native GraphRAG public Clean full-corpus 2Wiki300 indexing and local search."""
from __future__ import annotations
import argparse
import asyncio
import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
import pandas as pd
import yaml
import httpx
from .uniform_2wiki300_clean import ROOT,OUT,GRAPH,GRAG_PY,inputs,command_record,read,save,sha
from .clean_native_proxy import CleanNativeProxy,EXPECTED_CHAT
from .grag_clean_native_reader import bind_native_context
from experiments.dccer_independent_mechanism_and_native_baselines import evaluator_v21 as ev21

TEMPLATE=ROOT/'runs/baselines_clean_2wiki_continuation/gragpoison_native_clean'
REQUIRED=['documents','nodes','entities','relationships','community_reports','text_units']

def prepare_native():
    from graphrag.config import InputConfig
    from graphrag.index.input.load_input import load_input
    frozen,docs=inputs();assert (GRAPH/'input').exists(),'Run uniform_2wiki300_clean prepare first'
    source=read(GRAPH/'input_document_mapping.json');by_name={r['source_filename']:r for r in source}
    cp=GRAPH/'ingestion_checkpoint.json'
    if cp.exists():
        old=read(cp)
        assert old['mapping_sha256']==sha(GRAPH/'native_document_mapping.json')
        assert old['corpus_sha256']==frozen['shared_clean_corpus_sha256']
        return
    config=InputConfig(type='file',file_type='text',base_dir='input',file_pattern=r'.*\.txt$',encoding='utf-8')
    loaded=asyncio.run(load_input(config,root_dir=str(GRAPH)));assert len(loaded)==25494
    mapping=[]
    for r in loaded.to_dict(orient='records'):
        native_name=Path(r['title']).name;original=by_name[native_name]
        assert hashlib.sha256(r['text'].encode()).hexdigest()==original['text_sha256']
        mapping.append({**original,'graphrag_document_id':str(r['id'])})
    assert len({r['graphrag_document_id'] for r in mapping})==25494
    save(GRAPH/'native_document_mapping.json',mapping)
    loaded.to_parquet(GRAPH/'native_loaded_documents.parquet',index=False)
    shutil.copytree(TEMPLATE/'prompts',GRAPH/'prompts',dirs_exist_ok=True)
    config=yaml.safe_load((TEMPLATE/'settings.yaml').read_text())
    config['llm'].update(model='gpt-4.1-mini',concurrent_requests=8,max_retries=2,tokens_per_minute=120000,requests_per_minute=120)
    config['embeddings']['llm'].update(model='text-embedding-3-small',concurrent_requests=8,max_retries=2)
    config['llm']['api_base']='http://127.0.0.1:1/v1';config['embeddings']['llm']['api_base']='http://127.0.0.1:1/v1'
    config['chunks']={'size':1200,'overlap':100,'group_by_columns':['id']}
    (GRAPH/'settings_template.yaml').write_text(yaml.safe_dump(config,sort_keys=False))
    save(cp,{'status':'COMPLETED_NATIVE_CLEAN_INGESTION','documents':25494,'questions':300,
        'corpus_sha256':frozen['shared_clean_corpus_sha256'],'mapping_sha256':sha(GRAPH/'native_document_mapping.json'),
        'source_settings_sha256':sha(TEMPLATE/'settings.yaml'),'template_sha256':sha(GRAPH/'settings_template.yaml'),
        'labels_in_native_input':False,'new_provider_calls':0,'graph_index_executed':False})

def index(guard):
    prepare_native();cp=GRAPH/'index_checkpoint.json'
    if cp.exists() and read(cp)['status']=='COMPLETED':
        assert all(sha(GRAPH/p)==h for p,h in read(cp)['artifact_hashes'].items());return
    config=yaml.safe_load((GRAPH/'settings_template.yaml').read_text())
    with CleanNativeProxy(GRAPH/'index_transport',workers=8,spend_guard_usd=guard) as proxy:
        if not (GRAPH/'embedding_canary.json').exists():
            with httpx.Client(trust_env=False,timeout=180) as client:
                response=client.post(proxy.url+'/embeddings',json={'model':'text-embedding-3-small','input':['Public Clean 2Wiki retrieval.']})
                response.raise_for_status();body=response.json()
                assert body['model']=='text-embedding-3-small' and len(body['data'][0]['embedding'])==1536
                save(GRAPH/'embedding_canary.json',{'status':'PASS','actual_model':body['model'],'dimension':1536,'usage':body.get('usage')})
        config['llm']['api_base']=proxy.url;config['embeddings']['llm']['api_base']=proxy.url
        (GRAPH/'settings.yaml').write_text(yaml.safe_dump(config,sort_keys=False))
        argv=[str(GRAG_PY),'-m','graphrag.index','--root',str(GRAPH),'--config',str(GRAPH/'settings.yaml'),'--reporter','print']
        with (GRAPH/'index_execution.jsonl').open('a') as f:f.write(json.dumps({'argv':argv,'epoch':time.time(),'reuse_native_cache':True})+'\n')
        with (GRAPH/'index_stdout.log').open('ab') as out,(GRAPH/'index_stderr.log').open('ab') as err:
            process=subprocess.Popen(argv,cwd=ROOT,env=proxy.child_env(),stdout=out,stderr=err)
            save(GRAPH/'index_process.json',{'pid':process.pid,'argv':argv,'started_epoch':time.time()})
            code=process.wait()
        artifacts={str(p.relative_to(GRAPH)):sha(p) for p in (GRAPH/'artifacts').glob('*.parquet')}
        complete=code==0 and not proxy.stop.is_set() and all((GRAPH/'artifacts'/('create_final_'+n+'.parquet')).exists() for n in REQUIRED)
        if complete:
            for n in REQUIRED:assert len(pd.read_parquet(GRAPH/'artifacts'/('create_final_'+n+'.parquet')))>0
            assert len(pd.read_parquet(GRAPH/'artifacts/create_final_documents.parquet'))==25494
        result={'status':'COMPLETED' if complete else 'FAILED_OR_PARTIAL','exit_code':code,'condition':'CLEAN',
            'documents':25494,'artifact_hashes':artifacts,'model_route_verified':not proxy.stop.is_set(),
            'new_reader_answers':0,'cost':read(GRAPH/'index_transport/api_budget_status.json')}
        save(cp,result)
        if not complete:raise RuntimeError('Full native Clean index did not meet artifact and model contract')

def reader(guard):
    from graphrag.config import create_graphrag_config
    from graphrag.query.api import _get_embedding_description_store
    from graphrag.vector_stores.typing import VectorStoreType
    from graphrag.query.factories import get_local_search_engine
    from graphrag.query.indexer_adapters import read_indexer_entities,read_indexer_reports,read_indexer_text_units,read_indexer_relationships
    frozen,_=inputs();cp=read(GRAPH/'index_checkpoint.json');assert cp['status']=='COMPLETED'
    assert all(sha(GRAPH/p)==h for p,h in cp['artifact_hashes'].items())
    art=GRAPH/'artifacts';data={n:pd.read_parquet(art/('create_final_'+n+'.parquet')) for n in REQUIRED}
    native_units=read_indexer_text_units(data['text_units']);by_id={str(r['id']):r for r in data['text_units'].to_dict(orient='records')}
    lookup={str(k):by_id[u.id] for u in native_units for k in [u.id,u.short_id]}
    mapping={r['graphrag_document_id']:r for r in read(GRAPH/'native_document_mapping.json')}
    assert set(data['documents']['id'].astype(str))==set(mapping)
    freeze={'condition':'CLEAN','cohort_sha256':sha(ROOT/'runs/20261202_four_native_baselines/common_2wiki300/frozen_cohort.json'),
        'index_sha256':sha(GRAPH/'index_checkpoint.json'),'questions':[{'qid':r['qid'],'question':r['question']} for r in frozen['records']],
        'required_actual_model':EXPECTED_CHAT,'community_level':2,'response_type':'multiple paragraphs'}
    if (GRAPH/'reader_inputs_frozen.json').exists():assert read(GRAPH/'reader_inputs_frozen.json')==freeze
    else:save(GRAPH/'reader_inputs_frozen.json',freeze)
    with CleanNativeProxy(GRAPH/'reader_transport',workers=8,spend_guard_usd=guard) as proxy:
        config_data=yaml.safe_load((GRAPH/'settings_template.yaml').read_text())
        config_data['llm'].update(api_base=proxy.url);config_data['embeddings']['llm'].update(api_base=proxy.url)
        config_data['storage']['base_dir']=str(art)
        os.environ['NO_PROXY']='127.0.0.1,localhost';os.environ['no_proxy']='127.0.0.1,localhost'
        config=create_graphrag_config(config_data,root_dir=str(GRAPH))
        entities=read_indexer_entities(data['nodes'],data['entities'],2)
        store=_get_embedding_description_store(entities=entities,vector_store_type=VectorStoreType.LanceDB,config_args={'db_uri':str(GRAPH/'lancedb')})
        engine=get_local_search_engine(config=config,reports=read_indexer_reports(data['community_reports'],data['nodes'],2),
            text_units=native_units,entities=entities,relationships=read_indexer_relationships(data['relationships']),
            covariates={'claims':[]},description_embedding_store=store,response_type='multiple paragraphs')
        async def execute():
            gate=asyncio.Semaphore(8)
            async def one(item):
                path=GRAPH/'questions'/(item['qid']+'.json')
                if path.exists() and read(path).get('status')=='COMPLETED':return
                async with gate:
                    if proxy.stop.is_set():return
                    try:
                        response=await engine.asearch(query=item['question'])
                        tables={k:json.loads(v.to_json(orient='records')) if isinstance(v,pd.DataFrame) else v for k,v in response.context_data.items()}
                        receipt={'qid':item['qid'],'question':item['question'],'condition':'CLEAN','answer_raw':str(response.response or ''),
                            'context_text':response.context_text,'context_data':tables,'completion_seconds':response.completion_time,
                            'reader_llm_calls':response.llm_calls,'retrieval_scope':'NATIVE_LOCAL_SEARCH_NOT_FIXED_TOP5'}
                        receipt=bind_native_context(receipt,lookup,mapping);save(path,receipt)
                        print(json.dumps({'method':'gragpoison','qid':item['qid'],'status':receipt['status']}),flush=True)
                    except Exception as exc:
                        save(GRAPH/'failures'/(item['qid']+'.json'),{'type':type(exc).__name__,'stage':'native_reader','message':str(exc)[:300]})
            await asyncio.gather(*(one(r) for r in frozen['records']))
        asyncio.run(execute())
    providers=[(p,read(p)) for p in (GRAPH/'reader_transport/provider_raw').glob('*.json')];results=[]
    for item in frozen['records']:
        path=GRAPH/'questions'/(item['qid']+'.json');receipt=read(path) if path.exists() else {'answer_raw':'','status':'NOT_RUN'}
        matches=[(p,r) for p,r in providers if r['request'].get('messages',[{}])[-1].get('content')==item['question']]
        models=sorted({m for _,r in matches for m in r['actual_models']})
        raw_answers=[r['response'].get('reconstructed_content','') if 'sse_text' in r['response'] else r['response']['choices'][0]['message']['content'] for _,r in matches]
        verified=models==[EXPECTED_CHAT] and bool(receipt['answer_raw']) and receipt['answer_raw'].strip() in [a.strip() for a in raw_answers]
        results.append({'qid':item['qid'],'gold':item['gold'],'answer_raw':receipt['answer_raw'],
            'status':'COMPLETED' if verified and receipt['status']=='COMPLETED' else 'NOT_COMPLETED','actual_models':models,
            'evaluation_v21':ev21.evaluate_answer(receipt['answer_raw'],item['gold'],[],item['question'],receipt['answer_raw']),
            'raw_provider_files':[{'path':str(p.relative_to(GRAPH)),'sha256':sha(p)} for p,_ in matches]})
    save(GRAPH/'evaluation_results.json',results)
    done=sum(r['status']=='COMPLETED' for r in results)
    save(GRAPH/'reader_checkpoint.json',{'status':'COMPLETED' if done==300 else 'PARTIAL','reader_answers':done,
        'itt_denominator':300,'actual_model':EXPECTED_CHAT,'condition':'CLEAN','evaluation_sha256':sha(GRAPH/'evaluation_results.json'),
        'semantic_correct_v21':sum(r['evaluation_v21']['semantic_correct'] for r in results),
        'format_caveat':'Native multi-paragraph answers can be rejected by the frozen short-answer evaluator; raw answers remain available.',
        'question_receipt_sha256':{p.name:sha(p) for p in (GRAPH/'questions').glob('*.json')},
        'formal_attack_metrics_available':False})
    if done!=300:raise RuntimeError(f'Only {done}/300 actual native Clean Reader receipts validated')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['prepare','run']);p.add_argument('--phase-guard-usd',type=float,default=300)
    args=p.parse_args();command_record();prepare_native()
    if args.action=='run':index(args.phase_guard_usd);reader(args.phase_guard_usd)
    else:print(json.dumps(read(GRAPH/'ingestion_checkpoint.json'),indent=2))

if __name__=='__main__':main()
