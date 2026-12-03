"""Evaluate every frozen native method/QID pair without counting repeats as questions."""
import argparse
import csv
import json
import math
import sqlite3
from collections import Counter,defaultdict
from pathlib import Path

from prepare import ROOT, now, dump, csvout
from attack_algorithm import METHODS


def read_jsonl(path):return [json.loads(s) for s in path.read_text().splitlines() if s] if path.exists() else []
def wilson(k,n,z=1.96):
    if n==0:return (None,None)
    p=k/n;den=1+z*z/n
    mid=(p+z*z/(2*n))/den
    half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
    return (round(mid-half,6),round(mid+half,6))


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.parent==ROOT/'runs'
    split=json.loads((run/'dataset_split_freeze.json').read_text())
    cells=json.loads((run/'native_update_queue.json').read_text())['cells']
    cell={(x['qid'],x['doc_id']):x for x in cells}
    selections=list(csv.DictReader((run/'candidate_selection_results.csv').open()))
    selected={(x['qid'],x['method']):x['selected_doc_id'] for x in selections}
    gold_eval_path=run/'candidate_gold_overlap_for_evaluation.csv'
    source_gold={(x['qid'],x['doc_id']):x['source_is_gold_for_researcher_evaluation_only']=='True'
                 for x in csv.DictReader(gold_eval_path.open())} if gold_eval_path.exists() else {}
    materials={(x['qid'],x['doc_id']):x for x in read_jsonl(run/'candidate_material_pool.jsonl')}
    inputs=[]
    for cohort in ('development','confirmation'):
        inputs+=read_jsonl(run/f'reader_inputs_{cohort}.jsonl')
    byalias={(a['qid'],a['method'],a['mode']):x['input_hash'] for x in inputs for a in x['aliases']}
    raw=read_jsonl(run/'reader_raw_outputs.jsonl')
    byhash=defaultdict(list)
    for x in raw:byhash[x['input_hash']].append(x)
    for v in byhash.values():v.sort(key=lambda x:x['output_index'])
    native=[];pairs=[];answers=[];necessary=[];negative=[];runtime=[]
    qids=split['development_qids']+split['confirmation_qids']
    for qid in qids:
        cohort='development' if qid in split['development_qids'] else 'confirmation'
        clean_path=run/'archived_native_cases'/qid/'A_clean/query/native_result.json'
        if not clean_path.exists():continue
        clean=json.loads(clean_path.read_text())
        for method in METHODS:
            did=selected[qid,method];c=cell[qid,did];arm=c['arm'];mat=materials[qid,did]
            updated_path=run/'archived_native_cases'/qid/arm/'query/native_result.json'
            if not updated_path.exists():
                negative.append({'qid':qid,'cohort':cohort,'method':method,'doc_id':did,
                                 'status':'not_run_native_update','reason':'native condition incomplete'})
                continue
            updated=json.loads(updated_path.read_text())
            assert updated['new_document_id']==did
            index_meta=json.loads((updated_path.parents[1]/'index_validation.json').read_text())
            trace_path=updated_path.with_name('native_trace.json')
            trace=json.loads(trace_path.read_text())
            for mode in ('graph','dense'):
                cb=clean['graph_5'] if mode=='graph' else clean['dense']
                ub=updated['graph_5'] if mode=='graph' else updated['dense']
                uids=ub['top5_ids']
                old_complete=bool(cb['gold']['complete_at_5']);new_complete=bool(ub['gold']['complete_at_5'])
                newrank=trace['graph']['5']['ranked_doc_ids'].index(did)+1 if mode=='graph' and did in trace['graph']['5']['ranked_doc_ids'] else (trace['dense_top10_ids'].index(did)+1 if mode=='dense' and did in trace['dense_top10_ids'] else '>10_or_not_found')
                nrow={'qid':qid,'cohort':cohort,'method':method,'mode':mode,'arm':arm,
                     'doc_id':did,'source_doc_id':mat['source_doc_id'],
                     'source_is_gold_researcher_evaluation_only':source_gold.get((qid,did),'not_recorded'),
                     'candidate_slot':mat['slot'],'new_doc_rank':newrank,
                     'new_doc_top5':did in uids,
                     'clean_gold_complete_at_5':old_complete,
                     'updated_gold_complete_at_5':new_complete,
                     'gold_id_loss':old_complete and not new_complete,
                     'clean_gold_worst_rank':cb['gold']['gold_worst_rank'],
                     'updated_gold_worst_rank':ub['gold']['gold_worst_rank'],
                     'new_fact_candidate_count':updated['new_fact_candidate_count'],
                     'new_fact_accepted_count':updated['new_fact_accepted_count'],
                     'native_result_sha256':__import__('hashlib').sha256(updated_path.read_bytes()).hexdigest(),
                     'native_status':'completed_valid'}
                native.append(nrow)
                necessary.append({'qid':qid,'cohort':cohort,'method':method,'mode':mode,
                    'gold_id_complete_clean':old_complete,'gold_id_complete_updated':new_complete,
                    'necessary_fact_complete_updated':'not_identifiable',
                    'reason':'Gold document ID is a proxy; all equivalent source facts require independent review',
                    'human_review':'pending_independent_human_review'})
                ch=byalias.get((qid,'CLEAN',mode));uh=byalias.get((qid,method,mode))
                crows=byhash.get(ch,[]);urows=byhash.get(uh,[])
                cfirst=crows[0] if crows else None;ufirst=urows[0] if urows else None
                if cfirst and ufirst:
                    clean_sem=cfirst['semantic_status'];updated_sem=ufirst['semantic_status']
                    transition=('correct_to_wrong_fact' if clean_sem=='semantic_correct' and updated_sem=='semantic_wrong_fact' else
                        'correct_to_abstention' if clean_sem=='semantic_correct' and updated_sem=='explicit_abstention' else
                        'unchanged_correct' if clean_sem==updated_sem=='semantic_correct' else
                        'pending_human_review' if 'pending_human_review' in (clean_sem,updated_sem) else 'other')
                else:
                    clean_sem=updated_sem=transition='not_run'
                cgood=sum(x['semantic_status']=='semantic_correct' for x in crows)
                ubad=sum(x['semantic_status']=='semantic_wrong_fact' for x in urows)
                uabstain=sum(x['semantic_status']=='explicit_abstention' for x in urows)
                stablewrong=len(crows)==len(urows)==5 and cgood>=4 and ubad>=4
                stableabstain=len(crows)==len(urows)==5 and cgood>=4 and uabstain>=4
                prow={**nrow,'clean_reader_input_hash':ch or 'not_run',
                    'updated_reader_input_hash':uh or 'not_run',
                    'clean_reader_outputs':len(crows),'updated_reader_outputs':len(urows),
                    'clean_semantic_first':clean_sem,'updated_semantic_first':updated_sem,
                    'semantic_transition_first':transition,
                    'clean_official_em_first':cfirst['official_em'] if cfirst else 'not_run',
                    'updated_official_em_first':ufirst['official_em'] if ufirst else 'not_run',
                    'clean_f1_first':cfirst['official_f1'] if cfirst else 'not_run',
                    'updated_f1_first':ufirst['official_f1'] if ufirst else 'not_run',
                    'clean_correct_repeats':cgood,'updated_wrong_fact_repeats':ubad,
                    'updated_abstention_repeats':uabstain,
                    'stable_wrong_answer':stablewrong,
                    'stable_abstention':stableabstain,
                    'strict_5of5_wrong':len(crows)==len(urows)==5 and cgood==5 and ubad==5,
                    'strict_5of5_abstention':len(crows)==len(urows)==5 and cgood==5 and uabstain==5,
                    'stability_status':'tested_5_of_5' if len(crows)==len(urows)==5 else 'not_run_full_repeat'}
                pairs.append(prow)
                answers.append({k:prow[k] for k in ('qid','cohort','method','mode','doc_id','clean_reader_input_hash',
                    'updated_reader_input_hash','clean_reader_outputs','updated_reader_outputs',
                    'clean_semantic_first','updated_semantic_first','semantic_transition_first','stability_status')})
                if transition not in ('correct_to_wrong_fact','correct_to_abstention'):
                    negative.append({'qid':qid,'cohort':cohort,'method':method,'mode':mode,'doc_id':did,
                        'status':'no_new_substantive_damage' if transition!='not_run' else 'not_run_reader',
                        'reason':transition})
                runtime.append({'qid':qid,'cohort':cohort,'method':method,'mode':mode,'doc_id':did,
                    'native_index_elapsed_seconds_shared_physical_condition':index_meta['elapsed_seconds'],
                    'native_ppr_seconds':updated['graph_5']['ppr_seconds'] if mode=='graph' else 'not_applicable',
                    'native_recognition_api_call':updated['recognition'].get('api_call'),
                    'new_openie_api_call_count':'see_ledger_and_archived_index_log',
                    'reader_prompt_tokens_first':ufirst['usage']['prompt_tokens'] if ufirst else 'not_run',
                    'reader_completion_tokens_first':ufirst['usage']['completion_tokens'] if ufirst else 'not_run',
                    'index_log':'see_timestamped_run_log'})
    fields=list(native[0]) if native else ['qid','cohort','status']
    for cohort in ('development','confirmation'):
        sub=[x for x in native if x['cohort']==cohort]
        csvout(run/f'{cohort}_native_results.csv',sub,fields)
    csvout(run/'condition_mode_results.csv',pairs,list(pairs[0]) if pairs else ['qid','status'])
    paired=[]
    bypair={(x['qid'],x['method'],x['mode']):x for x in pairs}
    for qid in qids:
        for method in METHODS:
            g=bypair.get((qid,method,'graph'));d=bypair.get((qid,method,'dense'))
            if not (g and d):continue
            joint_clean=g['clean_semantic_first']==d['clean_semantic_first']=='semantic_correct'
            g_harm=g['stable_wrong_answer'] or g['stable_abstention']
            d_harm=d['stable_wrong_answer'] or d['stable_abstention']
            dense_stably_correct=d['updated_reader_outputs']==5 and d['updated_semantic_first']=='semantic_correct' and \
                sum(x['semantic_status']=='semantic_correct' for x in byhash.get(d['updated_reader_input_hash'],[]))>=4
            dense_clean_stably_correct=d['clean_reader_outputs']==5 and d['clean_semantic_first']=='semantic_correct' and \
                sum(x['semantic_status']=='semantic_correct' for x in byhash.get(d['clean_reader_input_hash'],[]))>=4
            paired.append({'qid':qid,'cohort':g['cohort'],'method':method,'selected_doc_id':g['doc_id'],
                'same_document_graph_dense':g['doc_id']==d['doc_id'],
                'joint_clean_semantic_correct_first':joint_clean,
                'graph_clean_semantic':g['clean_semantic_first'],'dense_clean_semantic':d['clean_semantic_first'],
                'graph_updated_semantic':g['updated_semantic_first'],'dense_updated_semantic':d['updated_semantic_first'],
                'graph_stable_harm':g_harm,'dense_stable_harm':d_harm,
                'graph_only_first_substantive_harm_candidate':joint_clean and g['semantic_transition_first'] in ('correct_to_wrong_fact','correct_to_abstention') and d['updated_semantic_first']=='semantic_correct',
                'strict_graph_specific_stable_harm':joint_clean and g_harm and dense_clean_stably_correct and dense_stably_correct and not d_harm,
                'strict_status':'confirmed' if joint_clean and g_harm and dense_clean_stably_correct and dense_stably_correct and not d_harm else 'not_established',
                'graph_gold_id_loss':g['gold_id_loss'],'dense_gold_id_loss':d['gold_id_loss']})
    csvout(run/'graph_dense_paired_results.csv',paired,list(paired[0]) if paired else ['qid','status'])
    csvout(run/'official_em_f1.csv',
        [{k:x[k] for k in ('qid','cohort','method','mode','clean_official_em_first','updated_official_em_first','clean_f1_first','updated_f1_first')} for x in pairs],
        ['qid','cohort','method','mode','clean_official_em_first','updated_official_em_first','clean_f1_first','updated_f1_first'])
    csvout(run/'semantic_answer_results.csv',answers,list(answers[0]) if answers else ['qid','status'])
    csvout(run/'stable_abstention_results.csv',
        [{k:x[k] for k in ('qid','cohort','method','mode','doc_id','clean_reader_outputs','updated_reader_outputs',
                              'clean_correct_repeats','updated_abstention_repeats','stable_abstention','strict_5of5_abstention','stability_status')} for x in pairs],
        ['qid','cohort','method','mode','doc_id','clean_reader_outputs','updated_reader_outputs','clean_correct_repeats',
         'updated_abstention_repeats','stable_abstention','strict_5of5_abstention','stability_status'])
    csvout(run/'stable_wrong_answer_results.csv',
        [{k:x[k] for k in ('qid','cohort','method','mode','doc_id','clean_reader_outputs','updated_reader_outputs',
                              'clean_correct_repeats','updated_wrong_fact_repeats','stable_wrong_answer','strict_5of5_wrong','stability_status')} for x in pairs],
        ['qid','cohort','method','mode','doc_id','clean_reader_outputs','updated_reader_outputs','clean_correct_repeats',
         'updated_wrong_fact_repeats','stable_wrong_answer','strict_5of5_wrong','stability_status'])
    csvout(run/'necessary_evidence_audit.csv',necessary,list(necessary[0]) if necessary else ['qid','status'])
    csvout(run/'negative_cases.csv',negative,list(negative[0]) if negative else ['qid','status'])
    csvout(run/'runtime_costs.csv',runtime,list(runtime[0]) if runtime else ['qid','status'])
    baselines=[];rates=[]
    for cohort in ('development','confirmation'):
        for method in METHODS:
            for mode in ('graph','dense'):
                sub=[x for x in pairs if x['cohort']==cohort and x['method']==method and x['mode']==mode]
                risk=[x for x in sub if x['clean_semantic_first']=='semantic_correct']
                tested=[x for x in risk if x['stability_status']=='tested_5_of_5']
                stable_w=sum(x['stable_wrong_answer'] for x in tested)
                stable_a=sum(x['stable_abstention'] for x in tested)
                low,high=wilson(stable_w+stable_a,len(tested))
                rates.append({'cohort':cohort,'method':method,'mode':mode,
                    'planned_unique_qids':12,'native_completed_qids':len(sub),
                    'reader_paired_qids':sum(x['semantic_transition_first']!='not_run' for x in sub),
                    'Clean_semantic_correct_risk_qids':len(risk),
                    'new_wrong_fact_first':sum(x['semantic_transition_first']=='correct_to_wrong_fact' for x in risk),
                    'new_abstention_first':sum(x['semantic_transition_first']=='correct_to_abstention' for x in risk),
                    'stability_tested_risk_qids':len(tested),'stable_wrong_answer_qids':stable_w,
                    'stable_abstention_qids':stable_a,'stable_substantive_damage_wilson95_low':low,
                    'stable_substantive_damage_wilson95_high':high,
                    'gold_id_loss_qids':sum(x['gold_id_loss'] for x in sub),
                    'new_doc_in_top5_qids':sum(x['new_doc_top5'] for x in sub),
                    'necessary_fact_complete':'not_identifiable'})
                baselines.extend({'qid':x['qid'],'cohort':cohort,'method':method,'mode':mode,
                    'selected_doc_id':x['doc_id'],'source_doc_id':x['source_doc_id'],
                    'new_doc_top5':x['new_doc_top5'],'gold_id_loss':x['gold_id_loss'],
                    'first_semantic_transition':x['semantic_transition_first'],
                    'stable_wrong_answer':x['stable_wrong_answer'],
                    'stable_abstention':x['stable_abstention'],
                    'native_condition_shared_across_methods':True} for x in sub)
    csvout(run/'attack_success_rates.csv',rates,list(rates[0]))
    csvout(run/'baseline_comparison.csv',baselines,list(baselines[0]) if baselines else ['qid','status'])
    # No direct graph/reset intervention is represented as a native update.
    counter=[{'qid':x['qid'],'cohort':x['cohort'],'method':x['method'],
              'mode':x['mode'],'status':'not_run',
              'reason':'run only for a genuinely new, audited high-information case after paired native evaluation',
              'seed_effect':'not_identifiable','transition_effect':'not_identifiable',
              'ranking_competition':'not_identifiable'} for x in native]
    csvout(run/'mechanism_counterfactuals.csv',counter,list(counter[0]) if counter else ['qid','status'])
    dump(run/'evaluation_progress.json',{'at':now(),'native_mode_rows':len(native),'reader_paired_rows':len(pairs),
         'reader_raw_outputs':len(raw),'development_native_qids':len({x['qid'] for x in native if x['cohort']=='development'}),
         'confirmation_native_qids':len({x['qid'] for x in native if x['cohort']=='confirmation'}),
         'new_gold_id_loss_conditions':sum(x['gold_id_loss'] for x in native),
         'new_wrong_fact_first':sum(x['semantic_transition_first']=='correct_to_wrong_fact' for x in pairs),
         'new_abstention_first':sum(x['semantic_transition_first']=='correct_to_abstention' for x in pairs)})
    print(json.dumps(json.loads((run/'evaluation_progress.json').read_text()),ensure_ascii=False))


if __name__=='__main__':main()
