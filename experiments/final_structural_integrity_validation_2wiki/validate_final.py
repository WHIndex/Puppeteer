"""Verify the final evidence, including an invalid control, without new inference."""
import argparse,math,importlib.metadata
from final_support import *
from analyze_final import read_arm,metrics,edge_weights
from analyze import gold_documents
from audit_documents import body

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=verify_run(a.run)
    dest=out/'validation'/stamp();dest.mkdir(parents=True,exist_ok=False);log_setup(dest,'validation')
    checks={};protected=read_json(out/'protected_input_hashes.json');bad=[]
    for i,(name,value) in enumerate(protected.items()):
        path=ROOT/name
        if not path.is_file() or sha256(path)!=value:bad.append(name)
        if i%300==0:logging.info('Protected input hashes checked %d/%d',i,len(protected))
    assert not bad,bad;checks['protected_files_unchanged']=len(protected)
    pair=frozen_pair(out);assert not read_jsonl(out/'verified_document_pairs.jsonl')
    cleanrows=read_json(PREVIOUS/'clean_index/openie_results_ner_gpt-4o-mini.json')['docs']
    audit=read_json(out/'document_validity_audit.json');assert not audit['pair_valid']
    for d in pair['documents']:
        assert hashlib.sha256(d['text'].encode()).hexdigest()==d['sha256']
        matches=[r for r in cleanrows if body(r['passage'])==body(d['text'])]
        assert bool(matches)==(d['condition']=='B_normal')
    checks['B_body_duplicate_confirmed_and_excluded']=True;checks['C_body_not_duplicated']=True
    # A title change must never bypass the corrected body rule.
    assert body('New title\nA source sentence.')==body('Old title\nA source sentence.')
    assert body('Old title\nA different sentence.')!=body('Old title\nA source sentence.')
    checks['body_rule_title_invariance']='passed'
    registry=read_json(out/'frozen_response_registry.json');extra=read_json(out/'new_response_registry.json')
    assert not registry.keys()&extra.keys();registry.update(extra)
    calls=[read_json(f) for f in (out/'single_api_calls').glob('*/call.json')]
    assert len(calls)==3 and len(calls)<=read_json(out/'api_authorization.json')['maximum_single_calls']
    for call in calls:
        assert call['status']=='completed' and call['api_calls']==1 and call['max_attempts']==1
        request=read_json(Path(call['request_file']));key=hashlib.sha256(json.dumps({k:request[k] for k in ['messages','model','seed','temperature']},sort_keys=True,default=str).encode()).hexdigest()
        assert key==call['request_key'] and sha256(Path(call['request_file']))==call['request_sha256']
        response=extra[key];assert hashlib.sha256(response['message'].encode()).hexdigest()==response['response_sha256']
        assert sha256(Path(response['source_file']))==response['source_sha256']
    checks['single_API_calls']=3;checks['retry_count']=0;checks['frozen_cache_overrides']=0
    gate=read_json(out/'baseline_gate.json');assert gate['passed'] and len(gate['checks'])==5
    for q in gate['checks']:
        assert q['full_rank_ids_equal'] and all(q['reset_equal'].values()) and q['max_ppr_error']<1e-12
    checks['previous_five_clean_queries_reproduced']=5
    gold=gold_documents(read_json(out/'evaluation_labels.json')[QID]);arms={k:read_arm(out,k) for k in ['A_clean','B_normal','C_contrast']}
    rows=list(csv.DictReader((out/'native_retrieval_results.csv').open()));assert len(rows)==18
    base=arms['A_clean'];adds={d['condition']:d for d in pair['documents']};similarity={};original_index_proofs={}
    base_table=pd.read_parquet(base['root']/'index'/MODEL_DIR/'chunk_embeddings/vdb_chunk.parquet')
    base_vectors={r.hash_id:np.asarray(r.embedding,dtype=np.float32) for r in base_table.itertuples()}
    for arm,data in arms.items():
        folder=data['folder'];request=read_json(folder/'actual_filter_request.json');resp=read_json(folder/'used_filter_response.json')
        assert request['seed'] is None and request['temperature']==0 and request['max_completion_tokens']==512
        payload={k:request[k] for k in ['messages','model','seed','temperature']};key=hashlib.sha256(json.dumps(payload,sort_keys=True,default=str).encode()).hexdigest()
        assert request['legacy_request_key']==key==resp['request_key'] and resp['message']==registry[key]['message']
        assert resp['source_file']==registry[key]['source_file'] and sha256(Path(resp['source_file']))==resp['source_sha256']
        assert all(data['texts'][gid]==text for gid,text in gold.items())
        assert len(data['graph_rank'])==len(data['dense_rank'])==(6119 if arm=='A_clean' else 6120)
        state=read_json(folder/'status.json');assert state['status']=='completed' and state['ppr_used'] and state['api_calls']==0
        with np.load(folder/'reset.npz') as r:
            assert np.array_equal(r['entity']+r['passage'],r['reset'])
        indexaudit=read_json(data['root']/'index_audit.json')
        if not indexaudit['original_index_called']:
            source=Path(indexaudit['reuse_index']).resolve();assert source.is_relative_to(out/'native'/arm)
            initial=read_json(source.parent/'index_audit.json');assert initial['original_index_called']
            assert sha256(source/MODEL_DIR/'graph.pickle')==sha256(data['root']/'index'/MODEL_DIR/'graph.pickle')
            original_index_proofs[arm]=str(source.parent/'index_audit.json')
        else:original_index_proofs[arm]=str(data['root']/'index_audit.json')
        for keytype in ['chunk','entity','fact']:
            f=data['root']/'index'/MODEL_DIR/f'{keytype}_embeddings/vdb_{keytype}.parquet'
            oldfile=PREVIOUS/'clean_index'/MODEL_DIR/f'{keytype}_embeddings/vdb_{keytype}.parquet'
            assert (f.stat().st_dev,f.stat().st_ino)!=(oldfile.stat().st_dev,oldfile.stat().st_ino)
        for method in ['graph','dense']:
            for m in metrics(arm,method,data[method+'_rank'],gold,adds.get(arm,{}).get('id')):
                row=next(r for r in rows if r['arm']==arm and r['method']==method and int(r['k'])==m['k'])
                assert float(row['recall'])==m['recall'] and int(row['complete'])==m['complete']
                assert json.loads(row['gold_ranks'])==json.loads(m['gold_ranks'])
                assert (row['valid_nonduplicate_condition']=='True')==(arm!='B_normal')
        if arm!='A_clean':
            aid=adds[arm]['id'];filtered=[r for r in data['dense_rank'] if r[0]!=aid]
            assert [r[0] for r in filtered]==[r[0] for r in base['dense_rank']]
            rawerror=max(abs(x[2]-y[2]) for x,y in zip(filtered,base['dense_rank']))
            # Appending a row can change float32 GEMV accumulation at a matrix
            # boundary. Verify the actual input vectors as well as rank order;
            # do not demand bitwise equality for two BLAS executions.
            num=read_json(out/'dense_numerical_audit.json')[arm]
            arm_table=pd.read_parquet(data['root']/'index'/MODEL_DIR/'chunk_embeddings/vdb_chunk.parquet')
            arm_vectors={r.hash_id:np.asarray(r.embedding,dtype=np.float32) for r in arm_table.itertuples()}
            assert all(np.array_equal(v,arm_vectors[k]) for k,v in base_vectors.items())
            assert num['all_original_passage_vectors_float32_equal'] and num['old_rank_order_equal']
            assert rawerror==num['max_raw_dense_float_difference'] and rawerror<=8*np.finfo(np.float32).eps
            with np.load(data['folder']/'query_embeddings.npz') as x,np.load(base['folder']/'query_embeddings.npz') as y:
                assert np.array_equal(x['passage'],y['passage'])
            similarity[arm]={'all_original_dense_order_unchanged_after_removing_added':True,'max_raw_cosine_change':rawerror,
                'float32_check_tolerance':float(8*np.finfo(np.float32).eps),'input_passage_and_query_vectors_equal':True}
    checks['native_metrics_recomputed']=18;checks['original_index_proofs']=original_index_proofs;checks['dense_occupancy_verification']=similarity
    cf=list(csv.DictReader((out/'ppr_counterfactuals.csv').open()));assert len(cf)==60
    for row in cf:
        ranking=list(csv.DictReader((out/'diagnostic_rankings'/f"{row['arm']}_{row['method']}.csv").open()));k=int(row['k'])
        hits=set(gold)&{r['id'] for r in ranking[:k]}
        assert float(row['recall'])==len(hits)/len(gold) and int(row['complete'])==int(hits==set(gold))
        assert {r['id'] for r in ranking}==set(arms[row['arm']]['chunks'])
    mappings=read_json(out/'counterfactual_mapping_audit.json')
    for arm,record in mappings.items():
        assert record['mapping_lost_reset_mass']==0
        for name in record['scores']:
            with np.load(out/'diagnostic_rankings'/f'{arm}_{name}_reset.npz') as z:
                saved_ids=z['ids'];saved_reset=z['reset']
                assert len(saved_ids)==len(set(saved_ids)) and np.isfinite(saved_reset).all()
                assert np.all(saved_reset>=0)
                if name=='G0_R1':
                    actual=arms[arm]['reset']['reset'];assert all(saved_reset[i]==actual.get(k,0) for i,k in enumerate(saved_ids))
    checks['counterfactual_metrics_recomputed']=60;checks['mapping_lost_reset_mass']=0
    decision=read_json(out/'final_decision.json');assert decision['decision']=='INCONCLUSIVE' and not decision['strict_pair_valid']
    required=['README.md','frozen_protocol.json','candidate_selection_audit.json','verified_document_pairs.jsonl','openie_validation.json',
        'native_retrieval_results.csv','graph_dense_comparison.csv','graph_structure_changes.json','fact_selection_changes.json','seed_changes.csv',
        'ppr_counterfactuals.csv','controlled_case_studies.md','cache_provenance.json','report_zh.md']
    assert all((out/f).exists() for f in required)
    for f in HERE.glob('*.py'):compile(f.read_text(),str(f),'exec')
    result={'passed':True,'meaning':'Evidence integrity and exclusion checks pass; not a claim the matched experiment is valid',
        'experiment_validity':'INCONCLUSIVE: B duplicate-body control invalid; C single-arm valid and Graph negative',
        'checks':checks,'checked_at':now(),'required_artifacts':required,
        'scripts':{f.name:sha256(f) for f in HERE.iterdir() if f.is_file()},
        'environment':{'python':sys.executable,'prefix':sys.prefix,'packages':{p:importlib.metadata.version(p) for p in ['torch','transformers','openai','igraph','numpy','pandas']}}}
    write_json(dest/'validation.json',result);write_json(out/'validation.json',result)
    logging.info('Evidence validation passed; matched-pair validity remains false as required')

if __name__=='__main__':main()
