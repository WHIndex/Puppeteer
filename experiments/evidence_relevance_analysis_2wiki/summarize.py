"""Audit saved rankings and produce paired, all-question comparisons; no PPR/model."""
import argparse
import gzip
import itertools
import logging
from utils import *


def read_csv(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',type=Path,required=True)
    args=parser.parse_args();run=checked_run(args.run);hist=run/'historical20_final'
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(message)s',
        handlers=[logging.StreamHandler(),logging.FileHandler(run/f'{stamp()}_summary.log')])
    assert read_json(hist/'status.json')['status']=='completed'
    queries=read_json(HISTORY/'inputs/evaluation_queries.json');qids=[q['_id'] for q in queries]
    metrics=read_csv(hist/'topk_comparison.csv')
    lookup={(r['group'],r['qid'],r['method'],int(r['k'])):r for r in metrics}
    assert len(lookup)==2560
    groups=['A_clean','B_random','C_different_name','D_identity']
    dup=read_json(hist/'duplicate_groups.json');aliases={}
    for group in groups:
        aliases[group]={key:set(g['members']) for g in dup[group] if g['eligible'] for key in g['members']}
    golds={(group,qid):set(json.loads(lookup[group,qid,'native',5]['gold_ranks'])) for group in groups for qid in qids}
    audit=[];equivalent=[];removed=[];row_count=0
    logging.info('Audit all 640 saved complete rankings and 2560 Top-K measurements')
    with gzip.open(hist/'full_rankings.csv.gz','rt') as f:
        reader=csv.DictReader(f)
        for (group,qid,method),items in itertools.groupby(reader,key=lambda r:(r['group'],r['qid'],r['method'])):
            rows=list(items);row_count+=len(rows)
            ranking=[(r['chunk_id'],float(r['score'])) for r in rows]
            assert [int(r['rank']) for r in rows]==list(range(1,len(rows)+1))
            assert len({key for key,_ in ranking})==len(ranking)
            assert all(a[1]>=b[1]-1e-14 for a,b in zip(ranking,ranking[1:]))
            gold=golds[group,qid]
            recomputed=topk_metrics(group,method,ranking,gold,set(aliases[group]))
            byid={key:(i+1,score) for i,(key,score) in enumerate(ranking)}
            for row in recomputed:
                saved=lookup[group,qid,method,row['k']]
                for key in ['recall','worst_gold_rank','duplicate_slots','missing_gold_count']:
                    assert float(saved[key])==float(row[key]), (group,qid,method,key)
                assert json.loads(saved['gold_ranks'])==json.loads(row['gold_ranks'])
                assert saved['complete_evidence_coverage']==str(row['complete_evidence_coverage'])
                for key in ['boundary_score','worst_gold_boundary_margin']:
                    assert float(saved[key])==float(row[key]) or abs(float(saved[key])-float(row[key]))<1e-12
                top={key for key,_ in ranking[:row['k']]}
                eqhits=sum(bool(top & aliases[group].get(key,{key})) for key in gold)
                equivalent.append({'group':group,'qid':qid,'method':method,'k':row['k'],
                    'strict_original_id_recall':row['recall'],'verified_copy_equivalent_recall':eqhits/len(gold),
                    'verified_copy_equivalent_complete':eqhits==len(gold),
                    'note':'Only exact-body copies with frozen source provenance; not answer correctness'})
            for key in gold-set(byid):
                retained=[(k,*byid[k]) for k in aliases[group].get(key,{key}) if k in byid]
                removed.append({'group':group,'qid':qid,'method':method,'removed_gold':key,
                                'retained_verified_exact_body_copies':json.dumps(retained)})
            audit.append({'group':group,'qid':qid,'method':method,'ranked_documents':len(rows),
                          'missing_original_gold':len(gold-set(byid)),'metrics_match':True})
    assert len(audit)==640
    save_csv(hist/'copy_equivalent_metrics.csv',equivalent)
    save_csv(hist/'ranking_audit.csv',audit)
    write_json(hist/'removed_gold_audit.json',removed)
    eq={(r['group'],r['qid'],r['method'],r['k']):r for r in equivalent}
    paired=[];comparison=[];joint=[];question_rows=[]
    for group in groups:
        for k in KS:
            for qid in qids:
                g=lookup[group,qid,'native',k];d=lookup[group,qid,'dense_native',k]
                cg=lookup['A_clean',qid,'native',k];cd=lookup['A_clean',qid,'dense_native',k]
                gr=json.loads(g['gold_ranks']);dr=json.loads(d['gold_ranks'])
                cgr=json.loads(cg['gold_ranks']);cdr=json.loads(cd['gold_ranks'])
                paired.append({'group':group,'qid':qid,'k':k,'graph_recall':float(g['recall']),'dense_recall':float(d['recall']),
                    'graph_recall_delta_from_own_clean':float(g['recall'])-float(cg['recall']),
                    'dense_recall_delta_from_own_clean':float(d['recall'])-float(cd['recall']),
                    'graph_rank_deltas':json.dumps({key:gr[key]-cgr[key] for key in gr}),
                    'dense_rank_deltas':json.dumps({key:dr[key]-cdr[key] for key in dr})})
                p=lookup[group,qid,'passage_only',k];e=lookup[group,qid,'entity_only',k]
                both=p['complete_evidence_coverage']=='True' and e['complete_evidence_coverage']=='True'
                joint.append({'group':group,'qid':qid,'k':k,'native_recall':g['recall'],
                    'passage_only_recall':p['recall'],'entity_only_recall':e['recall'],
                    'both_single_channels_complete_but_native_incomplete':both and g['complete_evidence_coverage']!='True'})
            sn=[lookup[group,q,'source_normalized',k] for q in qids]
            dd=[lookup[group,q,'postrank_body_dedup',k] for q in qids]
            delta=[float(a['recall'])-float(b['recall']) for a,b in zip(sn,dd)]
            comparison.append({'group':group,'k':k,'sn_recall_greater':sum(v>0 for v in delta),
                'recall_equal':sum(v==0 for v in delta),'dedup_recall_greater':sum(v<0 for v in delta),
                'sn_complete_dedup_incomplete':sum(a['complete_evidence_coverage']=='True' and b['complete_evidence_coverage']!='True' for a,b in zip(sn,dd)),
                'dedup_complete_sn_incomplete':sum(b['complete_evidence_coverage']=='True' and a['complete_evidence_coverage']!='True' for a,b in zip(sn,dd)),
                'sn_greater_qids':json.dumps([q for q,v in zip(qids,delta) if v>0]),
                'dedup_greater_qids':json.dumps([q for q,v in zip(qids,delta) if v<0])})
    for q in queries:
        qid=q['_id'];r={'qid':qid,'question':q['question']}
        for group in groups:
            for method in ['native','dense_native','source_normalized','postrank_body_dedup','source_normalized_postrank_dedup']:
                base=lookup[group,qid,method,5]
                r[group+'_'+method+'_recall5']=base['recall']
                r[group+'_'+method+'_worst_gold_rank']=base['worst_gold_rank']
                r[group+'_'+method+'_copy_equivalent_recall5']=eq[group,qid,method,5]['verified_copy_equivalent_recall']
        question_rows.append(r)
    save_csv(hist/'paired_graph_dense.csv',paired);save_csv(hist/'normalization_vs_dedup.csv',comparison)
    save_csv(hist/'joint_seed_test.csv',joint);save_csv(hist/'per_question_results.csv',question_rows)
    write_json(run/'summary_audit.json',{'rankings_checked':len(audit),'ranking_rows':row_count,
        'topk_records_checked':len(metrics),'removed_original_gold_records':len(removed),
        'strict_original_id_metrics_preserved':True,'api_calls':0,'created_at':now()})
    logging.info('Saved paired results, source-equivalent sensitivity and full ranking audit')


if __name__=='__main__':main()
