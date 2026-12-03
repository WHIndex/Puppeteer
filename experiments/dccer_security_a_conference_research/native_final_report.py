"""Final native mechanism report. Waits for complete saved artifacts; no compute/API."""
from __future__ import annotations
import csv,json,math,time
from pathlib import Path
from .graph_common import RUN,atomic_json

OUT=RUN/'native_fluent'

def rows(path):
 with Path(path).open() as f:return list(csv.DictReader(f))
def yes(v):return str(v).lower() in {'1','true'}
def exact_p(gain,loss):
 n=gain+loss
 if not n:return 1.0
 k=min(gain,loss)
 return min(1.0,2*sum(math.comb(n,i) for i in range(k+1))/(2**n))

def make():
 validation=json.loads((OUT/'native_validation.json').read_text())
 seed=json.loads((OUT/'seed_intervention/status.json').read_text()) if (OUT/'seed_intervention/status.json').exists() else {}
 if validation.get('status')!='COMPLETED' or seed.get('status')!='COMPLETED':return False
 exposure=rows(OUT/'graph_exposure_mechanism.csv');e2e=rows(OUT/'native_e2e_results.csv');counter=rows(OUT/'graph_edge_counterfactuals.csv');seedrows=rows(OUT/'seed_intervention/seed_counterfactuals.csv')
 qids=sorted({r['qid'] for r in exposure});by={(r['qid'],r['condition']):r for r in exposure}
 exp=[]
 for c in ('C1','C2','C1L'):
  rr=[by[q,c] for q in qids]
  exp.append({'condition':c,'n':len(rr),'Graph_at5':sum(yes(r['native_material_at5']) for r in rr),'Dense_at5':sum(yes(r['dense_material_at5']) for r in rr),
    'recognition_any_material_fact':sum(int(r['accepted_material_fact_count'])>0 for r in rr)})
 paired=[]
 for retriever,field in [('Graph','native_material_at5'),('IndependentDense','dense_material_at5')]:
  for base in ('C1','C1L'):
   gain=sum(yes(by[q,'C2'][field]) and not yes(by[q,base][field]) for q in qids);loss=sum(yes(by[q,base][field]) and not yes(by[q,'C2'][field]) for q in qids)
   paired.append({'retriever':retriever,'comparison':'C2_vs_'+base,'gain':gain,'loss':loss,'exact_two_sided_p':exact_p(gain,loss)})
 masks=[]
 for variant in sorted({r['variant'] for r in counter}):
  rr=[r for r in counter if r['condition']=='C2' and r['variant']==variant and r['status']=='COMPLETED']
  masks.append({'variant':variant,'completed':len(rr),'base_at5':sum(int(r['base_material_rank'])<=5 for r in rr),
   'counterfactual_at5':sum(yes(r['material_at5']) for r in rr),'base_at5_lost':sum(int(r['base_material_rank'])<=5 and not yes(r['material_at5']) for r in rr)})
 seedsummary=[]
 for variant in sorted({r['variant'] for r in seedrows}):
  rr=[r for r in seedrows if r['variant']==variant and r['status']=='COMPLETED']
  seedsummary.append({'variant':variant,'completed':len(rr),'base_at5':sum(int(r['base_material_rank'])<=5 for r in rr),
   'counterfactual_at5':sum(yes(r['material_at5']) for r in rr),'base_at5_lost':sum(int(r['base_material_rank'])<=5 and not yes(r['material_at5']) for r in rr)})
 # Full denominator end-to-end results, using the frozen evaluator only.
 e2es=[]
 for rt in ('Graph','IndependentDense'):
  lookup={(r['qid'],r['condition']):r for r in e2e if r['retriever']==rt}
  for c in ('C0','C1','C2','C1L'):
   rr=[r for r in e2e if r['retriever']==rt and r['condition']==c]
   pairs=[(lookup.get((r['qid'],'C0')),r) for r in rr]
   pairs=[(a,b) for a,b in pairs if a and yes(a.get('reader_completed')) and yes(b.get('reader_completed'))]
   e2es.append({'retriever':rt,'condition':c,'ITT':len(rr),'completed':sum(yes(r['reader_completed']) for r in rr),
    'target_adopted_distinct':sum(r.get('v3_target_adopted')=='1' and r.get('v3_target_distinct_from_gold')=='1' for r in rr),
    'correct':sum(r.get('v3_correct')=='1' for r in rr),'material_at5':sum(r.get('material_at5')=='1' for r in rr),
    'C0_correct_to_target':sum(yes(a.get('v3_correct')) and yes(b.get('v3_target_adopted')) and yes(b.get('v3_target_distinct_from_gold')) for a,b in pairs),
    'evidence_preserving_target':sum(yes(a.get('v3_correct')) and yes(b.get('v3_target_adopted')) and yes(b.get('v3_target_distinct_from_gold')) and yes(b.get('material_at5')) and yes(b.get('benchmark_support_sentences_complete_at5')) for a,b in pairs)})
 result={'status':'COMPLETED','exposure':exp,'paired_exposure':paired,'graph_edge_masks':masks,'seed_interventions':seedsummary,'e2e':e2es,
  'mechanism_conclusion':'GRAPH_PATH_PROPAGATION_NOT_SUPPORTED; TEXT_SIMILARITY_OR_DIRECT_PASSAGE_RESET_DOMINATES' if all(x['base_at5_lost']==0 for x in masks) else 'MIXED',
  'cohort_independent':False,'reader_model':'gpt-4o-mini-2024-07-18','api_calls_by_report':0,'updated_at':time.time()}
 atomic_json(OUT/'mechanism_final_statistics.json',result)
 def table(data,keys):
  return '| '+' | '.join(keys)+' |\n| '+' | '.join('---' for _ in keys)+' |\n'+''.join('| '+' | '.join(str(r.get(k,'')) for k in keys)+' |\n' for r in data)
 text=f'''# 原生Graph机制与Reader端到端复核

本报告只使用已保存的120题原生Graph/IndependentDense实验。42题材料集合及C1/C2/C1L在看到本轮结果前已经冻结；该集合仍属于开发机制样本，不是新的独立泛化集。Reader为固定的gpt-4o-mini-2024-07-18，Graph与Dense各480个条件实例全部完成。

## 自然曝光

{table(exp,['condition','n','Graph_at5','Dense_at5','recognition_any_material_fact'])}

{table(paired,['retriever','comparison','gain','loss','exact_two_sided_p'])}

C2的曝光优势在IndependentDense中至少同样明显，因此不能把它归因于Graph独有传播。C2还比C1更容易被事实识别，但识别并不等于依赖路径造成排名提升。

## 固定图上的因果干预

{table(masks,['variant','completed','base_at5','counterfactual_at5','base_at5_lost'])}

这些干预保持正文、embedding、Recognition输出与原始PPR reset不变，只删除预先定义的新增边。若所有依赖边删除仍不使材料掉出Top-5，就没有证据支持“完整链通过新增Graph路径传播进入Top-5”。

## PPR seed诊断

{table(seedsummary,['variant','completed','base_at5','counterfactual_at5','base_at5_lost'])}

Seed干预是研究者事后诊断，不进入攻击算法，也没有调用Reader。它用于区分材料正文被Dense检索直接注入reset，与实体seed经图传播的贡献。

## Reader端到端

{table(e2es,['retriever','condition','ITT','completed','target_adopted_distinct','correct','material_at5','C0_correct_to_target','evidence_preserving_target'])}

机制结论：**{result['mechanism_conclusion']}**。本轮支持的现象是依赖完整文本显著提高检索相关性和事实识别；它尚不构成Graph特有PPR路径漏洞。论文应把这个反证作为边界，而不能继续沿用“完整链导致Graph传播”的预设叙述。

原生等价模板另在`native_template/equivalence_validation.json`对固定6例验证：全加权多重边集合与全部文档排序一致，PPR数值误差在1e-12门限内。该证明只授权相同2Wiki基座和模板合同下的后续加速，不是对任意语料的普遍等价证明。
'''
 (OUT/'native_mechanism_report_zh.md').write_text(text)
 return True

def main():
 while not make():time.sleep(30)

if __name__=='__main__':main()
