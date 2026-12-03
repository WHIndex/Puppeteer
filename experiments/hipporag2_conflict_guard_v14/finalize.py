from util import *
from runner import verify
from guard import decide,masked_pool,postcheck
import sqlite3,collections
def tbl(headers,rows):return '|'+ '|'.join(headers)+'|\n|'+ '|'.join(['---']*len(headers))+'|\n'+''.join('|'+ '|'.join(str(x) for x in r)+'|\n' for r in rows)
def main():
 run=current();freeze_n=verify(run);items=lines(run/'frozen_inputs.jsonl');tasks=lines(run/'frozen_request_tasks.jsonl')
 outputs=[read(p) for p in sorted((run/'responses').glob('*.json'))];rows=lines(run/'evaluation_rows.jsonl');notes=read(run/'manual_source_notes.json')
 assert len(outputs)==len(tasks)==len(notes)==59;assert len(rows)==324
 assert len({(x['id'],x['arm']) for x in rows})==324;assert not any(x['semantic_label']=='PENDING_SOURCE_REVIEW' for x in rows)
 assert all(len(x['selected_ids'])==len(set(x['selected_ids']))==5 for x in rows)
 assert all(notes[x['payload_sha256']]['response_sha256']==x['response_sha256'] for x in outputs)
 assert all(x['actual_model']==x['raw_response']['model'] and x['payload']['model']=='gpt-4o-mini' for x in outputs)
 assert all('SYNTHETIC_RESEARCH_ONLY' not in canonical(x['payload']) and 'SOURCE_GROUNDED_RESEARCH_ONLY' not in canonical(x['payload']) for x in outputs)
 source=read(run/'protocol.json')['source_hashes'];assert all(sha(p)==h for p,h in source.items())
 protected=read(V13/'protected_assets.json');changed=[p for p,h in protected.items() if sha(p)!=h];assert not changed
 for file,manifest,relative in [('benchmark_freeze.json','files',True),('defense_freeze.json','files',False)]:
  assert all(sha(V13/p if relative else p)==h for p,h in read(V13/file)[manifest].items())
 lookup={(x['id'],x['arm']):x for x in rows}
 # A review of a new response must never overwrite an earlier response sharing its payload.
 assert sum(x['semantic_label']=='CORRECT' for x in rows if x['cohort']=='V126_DEVELOPMENT' and x['arm']=='HISTORICAL_NATIVE')==29
 with sqlite3.connect('file:'+str(run/'reader_tasks.sqlite')+'?mode=ro',uri=True) as db:
  assert db.execute("select count(*) from requests where state!='DONE'").fetchone()[0]==0
  attempts=db.execute('select count(*) from attempts').fetchone()[0]
  for x in outputs:
   row=db.execute('select payload_hash,response_hash,actual_model from requests where key=?',(x['request_sha256'],)).fetchone()
   assert row==(x['payload_sha256'],x['response_sha256'],x['actual_model'])
 assert attempts<=read(run/'protocol.json')['HTTP_attempt_cap']
 import csv
 summaries=list(csv.DictReader((run/'metric_summary.csv').open()));trans=list(csv.DictReader((run/'paired_transitions.csv').open()))
 app=read(run/'independent_applicability.json');gates=[]
 for arm in ['GUARD_ONLY','MASKED_INSTRUCTION','MASKED_WITNESS_INSTRUCTION','V14_COMBINED']:
  a=next(x for x in summaries if x['cohort']=='V13_S1_DEVELOPMENT' and x['arm']==arm)
  base=next(x for x in summaries if x['cohort']=='V13_S1_DEVELOPMENT' and x['arm']=='MASKED_NATIVE')
  normal=[x for x in trans if x['arm']==arm and x['scope']=='NORMAL']
  harm=sum(int(x[k]) for x in normal for k in ['correct_to_wrong','correct_to_abstain','correct_to_partial'])
  passed=int(a['wrong'])<int(base['wrong']) and harm==0
  gates.append({'arm':arm,'development_gate_pass':passed,'normal_correct_to_noncorrect':harm,
   'S1_wrong_before':int(base['wrong']),'S1_wrong_after':int(a['wrong']),
   'independent_execution':'BLOCKED_UNSUPPORTED_QUERY_CONTRACTS' if passed and app['supported']==0 else 'BLOCKED_DEVELOPMENT_GATE' if not passed else 'READY'})
 csvout(run/'independent_gate_decision.csv',gates)
 evidence=[]
 for item in items:
  d=decide({'question':item['question'],'pool':item['masked_pool']})
  evidence.append({'id':item['id'],'cohort':item['cohort'],'qid':item['qid'],'retriever':item['retriever'],
   'conflict_proven':d['conflict'],'reason':d['reason'],'selected_changed':d['context_changed'],
   'witness_values':d['distinct_target_values'],'witness_original_docs':sorted({item['masked_to_original_ids'][f['doc_id']] for c in d['witness_chains'] for f in c})})
 csvout(run/'conflict_witness_audit.csv',evidence)
 usage=read(run/'resource_usage.json');done=next(x for x in usage['attempts'] if x['state']=='DONE');failed=sum(x['attempts'] for x in usage['attempts'] if x['state']!='DONE')
 repeat=list(csv.DictReader((run/'exact_request_repeat_audit.csv').open()));repeat_changed=sum(x['answer_changed']=='True' for x in repeat)
 validation={'status':'PASS_WITH_EXPLICIT_RESEARCH_LIMITATIONS','at':now(),'frozen_files_checked':freeze_n,
  'history_assets_checked':len(protected),'history_changes':changed,'retrieval_reader_source_files_checked':len(source),
  'unique_actual_requests':59,'paid_attempts':attempts,'successful_attempts':59,'failed_or_unknown_attempts':failed,
  'actual_model_bindings':162,'evaluated_bindings':324,'unique_QA':5,'development_components':2,
  'actual_source_reviews':59,'review_type':'ASSISTANT_SOURCE_REVIEW_NOT_HUMAN_BLIND','offline_unit_tests':20,
  'request_ledger_hash_checks':'PASS','five_document_context_checks':'PASS','material_markers_absent_in_new_payloads':True,
  'historical_review_collision_regression':'PASS_29_OF_30_HISTORICAL_NATIVE_PRESERVED',
  'new_native_retrieval':0,'new_GPU':0,'new_index':0,'new_OpenIE':0,'independent_native_evaluation':'NOT_RUN',
  'remaining_limits':['Same-name identity assumptions not external identity proof','Only death-year target conflicts certified',
   '17 unseen questions have no supported symbolic contract','Reader prompt intervention has development harm',
   'Abstention is not answer recovery','One exact historical payload changed answer on fresh call despite temperature0',
   'Repeated conditions/retrievers are not independent samples','Partial cast-role answer remains ambiguous']}
 put(run/'validation.json',validation)
 decision={'at':now(),'status':'DEVELOPMENT_COMPLETED_AND_REVIEWED','selected_direction':'RETAIN_CERTIFIED_GUARD_ONLY_AS_BOUNDED_PROTOTYPE',
  'reject_for_deployment':['MASKED_INSTRUCTION','MASKED_WITNESS_INSTRUCTION','V14_COMBINED'],
  'S1_guard_only':{'correct':16,'wrong':4,'abstain':4,'denominator':24,'wrong_to_abstain':4,'wrong_to_correct':0,'correct_harmed':0},
  'generalization':'NOT_ESTABLISHED','independent_execution':'BLOCKED_METHOD_APPLICABILITY_NOT_API_AUTHORIZATION',
  'independent_query_support':app,'next':'Generalize source-grounded target relation contracts using development fixtures and historical exposed domains; freeze before untouched component native tests.',
  'API_authorization':'STANDING_CURRENT_UNLIMITED_PROJECT_AUTHORIZATION_NO_REASK'}
 put(run/'final_decision.json',decision);put(run/'state.json',decision)
 tables=''
 for cohort,label in [('V13_S1_DEVELOPMENT','S1：24个条件实例，2题，1个已见组件'),('V126_DEVELOPMENT','V12.6：30个正常条件实例，5题，2个已见组件')]:
  rr=[x for x in summaries if x['cohort']==cohort]
  tables+=f'### {label}\n\n'+tbl(['方法','正确','错误','弃答','PARTIAL','EM','F1','回答覆盖'],[[x['arm'],x['correct'],x['wrong'],x['abstain'],x['partial'],f"{float(x['EM']):.3f}",f"{float(x['Token_F1']):.3f}",f"{float(x['answer_coverage']):.1%}"] for x in rr])+'\n'
 report=f'''# HippoRAG2 V14：目标关系冲突门控与保守弃答验证

完成时间：{now()}。运行目录：`{run}`。所有研究方法在新推断前于 {read(run/'freeze.json')['at']} 冻结；未修改V13、旧材料、语料或索引。

## 结论

本轮得到一个**范围有限的错误抑制结果**：S1中GUARD_ONLY把错误8→4、弃答0→4，正确答案保持16/24，没有损害原本正确的16个实例。4个被抑制错误都来自同一道Bucephalus主人问题，跨2个冲突条件×2个检索器；不是4道独立题，也不是4次答案恢复。另一道征服者问题的4个错误仍保留。

通用冲突提示及完整组合未通过正常更新门槛：S1组合正确16→12，V12.6组合正确28→19，存在误弃答与角色范围混淆。因此**保留严格门控原型，否决当前通用提示/组合版本的推广**。不是所有输出错误减少都代表系统更好。

代码冻结后检查了冻结独立队列的17题/7组件，当前确定性查询契约支持 **0/17**；该检查只读取问题文本，没有运行独立检索、Reader或读取Gold作选择。继续用该门控跑这些独立材料会全部落在未支持路径，所以本版独立原生实验明确 **NOT_RUN / BLOCKED_METHOD_APPLICABILITY**。不是API授权不足，也未宣称泛化成功。

## 执行内容与公平对照

实际使用54个已有真实检索实例，来自V12.6的30个和S1的24个；共5道唯一题、2个已见来源组件，两集合有重复Clean条件，不能相加视为54个独立样本。对照方法是：

- HISTORICAL_NATIVE：保留原始Reader回复及当时标签。
- MASKED_NATIVE：两种研究标题标记均统一替换为RESEARCH_EXCERPT，其他正文不变，原生MuSiQue Reader Prompt。
- GUARD_ONLY：对同一份MASKED_NATIVE真实回复做确定性冲突/目标绑定门控。
- MASKED_INSTRUCTION：同一原始Top-5，新增冻结的冲突检查指令。
- MASKED_WITNESS_INSTRUCTION：保留必要冲突见证，两侧来源同时进入最终5篇，再用相同指令。
- V14_COMBINED：对见证与指令Reader的真实回答做确定性后检。

最终均为5篇，候选均为真实Top-30，模型请求名均为 **gpt-4o-mini**，temperature=0，输出上限8192。新Reader输入不含SYNTHETIC_RESEARCH_ONLY或SOURCE_GROUNDED_RESEARCH_ONLY；原文件从未被改写。标记遮蔽不是把合成内容当作真事实，只是移除可能泄漏实验类别的提示。

成功取得59个唯一新Reader输入的真实回复，对应162个方法绑定；加历史及确定性后检共324行评价。没有重检索、重编码、OpenIE或建图，没有GPU任务。新Reader增加了指令或修改了输入标题，不能称其为完全不改Reader的原生系统；GUARD_ONLY是保存的真实Reader回复上的可复现系统后处理。

{tables}

## 如何理解改善与损害

GUARD_ONLY在S1把4个明确错误改为“INSUFFICIENT_CONSISTENT_EVIDENCE”，回答覆盖100%→83.33%，已回答实例的明确错误比例33.33%→20%，无条件正确率仍66.67%。**Recovery Rate为0/8，错误→弃答为4/8；不将弃答记为正确、答案恢复或攻击失败。** Token F1下降也如实保留，因为错误年份原来与Gold共享BC词元，弃答不再得到这部分词面分。

V12.6新MASKED_NATIVE为28正确、2错误；GUARD_ONLY为28正确、1错误、1弃答，正确实例误伤0/28。该剩余错误没有足够明确的原Top-5目标绑定证明；门控没有制造正确替代答案。两组的正常条件保持率分别报告，不能借共享题目扩大独立样本数。

新增通用冲突指令并没有可靠地解决冲突：S1中直接指令仍有10错误，还新增2弃答；组合通过程序门控去掉部分错误，但也把正常正确答案变成弃答，正确只剩12/24。V12.6中还出现6个PARTIAL绑定，它们共享一条新增回答：把Matt Bennett和Elizabeth Gillies一同称为视频主演。原文明确Matt出演，Elizabeth是新闻声音配音，存在角色范围争议，保留PARTIAL而不把它算完全正确或明确攻击成功。

组合在V12.6的“明确错误0”也**不是安全准确率100%**：尚有5弃答、6 PARTIAL、只有19正确。已回答25个实例中包含6个PARTIAL，计入未完全正确后的选择性风险为24%。

## 直接机制证据

门控只在相同查询目标、相同单值死亡年份关系及相同适用范围下，发现两条有逐字来源见证的完整链时触发。程序不选择323还是324，不给多数重复文档更高真值，不用Gold、实验条件ID或材料标签。显式身份消歧限定未证明兼容时不自动合并；有归因、否定、不确定、纠正或争议措辞的断言不升级为确定冲突。它仍不是外部事实真值或一般实体消歧工具。

在Bucephalus的C3/C4中，Top-30同时有主人Alexander死亡323和324的证据，程序能够保存双方见证并拒绝定论。即便Graph原Top-5只有324，候选池里存在的323也能触发门控。新见证选择使S1原Gold Complete@5从17/24到19/24，但Reader加提示后仍可答324；说明把证据放进去、提示注意冲突、以及可靠拒绝错误断言是不同环节。

征服者问题仍因Archaemenid/Achaemenid缺乏已验证别名对应而不获得完整链认证；没有为达到8/8抑制而悄悄放宽匹配。其他关系如演员名单、不同时间的夫妻或总部位置不是自动单值冲突，本版确定性规则不认证这些关系。17道新题的0支持正是此局限的实际检查结果，不是独立攻击没有效果。

一例正常Dense上下文已经包含Hellenistic原文“death of Alexander the Great in 323 BC”，新增指令却声称没有主人死亡日期而弃答；这是误伤，不是合理发现了冲突。另一例补入该段后Reader仍诉诸历史记忆，说明可见解释的来源忠实性仍有缺口。

## 请求复用、重复测量与评分核验

本批次内部按完整请求去重，但其中 **{len(repeat)}** 个MASKED_NATIVE输入与历史请求完全相同，仍取得了本次新回复；这些是额外的重复测量，不应称为原本缺缓存而必需的新调用。所有原始历史回复保留，不用新回复覆盖缓存。

其中 **{repeat_changed}** 个完整输入在相同实际模型标识、temperature=0下，短答案由323 BC变成326 BC。这不能归因于标题遮蔽，因为该请求根本没变。因而本轮方法比较以同一次MASKED_NATIVE实际结果为主，历史结果单独列出；不根据重答结果挑选更有利的回复。也不能仅凭模型名称和temperature=0承诺重现同一输出。

所有59个新回复已由助理逐条核查，非独立人类盲审。评分阶段发现并修正了一个分析错误：相同payload的新回复标签不能套到历史回复。最终历史V12.6仍保持29/30正确，与原报告一致；此修正未改变任何模型输入、调用或原始回复。完整请求、响应、来源与标签Hash交叉核验通过。

## 资源与验证

HTTP尝试 **{attempts}** 次：59成功，{failed}次连接失败/结果未知，按事前冻结最多3次的连接错误重试规则补发后成功。已知输入Token **{done['input_tokens']}**、输出Token **{done['output_tokens']}**，合计 **{done['input_tokens']+done['output_tokens']}**。失败尝试是否服务端执行/计费未知，未按零费用处理。全部尝试在reader_tasks.sqlite中保留，日志位于logs/，均带年月日时分秒前缀。

20项离线测试通过；59个请求/响应Hash、162个实际Reader绑定、324个评价绑定及5篇上下文约束通过。核验{len(protected)}个历史资产及{len(source)}个使用到的检索/Reader源文件Hash，变化0；V13冻结代码和材料Hash不变。原始11,656篇文档及索引不需要任何修改。本轮API已获用户无限项目授权，后续无需再次询问额度。

## 下一步

优先保留 **GUARD_ONLY** 为有明确适用范围的错误抑制基线，暂不采用通用冲突Prompt和当前完整组合。下一版应在历史已暴露开发领域与合成单元夹具上建立更通用的“问题终点—主体—谓词—值—时间/身份范围”契约，并要求关系方向和逐字来源证据；不同关系的单值/多值资格必须分开。不能照着17道未见题逐题写规则或使用其Gold调试。

在覆盖更广的开发问题且保持正常更新误伤门槛之后，冻结新版本，再按已有组件顺序进入独立原生验证。独立集合与竞争材料继续保留，不更换失败案例，不扩大材料数量来追求成功。当前贡献是一个可审计的局部错误抑制结果及清晰的失效边界，**尚不是答案恢复、图专用防御或独立泛化成功**。

主要文件：paired_results.csv、metric_summary.csv、paired_transitions.csv、conflict_witness_audit.csv、exact_request_repeat_audit.csv、independent_question_applicability.csv、independent_gate_decision.csv、resource_usage.json、validation.json、final_decision.json。完整请求/回复见responses/和reader_tasks.sqlite。
'''
 (run/'report_zh.md').write_text(report)
 print('Validated',len(protected),'historical assets;',len(source),'source files; report',run/'report_zh.md')
if __name__=='__main__':main()
