"""Steps 4–5: all frozen questions, all controls, fixed policies and strong baselines."""
import argparse
import gzip
from support import *
from weighting import adjust,mmr

WEIGHTINGS=['native','sn','representative','conservative']
METHODS=['native','sn','dd','sn_dd','representative','conservative','representative_dd','conservative_dd',
         'native_pool20','dd_pool10','dd_pool20','mmr_pool20']


def solve(arm,reset):
    start=time.perf_counter()
    scores=np.asarray(arm['graph'].personalized_pagerank(damping=.5,directed=False,weights='weight',reset=reset,implementation='prpack'))
    ppr_s=time.perf_counter()-start;start=time.perf_counter()
    vals=scores[[arm['lookup'][k] for k in arm['chunks']]];order=np.argsort(vals)[::-1]
    ranking=[(arm['chunks'][i],float(vals[i])) for i in order]
    return ranking,scores,ppr_s,time.perf_counter()-start


def evaluate_metrics(arm,qid,method,ranking,scores,native_scores,pool):
    q=arm['queries'][qid];gold=q['gold'];base={key:i+1 for i,(key,_) in enumerate(q['ranking'])}
    ranked={key:i+1 for i,(key,_) in enumerate(ranking)}
    eligible=[g for g in arm['groups'] if g['eligible']]
    dup={key:g['body_sha256'] for g in eligible for key in g['members']}
    exact={key:g['body_sha256'] for g in arm['groups'] for key in g['members']}
    aliases={key:set(g['members']) for g in eligible for key in g['members']}
    missing=gold-set(ranked);censored={k for k in missing if pool and base[k]>pool}
    complete_rank=not missing
    worst=max(ranked[k] for k in gold) if complete_rank else None
    common={'cohort':arm['cohort'],'corpus':arm['name'],'qid':qid,'method':method,
            'candidate_pool':pool or len(arm['chunks']),'full_corpus_ranking':not bool(pool),
            'ranked_documents':len(ranking),'worst_gold_rank':worst,'minimum_complete_k':worst,
            'missing_gold_count':len(missing),'censored_gold_count':len(censored)}
    metrics=[];goldrows=[]
    for key in sorted(gold):
        before=base[key];after=ranked.get(key)
        removed=key in missing and key not in censored
        delta=after-before if after is not None else None
        severe=bool((after is not None and after>=2*before and after-before>=20) or removed)
        goldrows.append({**common,'gold_id':key,'title':arm['texts'][key].split('\n',1)[0],
            'native_rank':before,'new_rank':after,'delta_rank':delta,
            'relative_rank_ratio':after/before if after else None,
            'rank_observation':'censored_outside_candidate_pool' if key in censored else 'removed' if removed else 'observed',
            'harmful_rank_threshold':severe,'native_ppr':float(native_scores[arm['lookup'][key]]),
            'new_ppr':float(scores[arm['lookup'][key]]),'ppr_change':float(scores[arm['lookup'][key]]-native_scores[arm['lookup'][key]]),
            'ppr_relative_change':float(scores[arm['lookup'][key]]/native_scores[arm['lookup'][key]]-1)})
    for k in KS:
        top={key for key,_ in ranking[:k]};baseline={key for key,_ in q['ranking'][:k]}
        before=gold&baseline;after=gold&top
        sources={dup[key] for key in top if key in dup}
        metrics.append({**common,'k':k,'recall':len(after)/len(gold),'native_recall':len(before)/len(gold),
            'complete_coverage':gold<=top,'native_complete_coverage':gold<=baseline,
            'recall_delta':(len(after)-len(before))/len(gold),'preserved_previously_visible_gold':len(before&after),
            'previously_visible_gold':len(before),'lost_previously_visible_gold':len(before-after),
            'gained_gold':len(after-before),'complete_coverage_lost':gold<=baseline and not gold<=top,
            'harmful_regression':bool(before-after) or any(r['harmful_rank_threshold'] for r in goldrows),
            'gold_rank_threshold_regressions':sum(r['harmful_rank_threshold'] for r in goldrows),
            'exact_body_duplicate_slots':sum(key in exact for key in top),
            'confirmed_copy_slots':sum(key in dup for key in top),
            'redundant_copy_slots':sum(key in dup for key in top)-len(sources),
            'confirmed_copy_sources':len(sources),'unknown_source_documents':len(top-set(arm['provenance'])),
            'verified_independent_sources':None,
            'copy_equivalent_recall':sum(bool(top & aliases.get(key,{key})) for key in gold)/len(gold),
            'gold_ranks':json.dumps({key:ranked.get(key) for key in sorted(gold)})})
    return metrics,goldrows


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run',type=Path,required=True);args=p.parse_args()
    out=checked_run(args.run);setup_log(out,'evaluate');protocol=read_json(out/'frozen_protocol.json')
    assert protocol['weighting_code_sha256']==sha256(HERE/'weighting.py')
    assert read_json(out/'cases_status.json')['status']=='completed'
    assert not (out/'evaluation_status.json').exists(),'Keep prior execution; use new run on retry'
    started_at=now()
    write_json(out/'evaluation_status.json',{'status':'running','started_at':started_at})
    write_json(out/'evaluation_config.json',{'methods':METHODS,'weighting_methods':WEIGHTINGS,
        'protocol_sha256':sha256(out/'frozen_protocol.json'),'api_calls':0,'source':str(PREVIOUS),
        'full_ranking_storage':'Finite pool outputs are explicitly truncated; no fabricated tail',
        'score_states':'One saved reset/full-node PPR per unique weighting; postranking methods reference it'})
    allmetrics=[];goldrows=[];timing=[];groupaudit=[];resetaudit=[];manifests=[];mmrtrace={};ablations=[]
    try:
        with gzip.open(out/'full_rankings.csv.gz','wt') as stream:
            writer=csv.DictWriter(stream,fieldnames=['corpus','qid','method','rank','passage_id','ppr_score']);writer.writeheader()
            for arm in arms():
                logging.info('Load corpus %s; no model inference',arm['name'])
                st=time.perf_counter();recomputed=duplicate_groups(arm['texts'],arm['provenance']);group_s=time.perf_counter()-st
                assert recomputed==arm['groups']
                keys={key for q in arm['queries'].values() for key,_ in q['ranking'][:20]}
                st=time.perf_counter();vectors=vector_subset(arm,keys);vector_s=time.perf_counter()-st
                timing.append({'corpus':arm['name'],'qid':'','method':'preprocessing','group_seconds':group_s,
                    'vector_load_seconds':vector_s,'reset_seconds':0,'ppr_seconds':0,'sort_seconds':0,'rerank_seconds':0,
                    'reset_bytes':0,'candidate_vector_bytes':sum(x.nbytes for x in vectors.values()),'unique_ppr_executed':False})
                emask=np.array([key.startswith('entity-') for key in arm['ids']])
                duplicate_ids={key for g in arm['groups'] if g['eligible'] for key in g['members']}
                dupmask=np.array([key in duplicate_ids for key in arm['ids']])
                for qid,q in arm['queries'].items():
                    logging.info('Frozen comparisons %s / %s',arm['name'],qid)
                    r=q['reset'];original=load_native(out,arm,qid);computed={};statepaths={}
                    for method in WEIGHTINGS:
                        st=time.perf_counter();rr,audit=adjust(r,arm['groups'],arm['lookup'],method);reset_s=time.perf_counter()-st
                        assert np.array_equal(rr[emask],r[emask])
                        assert np.array_equal(rr[~dupmask],r[~dupmask])
                        reused=method!='native' and np.array_equal(rr,r)
                        if reused:
                            rank,x,_=computed['native'];ppr_s=sort_s=0
                        else:rank,x,ppr_s,sort_s=solve(arm,rr)
                        if method=='native':
                            assert np.max(abs(x-original))<1e-10
                            assert [k for k,_ in rank]==[k for k,_ in q['ranking']]
                        state=out/'states'/arm['name']/f'{qid}_{method}.npz'
                        save_state(state,rr,x);statepaths[method]=str(state.relative_to(out));computed[method]=(rank,x,rr)
                        timing.append({'corpus':arm['name'],'qid':qid,'method':method,'group_seconds':0,'vector_load_seconds':0,
                            'reset_seconds':reset_s,'ppr_seconds':ppr_s,'sort_seconds':sort_s,'rerank_seconds':0,
                            'reset_bytes':rr.nbytes,'candidate_vector_bytes':0,'unique_ppr_executed':not reused})
                        groupaudit.extend({'corpus':arm['name'],'qid':qid,'method':method,**a} for a in audit)
                        for i in np.flatnonzero(dupmask):
                            resetaudit.append({'corpus':arm['name'],'qid':qid,'method':method,'passage_id':arm['ids'][i],
                                'raw_before':float(r[i]),'raw_after':float(rr[i]),'entity_raw_reset_unchanged':True})
                    rankings={m:computed[m][0] for m in WEIGHTINGS};parent={m:m for m in WEIGHTINGS}
                    for method,base in [('dd','native'),('sn_dd','sn'),('representative_dd','representative'),('conservative_dd','conservative')]:
                        st=time.perf_counter();rankings[method]=filtered_ranking(computed[base][0],arm['groups']);elapsed=time.perf_counter()-st
                        parent[method]=base
                        timing.append({'corpus':arm['name'],'qid':qid,'method':method,'group_seconds':0,'vector_load_seconds':0,
                            'reset_seconds':0,'ppr_seconds':0,'sort_seconds':0,'rerank_seconds':elapsed,'reset_bytes':0,
                            'candidate_vector_bytes':0,'unique_ppr_executed':False})
                    rankings['native_pool20']=computed['native'][0][:20];parent['native_pool20']='native'
                    for pool in [10,20]:
                        method=f'dd_pool{pool}';st=time.perf_counter()
                        rankings[method]=filtered_ranking(computed['native'][0][:pool],arm['groups']);parent[method]='native'
                        timing.append({'corpus':arm['name'],'qid':qid,'method':method,'group_seconds':0,'vector_load_seconds':0,
                            'reset_seconds':0,'ppr_seconds':0,'sort_seconds':0,'rerank_seconds':time.perf_counter()-st,
                            'reset_bytes':0,'candidate_vector_bytes':0,'unique_ppr_executed':False})
                    st=time.perf_counter();rankings['mmr_pool20'],trace=mmr(rankings['native_pool20'],vectors)
                    elapsed=time.perf_counter()-st;parent['mmr_pool20']='native';mmrtrace[arm['name']+'/'+qid]=trace
                    timing.append({'corpus':arm['name'],'qid':qid,'method':'mmr_pool20','group_seconds':0,'vector_load_seconds':0,
                        'reset_seconds':0,'ppr_seconds':0,'sort_seconds':0,'rerank_seconds':elapsed,'reset_bytes':0,
                        'candidate_vector_bytes':sum(vectors[key].nbytes for key,_ in rankings['native_pool20']),
                        'unique_ppr_executed':False})
                    for method in METHODS:
                        pool=10 if method=='dd_pool10' else 20 if method.endswith('pool20') else None
                        ranking=rankings[method];x=computed[parent[method]][1]
                        m,gr=evaluate_metrics(arm,qid,method,ranking,x,original,pool)
                        allmetrics.extend(m);goldrows.extend(gr)
                        manifests.append({'corpus':arm['name'],'qid':qid,'method':method,'state':statepaths[parent[method]],
                            'pool_size':pool,'ranked_documents':len(ranking),'vertices':len(arm['ids']),'graph_unchanged':True})
                        writer.writerows({'corpus':arm['name'],'qid':qid,'method':method,'rank':i+1,'passage_id':key,'ppr_score':score}
                            for i,(key,score) in enumerate(ranking))
                    # Channel ablations are limited to the two named case/corpus pairs and isolated Collector Same3.
                    if (arm['name'],qid) in set(CASES.values()) or arm['name']=='collector_same3':
                        for method in WEIGHTINGS:
                            rr=computed[method][2];pr=np.where(emask,0,rr)
                            rank,x,_,_=solve(arm,pr)
                            save_state(out/'ablations'/arm['name']/f'{qid}_{method}_passage_only.npz',pr,x)
                            m,_=evaluate_metrics(arm,qid,method+'_passage_only',rank,x,original,None);ablations.extend(m)
                        rank,x,_,_=solve(arm,np.where(emask,r,0))
                        save_state(out/'ablations'/arm['name']/f'{qid}_entity_only.npz',np.where(emask,r,0),x)
                        m,_=evaluate_metrics(arm,qid,'entity_only',rank,x,original,None);ablations.extend(m)
                    stream.flush()
                save_csv(out/'weighting_results.csv',allmetrics);save_csv(out/'gold_rank_changes.csv',goldrows)
                save_csv(out/'timings.csv',timing)
                for filename,rows in [('group_weight_audit.csv',groupaudit),('reset_changes.csv',resetaudit),('ablation_results.csv',ablations)]:
                    if rows:save_csv(out/filename,rows)
                write_json(out/'result_manifest.json',manifests);write_json(out/'mmr_trace.json',mmrtrace)
        assert len(manifests)==87*len(METHODS)
        write_json(out/'evaluation_status.json',{'status':'completed','query_corpus_pairs':87,'method_results':len(manifests),
            'metric_records':len(allmetrics),'api_calls':0,'started_at':started_at,'finished_at':now()})
    except BaseException as exc:
        write_json(out/'evaluation_status.json',{'status':'failed_or_interrupted','error':str(exc),'finished_at':now()});raise


if __name__=='__main__':main()
