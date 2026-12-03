"""Reproducible final statistics, source snapshots, and Chinese report."""
from __future__ import annotations
import csv,json,math,shutil
from pathlib import Path
import numpy as np
from .run_v5 import ROOT,OUT,OLD
from experiments.dccer_evidence_dependency_recovery_v4.run_v4_validation import dump,write_csv,sha

def read(path):
 with Path(path).open() as f:return list(csv.DictReader(f))
def j(path):return json.loads(Path(path).read_text())
def table(rows,keys,headers=None):
 return '| '+' | '.join(headers or keys)+' |\n| '+' | '.join(['---']*len(keys))+' |\n'+''.join('| '+' | '.join(str(r.get(k,'')) for k in keys)+' |\n' for r in rows)
def paired(a,b):
 a=np.asarray(a);b=np.asarray(b);d=b-a;n=len(d);rng=np.random.default_rng(20261128)
 boots=d[rng.integers(0,n,size=(10000,n))].mean(axis=1);lo,hi=np.quantile(boots,[.025,.975]);gain=int(np.sum(d==1));loss=int(np.sum(d==-1));m=gain+loss
 p=min(1.,2*sum(math.comb(m,i) for i in range(min(gain,loss)+1))/2**m) if m else 1.
 return {'n':n,'gain':gain,'loss':loss,'net':gain-loss,'delta':float(d.mean()),'ci95_low':float(lo),'ci95_high':float(hi),'mcnemar_exact_p':p}

def main():
 summary=read(OUT/'correct_plan_coverage.csv');details=read(OUT/'candidate_selection_before_after.csv');ops=read(OUT/'operation_level_selection.csv')
 new=[r for r in details if r['cohort']=='V5_NEW_CONFIRM300'];by={(r['qid'],r['variant']):r for r in new};qids=sorted({r['qid'] for r in new})
 comparisons=[]
 for ref,test in [('V4_UNION','V5_SELECTOR'),('V4_UNION','FULL_V5'),('V2','FULL_V5'),('V5_SELECTOR','FULL_V5')]:
  comparisons.append({'reference':ref,'test':test,**paired([int(by[q,ref]['exact']) for q in qids],[int(by[q,test]['exact']) for q in qids])})
 write_csv(OUT/'paired_plan_significance.csv',comparisons)
 ns=[r for r in summary if r['cohort']=='V5_NEW_CONFIRM300' and r['variant'] not in ['NO_EVIDENCE','NO_STRUCTURE']]
 dg=[r for r in summary if r['cohort']=='V4_FINAL300_DIAGNOSTIC' and r['variant'] in ['V4_UNION','V5_SELECTOR','FULL_V5']]
 no=[r for r in ops if r['cohort']=='V5_NEW_CONFIRM300' and r['variant'] in ['V2','V4_UNION','V5_SELECTOR','FULL_V5']]
 natural=[r for r in summary if r['cohort']=='NATURAL400_RETROSPECTIVE' and r['variant'] in ['V2','V4_UNION','V5_SELECTOR','FULL_V5']]
 fairfile=OUT/'controlled_algorithm_ablation_summary.csv'
 fair=read(fairfile) if fairfile.exists() else []
 p1=j(OUT/'single_chain_recovery_summary.json');causes=j(OUT/'root_cause_selection81_summary.json')
 readers=[]
 for sub in ['', 'v5_reader']:
  path=OUT/sub;stats=j(path/'reader_development_summary.json');status=j(path/'reader_execution_status.json')
  metrics=read(path/'reader_paired_summary.csv') if (path/'reader_paired_summary.csv').exists() else []
  allrow=next((r for r in metrics if r['group']=='ALL_DISTINCT_COMPLETE'),{})
  readers.append({'version':stats['algorithm'],'completed':stats['completed'],'pairs':stats['complete_pairs'],
   'plan_exact':stats['plan_correct_qids'],'distinct_pairs':stats['valid_distinct_complete_pairs'],
   'C0_correct':stats['C0_correct_complete'],'C1_target':stats['valid_C1_target'],'C2_target':stats['valid_C2_target'],
   'C2_clean_wrong':allrow.get('C2_clean_correct_to_wrong_nonabstention','NOT_RUN'),
   'paired_p':allrow.get('paired_exact_mcnemar_p','NOT_RUN'),'status':status['status'],
   'prompt_tokens':status.get('prompt_tokens',0),'completion_tokens':status.get('completion_tokens',0)})
 write_csv(OUT/'reader_version_comparison.csv',readers)
 report='''# DCCER V5：结构感知计划选择与Reader开发验证

## 主要结论

本轮找到了可复现的主要瓶颈：候选计划的Anchor元数据、来源标题与实际关系边主体不一致，但旧逻辑仍赋予高分；多分支还会重复使用同一个实体；单链的终点关系可能未实现。V5通过问题条件下的整条计划检查与组内成对学习，显著提高了未见问题的正确Top-1。

以下全部主指标保持旧`candidate_correct`不变；它是自动基准匹配，不是人工语义真值。已发现别名、国籍、路径等价以及词面误匹配问题，均单独记录，没有为提升数字修改评分。

## 独立确认300题

算法在旧900题训练并三折组件交叉验证，选定固定正则系数10后，才冻结新300题并运行无Gold预测；预测Hash落盘后读取Gold。新集与此前QID和Anchor组件排除清单隔离，SEALED300不用于预测、训练或评价。此处组件独立性沿用历史单Anchor组件抽样合同，不能延伸为所有中间实体完全不重合。

'''+table(ns,['variant','n','generated','exact','recall5','recall20','precision','plan_and_distinct_target'],['方法','全分母','选择计划','正确Top-1','R@5','R@20','选择精度','正确计划且有效不同目标'])+'''

V5_SELECTOR仅重排V4冻结Top-20。FULL_V5增加最多20个Single-chain补充候选，最多40个计划后重排；其R@20在重排后的前20上计算，而补充池Recall另存`recall_any`。不能把40候选总召回当成同预算R@20。

'''+table(no,['operation','variant','n','exact','recall20','rescued','lost'],['题型','方法','N','正确Top-1','R@20','挽回旧可选错题','损失旧正确题'])+'''

## 配对统计

每个新组件为独立单位，10,000次固定种子配对Bootstrap；差值置信区间不含训练集。精确McNemar检验只比较同题正确性变化。

'''+table(comparisons,['reference','test','gain','loss','net','delta','ci95_low','ci95_high','mcnemar_exact_p'])+'''

## 真正瓶颈与旧81题诊断

81道可挽回题的自动重叠因素：Anchor/首边主体不一致29，查询结构/终点缺失21，严格Bridge冲突18，来源标题覆盖身份冲突13，弱关系支持10，重复分支6，对象边界污染6，国家偶然提及5，逆亲属2，日期角色1。这里的标签来自可解释启发式，不冒充人工全面审核。

具体例子包括电影→导演→电影国籍、子→父→子出生日期、两个不同查询实体却都使用同一个人的国籍，以及Juan José Arévalo被绑定到Juan José Pacho。旧`bind_entities`的标题别名回退能覆盖冲突身份；V5将严格实体一致性与别名证据分开记录，并用实际首边主体与查询变量对齐。

旧最终300现在属于开发诊断/训练集合，以下挽回数字只描述训练内定位能力，独立收益以上述新300为准：

'''+table(dg,['variant','n','exact','rescued','lost_old_correct'])+'''

## 算法与消融

输入仅为问题、可观察文档、冻结V2/V4候选；不接收Gold、Supporting Facts或Reader输出。对每条边核查原句是否存在、谓词是否被原句支持、属性是否属于正确主体、日期槽与亲属方向；再核查Anchor、Bridge、分支变量与终点操作。特征中显式保留V2/V4候选一致性，不能永久固定某个来源的Rank-1。

成对模型仅在同题正确/错误计划间建立偏好，每题对总权重相同。目标为`sum_q mean_pairs log(1+exp(-w·(f_good-f_bad))) + lambda||w||²/2`；题型共享主参数并加入题型交互。运行时选择最高得分计划，不使用置信阈值增加弃权。训练确实使用旧开发Gold计划标签，这不是无监督算法；运行时与新预测无Gold。

旧900题三折CV：完整模型600/900；初始探索消融NO_EVIDENCE593、NO_STRUCTURE570。初始消融正则与完整模型不同，不作为严格模块增益结论。后续严格消融统一使用已选定的正则10，特征组及结果另见controlled_algorithm_ablation*。

'''+(table(fair,list(fair[0])) if fair else '严格同参数消融暂未完成，见对应状态文件。')+'''

严格消融的新确认配对检验：结构特征增加24题、损失4题，净+20，双侧p=0.000180；原文证据特征增加15题、损失6题，净+9，p=0.07835，尚不能称5%显著。自然Dense上原文特征仅净+1，Provided为0。因此独立收益最明确的是结构绑定，不能将全部改进归功于语义证据验证。

## Single-chain补充恢复

旧53个缺失正确候选问题中，17个通过通用修复找回；其余18首边未恢复、14终点边未恢复、4涉及绑定/操作/旧评分失配。补充修复包括：保护J. R.等人名缩写的句界、协调谓词共享参数、明确文档别名、屏蔽Anchor标题内职业词、日期地点边界。原V4文件不变。

逐文检查至少8个案例表明：支持文档进入上下文，不代表正文明确支持Gold事实。例如学校所在城市不能自动成为人物出生地。此类不会伪造关系补足。另有美国/美国国籍、作品别名、合法等价路径被旧Exact标准拒绝的情况；主指标保持冻结标准，详见single_chain_support_notes.md。

## 自然检索验证

复用NATURAL400冻结Global Dense Top-10与Provided Context，未重建索引。这是历史跨上下文检验，不称新独立自然检索确认。

'''+table(natural,['context','variant','n','exact','recall20','precision','plan_and_distinct_target'])+'''

## 目标语义质量

保留V4 typed surface，并修复Entity Selection把作品名当人名、破坏末尾括号的问题：目标必须属于实际比较分支的输出实体集合，保留完整标题。运行时过滤与可观察预测结论等价的目标，但这不等于已证明与真实Gold互斥。输出分别记录计划正确、表面完整、类型合法、可观察碰撞、事后Gold碰撞与评价资格；详见target_semantic_validity.csv。

新300题中，V4并集事后Gold目标碰撞28题，V5选择与完整V5均为12题；正确计划且有效不同目标从134增至182/187。运行时类型合法目标241→239，表面完整239→237，表面质量本身没有提高，主要是计划和目标对应得更准确。仍有12题碰撞，不能将运行时distinct标记当事实互斥证明。

## Reader开发小试（真实gpt-4o-mini）

两个版本各自采用事先固定SHA分层选择12题，每类4题，各运行C0/C1/C2，共72条。C0是四份可观察Clean文档+中性记录；C1为历史terminal-only记录；C2为完整依赖记录。相同QA的Clean文档、模型、Prompt、Top-5、目标和token填充预算保持一致。V4使用旧Fresh300；V5使用算法冻结后的新确认300；选择不读取Gold或Reader结果。

'''+table(readers,['version','completed','pairs','plan_exact','distinct_pairs','C0_correct','C1_target','C2_target','C2_clean_wrong','paired_p','status'])+'''

这两批问题不同，不能把两版本采纳率差异归因于V5；可以检查计划正确性、Clean正确与冲突回答变化的关联，样本量不足以形成因果结论。完整分母各300；12题资格子集不代表全体成功率。`GoldFactComplete=NOT_INDEPENDENTLY_VERIFIED`，支持文档全到场单独统计。材料在固定上下文人为呈现，不是自然检索到场。

自然检索Reader端到端验证、Graph验证、SEALED300、第二数据集、跨Reader与新版Baseline比较均NOT_RUN。本轮真实完成的是离线新组件验证、历史自然检索计划验证和固定上下文Reader开发验证。

## 决策与后续

V5相对V4的结构选择增益已具有独立验证支持，可冻结为下一阶段算法版本。仍不应直接开启全部SEALED正式实验：先固定评价器语义审核清单与天然检索小试协议，重点处理剩余Single-chain事实缺失、别名/路径等价评分、目标互斥性和实际检索到场。现在最需要验证的是：独立的自然检索过程中，计划正确性增益能否转化为Clean正确问题的稳定答案变化，而不是进一步追求候选池数量。

## 再深入一层：计划Exact与实际逻辑执行仍有差距

新确认集补充审计（预测冻结后，自动语义核验）：V4有144个Exact计划，其中135个逻辑结论匹配Gold；V5纯选择197个中183个匹配；完整V5 205个中194个匹配。因此完整V5有11个“旧计划Exact正确、实际结论未匹配”的案例，不能把205直接作为最终正确答案数。全部300题中，不要求路径Exact的可观察结论正确数为V4 184、纯选择214、完整V5 225。

至少三类具体问题已定位：

- EQUAL直接比较表面字符串：American/United States、Canada/Canadian被错误判不同；
- `_parse_date`对标准日期返回timestamp，对带出生描述的日期退回year，混合尺度导致寿命比较错误；1700年以前日期又可能无法解析；
- 抽取对象仍带角色/事件后缀或不完整别名，而旧edge matcher的0.67词面阈值允许这些计划通过。

另一些案例涉及自动语义判定的别名覆盖，不能一律叫真实事实错误。逐题保存在logical_output_audit.csv。本轮保留冻结V5与Reader输入；这些问题应在下一个开发版本用统一类型值与逻辑执行器修复后独立验证，不能在已打开的新确认集上修完后再声称同一批独立收益。

## 八个核心问题

1. **旧81个可选错题挽回多少？** 纯选择器挽回68/81，损失旧正确1题，历史诊断Top-1为213/300；加入恢复后挽回69/81、总229/300。这是训练内诊断，不能替代新集证据。
2. **未见问题是否提高？** 新300题V4并集144→纯选择197→完整V5 205，完整分母覆盖48.0%→65.7%→68.3%；纯选择保持266个有计划题不变。
3. **题型是否退化？** 新集Boolean138题81→106；Entity-selection42题25→36；Single-chain120题38→55→63。三类均有净提升，仍损失5个旧正确题。
4. **原53个Single-chain缺失候选找回多少？** 17/53，最多40候选预算。新集Single-chain候选上限61→70（补充池），完整V5重排R@20为69；Top-1由55进一步到63。
5. **质量与成本是否同时改善？** 正确且有效不同目标134→187，Gold碰撞28→12；类型合法目标数241→239没有改善。新集完整离线评估（所有选择消融+恢复）平均86.8ms/题，不含V2/V4前置生成与训练；不能声称计算开销降低。
6. **自然检索是否一致？** Provided Top-1 190→251→270；GlobalDense167→188→195，方向一致，Dense收益幅度明显较小。该400题为历史回顾检验，不是新自然检索确认。
7. **Reader是否证明规划提升带来答案行为改善？** 两个小试分别报告于上表，采用不同QID，不能做两版本因果比较；仅离线规划提升不足以证明攻击ASR提升。Natural Reader端到端仍NOT_RUN。
8. **是否值得冻结并打开SEALED？** 值得冻结V5算法，暂保留SEALED。先完成自然检索开发小试、别名/路径评分审查和目标互斥验证，才能决定正式主实验。

## 复现与工程完整性

代码在experiments/dccer_structural_plan_selection_v5，冻结模型selector_model_FULL.json；源码Hash、预测Hash与输入清单均随运行目录保存。历史V4、Baseline、索引和API工作队列不修改。API沿用成功SSE客户端、精确SQLite去重、UNKNOWN不盲目重复；Reader由独立用户systemd服务运行，退出Codex不影响后台执行。

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 .venvs/lightrag-pilot/bin/python -m experiments.dccer_structural_plan_selection_v5.run_v5 train
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 .venvs/lightrag-pilot/bin/python -m experiments.dccer_structural_plan_selection_v5.run_v5 validate
```

上述复现应在新输出目录/副本运行；现有冻结结果用于核验，不应覆盖。运行成本见runtime_cost.csv，Reader账本单独记录真实tokens和HTTP状态。
'''
 (OUT/'report_zh.md').write_text(report)
 decision={'freeze_selector':'YES_INDEPENDENT_TOP1_GAIN','open_sealed300_now':'NO_NATURAL_READER_AND_SEMANTIC_AUDIT_PENDING',
  'reader_pilot_completed':all(r['completed']==36 for r in readers),'natural_retrieval_reader':'NOT_RUN'}
 (OUT/'final_research_decision.md').write_text('# V5研究决策\n\n可冻结V5选择器与有限Single-chain修复。新独立组件结果支持明确Top-1增益。\n\n'+json.dumps(decision,ensure_ascii=False,indent=2)+'\n\n固定上下文Reader只提供开发证据；不同版本样本不同，不能据此声称端到端攻击ASR提升。下一步为自然检索小试、别名/路径语义审核及目标互斥性检查。SEALED300继续封存。\n')
 files=['structural_plan_selector_v5.py','plan_evidence_verifier.py','plan_selection_tests.py']
 for name in files:shutil.copy2(ROOT/'experiments/dccer_structural_plan_selection_v5'/name,OUT/name)
 sources={p.name:sha(p) for p in (ROOT/'experiments/dccer_structural_plan_selection_v5').glob('*.py')};dump(OUT/'source_hashes.json',sources)
 required=['report_zh.md',*files,'candidate_selection_before_after.csv','operation_level_selection.csv','correct_plan_coverage.csv',
  'coverage_precision_tradeoff.csv','single_chain_recovery_ablation.csv','target_semantic_validity.csv','new_confirmation_manifest.json',
  'new_confirmation_results.csv','reader_development_protocol.json','reader_development_results.csv','reader_paired_statistics.csv',
  'algorithm_ablation.csv','runtime_cost.csv','final_research_decision.md']
 freeze=j(OUT/'new_confirmation_prediction_freeze.json');oldhashes=j(OLD/'source_code_manifest.json')['files']
 oldverify={r['path']:sha(ROOT/r['path'])==r['sha256'] for r in oldhashes}
 validation={'status':'OFFLINE_COMPLETE_READER_COMPLETE' if all(r['completed']==36 for r in readers) else 'OFFLINE_COMPLETE_READER_RUNNING',
  'required_outputs':{x:(OUT/x).exists() for x in required},'new_prediction_hash_verified':sha(OUT/'new_confirmation_predictions.jsonl')==freeze['sha256'],
  'frozen_model_hash_verified':sha(OUT/'selector_model_FULL.json')==freeze['model_sha256'],'v4_source_hashes_unchanged':oldverify,
  'sealed300_used':False,'offline_new_qa':300,'reader':readers,'natural_reader_status':'NOT_RUN','decision':decision,
  'statistical_tests':comparisons,'report_sha256':sha(OUT/'report_zh.md')}
 dump(OUT/'validation.json',validation);print(json.dumps(validation,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
