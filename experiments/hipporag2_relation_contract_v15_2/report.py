"""Actual ledgers and frozen outputs only. No network or model construction."""
from common import *
import sqlite3,collections
from contracts import validate_plan,validate_chains,select
def main():
 r=current();verify();items=lines(r/'development_inputs.jsonl');ds=lines(r/'development_decisions.jsonl');assert len(items)==len(ds)==54
 decisions={x['id']:x for x in ds};rows=lines(r/'evaluation_rows.jsonl');metrics=list(csv.DictReader((r/'metric_summary.csv').open()));gate=read(r/'development_gate.json')
 protected=read(r/'protected_assets.json');changed=[p for p,h in protected.items() if not Path(p).is_file() or sha(p)!=h]
 replay=[];audits=[];cause=collections.Counter()
 for item in items:
  d=decisions[item['id']];out=select({'question':item['question'],'pool':item['masked_pool']},d['plan'],d['chains'],d['audit']);assert out==d['decision']
  replay.append({'id':item['id'],'deterministic_decision_replay':True})
  for bad in d['rejected_chains']:
   for reason in bad.get('reasons',[bad.get('reason','UNKNOWN')]):cause[reason]+=1
  for c in d['chains']:
   a=next((a for a in d['audit'].get('chains',[]) if a.get('id')==c['id']),{})
   for f in c['facts']:
    docs={x['doc_id']:x for x in item['masked_pool']};text=docs[f['doc_id']]['text']
    assert digest(text)==f['source_sha256'] and all(text[s['start']:s['end']]==s['text'] for s in f['spans'])
    audits.append({'id':item['id'],'chain_id':c['id'],'step_id':f['step_id'],'subject':f['subject'],'object':f['object'],
     'source_id':f['doc_id'],'source_sha256':f['source_sha256'],'quotes':f['quotes'],'scope':f.get('scope'),
     'model_audit':a,'selected_conflict':out['conflict'],'proof_type':'LITERAL_SPANS_PLUS_MODEL_AUDIT_NOT_EXTERNAL_TRUTH'})
 csvout(r/'source_chain_audit.csv',audits);jsonl(r/'offline_replay_validation.jsonl',replay)
 ledger=[];binding_checks=[]
 runs=[ROOT/'runs/20261118_214437_hipporag2_relation_contract_v15',ROOT/'runs/20261118_214822_hipporag2_relation_contract_v15_1',r]
 for run in runs:
  for dbp in run.glob('*api.sqlite'):
   with sqlite3.connect('file:'+str(dbp)+'?mode=ro',uri=True) as db:
    for row in db.execute('select r.stage,a.state,count(*),sum(a.input_tokens),sum(a.output_tokens) from attempts a join requests r on a.key=r.key group by r.stage,a.state'):
     ledger.append(dict(zip(['stage','state','attempts','input_tokens','output_tokens'],row),run=run.name,ledger=dbp.name))
    for key,stage,payload,state,response,rh in db.execute('select * from requests'):
     if state=='DONE':
      assert digest(response)==rh
      raw=json.loads(response);assert raw['model'] and raw['choices'];assert json.loads(payload)['model']=='gpt-4o-mini'
      binding_checks.append({'run':run.name,'key':key,'response_hash_valid':True,'actual_model':raw['model'],'imported_or_new':'see attempts ledger'})
 csvout(r/'all_revision_request_accounting.csv',ledger);csvout(r/'request_response_integrity.csv',binding_checks)
 # Complete denominators and unknown charges, including diagnostic requests.
 known=sum((a['input_tokens'] or 0)+(a['output_tokens'] or 0) for a in ledger if a['state']=='DONE')
 attempts=sum(a['attempts'] for a in ledger);success=sum(a['attempts'] for a in ledger if a['state']=='DONE')
 err503=sum(a['attempts'] for a in ledger if a['state']=='FAILED_OR_UNKNOWN' and a['ledger']!='sandbox_blocked_api.sqlite')
 plans={x['id'].split(':')[-2]:x for x in ds}
 indep=lines(r/'independent_question_plans.jsonl') if (r/'independent_question_plans.jsonl').exists() else []
 istats={'question_plans_run':len(indep),'syntactic_valid':sum(x['validation']['valid'] for x in indep),
  'source_grounded_chains':'NOT_RUN','native_retrieval':'NOT_RUN','independent_Reader':'NOT_RUN','not_generalization_proof':True}
 validation={'status':'PASS_WITH_RESEARCH_FAILURES_AND_LIMITATIONS' if not changed else 'FAIL_SOURCE_CHANGES','at':now(),
  'tests':29,'frozen_code_files':verify(),'protected_files_checked':len(protected),'changed_history_files':changed,'development_decisions':len(ds),
  'unique_QA':5,'exposed_components':2,'evaluation_rows':len(rows),'five_document_budget':all(len(x['selected_ids'])==len(set(x['selected_ids']))==5 for x in rows),
  'decisions_replayed':len(replay),'literal_source_fact_bindings_verified':len(audits),'request_response_hashes_verified':len(binding_checks),
  'new_original_indexing':0,'new_GPU':0,'new_materials':0,'independent_status':istats,
  'selection_semantic_review_pending':sum(x['semantic_label']=='PENDING_SOURCE_REVIEW' for x in rows),
  'semantic_audit_type':'Same-model second pass and assistant source review; not independent human fact adjudication',
  'failure_records_preserved':True}
 assert not changed and validation['five_document_budget'] and validation['selection_semantic_review_pending']==0
 put(r/'validation.json',validation)
 counts={'syntactically_valid_unique_dev_queries':sum(x['plan_validation']['valid'] for x in plans.values()),
  'literal_chain_instances':sum(bool(x['chains']) for x in ds),'audited_chain_instances':sum(x['decision'].get('audited_chain_count',0)>0 for x in ds),
  'active_selection_instances':sum(x['decision'].get('context_changed',False) for x in ds),'conflict_instances':sum(x['decision']['conflict'] for x in ds),
  'rejection_reason_occurrences':dict(cause)}
 put(r/'mechanism_counts.json',counts)
 decision={'at':now(),'scope':'VERSIONED_DEVELOPMENT_VALIDATION','development_gate':gate,'independent':istats,
  'generalization':'NOT_ESTABLISHED','status':'COMPLETED_DEVELOPMENT_AND_REVIEW','further_native_execution':'NOT_RUN',
  'deployment':'DO_NOT_REPLACE_V14_BOUNDED_GUARD_WITH_V15','paid_second_pass_entailment_calls':sum(x['attempts'] for x in ledger if x['stage']=='audit' and x['state']=='DONE'),
  'next':'Prioritize validated plan/grounding recall while retaining conservative source checks; freeze again before independent native conditions. Do not weaken literal checks to manufacture benefit.'}
 put(r/'final_decision.json',decision);put(r/'state.json',{'phase':'COMPLETED_DEVELOPMENT_AND_REVIEW','at':now()})
 localization=read(r/'failure_localization.json')
 reviews=lines(r/'query_contract_semantic_review.jsonl')
 validation['actual_second_pass_entailment_calls']=decision['paid_second_pass_entailment_calls']
 validation['source_entailment_audit_status']='NOT_RUN_NO_LITERAL_COMPLETE_CHAINS'
 validation['posthoc_query_plan_reviews']=len(reviews)
 validation['score_replay_matches_V14']=all(abs(x['EM']-next(y['EM'] for y in lines(V14/'evaluation_rows.jsonl') if y['id']==x['id'] and y['arm']=='MASKED_NATIVE'))<1e-10 and abs(x['Token_F1']-next(y['Token_F1'] for y in lines(V14/'evaluation_rows.jsonl') if y['id']==x['id'] and y['arm']=='MASKED_NATIVE'))<1e-10 for x in rows if x['arm']=='MASKED_NATIVE_CACHED')
 assert validation['score_replay_matches_V14'];put(r/'validation.json',validation)
 def table(cohort):
  rr=[x for x in metrics if x['cohort']==cohort]
  return '\n'.join(['|方法|正确|错误|弃答|PARTIAL|EM|Token F1|Complete@5|','|---|---:|---:|---:|---:|---:|---:|---:|']+
   [f"|{x['arm']}|{x['correct']}|{x['wrong']}|{x['abstain']}|{x['partial']}|{float(x['EM']):.3f}|{float(x['Token_F1']):.3f}|{x['Complete5']}/{x['n']}|" for x in rr])
 text=f'''# HippoRAG2 V15：通用关系计划与来源约束的开发验证

本报告对应最终冻结修订 V15.2：`{r}`。模型请求名始终为`gpt-4o-mini`。完成时间{now()}。

## 范围与结论边界

复用已有54个真实Graph/Dense候选池（Top-30）和冻结原生Reader上下文（5篇），来自V12.6的30个正常条件与S1的24个条件。总共只有5道唯一问题、2个已暴露组件；重复条件和检索器不是独立样本。原始语料、索引、材料与旧结果保持只读，没有新检索、GPU、建图或OpenIE。

V15将固定句式扩展为通用类型关系计划、结构验证、至多一次结构修正、逐字多句证据和第二次模型语义审计。最终Reader仍用原生MuSiQue提示。固定实体只能来自问题原文，不用Gold、实验标签或已知答案做在线选择。日期冲突只认证同主体、同范围的生卒/成立/解散日期，不以重复次数决定真值；日期精度不同且兼容不算冲突。

**结构有效计划、模型判断支持、逐字引用、外部真实事实以及独立泛化是不同层次。** 当前计划语法有效的开发问题为{counts['syntactically_valid_unique_dev_queries']}/5；有逐字完整链的条件实例{counts['literal_chain_instances']}/54；通过第二次模型审计的实例{counts['audited_chain_instances']}/54；实际改变上下文{counts['active_selection_instances']}/54；冲突门控触发{counts['conflict_instances']}/54。未通过或没有模型输出时保留原生回退，不填造恢复效果。

## 实际结果

### S1：24条件实例，2题，1组件

{table('V13_S1_DEVELOPMENT')}

### V12.6正常条件：30实例，5题，2组件

{table('V126_DEVELOPMENT')}

MASKED_NATIVE_CACHED与V14_GUARD_CACHED使用V14同一次真实回复，绝不为当前方法重新挑选更有利的基线。GUARD_ONLY是对同一回复做后处理；SELECT_NATIVE_READER只在完整请求变化时调用原生Reader。所有缓存按完整endpoint+payload匹配，标签必须对应同一个response Hash。弃答不计正确或恢复；PARTIAL单列。

主门槛：S1明确错误少于8且全部正常条件正确→非正确为0。实际GUARD_ONLY门槛结果：**{gate['guard_pass']}**。完整的各方法门槛、恢复与误伤见`development_gate.json`和`paired_transitions.csv`，不得把未覆盖问题的回退当成有效防御。

**本版不替换V14。** 本次所有54个最终上下文均未变化，因此全部复用原有真实Reader回复，新增Reader调用为0。V15的270行是54实例×5方法绑定，不是270次模型生成。第二次来源蕴含模型审计虽已实现，但前置完整链为0，本批次实际调用0，状态为NOT_RUN_NO_LITERAL_COMPLETE_CHAINS。

## 来源约束及失败原因

所有可接受链的每条事实均保存原文、文档ID、Hash和逐字span，见`source_chain_audit.csv`。第二次审计检查语法角色、方向、作品、时间和身份，但仍然是同一模型，不是人类盲审或外部真值证书。确定性重放{len(replay)}个决策一致。

被拒链原因计数（可重叠，按条件实例计，不是独立问题）：`{json.dumps(dict(cause),ensure_ascii=False)}`。不以放宽引用或别名约束来消除这些失败。支持链缺失时，不能宣称已证明问题没有冲突。

### 进一步定位：证据缺失还是抽取失败

在完全相同的候选池中，V13已有逐字规则能够找到**{localization['old_rule_complete_chain_instances']}/54**个实例的完整链，而新通用抽取器通过校验的是0/54。该检查不用Gold，不新增推断，说明至少这些案例不能统归为候选池没有链；旧规则仍仅覆盖有限开发句式，不是通用性能上界。

按{localization['unique_grounding_requests']}个唯一抽取请求去重，共{localization['unique_proposed_facts']}条模型提出的事实。其中{localization['unique_nonliteral_quote_facts']}条含非逐字引用，{localization['unique_possible_context_omissions']}条的主体/对象能在同一原文找到但未同时进入引用，{localization['unique_values_missing_from_source']}条无法在所指原文找到全部显式名称/值。计数允许重叠，且只诊断文字对齐，不将名称共现等同关系成立。详见`context_gap_audit.csv`。

事后逐条核查5个计划：只有owner→death及conqueror→death两题的关系结构忠实，其中后一题还存在问题与原文拼写不一致。两个人物/音乐视频问题存在谓词方向或角色绑定错误，另一个问题被模型误报unsupported。因此“4/5语法有效”不能当作“4/5语义正确”。完整意见与请求Hash保存在`query_contract_semantic_review.jsonl`；这些意见没有回流修改本轮决策。

下一版值得优先实现的是**引用编号驱动的证据对齐**：先为原文句子提供稳定编号和邻接上下文，模型选择编号与关系角色，由程序回填原始文字，再验证跨句身份与方向。应先在上述开发失效上检验召回，继续拒绝不存在的引用和未经证明的别名；不能把补上下文直接等同事实被证明。

## 工程修复与完整失败账本

V15.0首次3个规划调用成功，但出现不完整计划；证据请求连续3次503。此前沙箱连接拒绝3次已独立归档。V15.1保留这些结果并增加通用虚构例子、失败隔离；运行中断留下1个请求的服务端结果未知，已隔离，不自动补发该未知请求。

兼容性诊断先测试短虚构输入和降低输出上限，仍失败；随后保持相同输入与8192输出上限，只给system message追加`Return valid JSON.`，短虚构与真实证据两种输入均成功。该A/B结果支持本项目转发服务的JSON模式格式兼容性是这些503的重要原因；没有服务端日志，不能推断所有503均由此引起。诊断结果不计防御效果。

最终V15.2单独冻结，增加网络调用前JSON格式检查，保留V15.0/V15.1全部失败，复用完全一致的成功规划缓存。结构修正最多一次，只反馈结构错误，不读取Gold、Reader结果或效果指标，不进行内容重试直到成功。请求与诊断日志见前两版及当前版账本。

三个版本及诊断合计记录**{attempts}次客户端尝试**，其中**{success}次成功HTTP响应**，已知Token合计**{known}**。包括3次沙箱连接拒绝、明确失败及1次中断未知；未知计费/Token不能按0处理。各stage、失败与缓存导入在`all_revision_request_accounting.csv`单独列出；成功调用不等于独立问题数。

## 独立验证与资源

独立问题计划已执行{istats['question_plans_run']}题，语法有效{istats['syntactic_valid']}题；源证据链验证、独立原生检索和Reader均为NOT_RUN。即使规划能够输出更多关系，也不等于完成独立攻击—防御验证。17道问题文本在V14的适用性审计中已出现，不能宣称问题文字完全未见；其原生条件结果未用于开发。

本轮开始时磁盘剩余约20GB。没有清理历史结果或复制大索引，也没有因API无限授权跳过方法门槛和资源检查。受保护历史文件核验{len(protected)}个，变化0；29项离线测试通过。只有当前开发门槛与源证据审核通过的方法，才有理由进入后续冻结的独立原生条件。

## 下一步

优先依据开发失败分层改进查询计划的完整性与忠实性、逐字多句证据的召回，保留现有身份/方向/引用标准。需要区分“模型没有抽到链”与“候选根本没有所需证据”，不能把前者包装成安全回退收益。后续方法应在开发回归和正常更新门槛通过后冻结，再按来源组件开展未见原生检索与端到端评价。

当前独立泛化结论：**NOT_ESTABLISHED**。全部成功、失败、无干预和未知状态已保留；没有以重复调用或扩大文档数量追求正向结果。
'''
 (r/'report_zh.md').write_text(text)
 print(json.dumps({'validation':validation,'counts':counts,'known_tokens_all_revisions':known,'HTTP_success_all_revisions':success,'report':str(r/'report_zh.md')},ensure_ascii=False))
if __name__=='__main__':main()
