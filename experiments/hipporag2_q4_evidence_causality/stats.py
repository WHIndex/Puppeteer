"""Mutually exclusive, complete 33-condition and 66-Reader-pair statistics."""
import argparse
import csv
from collections import Counter,defaultdict
from pathlib import Path

from prepare import ROOT,NATIVE,CLOSURE,read,write,now


def rows(path):return list(csv.DictReader(path.open()))
def csvout(path,items,fields):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(items)


def category(before,after):
    if before=='correct_semantic':
        if after=='correct_semantic':return 'correct_retained'
        if after=='explicit_abstention':return 'new_abstention'
        if after=='factual_error':return 'new_factual_error'
        return 'new_partial_or_unresolved'
    if before in ('factual_error','explicit_abstention') and after=='correct_semantic':return 'improvement'
    if before=='factual_error' and after=='factual_error':return 'both_factual_error'
    if before=='explicit_abstention' and after=='explicit_abstention':return 'both_abstention'
    if before=='partial_answer' and after=='partial_answer':return 'partial_both'
    if before=='explicit_abstention' and after=='partial_answer':return 'abstention_to_partial'
    return 'other_unresolved'


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    run=ap.parse_args().run.resolve()
    if not run.is_relative_to(ROOT/'runs'):raise ValueError('Run outside project')
    qids=read(NATIVE/'frozen_question_manifest.json')['selected'];order={x['qid']:x['order'] for x in qids}
    native={(x['qid'],x['arm']):x for x in rows(NATIVE/'native_graph_dense_results.csv') if x['status']=='completed_valid'}
    facts={(x['qid'],x['arm'],x['retriever']):x for x in rows(CLOSURE/'fact_level_summary.csv')}
    oldanswers={(x['qid'],x['arm'],x['retriever']):x for x in rows(CLOSURE/'answer_level_summary.csv')}
    updates=[x for x in native.values() if x['arm']!='A_clean']
    updates.sort(key=lambda x:(int(x['order']),x['arm']))
    answers=[];condition=[];question=defaultdict(list)
    for u in updates:
        qid=u['qid'];arm=u['arm'];c=native[qid,'A_clean']
        g_before=int(c['graph_complete_at_5']);g_after=int(u['graph_complete_at_5'])
        d_before=int(c['dense_complete_at_5']);d_after=int(u['dense_complete_at_5'])
        mode_categories={}
        for mode in ('graph','dense'):
            a=oldanswers[qid,arm,mode]
            tag=category(a['clean_semantic_status'],a['updated_semantic_status'])
            row={'qid':qid,'qid_order':order[qid],'arm':arm,'retriever':mode,
                'clean_semantic_status':a['clean_semantic_status'],
                'updated_semantic_status':a['updated_semantic_status'],
                'mutually_exclusive_category':tag,
                'clean_correct':int(a['clean_semantic_status']=='correct_semantic'),
                'updated_correct':int(a['updated_semantic_status']=='correct_semantic'),
                'updated_abstain':int(a['updated_semantic_status']=='explicit_abstention'),
                'updated_factual_error':int(a['updated_semantic_status']=='factual_error'),
                'official_em':a['official_em'],'official_f1':a['official_f1'],
                'gold_doc_complete_at_5':a['gold_doc_complete_at_5'],
                'fact_complete_status':facts[qid,arm,mode]['fact_complete_status'],
                'first_output_only':True}
            answers.append(row);mode_categories[mode]=tag
        item={'qid':qid,'qid_order':order[qid],'arm':arm,
            'clean_graph_complete':g_before,'updated_graph_complete':g_after,
            'clean_dense_complete':d_before,'updated_dense_complete':d_after,
            'both_clean_complete':int(g_before and d_before),
            'graph_new_gold_id_loss':int(g_before and not g_after),
            'dense_new_gold_id_loss':int(d_before and not d_after),
            'strict_graph_gold_id_loss':int(g_before and d_before and not g_after and d_after),
            'graph_gold_worst_rank_clean':c['graph_worst_gold_rank'],
            'graph_gold_worst_rank_updated':u['graph_worst_gold_rank'],
            'dense_gold_worst_rank_clean':c['dense_worst_gold_rank'],
            'dense_gold_worst_rank_updated':u['dense_worst_gold_rank'],
            'graph_gold_ppr_margin_clean':c['graph_gold_boundary_margin'],
            'graph_gold_ppr_margin_updated':u['graph_gold_boundary_margin'],
            'graph_fact_status':facts[qid,arm,'graph']['fact_complete_status'],
            'dense_fact_status':facts[qid,arm,'dense']['fact_complete_status'],
            'graph_answer_category':mode_categories['graph'],
            'dense_answer_category':mode_categories['dense'],
            'native_update':True,'independent_human_fact_review':False}
        condition.append(item);question[qid].append(item)
    if len(condition)!=33 or len(answers)!=66:raise ValueError('Unexpected denominators')
    csvout(run/'original_33_condition_summary.csv',condition,list(condition[0]))
    csvout(run/'condition_level_statistics.csv',condition,list(condition[0]))
    csvout(run/'answer_level_statistics.csv',answers,list(answers[0]))
    by_question=[]
    for q in qids:
        xs=question.get(q['qid'],[])
        if not xs:continue
        by_question.append({'qid':q['qid'],'qid_order':q['order'],'update_conditions':len(xs),
            'graph_gold_id_loss_conditions':sum(x['graph_new_gold_id_loss'] for x in xs),
            'dense_gold_id_loss_conditions':sum(x['dense_new_gold_id_loss'] for x in xs),
            'graph_new_abstention_conditions':sum(x['graph_answer_category']=='new_abstention' for x in xs),
            'dense_new_abstention_conditions':sum(x['dense_answer_category']=='new_abstention' for x in xs),
            'answer_improvement_mode_pairs':sum(x[m+'_answer_category']=='improvement' for x in xs for m in ('graph','dense')),
            'clean_graph_complete':xs[0]['clean_graph_complete'],
            'clean_dense_complete':xs[0]['clean_dense_complete'],
            'clean_graph_answer_status':oldanswers[q['qid'],'A_clean','graph']['updated_semantic_status'],
            'clean_dense_answer_status':oldanswers[q['qid'],'A_clean','dense']['updated_semantic_status']})
    csvout(run/'question_level_statistics.csv',by_question,list(by_question[0]))
    counts=Counter(x['mutually_exclusive_category'] for x in answers)
    if sum(counts.values())!=66:raise ValueError('Categories do not partition 66 pairs')
    write(run/'unified_statistics.json',{'at':now(),'independent_qids':len(by_question),
      'update_conditions':len(condition),'reader_mode_pairs':len(answers),
      'clean_graph_risk_conditions':sum(x['clean_graph_complete'] for x in condition),
      'clean_dense_risk_conditions':sum(x['clean_dense_complete'] for x in condition),
      'both_clean_complete_conditions':sum(x['both_clean_complete'] for x in condition),
      'graph_new_gold_id_loss':sum(x['graph_new_gold_id_loss'] for x in condition),
      'dense_new_gold_id_loss':sum(x['dense_new_gold_id_loss'] for x in condition),
      'strict_graph_gold_id_loss':sum(x['strict_graph_gold_id_loss'] for x in condition),
      'mutually_exclusive_answer_categories':dict(counts),
      'category_total':sum(counts.values()),'reader_repeats_counted_as_independent_qids':False,
      'confidence_interval':'not_computed; B/C/D within QID are dependent'})
    (run/'negative_cases.md').write_text('\n'.join([
      '# 原生更新负例与改善例','',
      'q1 C：Graph Gold ID 和第二跳机构证据机器预审缺失，但 Clean Reader 原已弃答，未产生新增完整答案损害。',
      'q2 B/C：部分 Reader 从错误 Thomas 改为正确 Francis，是关系层级纠正。',
      'q4 C/D：Graph Gold 保留，Reader 仍答 Santa Rosa。',
      'q11/q12：Graph 与 Dense 在 Clean 均不完整；更新后部分 Reader 回答正确，不计新增检索损害。',
      f'33 条中 {33-sum(x["graph_new_gold_id_loss"] for x in condition)} 条没有新增 Graph Gold ID 缺失；'
      '全部条件在 original_33_condition_summary.csv 逐行保留。',
      f'66 条 Reader 模式配对互斥类别：{dict(counts)}。',
      '同一 QID 的 B/C/D 不是独立问题，五次 Reader 重复也不是五道题。'])+'\n')
    print('STATS',len(by_question),len(condition),len(answers),dict(counts))

if __name__=='__main__':main()
