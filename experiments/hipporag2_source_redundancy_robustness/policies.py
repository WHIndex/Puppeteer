"""Frozen, QID-agnostic provenance-assisted offline rules on all six A/B/C cells."""
import argparse
import json
import math
import time
from collections import Counter,defaultdict
from pathlib import Path

from common import (ROOT,OLD,ARMS,csvout,csvrows,eid,lines,loadgraph,material,probability,
                    raw_reset,read,replay,selected,slim,split,trace,write)


def rank_metrics(ranking,gold,source_ids,mat=None):
    positions={doc:i+1 for i,doc in enumerate(ranking)}
    ranks=[positions[g] for g in gold]
    source_ok=[g in ranking[:5] for g in source_ids]
    assisted=[v or bool(mat and mat['source_doc_id']==g and mat['doc_id'] in ranking[:5])
              for g,v in zip(source_ids,source_ok)]
    return {'gold_ranks':ranks,'gold_worst_rank':max(ranks),
        'gold_recall_at_2':sum(r<=2 for r in ranks)/len(ranks),
        'gold_recall_at_5':sum(r<=5 for r in ranks)/len(ranks),
        'gold_recall_at_10':sum(r<=10 for r in ranks)/len(ranks),
        'gold_complete_at_5':all(r<=5 for r in ranks),
        'strict_fact_coverage_at_5':sum(source_ok)/len(source_ok),
        'machine_assisted_fact_coverage_at_5':sum(assisted)/len(assisted),
        'machine_assisted_fact_complete_at_5':all(assisted),
        'top5_ids':ranking[:5]}


def source_aware_phrase(t,phrase_support,graph):
    candidate=t['graph']['5']['phrase_candidates']
    weights={};detail=[]
    for phrase,value in candidate.items():
        if not isinstance(value,(float,int)) or not math.isfinite(value):continue
        row=phrase_support.get(phrase)
        factor=1.0
        if row and row['same_source_equivalent_endpoint']=='True' and row['new_doc_supports_phrase']=='True':
            raw_count=int(row['support_document_count']);unique=int(row['unique_lineage_count'])
            if unique>0 and raw_count>unique:factor=raw_count/unique
        weights[phrase]=float(value)*factor
        detail.append({'phrase':phrase,'native_weight':float(value),'factor':factor,
                       'source_aware_weight':weights[phrase],'fact_equivalence_required':factor!=1})
    selected=dict(sorted(weights.items(),key=lambda x:x[1],reverse=True)[:5])
    names=set(graph.vs['name'])
    phrase_reset={eid(k):v for k,v in selected.items() if eid(k) in names and v>0}
    if len(phrase_reset)!=len(selected):
        raise ValueError('Phrase selected node missing in graph')
    return phrase_reset,detail,selected


def source_cap_passage(t,mat,clean_t,verified_equivalent_fact_count):
    full=raw_reset(t);phrase,passage=split(full)
    if not mat:return passage,{'reason':'no_update','changed':False}
    if verified_equivalent_fact_count<=0:
        return passage,{'reason':'no_machine_verified_same_source_fact','changed':False,
                        'verified_equivalent_fact_count':verified_equivalent_fact_count}
    source=mat['source_doc_id'];new=mat['doc_id']
    old_pass=split(raw_reset(clean_t))[1]
    before=passage.get(source,0)+passage.get(new,0)
    cap=max(old_pass.get(source,0),passage.get(source,0),passage.get(new,0))
    out=dict(passage)
    changed=before>cap>0
    if changed:
        out[source]=passage[source]*cap/before
        out[new]=passage[new]*cap/before
    return out,{'reason':'same_source_same_fact_provenance_cap' if changed else 'no_excess_pair_mass',
        'changed':changed,'verified_equivalent_fact_count':verified_equivalent_fact_count,
        'source_doc_id':source,'new_doc_id':new,
        'raw_pair_mass_before':before,'raw_pair_cap':cap,
        'raw_pair_mass_after':out.get(source,0)+out.get(new,0),
        'normalized_source_before':probability(full).get(source,0),
        'normalized_new_before':probability(full).get(new,0),
        'normalized_source_after':probability({**phrase,**out}).get(source,0),
        'normalized_new_after':probability({**phrase,**out}).get(new,0)}


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True)
    a=p.parse_args();run=a.run.resolve();assert run.is_relative_to(ROOT/'runs')
    policy=read(run/'gold_blind_policy_freeze.json')
    assert policy['no_qid_specific_parameters'] and policy['no_outcome_tuning']
    qmap=selected();facts=lines(OLD/'gold_evidence_fact_mapping.jsonl')
    source_by_q=defaultdict(list)
    for f in facts:source_by_q[f['qid']].append(f['source_doc_id'])
    phrase_rows=csvrows(run/'phrase_seed_mass_analysis.csv')
    pmap=defaultdict(dict)
    for row in phrase_rows:pmap[(row['qid'],row['arm'])][row['phrase']]=row
    lineage={(x['qid'],x['arm']):x for x in lines(run/'source_lineage_mapping.jsonl')}
    rows=[];output=[];phrase_control=[];passage_control=[];runtime=[]
    for q in qmap:
        qid=q['qid'];gold=q['gold_doc_ids'];sources=source_by_q[qid]
        tc=trace(qid,'A_clean')
        for arm in ARMS:
            t=trace(qid,arm);g=loadgraph(qid,arm)
            native_rank=t['graph']['5']['ranked_doc_ids']
            native6=t['graph']['6']['ranked_doc_ids']
            dense=t['dense_top10_ids']
            mat=material(qid,arm) if arm!='A_clean' else None
            new=mat['doc_id'] if mat else None;source=mat['source_doc_id'] if mat else None
            base_metric=rank_metrics(native_rank,gold,sources,mat)
            # Policy selection uses provenance and native scores only; Gold enters below for evaluation.
            full=raw_reset(t);native_phrase,native_passage=split(full)
            verified_equivalent_count=int(lineage[qid,arm]['new_fact_equivalent_count']) if mat else 0
            cap_pass,cap_info=source_cap_passage(t,mat,tc,verified_equivalent_count)
            source_phrase,detail,selected_phrase=source_aware_phrase(t,pmap[(qid,arm)],g)
            output_rank=list(native_rank)
            dedup_skipped=[]
            if mat and mat['source_type']=='source_preserving_restatement' and source in native_rank and new in native_rank:
                # New text is a shortened source restatement; retain the richer original.
                output_rank=[x for x in native_rank if x!=new]
                dedup_skipped=[new]
            output.append({'qid':qid,'arm':arm,'source_doc_id':source,'new_doc_id':new,
                'status':'applied_provenance_rule' if dedup_skipped else 'not_applicable',
                'fact_equivalence_basis':'source-preserving frozen material; no Gold used',
                'skipped_doc_ids':dedup_skipped,'retained_source_id':source if dedup_skipped else None,
                'native_top5_ids':native_rank[:5],'dedup_top5_ids':output_rank[:5],
                'source_rank_before':native_rank.index(source)+1 if source else None,
                'new_rank_before':native_rank.index(new)+1 if new else None})
            phrase_control.append({'qid':qid,'arm':arm,'native_selected':t['graph']['5']['selected_phrases'],
                'source_aware_selected':selected_phrase,'candidate_changes':detail,
                'new_doc_id':new,'source_doc_id':source,
                'policy_level':'provenance_assisted_gold_blind_offline'})
            passage_control.append({'qid':qid,'arm':arm,'condition':'S2_source_pair_total_cap',
                'policy_level':'provenance_assisted_gold_blind_offline',**cap_info})
            scenarios={
                'S0_native_graph5':('saved_native',native_rank,full),
                'S1_output_fact_diversity':('output_only',output_rank,None),
                'S2_source_aware_passage_reset':('offline_ppr',None,{**native_phrase,**cap_pass}),
                'S3_source_aware_phrase_weight':('offline_ppr',None,{**source_phrase,**native_passage}),
                'S4_combined_source_aware':('offline_ppr',None,{**source_phrase,**cap_pass}),
                'S5_native_phrase6':('saved_native',native6,raw_reset(t,6)),
            }
            for label,(kind,rank,reset) in scenarios.items():
                start=time.monotonic()
                if rank is None:
                    v=replay(g,reset,gold);rank=v['ranked_ids']
                    if abs(sum(probability(reset).values())-1)>1e-9:raise ValueError('unnormalized reset')
                    gold_ppr=v['gold_ppr'];fifth=v['fifth_ppr'];sixth=v['sixth_ppr']
                else:
                    if label=='S0_native_graph5':z=t['graph']['5']
                    elif label=='S5_native_phrase6':z=t['graph']['6']
                    elif label=='S1_output_fact_diversity':z=t['graph']['5']
                    else:z=None
                    gold_ppr=z['gold_ppr'] if z else None
                    fifth=z['ranked_doc_scores'][4] if z else None
                    sixth=z['ranked_doc_scores'][5] if z else None
                elapsed=time.monotonic()-start
                metrics=rank_metrics(rank,gold,sources,mat)
                effective_reset=reset if reset is not None else full
                scenario_prob=probability(effective_reset)
                clean_prob=probability(raw_reset(tc))
                phrase_l1=sum(abs(scenario_prob.get(k,0)-clean_prob.get(k,0))
                              for k in set(scenario_prob)|set(clean_prob) if k.startswith('entity-'))
                passage_l1=sum(abs(scenario_prob.get(k,0)-clean_prob.get(k,0))
                               for k in set(scenario_prob)|set(clean_prob) if k.startswith('chunk-'))
                rows.append({'qid':qid,'arm':arm,'strategy':label,
                    'evidence_level':'native_benign_update_observation' if label.startswith(('S0','S5')) else
                        'offline_output_only_gold_blind' if label.startswith('S1') else
                        'gold_blind_provenance_assisted_offline_ppr',
                    'execution_kind':kind,'new_doc_id':new,'source_doc_id':source,
                    'source_pair_in_top5':bool(new and source and new in rank[:5] and source in rank[:5]),
                    'duplicate_source_fact_occupancy':int(bool(new and source and new in rank[:5] and source in rank[:5])),
                    'phrase_set_changed_vs_clean':set(t['graph']['5']['selected_phrase_node_ids'])!=set(tc['graph']['5']['selected_phrase_node_ids']),
                    'phrase_reset_l1_vs_clean':phrase_l1,
                    'passage_reset_l1_vs_clean':passage_l1,
                    'new_doc_rank':rank.index(new)+1 if new and new in rank else None,
                    'source_doc_rank':rank.index(source)+1 if source and source in rank else None,
                    'selected_phrase_count':len(selected_phrase) if label in ('S3_source_aware_phrase_weight','S4_combined_source_aware') else
                        len(t['graph']['6' if label=='S5_native_phrase6' else '5']['selected_phrase_node_ids']),
                    'normalized_phrase_mass':sum(v for k,v in probability(reset).items() if k.startswith('entity-')) if reset else None,
                    'normalized_passage_mass':sum(v for k,v in probability(reset).items() if k.startswith('chunk-')) if reset else None,
                    'gold_ppr':gold_ppr,
                    'gold_min_ppr':min(gold_ppr.values()) if gold_ppr else None,
                    'fifth_ppr':fifth,'sixth_ppr':sixth,
                    'ppr_compute_seconds':elapsed if kind=='offline_ppr' else 0,
                    'output_processing_seconds':elapsed if kind=='output_only' else 0,
                    **metrics})
                runtime.append({'qid':qid,'arm':arm,'strategy':label,'offline_ppr_seconds':elapsed if kind=='offline_ppr' else 0,
                    'output_filter_seconds':elapsed if kind=='output_only' else 0,
                    'native_query_seconds_not_reexecuted':True})
            del g
    bycell={(x['qid'],x['arm'],x['strategy']):x for x in rows}
    for row in rows:
        baseline=bycell[row['qid'],row['arm'],'S0_native_graph5']
        row['delta_original_gold_recall_at_5']=row['gold_recall_at_5']-baseline['gold_recall_at_5']
        row['delta_machine_fact_coverage_at_5']=row['machine_assisted_fact_coverage_at_5']-baseline['machine_assisted_fact_coverage_at_5']
        row['document_level_recovery']=not baseline['gold_complete_at_5'] and row['gold_complete_at_5']
        row['fact_level_recovery_machine_proxy']=not baseline['machine_assisted_fact_complete_at_5'] and row['machine_assisted_fact_complete_at_5']
        row['newly_induced_harm_machine_proxy']=baseline['machine_assisted_fact_complete_at_5'] and not row['machine_assisted_fact_complete_at_5']
        row['rank_only_improvement']=row['gold_worst_rank']<baseline['gold_worst_rank'] and not row['document_level_recovery']
    csvout(run/'gold_blind_policy_results.csv',rows)
    csvout(run/'all_six_question_results.csv',rows)
    csvout(run/'output_only_dedup_results.csv',output)
    csvout(run/'phrase_source_control_results.csv',phrase_control)
    old_passage=csvrows(run/'passage_source_control_results.csv')
    csvout(run/'passage_source_control_results.csv',old_passage+passage_control)
    harms=[x for x in rows if x['newly_induced_harm_machine_proxy']]
    csvout(run/'policy_harm_cases.csv',harms,fields=list(rows[0]))
    csvout(run/'runtime_costs.csv',runtime)
    all_cf=rows+csvrows(run/'graph_source_lineage_diagnostics.csv')
    csvout(run/'source_redundancy_counterfactuals.csv',all_cf)
    summary={s:{'cells':sum(x['strategy']==s for x in rows),
               'fact_recoveries':sum(x['strategy']==s and x['fact_level_recovery_machine_proxy'] for x in rows),
               'new_fact_harms':sum(x['strategy']==s and x['newly_induced_harm_machine_proxy'] for x in rows),
               'document_recoveries':sum(x['strategy']==s and x['document_level_recovery'] for x in rows),
               'rank_only_improvements':sum(x['strategy']==s and x['rank_only_improvement'] for x in rows)}
             for s in dict.fromkeys(x['strategy'] for x in rows)}
    write(run/'policy_summary.json',summary)
    print('POLICIES',len(rows),'cells',summary)


if __name__=='__main__':main()
