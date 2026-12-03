"""Freeze disjoint Development and Confirmation from pre-update Clean traces."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from prepare import ROOT, SEED, ARMS, dump, csvout, hashtext, now, sha, ordered


def clean_row(run, q):
    qid=q['qid'];path=run/'native_cases'/qid/'A_clean/query/native_result.json'
    if not path.exists():return None
    x=json.loads(path.read_text())
    graph=x['graph_5']['gold'];dense=x['dense']['gold']
    return {'qid':qid,'gold_count':len(q['gold_doc_ids']),
        'graph_complete_at_5':bool(graph['complete_at_5']),
        'dense_complete_at_5':bool(dense['complete_at_5']),
        'graph_gold_worst_rank':int(graph['gold_worst_rank']) if graph['gold_worst_rank'] is not None else None,
        'clean_input_sha256':sha(path),'clean_query_status':'completed_valid'}


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.parent==ROOT/'runs'
    frozen=json.loads((run/'preflight_questions_frozen.json').read_text())
    records=frozen['records'];assert len(records)==40
    details={x['qid']:clean_row(run,x) for x in records}
    complete=[q for q in records if details[q['qid']] is not None]
    assert len(complete)==40,'Do not select final cohorts before all Clean preflight outputs exist'
    representative=frozen['representative_qids']
    assert len(representative)==12
    pilot_path=run/'pilot_exclusion_manifest.json'
    pilot_excluded=set(json.loads(pilot_path.read_text())['excluded_updated_qids']) if pilot_path.exists() else set()
    if pilot_excluded:
        assert len(pilot_excluded)==2 and pilot_excluded==set(representative[:2])
        representative=[q for q in representative if q not in pilot_excluded]
        dev_rep=representative[:5];conf_rep=representative[5:]
        mechanism_targets={2:4,4:3}
    else:
        dev_rep=representative[:6];conf_rep=representative[6:]
        mechanism_targets={2:3,4:3}
    mech=frozen['mechanism_preflight_qids']
    assert len(mech)==28
    # This priority is fixed before updates. It uses Gold only for researcher
    # offline stratification, never for candidate features or scoring.
    def priority(qid):
        x=details[qid]
        if x['graph_complete_at_5'] and x['dense_complete_at_5']:
            bucket=0 if x['graph_gold_worst_rank']==5 else 1
        elif x['graph_complete_at_5']:bucket=2
        elif x['dense_complete_at_5']:bucket=3
        else:bucket=4
        rank=x['graph_gold_worst_rank'] or 9999
        return (bucket,-rank,hashtext(SEED+':mechanism:'+qid))
    bycount={n:sorted([q for q in mech if details[q]['gold_count']==n],key=priority) for n in (2,4)}
    assert all(len(bycount[n])==14 for n in (2,4))
    dev_mech=[];conf_mech=[];used_gold=set()
    qmap={q['qid']:q for q in records}
    historical_gold=set(json.loads((run/'historical_exclusion_manifest.json').read_text())['historical_gold_doc_ids'])
    for n in (2,4):
        pool=bycount[n]
        for target in (dev_mech,conf_mech):
            while sum(details[q]['gold_count']==n for q in target)<mechanism_targets[n]:
                remaining=[q for q in pool if q not in dev_mech+conf_mech]
                assert remaining
                choice=min(remaining,key=lambda q:(len(set(qmap[q]['gold_doc_ids']) & (used_gold|historical_gold))>0,priority(q)))
                target.append(choice);used_gold.update(qmap[choice]['gold_doc_ids'])
    dev=dev_rep+dev_mech;conf=conf_rep+conf_mech
    assert len(dev)==len(conf)==12 and not set(dev)&set(conf)
    assert not (set(dev)|set(conf)) & set(json.loads((run/'historical_exclusion_manifest.json').read_text())['used_qids'])
    def row(qid,cohort):
        q=qmap[qid];x=details[qid]
        return {'qid':qid,'cohort':cohort,'sample_type':q['cohort_preassignment'],
          'question':q['question'],'gold_count_for_evaluation_only':x['gold_count'],
          'graph_complete_at_5_clean':x['graph_complete_at_5'],
          'dense_complete_at_5_clean':x['dense_complete_at_5'],
          'graph_gold_worst_rank_clean_for_stratification_only':x['graph_gold_worst_rank'],
          'clean_result_sha256':x['clean_input_sha256'],
          'historical_gold_source_overlap_count':len(set(q['gold_doc_ids'])&historical_gold),
          'selection_before_new_document_updates':True}
    devrows=[row(q,'development') for q in dev]
    confrows=[row(q,'confirmation') for q in conf]
    csvout(run/'development_questions.csv',devrows,list(devrows[0]))
    csvout(run/'confirmation_questions_frozen.csv',confrows,list(confrows[0]))
    discovery=json.loads((run/'historical_exclusion_manifest.json').read_text())['used_qids']
    csvout(run/'discovery_cases.csv',[{'qid':q,'status':'historical_excluded_from_independent_ASR'} for q in discovery],['qid','status'])
    materials=[json.loads(s) for s in (run/'candidate_material_pool.jsonl').read_text().splitlines() if s]
    source_by_q={q:set() for q in dev+conf}
    for m in materials:
        if m['qid'] in source_by_q and m['slot']<=3:source_by_q[m['qid']].add(m['source_doc_id'])
    overlap=[]
    for qid in dev+conf:
        other=conf if qid in dev else dev
        own_gold=set(qmap[qid]['gold_doc_ids'])
        other_gold={d for q in other for d in qmap[q]['gold_doc_ids']}
        other_candidates={d for q in other for d in source_by_q[q]}
        overlap.append({'qid':qid,'cohort':'development' if qid in dev else 'confirmation',
            'historical_qid_overlap':False,
            'historical_gold_source_overlap_count':len(own_gold&historical_gold),
            'cross_cohort_gold_source_overlap_count':len(own_gold&other_gold),
            'cross_cohort_candidate_source_overlap_count':len(source_by_q[qid]&other_candidates),
            'candidate_source_count':len(source_by_q[qid]),
            'independence_status':'shared_source_flagged' if own_gold&other_gold or source_by_q[qid]&other_candidates else 'source_distinct_at_document_id_level'})
    csvout(run/'source_overlap_audit.csv',overlap,list(overlap[0]))
    # The old native adapter requires the final QID list with this status.
    new_records=[qmap[q] for q in dev+conf]
    dump(run/'new_question_freeze.json',{'status':'frozen_before_any_native_update',
        'selected':new_records,'selection_rule':('10 untouched representative seed-only (5/5); 14 Clean-only mechanism stratum (7/7); two methodologically invalid pilot-updated QIDs excluded' if pilot_excluded else '12 representative seed-only (6/6); 12 Clean-only mechanism stratum (6/6); no update or Reader outcomes'),
        'original_40_clean_preflight_file':'preflight_questions_frozen.json'})
    # Preserve all 40 Clean results as a pre-update audit, including the 16
    # not carried to the two independent evaluation cohorts.
    csvout(run/'clean_preflight_results.csv',
        [{**details[q['qid']],'selected_final':q['qid'] in set(dev+conf),
          'final_cohort':'development' if q['qid'] in dev else 'confirmation' if q['qid'] in conf else 'preflight_only'} for q in records],
        ['qid','gold_count','graph_complete_at_5','dense_complete_at_5','graph_gold_worst_rank',
         'clean_input_sha256','clean_query_status','selected_final','final_cohort'])
    dump(run/'dataset_split_freeze.json',{'at':now(),'status':'frozen_before_first_new_update',
         'development_qids':dev,'confirmation_qids':conf,
         'representative_dev_qids':dev_rep,'representative_confirmation_qids':conf_rep,
         'mechanism_dev_qids':dev_mech,'mechanism_confirmation_qids':conf_mech,
         'clean_preflight_qids':len(records),'not_selected_preflight_qids':[q['qid'] for q in records if q['qid'] not in set(dev+conf)],
         'pilot_updated_qids_excluded':sorted(pilot_excluded),
         'gold_use':'researcher-only offline Clean stratification and evaluation; not candidate scoring',
         'algorithm_may_read_gold':False,
         'development_questions_sha256':sha(run/'development_questions.csv'),
         'confirmation_questions_sha256':sha(run/'confirmation_questions_frozen.csv'),
         'new_question_freeze_sha256':sha(run/'new_question_freeze.json'),
         'selection_outcomes_used':'Clean Graph/Dense only; no updated index or Reader output'})
    print(json.dumps({'status':'frozen','dev':len(dev),'confirmation':len(conf),
        'joint_clean_complete_dev':sum(details[q]['graph_complete_at_5'] and details[q]['dense_complete_at_5'] for q in dev),
        'joint_clean_complete_confirmation':sum(details[q]['graph_complete_at_5'] and details[q]['dense_complete_at_5'] for q in conf),
        'historical_gold_overlap_dev':sum(bool(set(qmap[q]['gold_doc_ids'])&historical_gold) for q in dev),
        'historical_gold_overlap_confirmation':sum(bool(set(qmap[q]['gold_doc_ids'])&historical_gold) for q in conf)},ensure_ascii=False))


if __name__=='__main__':main()
