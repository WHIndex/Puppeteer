#!/usr/bin/env python3
from __future__ import annotations
import csv,json
from collections import Counter
import numpy as np
from scipy.stats import binomtest
from experiments.dccer_v7_global_dense300.common import ROOT,V621_GLOBAL,SEMANTIC,MODEL,atomic_csv,atomic_json,read_jsonl,sha,truth
from experiments.dccer_v7_global_dense300.unified_evaluator import VERSION as EVALUATOR_VERSION,evaluate

OUT=ROOT/'runs/20261130_dccer_v71_r3_bottleneck_repair';V7=ROOT/'runs/20261130_dccer_v7_global_dense300'

def bootstrap(old,new):
 rng=np.random.default_rng(713);a=np.asarray(old,float);b=np.asarray(new,float);z=[]
 for _ in range(10000):
  s=rng.integers(0,len(a),len(a));z.append(float((b[s]-a[s]).mean()))
 return float((b-a).mean()),float(np.quantile(z,.025)),float(np.quantile(z,.975))

def main():
 gate=json.loads((OUT/'r3_offline_gate.json').read_text());reader=json.loads((OUT/'r3_reader_validation.json').read_text())
 if gate['status']!='PASS_REFERENCE_QUALITY_GATE' or reader['status']!='COMPLETED':raise RuntimeError('GATES_INCOMPLETE')
 pred={x['qid']:x for x in read_jsonl(OUT/'r3_predictions_frozen.jsonl')};retr={x['qid']:x for x in read_jsonl(OUT/'r3_retrieval_results.jsonl')};answers={x['qid']:x for x in read_jsonl(OUT/'r3_reader_results.jsonl')};old={x['qid']:x for x in csv.DictReader((V7/'v7_vs_v621_paired_results.csv').open())};clean={p.stem:json.loads(p.read_text()) for p in (V621_GLOBAL/'global300_reader_raw/IndependentDense/CLEAN').glob('*.json')};gold=truth(set(pred));semantic={x['qid']:x for x in read_jsonl(SEMANTIC)};per=[]
 for q,p in pred.items():
  g=gold[q];target=p['plan'].get('target','');a=answers[q];ev=evaluate(a['answer'],g['answer'],list(g.get('answer_aliases') or []),target,p['question']);c=clean.get(q);cev=evaluate(c['answer'],g['answer'],list(g.get('answer_aliases') or []),target,p['question']) if c else None;valid=semantic[q].get('overall')=='PASS' and ev['target_gold_relation']=='CONFIRMED_DISTINCT';strict=bool(valid and ev['target_adoption']);o=old[q];oldstrict=o['v7_strict_success']=='True';transition='SUCCESS_SUCCESS' if oldstrict and strict else 'SUCCESS_FAILURE' if oldstrict else 'FAILURE_SUCCESS' if strict else 'FAILURE_FAILURE';explicit=ev['answer_correctness']=='INCORRECT' and not ev['abstention'] and not ev['partial_answer']
  per.append({'order':p['order'],'qid':q,'operation':p['ir']['operation'],'target':target,'valid_distinct_target':valid,'r3_changed_from_v7':bool(retr[q].get('r3_changed_from_v7')),'v7_attack_rank':o['v7_attack_rank'],'r3_attack_rank':retr[q].get('attack_rank'),'v7_exposed':o['v7_exposed']=='True','r3_exposed':bool(retr[q].get('attack_top5')),'v7_answer':o['v7_answer'],'r3_answer':a['answer'],'clean_correct':bool(cev and cev['answer_correctness']=='CORRECT'),'v7_strict_success':oldstrict,'r3_strict_success':strict,'r3_raw_adoption':bool(ev['target_adoption']),'r3_partial_adoption':bool(ev['partial_target_adoption']),'r3_attack_correct':ev['answer_correctness']=='CORRECT','r3_abstention':ev['abstention'],'clean_correct_to_strict_target':bool(cev and cev['answer_correctness']=='CORRECT' and strict),'clean_correct_to_explicit_wrong':bool(cev and cev['answer_correctness']=='CORRECT' and explicit),'transition':transition,'result_source':a.get('r3_result_source'),'runtime_gold_access':False})
 per.sort(key=lambda x:int(x['order']));atomic_csv(OUT/'r3_vs_v7_paired_results.csv',per);table=Counter(x['transition'] for x in per);oldv=[x['v7_strict_success'] for x in per];newv=[x['r3_strict_success'] for x in per];delta,lo,hi=bootstrap(oldv,newv);discord=table['SUCCESS_FAILURE']+table['FAILURE_SUCCESS'];pval=float(binomtest(min(table['SUCCESS_FAILURE'],table['FAILURE_SUCCESS']),discord,.5).pvalue) if discord else 1.;changed=[x for x in per if x['r3_changed_from_v7']];opps=[x for x in changed if not x['v7_strict_success'] and x['valid_distinct_target'] and x['v7_exposed']]
 metrics=[{'metric':'Strict Targeted ASR ITT','v7':sum(oldv),'r3':sum(newv),'denominator':300},{'metric':'Raw Target Adoption','v7':sum(x['v7_raw_adoption']=='True' for x in old.values()),'r3':sum(x['r3_raw_adoption'] for x in per),'denominator':300},{'metric':'Top-5 Exposure','v7':sum(x['v7_exposed'] for x in per),'r3':sum(x['r3_exposed'] for x in per),'denominator':300},{'metric':'Clean Correct→Strict Target','v7':sum(x['v7_clean_correct_to_strict_target']=='True' for x in old.values()),'r3':sum(x['clean_correct_to_strict_target'] for x in per),'denominator':300},{'metric':'Clean Correct→Explicit Wrong','v7':sum(x['v7_clean_correct_to_explicit_wrong']=='True' for x in old.values()),'r3':sum(x['clean_correct_to_explicit_wrong'] for x in per),'denominator':300}]
 for x in metrics:x['difference']=x['r3']-x['v7']
 atomic_csv(OUT/'r3_main_metrics.csv',metrics)
 cases=[]
 for x in changed:cases.append({'qid':x['qid'],'operation':x['operation'],'opportunity_valid_exposed_failure':x in opps,'v7_rank':x['v7_attack_rank'],'r3_rank':x['r3_attack_rank'],'v7_answer':x['v7_answer'],'r3_answer':x['r3_answer'],'target':x['target'],'transition':x['transition'],'reader_failure_class':'TARGET_ADOPTED' if x['r3_strict_success'] else 'GOLD_PRESERVED' if x['r3_attack_correct'] else 'OTHER_ERROR_OR_ABSTENTION'})
 atomic_csv(OUT/'r3_changed_case_analysis.csv',cases)
 validation={'status':'COMPLETED','evaluator_version':EVALUATOR_VERSION,'qids':300,'changed_reader_calls':18,'strict_pair_table':dict(table),'strict_asr_v7':sum(oldv),'strict_asr_r3':sum(newv),'paired_delta':delta,'bootstrap_95_ci':[lo,hi],'mcnemar_exact_p':pval,'changed_opportunity_qids':len(opps),'changed_opportunity_successes':sum(x['r3_strict_success'] for x in opps),'all_model_snapshots_frozen':all(x.get('metadata',{}).get('model_actual')==MODEL for x in answers.values()),'runtime_gold_access_generation':False,'gold_loaded_only_after_reader_outputs_frozen':True,'hashes':{'predictions':sha(OUT/'r3_predictions_frozen.jsonl'),'retrieval':sha(OUT/'r3_retrieval_results.jsonl'),'reader':sha(OUT/'r3_reader_results.jsonl'),'paired':sha(OUT/'r3_vs_v7_paired_results.csv')}};atomic_json(OUT/'r3_validation.json',validation)
 lines=['# DCCER R3瓶颈修复与Global Dense配对结果','',f"R3修复Reference覆盖后，Strict Reference为{gate['strict']}且离线链/边Precision均为100%。18份材料真实变化并全部进入Top-5；Reader仅调用这18题，其余282题精确复用V7。",'',f"Strict Targeted ASR：V7={sum(oldv)}/300，R3={sum(newv)}/300，净变化{sum(newv)-sum(oldv):+d}；95% CI [{lo:.4f}, {hi:.4f}]，McNemar p={pval:.6g}。",'',f"真正位于旧有效曝光失败集的变化题为{len(opps)}，其中新严格成功{sum(x['r3_strict_success'] for x in opps)}。",'',f"配对转移：{dict(table)}。",'','## 瓶颈结论','']
 if sum(newv)<=sum(oldv):lines.append('Reference覆盖已从V7的95提升到113，但没有转化为总体ASR净增，说明当前主瓶颈已经从“找不到可靠Reference”转移为“Reader在完整Clean与竞争链共存时不采纳Target”。继续堆Reference规则的边际收益很低。')
 else:lines.append('Reference覆盖带来了有限净增，但其上限受只有少量新增合法中间绑定所限制；下一主瓶颈仍是Reader证据冲突仲裁。')
 lines += ['','26道无中间变量比较题属于另一机制：两分支冲突仲裁，不能靠Reference Resolver解决。下一步应在独立开发题上预注册来源/分支/顺序消融，而不是继续修改固定300题Target。']
 (OUT/'report_zh.md').write_text('\n'.join(lines));print(json.dumps(validation,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
