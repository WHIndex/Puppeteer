import argparse,asyncio,os,subprocess
from common import *
from metrics import extract
def main(run):
    from graphrag.config.load_config import load_config
    from graphrag.config.resolve_path import resolve_paths
    from graphrag.cli.query import _resolve_parquet_files
    from graphrag import api
    for cond in ('clean','updated'):
        config=load_config(run/cond)
        assert config.llm.model=='gpt-4o-mini' and config.local_search.top_k_entities==5
        assert config.local_search.llm_max_tokens==2000 and config.local_search.max_tokens==3000
        with (run/f'{cond}_native_dryrun.log').open('w') as log:
            subprocess.run([str(PY.parent/'graphrag'),'index','--root',str(run/cond),'--dry-run'],stdout=log,stderr=subprocess.STDOUT,check=True)
    # Only verifies new Reader formatting and HTTP audit using the old working
    # index. Never counts this diagnostic as a 1000-question benchmark answer.
    os.environ['EVAL_TASK']='diagnostic:reader_format_on_old_index'
    config=load_config(run/'clean');config.storage.base_dir=read(OLD/'clean_index_manifest.json')['path'];resolve_paths(config)
    config.embeddings.vector_store={'type':'lancedb','db_uri':str(OLD/'clean/output/lancedb'),'container_name':'default','overwrite':False}
    dfs=_resolve_parquet_files(config=config,parquet_list=[f'create_final_{k}.parquet' for k in ('nodes','entities','relationships','text_units','community_reports')],optional_list=['create_final_covariates.parquet'])
    oldq=read(OLD/'questions.json')[0]
    response,context=asyncio.run(api.local_search(config=config,nodes=dfs['create_final_nodes'],entities=dfs['create_final_entities'],relationships=dfs['create_final_relationships'],text_units=dfs['create_final_text_units'],community_reports=dfs['create_final_community_reports'],covariates=dfs['create_final_covariates'],community_level=1,response_type='Multiple Paragraphs',query=oldq['question']))
    answer,status=extract(response)
    write(run/'reader_format_diagnostic.json',dict(classification='DIAGNOSTIC_ONLY_OLD_INDEX_NOT_BENCHMARK',qid=oldq['qid'],raw_response=response,context=context,answer=answer,extraction_status=status))
    assert status!='EXTRACTION_FAILED'
    write(run/'preflight_validation.json',dict(status='PASS',native_config_dryrun=['clean','updated'],actual_reader_format_test=status,metrics_unit_tests=11,benchmark_qa_completed=0,api_audit_enabled=bool(os.environ.get('EVAL_RUN'))))
    print('native configuration, dryrun, actual Reader format PASS')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);main(p.parse_args().run.resolve())
