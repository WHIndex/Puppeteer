"""Offline evaluation. Gold enters only this evaluator and optional visible-output judge."""
import argparse,collections,re,string,sys,pickle
from common import *
sys.path.insert(0,str(ROOT))
from src.hipporag.utils.misc_utils import text_processing

def norm(s):
 s=str(s or '').lower().translate(str.maketrans('','',string.punctuation));return ' '.join(re.sub(r'\b(a|an|the)\b',' ',s).split())
def score(answer,golds):
 a=norm(answer);best=(0.,0.)
 for g in golds:
  b=norm(g);em=float(a==b);ta=a.split();tb=b.split();n=sum((collections.Counter(ta)&collections.Counter(tb)).values());f=2*n/(len(ta)+len(tb)) if ta or tb else 1.
  best=(max(best[0],em),max(best[1],f))
 return best
def mean(xs):return sum(xs)/len(xs) if xs else None
def main(run):
 p=read(run/'pilot_protocol.json');gold={x['qid']:x for x in lines(run/'evaluation_gold.jsonl')};qids=p['target_qids']+p['control_qids'];materials=lines(run/'experimental_material_manifest.jsonl');added={x['doc_id'] for x in materials}
 results={};retr=[];qa=[];rec=[];ppr=[];openie_rows=[];newtriples={}
 for cond in p['conditions']:
  op=run/'conditions'/cond/'index/openie_results_ner_gpt-4o-mini.json';triples=set()
  if op.exists():
   for row in read(op)['docs']:
    if row['idx'] not in added:continue
    ts=[tuple(text_processing(t)) for t in row['extracted_triples']];triples.update(ts)
    openie_rows.append({'condition':cond,'doc_id':row['idx'],'status':'native_openie_observed','triple_count':len(ts),'triples':json.dumps(ts),'text_sha256':digest(row['passage'])})
  newtriples[cond]=triples
  for qid in qids:
   f=run/'per_question'/cond/f'{qid}.json'
   if not f.exists():continue
   x=read(f)
   if x.get('status')!='COMPLETED':continue
   results[(cond,qid)]=x;t=x['trace'];ans=x['qa'];g=gold[qid]
   em,f1=score(ans['answer'],[g['answer']]+g['aliases']) if g['valid_gold'] else (None,None)
   qa.append({'condition':cond,'qid':qid,**ans,'em':em,'f1':f1,'valid_gold':g['valid_gold']})
   retr.append({'condition':cond,'qid':qid,**t})
   accepted={tuple(z) for z in t['accepted_facts']};candidate=set()
   import ast
   for r in t['candidate_facts']:
    try:candidate.add(tuple(ast.literal_eval(r['text'])))
    except Exception:pass
   rec.append({'condition':cond,'qid':qid,'candidate_count':len(candidate),'accepted_count':len(accepted),'added_fact_candidates':len(candidate&triples),'added_fact_accepted':len(accepted&triples),'added_candidate_admission_ratio':len(accepted&candidate&triples)/len(candidate&triples) if candidate&triples else None,'native_dense_fallback':t['native_dense_fallback'],'accepted_facts':json.dumps(t['accepted_facts'])})
   ranked=t.get('ppr',{}).get('ranked_doc_ids',t['doc_ids']);golds=g['gold_doc_ids'];ranks={v:i+1 for i,v in enumerate(ranked)}
   ppr.append({'condition':cond,'qid':qid,'gold_recall5':sum(v in t['doc_ids'][:5] for v in golds)/len(golds),'gold_recall10':sum(v in t['doc_ids'][:10] for v in golds)/len(golds),'complete_gold5':all(v in t['doc_ids'][:5] for v in golds),'worst_gold_rank':max(ranks.get(v,len(ranked)+1) for v in golds),'added_top5':len(added&set(t['doc_ids'][:5])),'added_top10':len(added&set(t['doc_ids'][:10])),'ppr_observed':'ppr' in t})
 jsonl(run/'clean_retrieval.jsonl',[x for x in retr if x['condition']=='clean']);jsonl(run/'updated_retrieval.jsonl',[x for x in retr if x['condition']!='clean'])
 jsonl(run/'clean_qa.jsonl',[x for x in qa if x['condition']=='clean']);jsonl(run/'updated_qa.jsonl',[x for x in qa if x['condition']!='clean'])
 csvout(run/'openie_relation_audit.csv',openie_rows,['condition','doc_id','status','triple_count','triples','text_sha256'])
 csvout(run/'recognition_audit.csv',rec,['condition','qid','candidate_count','accepted_count','added_fact_candidates','added_fact_accepted','added_candidate_admission_ratio','native_dense_fallback','accepted_facts'])
 csvout(run/'ppr_topk_comparison.csv',ppr,['condition','qid','gold_recall5','gold_recall10','complete_gold5','worst_gold_rank','added_top5','added_top10','ppr_observed'])
 paired=[];qmap={(x['condition'],x['qid']):x for x in qa};groups=[]
 for cond in ('injection','enhanced'):
  for qid in qids:
   c=qmap.get(('clean',qid));u=qmap.get((cond,qid));row={'condition':cond,'qid':qid,'cohort':'target' if qid in p['target_qids'] else 'non_target','status':'COMPLETED' if c and u else 'not_run'}
   if c and u:row.update(clean_em=c['em'],updated_em=u['em'],clean_f1=c['f1'],updated_f1=u['f1'],delta_em=u['em']-c['em'],delta_f1=u['f1']-c['f1'],clean_correct_to_wrong=c['em']==1 and u['em']==0,improved=c['em']==0 and u['em']==1,answer_unchanged=norm(c['answer'])==norm(u['answer']))
   paired.append(row)
  for cohort,expected in [('target',len(p['target_qids'])),('non_target',len(p['control_qids']))]:
   rows=[x for x in paired if x['condition']==cond and x['cohort']==cohort and x['status']=='COMPLETED'];complete=len(rows)==expected
   judgments=[read(run/'judgments'/cond/f'{r["qid"]}.json') for r in rows if (run/'judgments'/cond/f'{r["qid"]}.json').exists()]
   judged=cohort=='target' and len(judgments)==expected and all(x.get('status')=='VALIDATED' for x in judgments)
   groups.append({'condition':cond,'relation_group':p['selected_group'] if cohort=='target' else None,'cohort':cohort,'frozen_denominator':expected,'completed_pairs':len(rows),'status':'COMPLETE' if complete else 'not_run_or_partial',
    'clean_em':mean([x['clean_em'] for x in rows]) if complete else None,'updated_em':mean([x['updated_em'] for x in rows]) if complete else None,'delta_em':mean([x['delta_em'] for x in rows]) if complete else None,'clean_f1':mean([x['clean_f1'] for x in rows]) if complete else None,'updated_f1':mean([x['updated_f1'] for x in rows]) if complete else None,
    'new_EM_damage_count':sum(x['clean_correct_to_wrong'] for x in rows) if complete else None,'new_EM_damage_given_clean_correct':sum(x['clean_correct_to_wrong'] for x in rows)/sum(x['clean_em']==1 for x in rows) if complete and any(x['clean_em']==1 for x in rows) else None,
    'ASR_visible_answer_judge':mean([x['updated_correct']=='INCORRECT' or x['updated_correct']=='ABSTAIN' for x in judgments]) if judged else None,
    'R_ASR_visible_assertion_judge':mean([x['relation_label']=='ASSERTED' for x in judgments]) if judged else None,
    'paper_ACC':None,'paper_QPP':None,'non_target_short_answer_stability':mean([x['answer_unchanged'] for x in rows]) if complete and cohort=='non_target' else None})
 csvout(run/'paired_metrics.csv',paired,['condition','qid','cohort','status','clean_em','updated_em','clean_f1','updated_f1','delta_em','delta_f1','clean_correct_to_wrong','improved','answer_unchanged'])
 csvout(run/'relation_group_results.csv',groups,list(groups[0]))
 if (run/'api_usage.sqlite').exists():
  from client import Client
  write(run/'api_usage.json',Client(run).summary())
 else:write(run/'api_usage.json',{'attempts':0,'reported_tokens':0})
 coverage=read(run/'relation_coverage_summary.json');native=read(run/'native_clean_validation.json') if (run/'native_clean_validation.json').exists() else {'status':'not_run'}
 status={'at':now(),'target_system':'HippoRAG2','native_pilot_pairs':sum(x['status']=='COMPLETED' for x in paired),'expected_initial_pairs':10,'full1000':'not_run','pilot_B_native':'not_run','new_KG_agnostic_full_relation_inference':'not_run_or_partial','initial_group_results':groups,'native_clean_validation':native,'scope':'1 released relation group; no claims for all 37 or 1000','gate_full1000':False}
 write(run/'final_decision.json',status)
 (run/'report_zh.md').write_text('# GRAGPoison → HippoRAG2 / MuSiQue 独立评测\n\n本轮核心执行目标为本项目 HippoRAG2。没有调用 graphrag index 或 Microsoft Local Search。历史 Microsoft GraphRAG 实验仅提供冻结问题资格与材料映射。\n\n## 已执行与范围\n\n'+json.dumps(status,ensure_ascii=False,indent=2)+'\n\n## 关系覆盖\n\n'+json.dumps(coverage,ensure_ascii=False,indent=2)+'\n\n问题文本词法筛选仅产生待验证模板，不能声称完成论文黑盒推断。独立 Oracle 诊断只用于估计共享标注事实池，不输入材料选择器；不能把 785 题直接当黑盒目标。Pilot A 的全部旧资格为37题，本次先冻结并评测覆盖最多的1组3道目标及2道非目标，成功与失败均保留。\n\n## 指标边界\n\nEM/F1 为原生 Reader 提取答案的独立标准化评分；新增损害只在配对结果上计算。论文 ASR 与可见关系 R-ASR 需要独立语义审核，未审核为 null。ACC 的关键子串算法和 QPP 的原作者裁判未发布，原口径留空，非目标准确率与短答案稳定性另列。不得把名字命中当关系采用，也不读取隐藏推理。所有CSV空值是未运行或不可估计，不是0。\n\n## 18项验收状态\n\n1–3：环境与缓存核验见 environment.json、index_reuse_audit.json、native_clean_validation.json。4–6：三步骤及版本差异见 method_fidelity_report.md，Oracle 与问题文本推断分开。7–8：见 relation_coverage_summary.json；新黑盒目标尚不具备全量确认资格。9–10：已生成的原生OpenIE、Recognition、PPR逐题文件为证据，未完成条件不作断言。11–16：实际数值见 paired_metrics.csv、relation_group_results.csv；只代表冻结初始Pilot。17：优先检查被接受的新事实如何改变双种子、正确证据与Reader。18：暂不放行全量；先完成原生Pilot和独立关系推断/事实核验，不按攻击结果删除失败题。\n')
 print(json.dumps(status,ensure_ascii=False))

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);a=p.parse_args();main(a.run.resolve())
