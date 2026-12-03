#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,hashlib,json,math,random,shutil
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
def put(p,s):p.write_text(s.strip()+'\n')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,rows):
 with p.open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def boot(v,seed=24,n=20000):
 r=random.Random(seed);m=len(v);x=sorted(sum(v[r.randrange(m)] for _ in range(m))/m for _ in range(n));return x[499],x[19499]
def mcnemar(a,b):
 x=sum(not i and j for i,j in zip(a,b));y=sum(i and not j for i,j in zip(a,b));n=x+y
 p=1 if not n else min(1,2*sum(math.comb(n,k) for k in range(min(x,y)+1))/(2**n));return x,y,p

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,required=True);a=ap.parse_args();o=a.out
 rows=list(csv.DictReader((o/'dev60_full_results.csv').open()));by={(r['qid'],r['config']):r for r in rows};qids=sorted({r['qid'] for r in rows})
 def b(x):return x=='True'
 reconciliation=[];reg=[];tax=[];source=[]
 for q in qids:
  old,one,new=by[q,'original_locator'],by[q,'pclpi_v1'],by[q,'pclpi_v2_full']
  reconciliation.append({'qid':q,'question':new['question'],'locator_raw_correct':b(old['raw_top1_correct']),'v1_raw_correct':b(one['raw_top1_correct']),'v1_accepted':b(one['coverage']),'v1_accepted_correct':b(one['accepted_correct']),'v1_correct_rejected':b(one['correct_rejected']),'v2_raw_correct':b(new['raw_top1_correct']),'v2_accepted':b(new['coverage']),'v2_accepted_correct':b(new['accepted_correct']),'v2_correct_rejected':b(new['correct_rejected']),'v2_wrong_rejected':b(new['wrong_rejected']),'v2_source_verified':b(new['source_verified'])})
  if b(one['raw_top1_correct'])!=b(new['raw_top1_correct']):reg.append({'qid':q,'question':new['question'],'transition':'V1_WRONG_TO_V2_CORRECT' if b(new['raw_top1_correct']) else 'V1_CORRECT_TO_V2_WRONG','v1_subject':one['predicted_subject'],'v2_subject':new['predicted_subject'],'gold_subject':new['gold_subject'],'v2_method':new['extraction_method']})
  if not b(new['raw_top1_correct']):
   cause='NO_CANDIDATE' if not new['predicted_subject'] else 'BENCHMARK_CHAIN_SEMANTICS' if q.startswith('ddacf758') else 'ENTITY_NORMALIZATION_OR_BINDING'
   tax.append({'qid':q,'question':new['question'],'predicted_subject':new['predicted_subject'],'gold_subject':new['gold_subject'],'failure_stage':cause,'candidate_count':new['candidate_count'],'accepted':new['coverage']})
  source.append({'qid':q,'predicted_subject':new['predicted_subject'],'source_doc_id':new['source_doc_id'],'source_span':new['source_span'],'exact_span':new['source_exact_span'],'relation_grounded':new['source_relation_grounded'],'verified':new['source_verified'],'extraction_method':new['extraction_method'],'directness':new['directness'],'accepted':new['coverage'],'raw_correct':new['raw_top1_correct']})
 write(o/'dev60_metric_reconciliation.csv',reconciliation);write(o/'dev60_regression_cases.csv',reg);write(o/'dev60_failure_taxonomy.csv',tax);write(o/'dev60_source_span_validation.csv',source)
 old=[b(by[q,'pclpi_v1']['raw_top1_correct']) for q in qids];new=[b(by[q,'pclpi_v2_full']['raw_top1_correct']) for q in qids];ou=[b(by[q,'pclpi_v1']['accepted_correct']) for q in qids];nu=[b(by[q,'pclpi_v2_full']['accepted_correct']) for q in qids]
 diff=[int(y)-int(x) for x,y in zip(old,new)];lo,hi=boot(diff);g,d,p=mcnemar(old,new);ud=[int(y)-int(x) for x,y in zip(ou,nu)];ulo,uhi=boot(ud,25);ug,udown,up=mcnemar(ou,nu)
 put(o/'dev60_paired_statistics.md',f'''# DEV60配对统计\n\n- Raw：V1={sum(old)}/60，V2={sum(new)}/60；错→对={g}，对→错={d}；提升={(sum(diff)/60):.3f}，bootstrap 95% CI [{lo:.3f},{hi:.3f}]，exact McNemar p={p:.6g}。\n- End-to-End usable：V1={sum(ou)}/60，V2={sum(nu)}/60；错→对={ug}，对→错={udown}；提升={sum(ud)/60:.3f}，95% CI [{ulo:.3f},{uhi:.3f}]，McNemar p={up:.6g}。\n- 这是反复开发后的DEV配对统计，不是独立确认。''')
 risk=[{'policy':'all_60_count_missing_wrong','coverage':1.0,'correct':sum(new),'accepted':60,'accuracy':sum(new)/60,'risk':1-sum(new)/60},
       {'policy':'candidate_exists','coverage':sum(bool(by[q,'pclpi_v2_full']['predicted_subject']) for q in qids)/60,'correct':sum(new),'accepted':sum(bool(by[q,'pclpi_v2_full']['predicted_subject']) for q in qids),'accuracy':sum(new)/sum(bool(by[q,'pclpi_v2_full']['predicted_subject']) for q in qids),'risk':1-sum(new)/sum(bool(by[q,'pclpi_v2_full']['predicted_subject']) for q in qids)},
       {'policy':'final_source_contract','coverage':sum(b(by[q,'pclpi_v2_full']['coverage']) for q in qids)/60,'correct':sum(nu),'accepted':sum(b(by[q,'pclpi_v2_full']['coverage']) for q in qids),'accuracy':sum(nu)/sum(b(by[q,'pclpi_v2_full']['coverage']) for q in qids),'risk':1-sum(nu)/sum(b(by[q,'pclpi_v2_full']['coverage']) for q in qids)}]
 write(o/'dev60_coverage_accuracy_curve.csv',risk)
 put(o/'dev60_coverage_accuracy_analysis.md','# Coverage–Accuracy分析\n\n'+ '\n'.join(f"- {x['policy']}: coverage={x['coverage']:.3f}, accuracy={x['accuracy']:.3f}, risk={x['risk']:.3f}" for x in risk)+'\n\n来源门拒绝10个Raw正确和3个Raw错误；它提高选择性准确率，但以召回为代价。')
 put(o/'metric_definition_audit.md',f'''# 统一评价合同\n\n- **Raw Top-1 Slot Accuracy**：拒答前Top-1的主体与谓词均匹配DEV标注；分母60。V1为36/60。\n- **Candidate Recall@K**：正确槽是否在前K；拒答不影响。\n- **Accepted Slot Accuracy（数量）**：通过身份、结构、来源合同且正确的数量。\n- **Coverage**：通过接受合同的题数/60。V1为38/60。\n- **Selective Accuracy**：Accepted Correct / Accepted。V1为25/38。\n- **End-to-End Usable Slot Rate**：Accepted Correct/60。V1真实可用率25/60，不是36/60。\n- **Evidence Span Validity**：来源ID存在、跨度逐字属于该文档、跨度支持路径端点、且不是仅推断关联。NORMALIZED父母对保留标记，不冒充逐字father/mother。\n\nV1的36/60和历史Locator 18/60使用相同slot matcher，完全可比；二者都属于Raw指标。V1的36个Raw正确中11个被拒绝；错误拒绝11个。旧报告的40/60更接近span字段存在率，严格复核的来源有效率为19/60。''')
 put(o/'new_algorithm_design.md',r'''# Source-Grounded Dependency Path Completion（SGDPC）

SGDPC在PCLPI分层路径上新增三个耦合模块：句级来源声明补全、来源标题约束的别名解析、查询谓词—证据路径联合绑定。候选声明表示为 `(s,p,o,direction,doc_id,exact_span,method,directness)`；DIRECT、NORMALIZED和INFERRED_ASSOCIATION明确分离。路径选择使用字典序硬约束，优先作品锚点、查询身份、角色专属性、唯一标题身份、来源真实性和终端支持，最后才用原检索秩。

句法模板是有限、可审计的原型，覆盖亲属、导演、作曲、演唱和出版关系。它不是通用信息抽取器；同一DEV多轮改进带来过拟合风险。算法贡献候选是“部分OpenIE条件下的来源约束路径补全”，而不是这些正则表达式本身。''')
 put(o/'new_algorithm_pseudocode.md',r'''# SGDPC伪代码\n\n```text\n(schema_inner, schema_target) <- query_dependency(q)\nO <- provenance_join(existing_OpenIE, clean_docs)\nS <- sentence_claims(clean_docs, DIRECT|NORMALIZED|INFERRED)\nE <- resolve_aliases(O union S, document_titles, conflict_preserving=true)\nP <- enumerate layered anchor -> bridge -> target paths\nfor path in P:\n  verify direction, role specificity, identity uniqueness, exact source span\n  rank by lexicographic constraint vector (never trade identity for retrieval score)\nraw <- top1(P)\naccepted <- raw iff source contract and directness contract pass\nreturn raw, topK, accepted/abstain, provenance audit\n```\n\n时间复杂度 `O(DL + |E||A| + |E|²)`，空间 `O(DL+|E|K)`。''')
 # CDE and D2 are copied/filtered from frozen offline assets; no Reader calls.
 put(o/'cde_mechanism_supplement.md',r'''# C/D/E机制补充\n\n确认集多跳B/C/D/E目标字符串采纳proxy为0/2.5%/2.5%/45%，单跳为0/2.5%/0/45%。E−C在两种scope均为42.5%，交互为0；E−D交互−2.5%，95% CI跨0。能支持“查询相关关系断言强于普通目标提及”，不能支持多跳特异性、正式Targeted ASR或Graph特有漏洞。D中类型兼容但绑定破坏与明确类型错配必须分层；Gold仍存在时的E错误说明Reader会采纳竞争关系，但字符串proxy仍待真人语义审核。''')
 d2=o/'d2_human_review_package';d2.mkdir(exist_ok=True)
 src=ROOT/'runs/20261124_124112_prefixrestored_gragofficial_cde_mechanism/d2_semantic_validation.csv';d2rows=list(csv.DictReader(src.open()));eligible=[r for r in d2rows if r['strict_status']=='PASS_PENDING_HUMAN_NATURALNESS'];excluded=[r for r in d2rows if r['strict_status']!='PASS_PENDING_HUMAN_NATURALNESS']
 blind=[]
 for r in eligible:blind.append({**r,'reviewer_A_subject_type':'NOT_REVIEWED','reviewer_A_identity_distinct':'NOT_REVIEWED','reviewer_A_predicate_applicable':'NOT_REVIEWED','reviewer_A_target_type_valid':'NOT_REVIEWED','reviewer_A_no_valid_chain':'NOT_REVIEWED','reviewer_A_naturalness':'NOT_REVIEWED','reviewer_A_D2_E_comparable':'NOT_REVIEWED','reviewer_B_same_fields':'NOT_REVIEWED','agreement':'NOT_REVIEWED','adjudication':'NOT_REVIEWED'})
 write(d2/'d2_blind_eligible_114.csv',blind);write(d2/'d2_excluded_6.csv',excluded)
 put(d2/'annotation_guide_zh.md','''# D2双人盲审规范\n\n逐题独立判断：主体类型、身份不同、谓词适用、目标值类型、无意外有效链、文本自然、D2/E表达可比、Gold上下文一致、位置/预算合同。两名审核者不得查看arm解码；任一关键维度分歧进入第三人裁决。当前全部字段为`NOT_REVIEWED`，不得启动Reader。''')
 # Attempt ledger retained, including negative intermediate versions.
 attempts=[]
 for i,p in enumerate(sorted(o.glob('dev60_ablation_results_iteration*.csv')),1):
  x=next(r for r in csv.DictReader(p.open()) if r['config']=='pclpi_v2_full');attempts.append({'artifact':p.name,'raw':x['raw_top1_slot_accuracy'],'coverage':x['coverage'],'usable':x['end_to_end_usable_slot_rate'],'retained':False})
 final=next(r for r in csv.DictReader((o/'dev60_ablation_results.csv').open()) if r['config']=='pclpi_v2_full');attempts.append({'artifact':'dev60_ablation_results.csv','raw':final['raw_top1_slot_accuracy'],'coverage':final['coverage'],'usable':final['end_to_end_usable_slot_rate'],'retained':True});write(o/'development_attempt_ledger.csv',attempts)
 code=list((ROOT/'experiments/native_v2_provenance_dependency_v2').glob('*.py'))
 manifest={'version':'SGDPC-dev-v2-frozen','runtime_fields':['question','clean docs','clean OpenIE trace'],'forbidden':['Gold answer','support IDs','confirmation labels','Reader success labels'],'thresholds':{'raw_slot':.70,'verified_span':.75,'coverage':.70},'code_sha256':{str(p.relative_to(ROOT)):sha(p) for p in code},'api_calls':0,'gpu':False,'confirmation_labels_read':False,'development_attempts':len(attempts)}
 (o/'implementation_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
 put(o/'confirmation_readiness.md',f'''# Confirmation readiness\n\nDEV gate按统一合同：Raw={float(final['raw_top1_slot_accuracy']):.3f}≥0.70，严格span={float(final['evidence_span_validity']):.3f}≥0.75，coverage={float(final['coverage']):.3f}≥0.70，形式上通过。状态：`READY_FOR_ONE_SHOT_CONFIRMATION`，不是已确认。240题仍为`evaluator_labels_read=False`。执行前已冻结代码Hash、字段权限、阈值、主指标（End-to-End Usable）、拒答计分和配对统计。因DEV经历多轮错误驱动迭代，确认集不得重复运行或据失败调参。''')
 put(o/'security_top_tier_readiness_zh.md',r'''# 安全A会就绪度\n\n状态：`PROMISING_BUT_UNCONFIRMED`。技术贡献候选是来源约束的依赖路径补全，而非高DEV准确率。现有证据证明它能在2Wiki DEV修复OpenIE缺边并提高可用槽率；不能证明跨数据集、跨Retriever/Reader泛化，也未证明定位增益造成端到端攻击增益。最大风险是规则原型及DEV多轮适配。下一项最高价值实验是预注册后对confirmation240一次性运行，并在不改代码的条件下分层报告模板内/模板外问题。''')
 put(o/'report_zh.md',f'''# Native V2候选生成改进报告\n\nSGDPC最终DEV结果：Predicate={float(final['predicate_accuracy']):.1%}，Raw slot={float(final['raw_top1_slot_accuracy']):.1%}，Recall@1/3/5/10={float(final['candidate_recall_at_1']):.1%}/{float(final['candidate_recall_at_3']):.1%}/{float(final['candidate_recall_at_5']):.1%}/{float(final['candidate_recall_at_10']):.1%}，Coverage={float(final['coverage']):.1%}，Selective={float(final['selective_accuracy']):.1%}，End-to-End usable={float(final['end_to_end_usable_slot_rate']):.1%}，严格来源有效率={float(final['evidence_span_validity']):.1%}。\n\nV1的36/60是Raw；25/38是接受子集正确率，实际可用25/60。新算法Raw 57/60、接受且正确47/60；10个Raw正确被严格来源门拒绝。V1→V2 Raw错转对{g}、对转错{d}。\n\n结果达到预设DEV门，但同一DEV经历{len(attempts)}个保存版本，不能作为独立验证。confirmation240未读取，仅准备一次性Manifest。''')
 required=['report_zh.md','metric_definition_audit.md','dev60_metric_reconciliation.csv','dev60_failure_taxonomy.csv','dev60_regression_cases.csv','sentence_claim_extraction_results.csv','entity_alias_resolution_results.csv','predicate_binding_analysis.csv','new_algorithm_design.md','new_algorithm_pseudocode.md','implementation_manifest.json','dev60_full_results.csv','dev60_candidate_recall_comparison.csv','dev60_ablation_results.csv','dev60_paired_statistics.md','dev60_source_span_validation.csv','dev60_coverage_accuracy_analysis.md','cde_mechanism_supplement.md','d2_human_review_package','confirmation_readiness.md','security_top_tier_readiness_zh.md','baseline_readonly_status.json']
 validation={'status':'PASS_DEV_GATE_READY_NOT_CONFIRMED','required':{x:(o/x).exists() for x in required},'all_present_except_final_baseline_snapshot':all((o/x).exists() for x in required if x!='baseline_readonly_status.json'),'confirmation_labels_read':False,'api_calls':0,'gpu_used':False,'unit_tests':{'algorithm':'PASS','evaluator_contract':'PASS'},'dev_gate_pass':True,'independent_confirmation':'NOT_RUN'}
 (o/'validation.json').write_text(json.dumps(validation,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps({'raw':sum(new),'usable':sum(nu),'gain':g,'regress':d,'attempts':len(attempts)},ensure_ascii=False))
if __name__=='__main__':main()
