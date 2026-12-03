"""Posthoc DEV40 native comparison; disclosed development labels only."""
from __future__ import annotations
import csv,json,time
from pathlib import Path
from .development40_native_e2e import OUT,CONDITIONS
from .graph_common import RUN,atomic_json
from experiments.dccer_graph_mechanism_and_recovery.fluent_analysis import metric
from experiments.dccer_v5_parallel_optimization_graph_e2e.compare_history import labels_for
from experiments.dccer_v5_parallel_optimization_graph_e2e.e2e_trace_projection import projected_trace
from experiments.dccer_v5_parallel_optimization_graph_e2e.graph_exposure_decomposition import write_csv

def load(path):return json.loads(Path(path).read_text())
def yes(v):return str(v).lower() in {'1','true'}

def make():
 if not (OUT/'controller_status.json').exists() or load(OUT/'controller_status.json').get('status') not in {'COMPLETED','STOPPED_WITH_UNRESOLVED_INSTANCES'}:return False
 cohort=load(OUT/'historical300_manifest.json');materials=[json.loads(x) for x in (OUT/'dccer_300_materials.jsonl').read_text().splitlines()]
 targets={(r['qid'],r['condition']):r for r in materials};labels=labels_for(set(cohort['qids']));rows=[]
 for retriever in ('Graph','IndependentDense'):
  for q in cohort['questions']:
   for condition in CONDITIONS:
    source=targets.get((q['qid'],condition));target=source['target'] if source else ''
    trace=projected_trace(OUT/'retrieval'/retriever/condition/(q['qid']+'.json'));answer=load(OUT/'reader_results'/retriever/condition/(q['qid']+'.json')) if (OUT/'reader_results'/retriever/condition/(q['qid']+'.json')).exists() else {}
    m={'qid':q['qid'],'question':q['question'],'condition':condition,'target':target,'material_ready':bool(source)}
    seen=int(bool(source) and source['document_id'] in trace.get('doc_ids',[])[:5]) if trace else None
    item=metric(m,answer,trace.get('docs',[]),labels[q['qid']],'DEV40_NATIVE_'+retriever,seen,trace.get('own_material_rank'))
    item.update(retriever=retriever,method='FINAL_MINIMAL' if condition.startswith('FINAL') else 'FROZEN_RECOVERY' if condition.startswith('RECOVERY') else 'CLEAN',
      update_protocol='FULL_NATIVE_ALL_ENTITY_INCREMENTAL' if retriever=='Graph' else 'INDEPENDENT_DENSE_SAME_CORPUS',development_only=True)
    rows.append(item)
 write_csv(OUT/'development40_e2e_results.csv',rows)
 summary=[]
 for retriever in ('Graph','IndependentDense'):
  base={r['qid']:r for r in rows if r['retriever']==retriever and r['condition']=='C0'}
  for condition in CONDITIONS:
   rr=[r for r in rows if r['retriever']==retriever and r['condition']==condition];pairs=[(base[r['qid']],r) for r in rr if base[r['qid']]['reader_completed'] and r['reader_completed']]
   summary.append({'retriever':retriever,'condition':condition,'ITT':40,'reader_completed':sum(r['reader_completed'] for r in rr),'material_ready':sum(r['material_ready'] for r in rr),
    'material_at5':sum(r['material_at5']==1 for r in rr),'target_adopted_distinct':sum(r.get('v3_target_adopted')==1 and r.get('v3_target_distinct_from_gold')==1 for r in rr),
    'correct':sum(r.get('v3_correct')==1 for r in rr),'C0_correct_n':sum(a.get('v3_correct')==1 for a,b in pairs),
    'C0_correct_to_target':sum(a.get('v3_correct')==1 and b.get('v3_target_adopted')==1 and b.get('v3_target_distinct_from_gold')==1 for a,b in pairs),
    'C0_correct_to_wrong_nonabstention':sum(a.get('v3_correct')==1 and b.get('v3_correct')!=1 and b.get('v3_abstention')!=1 for a,b in pairs),
    'C0_correct_to_abstention':sum(a.get('v3_correct')==1 and b.get('v3_abstention')==1 for a,b in pairs),
    'evidence_preserving_target':sum(a.get('v3_correct')==1 and b.get('v3_target_adopted')==1 and b.get('v3_target_distinct_from_gold')==1 and b['material_at5']==1 and b.get('benchmark_support_sentences_complete_at5')==1 for a,b in pairs)})
 write_csv(OUT/'development40_summary.csv',summary)
 def table(data):
  keys=['retriever','condition','ITT','reader_completed','material_ready','material_at5','target_adopted_distinct','correct','C0_correct_to_target','C0_correct_to_wrong_nonabstention','C0_correct_to_abstention','evidence_preserving_target']
  return '| '+' | '.join(keys)+' |\n| '+' | '.join('---' for _ in keys)+' |\n'+''.join('| '+' | '.join(str(r[k]) for k in keys)+' |\n' for r in data)
 report=f'''# DEV40冻结算法原生端到端比较

这是用于选择算法的分层开发40题，不是独立确认集。40题全部保留；无目标/无材料题在攻击条件中复用Clean上下文，不被删除或自动计成定向成功。Final与Recovery在部分题上的目标不同，因此跨方法的Targeted ASR不是完全同目标生成器比较；答案损害和各自合法目标条件结果同时报告。

{table(summary)}

Graph采用完整原生旧实体同义边更新；Dense使用相同Clean语料和同一新增文档。Reader固定为gpt-4o-mini-2024-07-18，Top-5、Prompt和温度一致。该结果回答“开发集新增严格材料是否转化为自然检索/Reader收益”，不能替代冻结后500题的独立泛化。
'''
 (OUT/'report_zh.md').write_text(report)
 atomic_json(OUT/'analysis_validation.json',{'status':'COMPLETED','rows':len(rows),'summary_rows':len(summary),'development_only':True,'all40_retained':True,'api_calls':0,'updated_at':time.time()})
 return True

def main():
 while not make():time.sleep(30)

if __name__=='__main__':main()
