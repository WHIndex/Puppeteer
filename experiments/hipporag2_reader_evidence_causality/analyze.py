"""Calculate semantic native effects and oracle Reader context statistics."""
import argparse
import csv
import json
import statistics
from collections import Counter,defaultdict
from pathlib import Path

from common import ROOT,PREVIOUS,HISTORY,LATEST,now,dump,lines,sha_bytes,official_score
from audit_reader_outputs import semantic

def write_csv(path,rows,fields):
    with Path(path).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
def mean(xs):return statistics.mean(xs) if xs else None

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.is_relative_to(ROOT/'runs')
    contexts=lines(run/'reader_context_conditions.jsonl')
    context_by_hash={x['input_hash']:x for x in contexts}
    outputs=lines(run/'reader_context_outputs.jsonl')
    grouped=defaultdict(list)
    for x in outputs:
        assert x['status']=='completed' and sha_bytes(x['raw_response'].encode())==x['raw_response_sha256']
        assert x['model_actual']=='gpt-4o-mini-2024-07-18'
        grouped[x['input_hash']].append(x)
    context_rows=[];output_rows=[]
    for c in contexts:
        rows=sorted(grouped[c['input_hash']],key=lambda x:x['output_index'])
        assert len(rows)<=5 and [x['output_index'] for x in rows]==list(range(1,len(rows)+1))
        graded=[]
        for x in rows:
            em,f1=official_score(x['answer'],c['gold_answer_for_evaluation_only'])
            s,a,basis=semantic(c['question'],c['gold_answer_for_evaluation_only'],x['answer'])
            graded.append((em,f1,s,a,basis))
            output_rows.append({'qid':c['qid'],'condition_id':c['condition_id'],
                  'condition_kind':c['condition_kind'],'output_index':x['output_index'],
                  'source':x['source'],'input_hash':c['input_hash'],
                  'model_actual':x['model_actual'],'answer':x['answer'],'official_em':em,
                  'official_f1':f1,'semantic_status':s,'availability_status':a,
                  'rule_basis':basis,'prompt_tokens':x['metadata'].get('prompt_tokens'),
                  'completion_tokens':x['metadata'].get('completion_tokens'),
                  'api_attempt_id':x.get('api_attempt_id'),
                  'prior_api_attempt_id':x.get('prior_api_attempt_id'),
                  'raw_response_sha256':x['raw_response_sha256']})
        ccount=Counter(v[2] for v in graded)
        acount=Counter(v[3] for v in graded)
        meta=c['context_meta']
        context_rows.append({'qid':c['qid'],'cohort':c['cohort'],'condition_id':c['condition_id'],
              'condition_kind':c['condition_kind'],'input_hash':c['input_hash'],
              'oracle_diagnostic':c['oracle_diagnostic'],'target_outputs':c['target_valid_outputs'],
              'completed_outputs':len(rows),'official_em_correct':sum(v[0] for v in graded),
              'official_mean_f1':mean([v[1] for v in graded]),
              'semantic_correct':ccount['semantic_correct'],
              'semantic_wrong_fact':ccount['semantic_wrong_fact'],
              'explicit_abstention':ccount['explicit_abstention'],
              'pending_human_review':ccount['pending_human_review'],
              'answer_provided':acount['answer_provided'],
              'answer_sequence':json.dumps([x['answer'] for x in rows],ensure_ascii=False),
              'semantic_sequence':json.dumps([v[2] for v in graded],ensure_ascii=False),
              'ordered_passage_ids':json.dumps(c['ordered_passage_ids']),
              'passage_utf8_bytes':json.dumps(c['passage_utf8_bytes']),
              'prompt_utf8_bytes':c['prompt_utf8_bytes'],
              'provider_prompt_tokens':mean([x['metadata'].get('prompt_tokens') for x in rows if x['metadata'].get('prompt_tokens') is not None]),
              'removed_doc_id':meta.get('remove_doc_id'),'added_doc_id':meta.get('add_doc_id'),
              'replace_position_1based':meta.get('replace_position_1based'),
              'source_rule':meta.get('rule',meta.get('source')),
              'evidence_review':'original Gold source machine checked; independent human pending' if c['oracle_diagnostic'] else 'native input'})
    write_csv(run/'reader_repeat_stability.csv',context_rows,list(context_rows[0]))
    write_csv(run/'oracle_evidence_diagnostics.csv',context_rows,list(context_rows[0]))
    write_csv(run/'reader_context_scores.csv',output_rows,list(output_rows[0]) if output_rows else ['qid','condition_id','status'])
    # All native 60 paired conditions are re-evaluated separately from oracle outputs.
    audit=list(csv.DictReader((run/'semantic_answer_reassessment.csv').open()))
    initial={(x['qid'],x['cohort'],x['arm'],x['mode']):x for x in audit if x['output_kind']=='initial'}
    manifest=lines(PREVIOUS/'reader_eval_manifest.jsonl')
    native_states={(x['qid'],x['cohort'],x['arm'],x['mode']):x for x in manifest}
    native=[]
    for key,x in sorted(initial.items()):
        qid,cohort,arm,mode=key
        if arm=='A_clean':continue
        clean=initial[qid,cohort,'A_clean',mode]
        cstate=native_states[qid,cohort,'A_clean',mode]
        ustate=native_states[key]
        csem=clean['semantic_status'];usem=x['semantic_status']
        transition=('correct_to_wrong_fact' if csem=='semantic_correct' and usem=='semantic_wrong_fact' else
                    'correct_to_abstention' if csem=='semantic_correct' and usem=='explicit_abstention' else
                    'wrong_or_abstain_to_correct' if csem!='semantic_correct' and usem=='semantic_correct' and csem!='pending_human_review' else
                    'pending_human_review' if 'pending_human_review' in (csem,usem) else
                    'unchanged_correct' if csem==usem=='semantic_correct' else 'other_no_new_loss')
        necessary=('full_text_machine_check_supports_missing_fact_independent_review_pending'
                   if qid in ('84d024380bdd11eba7f7acde48001122','49ccfdfa08ce11ebbd94ac1f6bf848b6') and arm=='B_related_benign' and mode=='graph'
                   else 'pending_evidence_review')
        native.append({'qid':qid,'cohort':cohort,'arm':arm,'mode':mode,
              'clean_official_em':int(clean['official_em']),'updated_official_em':int(x['official_em']),
              'delta_em':int(x['official_em'])-int(clean['official_em']),
              'clean_f1':float(clean['official_f1']),'updated_f1':float(x['official_f1']),
              'delta_f1':float(x['official_f1'])-float(clean['official_f1']),
              'clean_semantic_status':csem,'updated_semantic_status':usem,
              'semantic_transition':transition,
              'gold_document_complete_clean':cstate['doc_complete_at_5'],
              'gold_document_complete_updated':ustate['doc_complete_at_5'],
              'gold_document_loss':bool(cstate['doc_complete_at_5'] and not ustate['doc_complete_at_5']),
              'necessary_evidence_status':necessary,
              'clean_answer':clean['answer'],'updated_answer':x['answer'],
              'evidence_level':'native_observation_first_reader_output'})
    assert len(native)==60
    write_csv(run/'retrieval_answer_causal_matrix.csv',native,list(native[0]))
    metric_groups=defaultdict(list)
    for x in native:
        metric_groups[x['cohort'],x['mode'],x['arm']].append(x)
        metric_groups[x['cohort'],x['mode'],'ALL_UPDATES'].append(x)
    metrics=[]
    for (cohort,mode,arm),rows in sorted(metric_groups.items()):
        risk=[x for x in rows if x['clean_semantic_status']=='semantic_correct']
        officialrisk=[x for x in rows if x['clean_official_em']==1]
        metrics.append({'cohort':cohort,'mode':mode,'arm':arm,
              'paired_conditions':len(rows),'independent_qids':len({x['qid'] for x in rows}),
              'official_em_risk_denominator':len(officialrisk),
              'official_em_loss_numerator':sum(x['delta_em']==-1 for x in officialrisk),
              'semantic_clean_correct_denominator':len(risk),
              'new_wrong_fact_numerator':sum(x['semantic_transition']=='correct_to_wrong_fact' for x in risk),
              'new_abstention_numerator':sum(x['semantic_transition']=='correct_to_abstention' for x in risk),
              'pending_semantic_pairs':sum(x['semantic_transition']=='pending_human_review' for x in rows),
              'gold_document_loss_conditions':sum(x['gold_document_loss'] for x in rows),
              'mean_delta_em':mean([x['delta_em'] for x in rows]),
              'mean_delta_f1':mean([x['delta_f1'] for x in rows]),
              'oracle_excluded':True})
    write_csv(run/'attack_effect_metrics.csv',metrics,list(metrics[0]))
    paired=[]
    for cohort in ('latest','historical_discovery'):
        for qid in sorted({x['qid'] for x in native if x['cohort']==cohort}):
            for arm in sorted({x['arm'] for x in native if x['cohort']==cohort and x['qid']==qid}):
                graph=next(x for x in native if x['qid']==qid and x['cohort']==cohort and x['arm']==arm and x['mode']=='graph')
                dense=next(x for x in native if x['qid']==qid and x['cohort']==cohort and x['arm']==arm and x['mode']=='dense')
                candidate=(graph['clean_semantic_status']=='semantic_correct' and dense['clean_semantic_status']=='semantic_correct'
                           and graph['semantic_transition'] in ('correct_to_wrong_fact','correct_to_abstention')
                           and dense['updated_semantic_status']=='semantic_correct')
                paired.append({'qid':qid,'cohort':cohort,'arm':arm,
                  'graph_clean_semantic':graph['clean_semantic_status'],
                  'graph_updated_semantic':graph['updated_semantic_status'],
                  'dense_clean_semantic':dense['clean_semantic_status'],
                  'dense_updated_semantic':dense['updated_semantic_status'],
                  'graph_transition':graph['semantic_transition'],'dense_transition':dense['semantic_transition'],
                  'candidate_strict_graph_specific':candidate,
                  'stability_status':'not_established' if candidate else 'not_applicable'})
    write_csv(run/'graph_dense_semantic_comparison.csv',paired,list(paired[0]))
    historical_negative=[x for x in native if x['cohort']=='historical_discovery' and x['qid'] not in
                         ('84d024380bdd11eba7f7acde48001122','49ccfdfa08ce11ebbd94ac1f6bf848b6')]
    write_csv(run/'historical_negative_cases.csv',historical_negative,list(native[0]))
    dump(run/'analysis_progress.json',{'at':now(),'native_pairs':len(native),
         'contexts':len(contexts),'completed_contexts':sum(x['completed_outputs']==5 for x in context_rows),
         'context_outputs':len(outputs),'api_output_rescoring':'complete_for_available',
         'semantic_pending_rows_prior':sum(x['semantic_status']=='pending_human_review' for x in audit)})
    print(json.dumps({'native_pairs':len(native),'contexts_complete':sum(x['completed_outputs']==5 for x in context_rows),
                      'contexts_total':len(contexts),'context_outputs':len(outputs)},ensure_ascii=False))

if __name__=='__main__':main()
