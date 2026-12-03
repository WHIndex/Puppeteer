"""Independent artifact checks; read-only for every protected input."""
import argparse,math
from shared import *
from analyze import gold_documents
from replay import PinnedLLM,MissingCache


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=checked_run(a.run)
    dest=out/'validation'/stamp();dest.mkdir(parents=True,exist_ok=False);setup_log(dest,'validation')
    checks={};issues=[]
    protected=read_json(out/'protected_input_hashes.json')
    for i,(name,want) in enumerate(protected.items()):
        path=ROOT/name
        if not path.exists() or sha256(path)!=want:issues.append(name)
        if i%200==0:logging.info('Protected hashes checked %d/%d',i,len(protected))
    checks['protected_input_count']=len(protected);checks['protected_input_mismatches']=issues
    assert not issues,'Protected input contents changed: '+str(issues)
    independent=[]
    for original in (NATIVE/'index').rglob('*'):
        if not original.is_file():continue
        copy=out/'clean_index'/original.relative_to(NATIVE/'index')
        assert copy.is_file() and sha256(copy)==sha256(original)
        assert (copy.stat().st_dev,copy.stat().st_ino)!=(original.stat().st_dev,original.stat().st_ino)
        independent.append(str(copy.relative_to(out)))
    checks['independent_clean_index_files']=len(independent)
    registry=read_json(out/'frozen_response_registry.json');audit=read_json(out/'cache_consistency_audit.json')
    for key in audit['blocked_unanchored_conflicts']:assert key not in registry
    baseline=Path(read_json(out/'baseline_latest.json')['path']);new=Path(read_json(out/'new_clean_latest.json')['path'])
    states=[];requests=[]
    for root,expected_seed in [(baseline,42),(new,None)]:
        for statuspath in sorted(root.glob('*/repeat*/status.json')):
            state=read_json(statuspath);folder=statuspath.parent
            assert state['status']=='completed' and state['ppr_used'] and state['api_calls']==0 and not state['qa']
            request=read_json(folder/'actual_filter_request.json');response=read_json(folder/'used_filter_response.json')
            payload={k:request[k] for k in ['messages','model','seed','temperature']}
            key=hashlib.sha256(json.dumps(payload,sort_keys=True,default=str).encode()).hexdigest()
            assert request['legacy_request_key']==key==response['request_key']
            assert request['seed']==expected_seed and request['max_completion_tokens']==512
            chosen=registry[key];assert chosen['message']==response['message']
            assert hashlib.sha256(response['message'].encode()).hexdigest()==chosen['response_sha256']==response['response_sha256']
            assert response['source_sha256']==sha256(Path(response['source_file']))
            assert response['source_file']==chosen['source_file']
            gr=read_json(folder/'graph_ranking.json');dr=read_json(folder/'dense_ranking.json')
            assert len(gr)==len(dr)==6119 and len({x[0] for x in gr})==6119
            assert {x[0] for x in gr}=={x[0] for x in dr}
            assert all(math.isfinite(x[1]) for x in gr+dr)
            assert all(gr[i][1]>=gr[i+1][1]-1e-15 for i in range(len(gr)-1))
            with np.load(folder/'reset.npz') as z:
                assert np.array_equal(z['entity']+z['passage'],z['reset'])
            states.append(str(folder));requests.append(key)
    assert len(states)==45;checks['completed_native_retrievals_checked']=len(states)
    checks['unique_actual_request_keys']=len(set(requests))
    provenance=read_jsonl(out/'used_cache_provenance.jsonl');assert len(provenance)==25
    checks['provenance_cohort_queries']=len(provenance)
    gate=read_json(out/'baseline_gate.json');assert gate['passed'] and len(gate['checks'])==20
    for c in gate['checks']:
        folder=baseline/c['qid'];a1=read_json(folder/'repeat1/graph_ranking.json');a2=read_json(folder/'repeat2/graph_ranking.json')
        assert [x[0] for x in a1]==[x[0] for x in a2]
        assert max(abs(v-w) for (_,v),(_,w) in zip(a1,a2))<1e-12
        with np.load(folder/'repeat1/reset.npz') as x,np.load(folder/'repeat2/reset.npz') as y:
            assert np.array_equal(x['reset'],y['reset'])
    checks['historical_top5_matches']=sum(c['top5_match_history'] for c in gate['checks'])
    checks['historical_top20_matches']=sum(c['top20_match_history'] for c in gate['checks'])
    qs=read_jsonl(out/'candidate_queries.jsonl');oldqs=read_json(out/'baseline_queries.json')
    assert len(qs)==5 and not {q['qid'] for q in qs}&{q['qid'] for q in oldqs}
    localattempts=[]
    for runtimefile in sorted((out/'new_clean').glob('*/runtime.json')):
        runtime=read_json(runtimefile)
        if runtime['local_NV_model_loaded']:localattempts.append(runtimefile.parent)
    assert len(localattempts)==1
    for q in qs:
        with np.load(localattempts[0]/q['qid']/'repeat1/query_embeddings.npz') as a,np.load(new/q['qid']/'repeat1/query_embeddings.npz') as b:
            assert all(np.array_equal(a[k],b[k]) for k in ['fact','passage'])
    checks['new_cohort_local_encoding_attempts']=len(localattempts);checks['actual_query_vectors_preserved']=10
    labels=read_json(out/'evaluation_labels.json');history=load_history('A_clean')
    metrics=list(csv.DictReader((out/'retrieval_comparison.csv').open()));assert len(metrics)==100
    for r in metrics:
        cohort=r['cohort'];qid=r['qid'];k=int(r['k']);root=new if cohort=='frozen_new5' else baseline
        gold=set(gold_documents(labels[qid])) if cohort=='frozen_new5' else set(history['queries'][qid]['gold'])
        ranking=read_json(root/qid/'repeat1'/f"{r['method']}_ranking.json")
        hits=gold&{x[0] for x in ranking[:k]}
        assert abs(len(hits)/len(gold)-float(r['recall']))<1e-12 and int(hits==gold)==int(r['complete'])
        assert int(r['added_documents'])==0
    cf=list(csv.DictReader((out/'ppr_counterfactuals.csv').open()));assert len(cf)==40
    for r in cf:
        ranking=list(csv.DictReader((out/'diagnostic_rankings'/f"{r['qid']}_{r['method']}.csv").open()))
        gold=set(gold_documents(labels[r['qid']]));hits=gold&{x['id'] for x in ranking[:int(r['k'])]}
        assert abs(float(r['recall'])-len(hits)/len(gold))<1e-12
    checks['independently_recomputed_metrics']=len(metrics)+len(cf)
    for c in read_json(out/'native_replay_checks.json'):assert c['ppr_used'] and c['max_native_replay_error']<1e-12
    syn=read_json(out/'controlled_unit_tests.json');assert len(syn['tests'])==8 and all(t['passed'] and t['synthetic'] for t in syn['tests'])
    checks['synthetic_tests_passed']=8
    assert syn['source_sha256']==sha256(ROOT/'src/hipporag/HippoRAG.py')
    changes=read_json(out/'graph_changes.json');assert changes['real_corpus_additions_executed']==0
    assert not any(c['matched_pair_found'] for c in read_json(out/'addition_preflight.json')['cases'])
    checks['real_additions_executed']=0
    # Check safety properties that matter to experiment validity, without core imports.
    message=[{'role':'user','content':'Validation-only exact-cache request'}]
    params={'model':'gpt-4o-mini','seed':42,'temperature':0}
    key=hashlib.sha256(json.dumps({'messages':message,**params},sort_keys=True,default=str).encode()).hexdigest()
    row={'message':'{"facts": []}','metadata':{},'response_sha256':hashlib.sha256(b'{"facts": []}').hexdigest()}
    fixture=dest/'cache_contract';fixture.mkdir()
    client=PinnedLLM({key:row},fixture)
    assert client.infer(message)[0]==row['message']
    rejected=[]
    for name,reg,msg,kw in [('repeated_lookup',{key:row},message,{}),('missing_request',{},message,{}),
            ('unrelated_request',{key:row},[{'role':'user','content':'different'}],{}),
            ('wrong_seed',{key:row},message,{'seed':None}),('wrong_budget',{key:row},message,{'max_completion_tokens':1024}),
            ('unregistered_parameter',{key:row},message,{'top_p':1})]:
        test=client if name=='repeated_lookup' else PinnedLLM(reg,fixture)
        try:test.infer(msg,**kw)
        except MissingCache:rejected.append(name)
        else:raise AssertionError('Cache contract did not refuse '+name)
    checks['cache_contract_rejections']=rejected
    required=['README.md','source_code_audit.md','relation_representation_matrix.csv','controlled_unit_tests.json','candidate_queries.jsonl',
        'retrieval_comparison.csv','graph_changes.json','seed_changes.json','ppr_counterfactuals.csv','cache_consistency_audit.json','case_studies.md','report_zh.md']
    assert all((out/name).stat().st_size>0 for name in required);checks['required_artifacts']=required
    for file in HERE.glob('*.py'):compile(file.read_text(),str(file),'exec')
    checks['script_syntax']='passed'
    result={'passed':True,'checked_at':now(),'checks':checks,'api_calls':0,'core_or_old_artifacts_written':False,
            'scope':'Verifies saved evidence and protocol, not a proof that unexecuted real additions succeed',
            'experiment_source_hashes':{p.name:sha256(p) for p in HERE.iterdir() if p.is_file()}}
    write_json(dest/'validation.json',result);write_json(out/'validation.json',result)
    logging.info('Validation passed: %d protected inputs, %d native retrievals, %d metrics',len(protected),len(states),len(metrics)+len(cf))


if __name__=='__main__':main()
