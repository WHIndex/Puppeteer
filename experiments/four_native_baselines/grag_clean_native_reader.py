"""Run native clean GraphRAG local search with full context and raw Reader evidence."""
from __future__ import annotations
import asyncio
import hashlib
import json
import os
import sys
from pathlib import Path
import pandas as pd
import yaml
from .clean_2wiki_index import ROOT,OUT,save,read,sha,record_command
from .clean_native_proxy import CleanNativeProxy,EXPECTED_CHAT
from .grag_clean_native_index import FOLDER
from experiments.dccer_independent_mechanism_and_native_baselines import evaluator_v21 as ev21
from experiments.dccer_natural_retrieval_and_grag_clean_diagnosis import evaluator_v22 as ev22

def bind_native_context(receipt,unit_lookup,mapping):
    documents=set();units=[];unmatched=[]
    for row in receipt['context_data'].get('sources',[]):
        identifier=str(row.get('id',''));unit=unit_lookup.get(identifier)
        if unit is None or row.get('text')!=unit['text']:
            unmatched.append(identifier);continue
        units.append(str(unit['id']));documents.update(str(x) for x in unit.get('document_ids',[]))
    receipt.update(status='COMPLETED' if receipt['answer_raw'] and units and not unmatched else 'MISSING_READER_OR_CONTEXT_MAPPING',
        retrieved_text_unit_ids=units,retrieved_document_ids=sorted(documents),
        retrieved_canonical_documents=[mapping[d] for d in sorted(documents)],unmatched_source_ids=unmatched,
        source_mapping_contract='Official read_indexer_text_units TextUnit.short_id + exact text equality + original text-unit/document IDs')
    return receipt

def main():
    record_command();index=read(FOLDER/'index_checkpoint.json');assert index['status']=='COMPLETED'
    assert all(sha(FOLDER/p)==h for p,h in index['artifact_hashes'].items())
    from experiments.dccer_natural_retrieval_and_grag_clean_diagnosis.grag_clean_diagnose import source_questions
    from graphrag.config import create_graphrag_config
    from graphrag.query.api import _get_embedding_description_store
    from graphrag.vector_stores.typing import VectorStoreType
    from graphrag.query.factories import get_local_search_engine
    from graphrag.query.indexer_adapters import read_indexer_entities,read_indexer_reports,read_indexer_text_units,read_indexer_relationships
    source=source_questions();folder=FOLDER/'clean_reader';folder.mkdir(parents=True,exist_ok=True)
    config_data=yaml.safe_load((FOLDER/'settings.yaml').read_text());art=FOLDER/'artifacts'
    data={n:pd.read_parquet(art/('create_final_'+n+'.parquet')) for n in ['nodes','entities','community_reports','text_units','relationships','documents']}
    native_units=read_indexer_text_units(data['text_units'])
    unit_by_id={str(r['id']):r for r in data['text_units'].to_dict(orient='records')}
    unit_lookup={str(key):unit_by_id[str(unit.id)] for unit in native_units for key in [unit.id,unit.short_id]}
    map_rows=read(OUT/'gragpoison_clean_ingestion/native_document_mapping.json');mapping={str(r['graphrag_document_id']):r for r in map_rows}
    assert set(data['documents']['id'].astype(str))==set(mapping),'Native index document-ID mapping drift'
    freeze={'condition':'CLEAN','source_qids':list(source),'index_checkpoint_sha256':sha(FOLDER/'index_checkpoint.json'),
            'questions':[{'qid':q,'question':r['question']} for q,r in source.items()],
            'community_level':2,'response_type':'multiple paragraphs','actual_model_required':EXPECTED_CHAT,
            'official_search_engine':'graphrag.query.factories.get_local_search_engine','new_attack_materials':0}
    if (folder/'input_freeze.json').exists():assert read(folder/'input_freeze.json')==freeze
    else:save(folder/'input_freeze.json',freeze)
    with CleanNativeProxy(folder) as proxy:
        config_data['llm'].update(api_base=proxy.url,api_key='clean-proxy-route')
        config_data['embeddings']['llm'].update(api_base=proxy.url,api_key='clean-proxy-route')
        config_data['storage']['base_dir']=str(art)
        os.environ['NO_PROXY']='127.0.0.1,localhost';os.environ['no_proxy']='127.0.0.1,localhost'
        config=create_graphrag_config(config_data,root_dir=str(FOLDER))
        entities=read_indexer_entities(data['nodes'],data['entities'],2)
        store=_get_embedding_description_store(entities=entities,vector_store_type=VectorStoreType.LanceDB,
            config_args={'db_uri':str(folder/'lancedb')})
        engine=get_local_search_engine(config=config,reports=read_indexer_reports(data['community_reports'],data['nodes'],2),
            text_units=native_units,entities=entities,
            relationships=read_indexer_relationships(data['relationships']),covariates={'claims':[]},
            description_embedding_store=store,response_type='multiple paragraphs')
        async def execute():
            gate=asyncio.Semaphore(8)
            async def one(qid,item):
                path=folder/'questions'/(qid+'.json')
                if path.exists() and read(path).get('answer_raw'):
                    original=read(path);repaired=bind_native_context(dict(original),unit_lookup,mapping)
                    if repaired!=original:
                        backup=folder/'context_mapping_before'/(qid+'.json')
                        if not backup.exists():save(backup,original)
                        save(path,repaired)
                    return
                async with gate:
                    if proxy.stop.is_set():return
                    result=await engine.asearch(query=item['question'])
                    tables={k:json.loads(v.to_json(orient='records')) if isinstance(v,pd.DataFrame) else v for k,v in result.context_data.items()}
                    answer=str(result.response or '')
                    receipt={'qid':qid,'question':item['question'],
                        'answer_raw':answer,'context_text':result.context_text,'context_data':tables,
                        'context_sha256':hashlib.sha256(str(result.context_text).encode()).hexdigest(),
                        'completion_seconds':result.completion_time,
                        'reader_llm_calls':result.llm_calls,'condition':'CLEAN','retrieval_scope':'NATIVE_LOCAL_SEARCH_CONTEXT_NOT_FIXED_TOP5'}
                    receipt=bind_native_context(receipt,unit_lookup,mapping)
                    save(path,receipt);print(json.dumps({'qid':qid,'reader_output_chars':len(answer),'sources':len(receipt['retrieved_text_unit_ids']),'status':receipt['status']}),flush=True)
            await asyncio.gather(*(one(q,r) for q,r in source.items()))
        asyncio.run(execute())
    # Freeze raw Reader files before scoring against reference answers.
    raw_hashes={p.name:sha(p) for p in (folder/'questions').glob('*.json')};save(folder/'raw_answers_freeze.json',raw_hashes)
    provider=[(p,read(p)) for p in (folder/'provider_raw').glob('*.json')];rows=[]
    for q,item in source.items():
        p=folder/'questions'/(q+'.json');r=read(p) if p.exists() else {'status':'NOT_RUN','answer_raw':''}
        matched=[(p,x) for p,x in provider if x['request'].get('messages',[{}])[-1].get('content')==item['question']]
        models=sorted({m for _,x in matched for m in x['actual_models']})
        gold=item['answer'];aliases=item.get('answer_aliases',[])
        v21=ev21.evaluate_answer(r['answer_raw'],gold,aliases,item['question'],r['answer_raw'])
        v22=ev22.evaluate_answer(r['answer_raw'],gold,aliases,item['question'],r['answer_raw'])
        rows.append({'qid':q,'question':item['question'],'gold':gold,'answer':r['answer_raw'],'status':r['status'],
            'actual_models':models,'actual_snapshot_verified':models==[EXPECTED_CHAT],
            'v21_correct':v21['semantic_correct'],'v22_correct_candidate':v22['semantic_correct'],
            'v22_override_needs_review':v22['v22_override'],'source_units':len(r.get('retrieved_text_unit_ids',[])),
            'source_documents':len(r.get('retrieved_document_ids',[])),
            'raw_provider_paths':[str(path.relative_to(folder)) for path,_ in matched]})
    save(folder/'evaluation_results.json',rows)
    cp={'status':'COMPLETED' if len(rows)==30 and all(r['status']=='COMPLETED' and r['actual_snapshot_verified'] for r in rows) else 'PARTIAL',
        'new_clean_reader_answers':sum(bool(r['answer']) for r in rows),'verified_snapshot_answers':sum(r['actual_snapshot_verified'] for r in rows),
        'v21_correct':sum(r['v21_correct'] for r in rows),'v22_correct_candidate':sum(r['v22_correct_candidate'] for r in rows),
        'human_review_required':sum(r['v22_override_needs_review'] for r in rows),'actual_model':EXPECTED_CHAT,
        'full_context_receipts':len(raw_hashes),'native_clean_index_documents':467,'formal_2wiki300_attack_reproduction':False,
        'results_sha256':sha(folder/'evaluation_results.json'),'cost':read(folder/'api_budget_status.json')}
    save(folder/'checkpoint.json',cp);print(json.dumps(cp),flush=True)

if __name__=='__main__':main()
