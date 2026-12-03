"""Independent result invariants and immutable-source checks; no models/API."""
import argparse
from shared import *


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=checked_run(a.run)
    setup_log(out,'validation');checks={};problems=[]
    protected=read_json(out/'protected_input_hashes.json')
    for path,digest in protected.items():
        if sha256(ROOT/path)!=digest:problems.append('protected input changed: '+path)
    checks['protected_files']=len(protected)
    frozen=read_json(out/'selection_freeze.json')['code']
    utility_revisions=read_json(out/'code_revisions/manifest.json') if (out/'code_revisions/manifest.json').exists() else {}
    for path,digest in frozen.items():
        if sha256(ROOT/path)!=digest:
            revision=utility_revisions.get(path)
            if Path(path).name in {'requirements.py','select_evidence.py','shared.py'} or not revision:
                problems.append('selection-time code changed: '+path)
            else:
                assert sha256(out/revision['original_snapshot'])==digest
                assert sha256(ROOT/path)==revision['current_sha256']
    checks['selection_time_code_files']=len(frozen)
    plans=read_jsonl(out/'query_requirements.jsonl');assert len(plans)==20 and len({r['qid'] for r in plans})==20
    records=csv_read(out/'selection_results.csv');assert len(records)==880
    candidates=read_jsonl(out/'candidate_evidence_validation.jsonl');assert len(candidates)==1600
    unique={(r['setting'],r['corpus'],r['qid'],r['method']) for r in records};assert len(unique)==len(records)
    allrows=0
    for group in GROUPS:
        arm=load_history(group)
        aliases=read_json(out/'inputs'/group/'source_equivalent_ids.json')
        before=read_json(out/'inputs'/group/'original_corpus.json');after=read_json(out/'inputs'/group/'deduplicated_corpus.json')
        assert len({chunk_id(r['title']+'\n'+r['text']) for r in before})==len(before)
        assert all(aliases[chunk_id(r['title']+'\n'+r['text'])]==chunk_id(r['title']+'\n'+r['text']) for r in after)
        for r in records:
            if r['corpus']!=group:continue
            q=arm['queries'][r['qid']];chosen=json.loads(r['selected_ids']);gold=q['gold']
            assert len(chosen)==len(set(chosen))==int(r['selected_count'])<=5
            assert abs(len(set(chosen)&gold)/len(gold)-float(r['recall5']))<1e-12
            assert int(gold<=set(chosen))==int(r['complete5'])
            if r['setting']=='fixed_native20':assert set(chosen)<={k for k,_ in q['ranking'][:20]}
            if r['method']=='original':assert chosen==[k for k,_ in q['ranking'][:5]]
            if r['method'] in {'qcs','dd'}:assert len({aliases[k] for k in chosen})==len(chosen)
            allrows+=1
    checks.update(selection_rows=allrows,fixed_candidate_rows=sum(r['setting']=='fixed_native20' for r in records),
        end_to_end_rows=sum(r['setting']=='end_to_end' for r in records),candidate_rows=len(candidates))
    prior=pd.read_csv(PREVIOUS/'weighting_results.csv')
    prior=prior[(prior.k==5)&(prior.cohort=='historical20')].set_index(['corpus','qid','method'])
    baseline_checks=0
    for r in records:
        mapping={'original':'native_pool20','dd':'dd_pool20','mmr':'mmr_pool20'} if r['setting']=='fixed_native20' else {'original':'native','dd':'dd','sn':'sn'}
        if r['method'] not in mapping:continue
        ref=prior.loc[(r['corpus'],r['qid'],mapping[r['method']])]
        assert abs(float(r['recall5'])-float(ref.recall))<1e-12
        assert int(r['complete5'])==int(ref.complete_coverage)
        baseline_checks+=1
    checks['historical_baseline_metric_cross_checks']=baseline_checks
    if (out/'native_filter_drift.csv').exists():
        drift=pd.read_csv(out/'native_filter_drift.csv');rebuild=pd.read_csv(out/'graph_rebuild_fixed_reset_diagnostic.csv')
        assert len(drift)==len(rebuild)==80 and drift.candidate_facts_equal.all()
        assert rebuild.top5_equal.all() and rebuild.top20_equal.all()
        assert rebuild.lost_raw_reset_mass.eq(0).all()
        checks['cache_filter_drift_pairs']=int((~drift.selected_facts_equal).sum())
        checks['same_key_multiresponse_pairs']=int((drift.response_variants_for_exact_key>1).sum())
        checks['rebuilt_graph_fixed_reset_diagnostics']=len(rebuild)
    if (out/'token_budget_results.csv').exists():
        tokens=csv_read(out/'token_budget_results.csv')
        assert len(tokens)==80*8*3
        assert all(int(r['tokens'])<=int(r['budget']) for r in tokens)
        checks['token_budget_rows']=len(tokens)
    native=read_json(out/'preindex_dedup_audit.json').get('execution',{})
    assert native.get('api_calls_executed',0)==0
    checks['native_status']=native.get('status')
    if (out/'preindex_retrieval_results.csv').exists():
        rows=csv_read(out/'preindex_retrieval_results.csv');checks['preindex_metric_rows']=len(rows)
        assert len({(r['corpus'],r['qid'],r['method'],r['k']) for r in rows})==len(rows)
    checks['source_immutability_ok']=not problems
    write_json(out/'validation.json',{'status':'passed' if not problems else 'failed','checked_at':now(),'checks':checks,'failures':problems})
    if problems:raise AssertionError(problems)
    logging.info('Validation passed: %s',checks)


if __name__=='__main__':main()
