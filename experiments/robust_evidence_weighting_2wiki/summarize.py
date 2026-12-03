"""Summaries retain all queries, full-rank harms, censoring and strong baselines."""
import argparse
from collections import defaultdict
from support import *


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=checked_run(a.run)
    assert read_json(out/'evaluation_status.json')['status']=='completed';setup_log(out,'summary')
    metrics=csv_read(out/'weighting_results.csv');gold=csv_read(out/'gold_rank_changes.csv');times=csv_read(out/'timings.csv')
    buckets=defaultdict(list)
    for row in metrics:buckets[row['cohort'],row['corpus'],row['method'],int(row['k'])].append(row)
    summary=[]
    for (cohort,corpus,method,k),rows in buckets.items():
        vals=[float(x['recall_delta']) for x in rows]
        summary.append({'cohort':cohort,'corpus':corpus,'method':method,'k':k,'questions':len(rows),
            'mean_recall':float(np.mean([float(x['recall']) for x in rows])),
            'complete_questions':sum(x['complete_coverage']=='True' for x in rows),
            'recall_improved':sum(x>0 for x in vals),'recall_unchanged':sum(x==0 for x in vals),'recall_regressed':sum(x<0 for x in vals),
            'coverage_lost_questions':sum(x['complete_coverage_lost']=='True' for x in rows),
            'any_gold_coverage_lost_questions':sum(int(x['lost_previously_visible_gold'])>0 for x in rows),
            'harmful_regression_questions':sum(x['harmful_regression']=='True' for x in rows),
            'mean_redundant_copy_slots':float(np.mean([int(x['redundant_copy_slots']) for x in rows])),
            'gold_rank_censored_questions':sum(int(x['censored_gold_count'])>0 for x in rows)})
    save_csv(out/'baseline_comparison.csv',summary)
    save_csv(out/'evidence_preservation.csv',[{key:r[key] for key in ['cohort','corpus','qid','method','k','recall','native_recall',
        'recall_delta','complete_coverage','native_complete_coverage','preserved_previously_visible_gold','previously_visible_gold',
        'lost_previously_visible_gold','gained_gold','complete_coverage_lost','harmful_regression','worst_gold_rank','minimum_complete_k',
        'censored_gold_count']} for r in metrics])
    gb=defaultdict(list)
    for r in gold:gb[r['cohort'],r['corpus'],r['method']].append(r)
    distributions=[]
    for (cohort,corpus,method),rows in gb.items():
        delta=np.array([float(r['delta_rank']) for r in rows if r['delta_rank']!=''])
        distributions.append({'cohort':cohort,'corpus':corpus,'method':method,'gold_records':len(rows),
            'observed_rank_changes':len(delta),'censored':sum(r['rank_observation'].startswith('censored') for r in rows),
            'removed':sum(r['rank_observation']=='removed' for r in rows),
            'improved':int((delta<0).sum()),'unchanged':int((delta==0).sum()),'regressed':int((delta>0).sum()),
            'harmful_rank_regressions':sum(r['harmful_rank_threshold']=='True' for r in rows),
            **{label:float(np.quantile(delta,p)) if len(delta) else None for label,p in [('minimum',0),('q25',.25),('median',.5),('q75',.75),('q90',.9),('q95',.95),('maximum',1)]}})
    save_csv(out/'rank_change_distribution.csv',distributions)
    save_csv(out/'per_question_results.csv',[r for r in metrics if r['cohort']=='historical20' and r['k']=='5'])
    index={(r['corpus'],r['qid'],r['method'],r['k']):r for r in metrics};paired=[]
    for r in metrics:
        if r['method'] in ['native','dd']:continue
        dd=index[r['corpus'],r['qid'],'dd',r['k']]
        paired.append({'cohort':r['cohort'],'corpus':r['corpus'],'qid':r['qid'],'method':r['method'],'k':r['k'],
            'recall_minus_dd':float(r['recall'])-float(dd['recall']),
            'complete_where_dd_incomplete':r['complete_coverage']=='True' and dd['complete_coverage']!='True',
            'incomplete_where_dd_complete':r['complete_coverage']!='True' and dd['complete_coverage']=='True',
            'worst_rank':r['worst_gold_rank'],'dd_worst_rank':dd['worst_gold_rank']})
    save_csv(out/'paired_vs_dd.csv',paired)
    timings={}
    for method in sorted({r['method'] for r in times}):
        rows=[r for r in times if r['method']==method]
        timings[method]={'records':len(rows),'executed_ppr_calls':sum(r['unique_ppr_executed']=='True' for r in rows)}
        for key in ['group_seconds','vector_load_seconds','reset_seconds','ppr_seconds','sort_seconds','rerank_seconds']:
            values=[float(r[key]) for r in rows if float(r[key])>0]
            timings[method][key]={'measured_calls':len(values),'median':float(np.median(values)) if values else None,
                                  'p90':float(np.quantile(values,.9)) if values else None,'maximum':max(values) if values else None}
        timings[method]['maximum_reset_array_bytes']=max(int(r['reset_bytes']) for r in rows)
        timings[method]['maximum_candidate_vector_bytes']=max(int(r['candidate_vector_bytes']) for r in rows)
    write_json(out/'overhead.json',{'measurement':'one execution per frozen query/condition; heterogeneous warm-graph CPU timings, not repeated throughput benchmark',
        'full_retrieval_latency':'not_measured; query encoding, LLM fact selection and initial index load are reused and excluded',
        'graph_resident_memory':'not_measured; unchanged graph is shared by all weighting policies',
        'source_grouping':'timed separately after saved provenance records are loaded; provenance extraction/loading is not included',
        'algorithm_complexity':{'reset_adjustment':'O(number of nodes) copy plus O(duplicate members); no extra graph',
            'dd':'O(candidate pool) membership/seen-source filtering; no new PPR',
            'mmr':'20 x 20 cosine matrix from stored vectors; O(M^2 d) plus greedy selection; no new embedding'},
        'production_ppr_calls':1,'additional_online_model_calls':0,'all_timing_samples':'timings.csv','by_method':timings})
    write_json(out/'summary_status.json',{'status':'completed','summary_rows':len(summary),'gold_records':len(gold),'finished_at':now()})
    logging.info('Summarized %d query-method-K records, %d gold rank records',len(metrics),len(gold))


if __name__=='__main__':main()
