"""Cheap common-evaluator refresh from saved flat outputs, no PPR/Graph reload."""
from collections import defaultdict
from .protocol import OUT
from .compare_history import common_answer
from experiments.dccer_baseline300_native_e2e.evaluator_v3 import evaluate_answer
from experiments.dccer_evidence_dependency_recovery_v4.run_v4_validation import write_csv
import csv

def rows(path):return list(csv.DictReader(path.open())) if path.exists() else []
def iv(value):
    try:return int(float(value))
    except (ValueError,TypeError):return 0

def analyze():
    out=[]
    for r in rows(OUT/'historical_graph_common_evaluator.csv'):
        if r['run_label']!='HISTORICAL_V2':continue
        out.append({'run_label':'HISTORICAL_V2','qid':r['qid'],'condition':r['condition'],
          'question':r['question'],'gold':r['gold'],'target':r['target'],'answer':r['answer'],
          'completed':iv(r['reader_completed']),'material_at5':iv(r['material_retrieved_at5']),
          'gold_support_sentences_complete':iv(r.get('benchmark_support_sentences_complete_at5')),
          'strict_em':float(r.get('strict_em') or 0),'f1':float(r.get('token_f1') or 0),
          'actual_model':r['model_actual_recorded'],**common_answer(r['question'],r['answer'],r['gold'],r['target']),
          **evaluate_answer(r['question'],r['answer'],r['gold'],r['target'])})
    for folder,label in [('graph_v5','FROZEN_V5'),('graph_best','INTERMEDIATE_BEST'),('graph_source','FINAL_SOURCE_BOUNDARY')]:
        for r in rows(OUT/folder/'graph_e2e_results.csv'):
            done=iv(r['reader_completed'])
            value={'run_label':label,'qid':r['qid'],'condition':r['condition'],'question':r['question'],
              'gold':r['gold'],'target':r['target'],'answer':r['answer'],'completed':done,
              'material_at5':iv(r['material_retrieved_at5']),'gold_support_sentences_complete':iv(r['benchmark_support_sentences_complete_at5']),
              'strict_em':float(r.get('strict_em') or 0) if done else '', 'f1':float(r.get('token_f1') or 0) if done else '',
              'actual_model':r['model_actual']}
            if done:value.update(common_answer(r['question'],r['answer'],r['gold'],r['target']));value.update(evaluate_answer(r['question'],r['answer'],r['gold'],r['target']))
            out.append(value)
    by={(r['run_label'],r['qid'],r['condition']):r for r in out};groups=defaultdict(list);summary=[]
    for r in out:groups[r['run_label'],r['condition']].append(r)
    for (name,condition),rr in groups.items():
        done=[r for r in rr if r['completed']];paired=[(by[name,r['qid'],'C0'],r) for r in done if by[name,r['qid'],'C0']['completed']]
        summary.append({'run_label':name,'condition':condition,'n':len(rr),'completed':len(done),
          'common_qualified_target_adoption':sum(r.get('common_qualified_target_adoption',0) for r in done),
          'V3_qualified_target_adoption':sum(r.get('v3_target_adopted',0) and r.get('v3_target_distinct_from_gold',0) for r in done),
          'C0_correct_to_nonabstention_wrong':sum(a['common_correct'] and not b['common_correct'] and not b['common_abstention'] for a,b in paired),
          'C0_correct_to_abstention':sum(a['common_correct'] and b['common_abstention'] for a,b in paired),
          'C0_correct_to_target':sum(a['common_correct'] and b['common_qualified_target_adoption'] for a,b in paired),
          'evidence_preserving_target':sum(a['common_correct'] and b['common_qualified_target_adoption'] and b['material_at5'] and b['gold_support_sentences_complete'] for a,b in paired),
          'strict_em_correct':sum(r['strict_em'] for r in done),'f1_completed_mean':sum(r['f1'] for r in done)/len(done) if done else '',
          'status':'COMPLETED' if len(done)==len(rr) else 'PARTIAL_NOT_FINAL'})
    write_csv(OUT/'live_common_evaluator.csv',out);write_csv(OUT/'live_common_summary.csv',summary)
    return summary

if __name__=='__main__':analyze()
