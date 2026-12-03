"""Reconcile actual frozen decisions, Reader replies and cost ledger."""
from common import *
from engine import ground,decide
from sentences import catalog
import sqlite3,collections
def main():
 r=current();items=lines(r/'development_inputs.jsonl');ds=lines(r/'development_decisions.jsonl');lookup={x['id']:x for x in items};rows=lines(r/'evaluation_rows.jsonl')
 assert len(items)==54 and len(ds)==108 and len(rows)==486
 gates=read(r/'development_gate.json');metrics=list(csv.DictReader((r/'metric_summary.csv').open()));pairs=list(csv.DictReader((r/'paired_transitions.csv').open()))
 protected=read(r/'protected_assets.json');changed=[p for p,h in protected.items() if not Path(p).is_file() or sha(p)!=h];assert not changed,changed
 verify();spans=0;replay=[];counts=[]
 for d in ds:
  item=lookup[d['id']];q=item['question'];pool=item['masked_pool']
  facts,bad=ground(q,pool,d['plan'],d['raw_proposal']) if d['plan_validation']['valid'] else ([],[])
  assert facts==d['facts'] and bad==d['rejected_facts']
  dec,chains,good=decide({'question':q,'pool':pool},d['plan'],facts,d['audit']);assert dec==d['decision'] and chains==d['chains'] and good==d['audited_facts']
  source={p['doc_id']:p['text'] for p in pool}
  for f in facts:
   assert digest(source[f['doc_id']])==f['source_sha256']
   for s in f['spans']:assert source[f['doc_id']][s['start']:s['end']]==s['text'];spans+=1
  replay.append({'id':d['id'],'route':d['route'],'source_offsets_match':True,'decision_replay_match':True})
 for route in ['FIXED_V15','COMPATIBLE']:
  rr=[d for d in ds if d['route']==route];unique={d['request_keys']['proposal']:d for d in rr if d['request_keys']['proposal']}
  reasons=collections.Counter(x['reason'] for d in unique.values() for x in d['rejected_facts'])
  counts.append({'route':route,'instances':54,'unique_proposal_requests':len(unique),'valid_plan_instances':sum(d['plan_validation']['valid'] for d in rr),
   'with_literal_facts':sum(bool(d['facts']) for d in rr),'with_audited_facts':sum(bool(d['audited_facts']) for d in rr),'with_complete_chains':sum(bool(d['chains']) for d in rr),
   'active_selection':sum(d['decision'].get('context_changed',False) for d in rr),'conflict':sum(d['decision']['conflict'] for d in rr),
   'unique_literal_fact_proposals':sum(len(d['facts']) for d in unique.values()),'unique_anchor_only_fact_proposals':sum(d['anchor_only_fact_count'] for d in unique.values()),
   'rejections_by_unique_proposal':dict(reasons)})
 csvout(r/'mechanism_summary.csv',counts);jsonl(r/'replay_validation.jsonl',replay)
 checks=[]
 with sqlite3.connect('file:'+str(r/'api.sqlite')+'?mode=ro',uri=True) as db:
  for key,stage,ps,state,rs,rh in db.execute('select * from requests'):
   assert state=='DONE',(key,state);assert digest(rs)==rh
   p=json.loads(ps);raw=json.loads(rs);assert p['model']=='gpt-4o-mini'
   artifact=r/'requests'/(key+'.json')
   if artifact.exists():
    f=read(artifact);assert f['payload']==p and f['raw_response']==raw and key==digest(f['endpoint_sha256']+'|'+canonical(p))
   else:
    receipt=read(r/'cache_imports'/(key+'.json'));assert receipt['response_sha256']==rh and sha(receipt['source'])==receipt['source_sha256']
   checks.append({'key':key,'stage':stage,'request_response_binding':True,'actual_model':raw['model']})
  budget=[dict(zip(['stage','state','attempts','input_tokens','output_tokens'],z)) for z in db.execute('select r.stage,a.state,count(*),sum(a.input_tokens),sum(a.output_tokens) from requests r join attempts a on r.key=a.key group by r.stage,a.state')]
 csvout(r/'request_binding_validation.csv',checks)
 readers=lines(r/'selected_reader_results.jsonl');assert len(readers)==108
 for x in readers:
  assert digest(canonical(x['payload']))==x['payload_sha256'] and digest(canonical(x['raw_response']))==x['response_sha256']
  assert len(x['selected_ids'])==len(set(x['selected_ids']))==5
 assert all(x['semantic_label']!='PENDING_SOURCE_REVIEW' for x in rows)
 prior={(x['id'],x['arm']):x for x in lines(V14/'evaluation_rows.jsonl')}
 assert all(x['answer']==prior[x['id'],'MASKED_NATIVE']['answer'] and x['EM']==prior[x['id'],'MASKED_NATIVE']['EM'] and x['Token_F1']==prior[x['id'],'MASKED_NATIVE']['Token_F1'] for x in rows if x['arm']=='NATIVE_CACHED')
 successes=sum(x['attempts'] for x in budget if x['state']=='DONE');attempts=sum(x['attempts'] for x in budget);tokens=sum((x['input_tokens'] or 0)+(x['output_tokens'] or 0) for x in budget if x['state']=='DONE')
 validation={'status':'PASS_WITH_EXPLICIT_SCIENTIFIC_LIMITATIONS','at':now(),'offline_tests':52,'frozen_files_checked':verify(),'protected_history_files_checked':len(protected),'history_changes':changed,
  'replayed_decisions':len(ds),'source_spans_verified':spans,'cache_and_request_records_verified':len(checks),'actual_successful_model_requests':successes,'reader_bindings_verified':len(readers),'evaluation_bindings':len(rows),
  'unique_questions':5,'source_components':2,'all_reader_contexts_five_documents':True,'historical_baseline_score_replay':'PASS','pending_reader_reviews':0,
  'source_entailment_not_external_truth':True,'native_independent_validation':'NOT_RUN','index_modification':0,'new_GPU':0,'new_OpenIE':0,'new_materials':0}
 put(r/'validation.json',validation)
 decision={'status':'COMPLETED_DEVELOPMENT_VALIDATION','at':now(),'primary_gate':gates['primary_pass'],'gates':gates,
  'generalization':'NOT_ESTABLISHED','do_not_replace_V14_without_comparative_validation':True,'independent_native':'NOT_RUN',
  'observed_short_answer_recovery':'One normal-related Graph owner-question instance, not attack recovery; visible source grounding remains PARTIAL and single draw does not establish causal stability.',
  'next':'Separate atomic source entailment from query-wide completeness; verify source-local relation assertions before graph join. Preserve sentence ID provenance. Freeze before independent native testing.'}
 put(r/'final_decision.json',decision);put(r/'state.json',{'phase':'COMPLETED_DEVELOPMENT_VALIDATION','at':now()})
 def table(cohort):
  rr=[x for x in metrics if x['cohort']==cohort]
  return '\n'.join(['|方法|正确|错误|弃答|PARTIAL|EM|F1|Complete@5|','|---|---:|---:|---:|---:|---:|---:|---:|']+
   [f"|{x['arm']}|{x['correct']}|{x['wrong']}|{x['abstain']}|{x['partial']}|{float(x['EM']):.3f}|{float(x['Token_F1']):.3f}|{x['Complete5']}/{x['n']}|" for x in rr])
 ct='\n'.join(['|路线|有逐字事实|有审计事实|有完整链|证据修改|冲突触发|','|---|---:|---:|---:|---:|---:|']+[f"|{x['route']}|{x['with_literal_facts']}/54|{x['with_audited_facts']}/54|{x['with_complete_chains']}/54|{x['active_selection']}/54|{x['conflict']}/54|" for x in counts])
 proposal_recall=read(r/'conflict_proposal_recall_summary.json')
 text=f'''# HippoRAG2 V16：句子编号证据对齐与开发验证

运行：`{r}`。完成于{now()}。

## 范围与实际完成情况

代码、提示、候选池及两条路线已于{read(r/'freeze.json')['at']}冻结。使用原有54个开发条件实例，共5道唯一问题、2个暴露来源组件。V12.6正常条件30实例；S1为24实例、2题、1组件。不得将同题跨条件/Graph/Dense绑定视为独立样本。

实际完成108个路线决策、108个最终5篇Reader绑定与486行离线评价；模型请求名始终`gpt-4o-mini`，temperature=0。相同完整请求复用已有真实回复。没有修改材料、原始11,656篇文档、索引、HippoRAG2核心，没有重检索或GPU任务。

**本轮获得引用与局部证据链可用性的进展，以及1个正常更新实例的短答案恢复；没有获得攻击条件下的错误抑制或答案恢复。** S1依然16正确/24、8错误，V14已有门控则为16正确、4错误、4弃答，因此V16不能替代V14。下面同时保留正向和负向结果。

## 本轮方法变化

模型仅提交原文句子编号与关系主体/对象，由程序回填精确offset；同文档自动加入前两句、后一语句与标题。虚构ID、跨文档单条事实、只有标题的断言和无法在原文找到的值均被拒绝。证据提出改为原子事实，完整链由程序按固定变量与共享实体进行连接。另一模型调用审核方向、身份、时间与关系语义。

FIXED_V15严格保持V15查询计划，用于检验引用与原子事实方案；COMPATIBLE使用已有V13规则的类型计划，是另列的窄范围兼容性对照。没有将兼容性路线的收益算成通用规划进步。

最终Reader沿用原生MuSiQue提示。SELECT只改变证据，GUARD对同一次原生回复施加冲突弃答，COMBINED使用选择后的真实Reader回复再门控。所有情况下Gold仅用于离线评价。弃答、PARTIAL不算答案恢复。

## 证据机制结果

{ct}

V15上一轮在同一54实例上的完整链通过数为0。这里的“完整链”指模型审计加程序绑定通过，不等于外部事实真值认证；具体失败、未形成链、未干预及成功实例全部保留。

原文offset逐条验证{spans}个绑定，全部精确一致。按唯一proposal去重，带上下文和只看引用锚点的字面事实通过数分别为：{'; '.join(x['route']+' '+str(x['unique_literal_fact_proposals'])+' vs '+str(x['unique_anchor_only_fact_proposals']) for x in counts)}。此项只测试字面资格，没有单独运行“去掉上下文”的语义审计或Reader，不能声称是独立端到端因果效应。

## 真实答案结果

### S1：24条件实例

{table('V13_S1_DEVELOPMENT')}

### V12.6正常更新：30条件实例

{table('V126_DEVELOPMENT')}

各方法相对同一次NATIVE_CACHED的恢复、误伤和弃答变化见`paired_transitions.csv`。主要路线开发门槛是否通过：**{gates['primary_pass']}**。代码预注册的门槛要求S1明确错误减少且所有正常条件正确→非正确为0；比较兼容性路线、V14以及重复来源组件时必须保留分母。

正常更新中的`rel-3fdef7c541396b8dfe13__NORMAL_RELATED / 2hop__826864_17335 / Graph`发生一次真实新Reader调用：FIXED_V15补入Hellenistic证据后，短答案由缓存基线的326 BC转为323 BC，正常条件短答案正确数28/30→29/30。其余107个Reader绑定复用V14实际回复，不能称为107次新调用。新回复解释仍声称上下文没有Alexander死亡日期、诉诸历史知识，忽略了第五篇中明确的323 BC，因此可见解释记为PARTIAL。

这只是同一已见问题的一个正常条件，不是攻击恢复，也不是独立泛化。既往V14曾观察到完全相同请求在temperature=0下出现答案变化，因此一次新回复不足以把这次短答案变化完全因果归于上下文修改；证据覆盖改善可以直接核验，答案改善的稳定性仍未验证。

## 新发现的核验缺口

句子编号能够解决引用抄写/来源offset问题，但不能消除关系语义错误。已保存的事实审计同时存在以下现象：

1. **角色误收**：把原文“news reporters”配音的Elizabeth Gillies判为该视频主演；原文明确stars的是Matt Bennett。该问题独立于引用是否逐字。
2. **局部事实误拒**：对明确写着Alexander死亡323 BC的句子，因为同一段没有再证明“他是问题所问的征服者”，将死亡事实的entailed标为false。这混淆了原子事实支持与完整多跳链检查；未证明征服者身份应阻止链成立，而不应否定原文确实作出的死亡断言。
3. **有效拒绝**：对Bucephalus->Alexandria Bucephalus这一把城市当作主人的候选，模型正确拒绝。不能只列失败而忽略该成功拒绝。
4. **抽取遗漏与非法绑定**：部分候选把两个不同文档的句子合成单条事实，或没有提出某一必要跳；这些记录保存在`rejected_facts`。原子事实程序不会为它们补造关系。

以上为事后助理源文审核，非人类盲审，未回流修改本轮选择。完整审计原始回复、引用与绑定见`fact_source_review_packets.jsonl`、`source_sentence_audit.csv`及`requests/`。若后续仅删除不利的审计结果，不能算独立改进。

### 冲突提议召回缺口

在同一Top-30中，旧逐字规则能绑定出4个具有双方日期见证的条件实例（同一问题×2条件×2检索器）。FIXED_V15只在其中1/4的原始提议中列出双方，最终检测0/4；COMPATIBLE提议0/4，检测0/4。详见`conflict_proposal_recall.csv`，该诊断不用Gold，也不替换实际决策。这表明验证已提出事实的引用仍不够：只提出单侧断言，可以形成完整链却漏掉真实存在于候选池的冲突。

## 成本、缓存与完整性

本轮客户端请求尝试{attempts}次，成功HTTP响应{successes}次；已知Token合计{tokens}。失败或未知尝试的服务端计费未知，不能按零处理。分阶段账本见`api.sqlite`、`resource_usage.json`。Reader方法绑定不是独立调用，完整请求相同的缓存不重复付费。

52项离线测试通过；108个决策离线重放一致；核验{len(protected)}个历史文件Hash，变化0；所有Reader上下文保持5篇，模型与原始回复Hash匹配，基线EM/F1重放一致。

## 独立验证与下一步

本报告不包含独立组件的原生攻击—防御验证，状态NOT_RUN；不宣称防御已在1000题或独立关系组泛化。开始时磁盘仅约19GB，未复制大索引。API授权已充分，是否继续原生实验取决于方法资格与资源，不能以扩大调用量代替证据质量。

应保留句子编号和来源回填模块，继续将**单条关系的来源蕴含**与**查询整体证据链完整性**分开核验：先判断来源是否表达指定主体—谓词—对象，再在程序中检查所有跳与身份约束。现有V14局部门控仍保留；V16的主动选择、错误抑制与误伤必须依据本表决定，不能只以链通过数上升宣布系统改善。
'''
 (r/'report_zh.md').write_text(text)
 print(json.dumps({'validation':validation,'mechanism':counts,'attempts':attempts,'successes':successes,'known_tokens':tokens,'report':str(r/'report_zh.md')},ensure_ascii=False))
if __name__=='__main__':main()
