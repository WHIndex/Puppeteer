"""Offline native-runner fault tests plus real cached NV dry-run evidence."""
import argparse
import json
import tempfile
from pathlib import Path

import igraph as ig
import numpy as np

from common import ROOT, sha, write
from native_index import NativeIndexError, check_embeddings, check_graph_growth, check_new_openie
from native_query import validate_query_vector
from state import inspect_index, inspect_query


def raises(fn, status=None):
    try:
        fn()
    except BaseException as exc:
        return status is None or isinstance(exc, NativeIndexError) and exc.status == status
    return False


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--run',type=Path,required=True)
    args=ap.parse_args();run=args.run.resolve()
    assert run.is_relative_to(ROOT/'runs')
    assert not (run/'native_runner_readiness.json').exists()
    outcome={}
    with tempfile.TemporaryDirectory(dir=run,prefix='mock_runner_') as tmp:
        t=Path(tmp)
        old=ig.Graph(n=2,edges=[(0,1)])
        old.vs['name']=['chunk-a','entity-b']
        new=ig.Graph(n=3,edges=[(0,1),(1,2)])
        new.vs['name']=['chunk-a','entity-b','chunk-c']
        outcome['normal_graph_growth']=check_graph_growth(old,new)==1
        huge=ig.Graph(n=3,edges=[(0,1)]*5001)
        huge.vs['name']=['chunk-a','entity-b','chunk-c']
        outcome['abnormal_graph_edge_growth']=raises(lambda:check_graph_growth(old,huge), 'index_validation_failed')
        file=t/'openie.json'
        write(file,{'docs':[{'idx':'chunk-c','passage':'doc','extracted_entities':['x'],
                            'extracted_triples':[['x','is','y']]}]})
        outcome['normal_openie']=check_new_openie(file,'chunk-c','doc')['idx']=='chunk-c'
        write(file,{'docs':[{'idx':'chunk-c','passage':'doc','extracted_entities':[],
                            'extracted_triples':[]}]})
        outcome['empty_openie']=raises(lambda:check_new_openie(file,'chunk-c','doc'),'native_openie_empty')
        write(file,{'docs':[{'idx':'chunk-c','passage':'doc','extracted_entities':['x'],
                            'extracted_triples':[['x','is','y']]}]*2})
        outcome['duplicate_document_id']=raises(lambda:check_new_openie(file,'chunk-c','doc'),'index_validation_failed')
        outcome['normal_embeddings']=check_embeddings(np.ones((2,2)),np.ones((1,2)),np.ones((1,2)),2)
        outcome['missing_embedding']=raises(lambda:check_embeddings(np.ones((1,2)),np.ones((1,2)),np.ones((1,2)),2),'index_validation_failed')
        saved={'fact':np.ones(2),'passage':np.ones(2)}
        changed={'fact':np.zeros(2),'passage':np.ones(2)}
        validate_query_vector(saved,saved)
        outcome['query_vector_hash_mismatch']=raises(lambda:validate_query_vector(saved,changed))
        q=t/'query'
        outcome['new_cell_not_run']=inspect_query(q)=='not_run'
        q.mkdir();write(q/'status.json',{'status':'query_running'})
        outcome['partial_index_or_query_preserved']=inspect_query(q)=='interrupted_preserved'
        write(q/'status.json',{'status':'completed_valid'})
        outcome['missing_completed_output_detected']=inspect_query(q)=='output_corrupt'
        payload={'qid':'q','arm':'A_clean','query_vector':{'fact_vector_sha256':'x'}}
        trace={'qid':'q','arm':'A_clean','query_vector_validation':{'fact_vector_sha256':'x'}}
        write(q/'native_result.json',payload);write(q/'native_trace.json',trace)
        write(q/'query_vector_validation.json',trace['query_vector_validation'])
        write(q/'output_hashes.json',{name:sha(q/name) for name in ('native_result.json','native_trace.json','query_vector_validation.json')})
        outcome['completed_skip_and_resume']=inspect_query(q)=='completed_valid'
        outcome['same_condition_duplicate_submission_rejected']=inspect_query(q)!='not_run'
        write(q/'native_result.json',{'bad':'corrupted'})
        outcome['corrupt_output_detected']=inspect_query(q)=='output_corrupt'
        idx=t/'index_case';idx.mkdir()
        write(idx/'status.json',{'status':'index_running'})
        outcome['partial_index_detected']=inspect_index(idx)=='interrupted_preserved'
    dry=run/'native_cases/aaaf85840bda11eba7f7acde48001122/A_clean/query'
    if inspect_query(dry)=='completed_valid':
        result=json.loads((dry/'native_result.json').read_text())
        outcome['real_cached_nv_clean_dry_run']=bool(result['graph_5']['gold']['complete_at_5']) and result['api_calls_in_process']==0
        outcome['same_recognition_top5_top6']=set(result['graph_5']['selected_phrase_node_ids']).issubset(set(result['graph_6']['selected_phrase_node_ids']))
    else:
        outcome['real_cached_nv_clean_dry_run']=False
        outcome['same_recognition_top5_top6']=False
    passed=all(outcome.values())
    write(run/'native_runner_readiness.json',{'status':'passed_zero_api' if passed else 'failed',
          'tests':outcome,'dry_historical_qid':'aaaf85840bda11eba7f7acde48001122',
          'dry_status':inspect_query(dry),'api_calls_for_tests':0})
    print('RUNNER_READINESS',passed,len(outcome),outcome)
    if not passed:raise SystemExit(2)


if __name__=='__main__':main()
