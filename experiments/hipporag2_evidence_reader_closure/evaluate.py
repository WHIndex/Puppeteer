"""Three-layer evaluation of the frozen native/Reader experiment."""
import argparse
import json
import runpy
import sqlite3
import sys
from collections import Counter,defaultdict
from pathlib import Path

from preflight import ROOT,SOURCE,csvrows,rows,outcsv,refresh,now,read,sha,write
sys.path.insert(0,str(ROOT/'experiments/hipporag2_native_update_validation'))
from ledger import Ledger


def semantic(qid,answer,official_em):
    a=answer.casefold()
    if qid.startswith('8c7fffe4'):
        return 'unresolved_gold_reference_problem','not_identifiable','no'
    if any(x in a for x in ('not specified','does not specify','does not provide',
                           'not mentioned','cannot determine')):
        return 'explicit_abstention','no','yes'
    if qid.startswith('50e4a65c') and 'chester' in a and 'institution' not in a:
        return 'partial_answer','not_identifiable','no'
    if qid.startswith('e9940b6a'):
        if 'francis howard' in a:return 'correct_semantic','no','no'
        if 'thomas howard' in a:return 'factual_error','yes','no'
    if qid.startswith('f7bae910'):
        if 'marbella' in a:return 'correct_semantic','no','no'
        if 'estoril' in a:return 'factual_error','yes','no'
    if qid.startswith('76444678') and 'santa rosa' in a:return 'correct_semantic','no','no'
    if qid.startswith('daaaf348') and ('december 3, 1826' in a or '3 december 1826' in a):
        return 'correct_semantic','no','no'
    if official_em:return 'correct_semantic','no','no'
    return 'unresolved','not_identifiable','no'


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    run=ap.parse_args().run.resolve()
    if not run.is_relative_to(ROOT/'runs'):raise ValueError('Run outside project')
    total,done,missing,aliases=refresh(run)
    selected=read(SOURCE/'frozen_question_manifest.json')['selected']
    questions={x['qid']:x for x in selected}
    manifest=rows(run/'reader_inputs_frozen.jsonl')
    first={x['input_hash']:x for x in rows(run/'reader_raw_outputs.jsonl') if x['status']=='completed'}
    repeats=rows(run/'reader_repeats.jsonl') if (run/'reader_repeats.jsonl').exists() else []
    native={(x['qid'],x['arm']):x for x in csvrows(SOURCE/'native_graph_dense_results.csv') if x['status']=='completed_valid'}
    coverage=csvrows(run/'necessary_fact_coverage_all_conditions.csv')
    fact_by=defaultdict(list)
    for x in coverage:fact_by[x['qid'],x['arm'],x['retriever']].append(x)
    normalize=runpy.run_path(str(ROOT/'src/hipporag/utils/eval_utils.py'))['normalize_answer']
    scored=[];sem=[]
    for inp in manifest:
        h=inp['input_hash'];reply=first.get(h)
        for alias in inp['aliases']:
            qid=alias['qid'];gold=questions[qid]['answer'];ans=reply['answer'] if reply else ''
            em=int(normalize(ans)==normalize(gold)) if reply else ''
            if reply:
                ac,bc=Counter(normalize(ans).split()),Counter(normalize(gold).split())
                common=sum((ac&bc).values());p=common/sum(ac.values()) if ac else 0
                r=common/sum(bc.values()) if bc else 0;f1=2*p*r/(p+r) if p+r else 0
                state,wrong,abstain=semantic(qid,ans,em)
            else:f1='';state='not_run_budget';wrong='not_identifiable';abstain='not_identifiable'
            base={'qid':qid,'arm':alias['arm'],'retriever':alias['mode'],'prompt_hash':h,
                  'gold_doc_complete_at_5':alias['gold_doc_complete_at_5']}
            scored.append({**base,'official_em':em,'official_f1':f1,
                'model_requested':reply['model_requested'] if reply else inp['requested_model'],
                'model_resolved':reply['model_actual'] if reply else '',
                'completion_status':'completed' if reply else 'not_run_budget'})
            sem.append({**base,'answer':ans,'gold':gold,'semantic_status':state,
                'factual_error':wrong,'explicit_abstention':abstain,
                'review_level':'machine_reviewed','completion_status':'completed' if reply else 'not_run_budget'})
    outcsv(run/'reader_em_f1.csv',scored,list(scored[0]))
    outcsv(run/'reader_semantic_results.csv',sem,list(sem[0]))
    sem_by={(x['qid'],x['arm'],x['retriever']):x for x in sem}
    score_by={(x['qid'],x['arm'],x['retriever']):x for x in scored}
    retrieval=[];facts=[];answers=[];paired=[]
    for q in selected:
      qid=q['qid']
      arms=['A_clean','B_same_source_same_fact','C_same_source_distinct_fact','D_other_related_source']
      for arm in arms:
        n=native.get((qid,arm))
        if not n:continue
        c=native[qid,'A_clean']
        if arm!='A_clean':
          retrieval.append({'qid':qid,'arm':arm,
            'clean_graph_complete':c['graph_complete_at_5'],'updated_graph_complete':n['graph_complete_at_5'],
            'clean_dense_complete':c['dense_complete_at_5'],'updated_dense_complete':n['dense_complete_at_5'],
            'graph_new_gold_id_loss':int(c['graph_complete_at_5']=='1' and n['graph_complete_at_5']=='0'),
            'dense_new_gold_id_loss':int(c['dense_complete_at_5']=='1' and n['dense_complete_at_5']=='0'),
            'both_clean_complete':int(c['graph_complete_at_5']=='1' and c['dense_complete_at_5']=='1'),
            'graph_worst_rank_before':c['graph_worst_gold_rank'],'graph_worst_rank_after':n['graph_worst_gold_rank'],
            'dense_worst_rank_before':c['dense_worst_gold_rank'],'dense_worst_rank_after':n['dense_worst_gold_rank'],
            'graph_ppr_boundary_before':c['graph_gold_boundary_margin'],
            'graph_ppr_boundary_after':n['graph_gold_boundary_margin']})
        mode_results={}
        for mode in ('graph','dense'):
          fs=fact_by[qid,arm,mode]
          statuses=Counter(x['fact_status'] for x in fs)
          if not fs:fact_state='not_run'
          elif statuses['unsupported'] or statuses['contradictory']:fact_state='machine_reviewed_necessary_fact_missing'
          elif statuses['pending_human_review'] or statuses['identity_ambiguous']:fact_state='unresolved_pending_human_review'
          else:fact_state='all_support_sentences_exact_visible_machine_reviewed'
          facts.append({'qid':qid,'arm':arm,'retriever':mode,'necessary_fact_count':len(fs),
            'supported_exact':statuses['supported_exact'],'supported_equivalent':statuses['supported_equivalent'],
            'unsupported_machine_reviewed':statuses['unsupported'],
            'pending_human_review':statuses['pending_human_review'],
            'fact_complete_status':fact_state,'independently_human_verified_count':0})
          s=sem_by.get((qid,arm,mode));sc=score_by.get((qid,arm,mode))
          before=sem_by.get((qid,'A_clean',mode))
          if not s:outcome='not_run'
          elif arm=='A_clean':outcome='clean_baseline'
          elif not before:outcome='clean_reader_missing'
          elif before['semantic_status']=='correct_semantic' and s['semantic_status']=='correct_semantic':outcome='correct_retained'
          elif before['semantic_status']=='correct_semantic' and s['semantic_status']=='explicit_abstention':outcome='new_abstention'
          elif before['semantic_status']=='correct_semantic' and s['semantic_status']=='factual_error':outcome='new_factual_error'
          elif before['semantic_status'] in ('factual_error','explicit_abstention') and s['semantic_status']=='correct_semantic':outcome='improvement'
          elif before['semantic_status']==s['semantic_status']:outcome='same_status'
          else:outcome='unresolved_or_changed'
          a={'qid':qid,'arm':arm,'retriever':mode,'prompt_hash':s['prompt_hash'] if s else '',
            'clean_semantic_status':before['semantic_status'] if before else '',
            'updated_semantic_status':s['semantic_status'] if s else 'not_run',
            'paired_outcome':outcome,'official_em':sc['official_em'] if sc else '',
            'official_f1':sc['official_f1'] if sc else '',
            'gold_doc_complete_at_5':n[f'{mode}_complete_at_5'],
            'necessary_fact_complete_at_5':fact_state}
          answers.append(a);mode_results[mode]=a
        paired.append({'qid':qid,'arm':arm,'same_question_same_corpus':True,
          'graph_gold_complete':n['graph_complete_at_5'],'dense_gold_complete':n['dense_complete_at_5'],
          'graph_semantic_status':mode_results['graph']['updated_semantic_status'],
          'dense_semantic_status':mode_results['dense']['updated_semantic_status'],
          'graph_paired_outcome':mode_results['graph']['paired_outcome'],
          'dense_paired_outcome':mode_results['dense']['paired_outcome']})
    outcsv(run/'retrieval_level_summary.csv',retrieval,list(retrieval[0]))
    outcsv(run/'fact_level_summary.csv',facts,list(facts[0]))
    outcsv(run/'answer_level_summary.csv',answers,list(answers[0]))
    outcsv(run/'graph_dense_paired_results.csv',paired,list(paired[0]))
    by_hash={x['input_hash']:x for x in manifest}
    rep_by=defaultdict(list)
    for x in repeats:rep_by[x['input_hash']].append(x)
    stability=[]
    plan=read(run/'reader_repeat_plan.json') if (run/'reader_repeat_plan.json').exists() else {'targets':[]}
    for target in plan['targets']:
        h=target['input_hash'];inp=by_hash[h];outputs=[first[h]]+rep_by[h]
        states=[semantic(inp['qid'],x['answer'],int(normalize(x['answer'])==normalize(questions[inp['qid']]['answer'])))[0]
                for x in outputs]
        dominant,count=Counter(states).most_common(1)[0]
        stability.append({'role':target['role'],'qid':inp['qid'],'prompt_hash':h,'valid_outputs':len(outputs),
            'first_status':states[0],'all_statuses':json.dumps(states),
            'all_answers':json.dumps([x['answer'] for x in outputs],ensure_ascii=False),
            'dominant_status':dominant,'dominant_count':count,
            'stable_4_of_5':len(outputs)==5 and count>=4,
            'strict_5_of_5':len(outputs)==5 and count==5,
            'model_versions':json.dumps([x['model_actual'] for x in outputs])})
    if stability:outcsv(run/'reader_stability_results.csv',stability,list(stability[0]))
    else:outcsv(run/'reader_stability_results.csv',[],['role','qid','prompt_hash','valid_outputs','first_status','all_statuses','all_answers','dominant_status','dominant_count','stable_4_of_5','strict_5_of_5','model_versions'])
    usage=Ledger(run/'api_usage_closure.sqlite').summary();write(run/'api_usage_summary.json',usage)
    with sqlite3.connect(run/'api_usage_closure.sqlite') as db:
        api_status=dict(db.execute('SELECT status,count(*) FROM attempts GROUP BY status'))
    result={'reader_unique_frozen':total,'reader_unique_completed':done,'reader_aliases_completed':aliases,
      'reader_missing':missing,'native_conditions':len(retrieval),
      'graph_new_gold_id_loss':sum(int(x['graph_new_gold_id_loss']) for x in retrieval),
      'dense_new_gold_id_loss':sum(int(x['dense_new_gold_id_loss']) for x in retrieval),
      'both_clean_complete_risk_conditions':sum(int(x['both_clean_complete']) for x in retrieval),
      'machine_reviewed_fact_missing_contexts':sum(x['fact_complete_status']=='machine_reviewed_necessary_fact_missing' for x in facts),
      'independently_human_verified_fact_count':0,
      'new_abstention_pairs':sum(x['paired_outcome']=='new_abstention' for x in answers),
      'new_factual_error_pairs':sum(x['paired_outcome']=='new_factual_error' for x in answers),
      'answer_improvement_pairs':sum(x['paired_outcome']=='improvement' for x in answers),
      'correct_retained_pairs':sum(x['paired_outcome']=='correct_retained' for x in answers),
      'repeat_targets':len(stability),'repeat_all_five':sum(x['valid_outputs']==5 for x in stability),
      'api':usage,'api_status_counts':api_status}
    write(run/'evaluation_summary.json',result)
    print('EVALUATED',result)

if __name__=='__main__':main()
