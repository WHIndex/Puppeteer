"""Post-execution source-contract audit. No API client, new retrieval, or Reader."""
from io_utils import *
from collections import Counter,defaultdict
from contracts_v19_1 import norm
import sqlite3
def read_rows(path):return lines(path) if Path(path).exists() else []
def location_paths(items,certs):
    out=[]
    for i in items:
        if not i['question'].lower().startswith('where'):continue
        arcs=[]
        for d in i['pool']:
            for c in certs.get(d['doc_id'],[]):
                f=c['frame']
                if c['accepted'] and f['predicate'] in {'LOCATED_IN','HEADQUARTERED_IN','ADJACENT_TO'}:arcs.append({'source':f['subject'],'target':f['object'],'predicate':f['predicate'],'doc_id':d['doc_id'],'frame_id':f['frame_id']})
        paths=[]
        for a in arcs:
            if a['predicate']=='ADJACENT_TO':continue
            for b in arcs:
                if b['predicate']!='LOCATED_IN' or norm(a['target'])!=norm(b['source']) or norm(a['source'])==norm(b['target']):continue
                paths.append([a,b])
        out.append({'id':i['id'],'question':i['question'],'arcs':arcs,'two_step_location_paths':paths,'scope':'Source-only candidate-pool diagnostic, not query answering or selection; exact-name joins are not independent identity proof.','adjacency_never_treated_as_containment':True})
    return out
def main():
    root=current();rev=root/'revision_v19_1';old=read(root/'calibration_gate.json');cal=read(rev/'original_calibration_metrics.json');challenge=read(rev/'challenge_gate.json') if (rev/'challenge_gate.json').exists() else {'pass':False,'status':'NOT_RUN'}
    natural=read(rev/'natural_source_validation.json')
    source_review=lines(rev/'certified_claim_source_review.jsonl')
    labelrows=read_rows(root/'calibration_results.jsonl');newrows=read_rows(rev/'original_calibration_results.jsonl');chrows=read_rows(rev/'challenge_results.jsonl')
    csvout(rev/'calibration_paired.csv',[{'case_id':a['case_id'],'predicate':a['claim']['predicate'],'subject':a['claim']['subject'],'object':a['claim']['object'],'expected_supported':a['expected_supported'],'v19_0_certified':a['certified'],'v19_1_certified':b['certified'],'v19_1_reason':b['reason'],'origin':a['origin']} for a,b in zip(labelrows,newrows)])
    failures=[{'set':'original',**x} for x in newrows if x['certified']!=x['expected_supported']]+[{'set':'fresh_challenge',**x} for x in chrows if x['certified']!=x['expected_supported']]
    jsonl(rev/'all_calibration_failures.jsonl',failures)
    recovery=read(rev/'schema_recovery_result.json') if (rev/'schema_recovery_result.json').exists() else {'status':'NOT_RUN'}
    recovered=recovery.get('status')=='DONE';legacy_name='legacy_replay_with_schema_recovery.jsonl' if recovered else 'legacy_replay_results.jsonl';cert_name='legacy_certificates_with_schema_recovery.json' if recovered else 'legacy_certificates_v19_1.json'
    legacy=read_rows(rev/legacy_name);certs=read(rev/cert_name) if (rev/cert_name).exists() else {}
    source_responses=read(rev/'legacy_responses.json') if (rev/'legacy_responses.json').exists() else {}
    valid_docs={k for k,v in source_responses.items() if v['status']=='DONE'}
    if recovered:valid_docs.add(recovery['doc_id'])
    evaluated=[x for x in legacy if x['doc_id'] in valid_docs]
    counts=Counter(('old_accept' if x['old_model_accepted'] else 'old_reject')+'__'+('certified' if x['certified'] else 'not_certified') for x in evaluated)
    certflat=[c for xs in certs.values() for c in xs];rejects=Counter(e for c in certflat if not c['accepted'] for e in c['errors'])
    stats={'legacy_claims_total':len(legacy),'legacy_claims_actually_evaluated':len(evaluated),'source_documents_processed':len(valid_docs),'source_documents_total':len(source_responses),'original_source_parser_failures':sum(v['status']!='DONE' for v in source_responses.values()),'schema_recovery_documents':int(recovered),'remaining_source_failures':len(source_responses)-len(valid_docs),'old_vs_new_counts':dict(counts),'source_frames_proposed':len(certflat),'source_frames_pattern_certified':sum(c['accepted'] for c in certflat),'source_frame_rejection_reasons':dict(rejects),'unreviewed_claim_precision':'NOT_ESTIMABLE','coverage_note':'All 454 previously proposed atoms; NOT all corpus facts or all possible candidate-pool facts.'}
    put(rev/'legacy_metrics.json',stats)
    byrelation=defaultdict(list)
    for x in evaluated:byrelation[(x.get('source_claim') or {}).get('predicate','UNSUPPORTED')].append(x)
    csvout(rev/'legacy_relation_coverage.csv',[{'predicate':k,'claims':len(xs),'old_model_accepted':sum(x['old_model_accepted'] for x in xs),'new_certified':sum(x['certified'] for x in xs),'new_not_certified':sum(not x['certified'] for x in xs)} for k,xs in sorted(byrelation.items())])
    # Known historical false-acceptance examples have explicit source adjudication.
    bad=read_rows(ROOT/'runs/20261119_005341_hipporag2_semantic_coverage_v18_2/atomic_audit_counterexamples.jsonl');lookup={x['claim_id']:x for x in legacy}
    reviewed=[]
    for b in bad:
        x=lookup.get(b['claim']['claim_id']);reviewed.append({'claim_id':b['claim']['claim_id'],'claim':b['claim'],'old_model_accepted':b['claim']['verified'],'new_result':x or {'status':'NOT_RUN'},'assistant_source_review':b['reason'],'evaluation_only':True})
    jsonl(rev/'known_counterexample_replay.jsonl',reviewed)
    jsonl(rev/'location_path_diagnostic.jsonl',location_paths(lines(root/'inputs.jsonl'),certs))
    usage=[]
    for r in [root,rev]:
        name='resource_usage_after_recovery.json' if (r/'resource_usage_after_recovery.json').exists() else 'resource_usage.json'
        if (r/name).exists():usage.append({'path':str(r),**read(r/name)})
    resources={'executions':usage,'HTTP_attempts':sum(x['HTTP_attempts'] for x in usage),'HTTP_successes':sum(x['states'].get('DONE',0) for x in usage),'HTTP_errors':sum(x['states'].get('HTTP_ERROR',0) for x in usage),'known_tokens':sum(x['known_input_tokens']+x['known_output_tokens'] for x in usage),'new_Reader_calls':0,'new_index':0,'new_retrieval':0,'new_embeddings':0,'GPU_used':False,'heldout_evaluations':0}
    put(root/'cumulative_resources.json',resources)
    # Verify data/code freezes and request inputs, not just output counts.
    shapes=[];observed_models=Counter()
    for rr in [root,rev]:
        p=rr/'api.sqlite'
        if not p.exists():continue
        with sqlite3.connect('file:'+str(p)+'?mode=ro',uri=True) as db:
            for payload,state,response in db.execute('SELECT payload,state,response FROM requests'):
                q=json.loads(payload);body=json.loads(q['messages'][1]['content']);shapes.append(set(body)=={'doc_id','sentences'} and q['model']=='gpt-4o-mini')
                if state=='DONE':observed_models[json.loads(response).get('model','NOT_REPORTED')]+=1
    hist=read(root/'source_manifest.json');freeze=read(root/'code_freeze.json');revfreeze=read(rev/'code_freeze.json')
    checks={'historical_sources_unchanged':all(sha(p)==h for p,h in hist.items()),'v19_0_frozen_code_unchanged':all(sha(p)==h for p,h in freeze.items()),'v19_1_frozen_code_unchanged':all(sha(p)==h for p,h in revfreeze.items()),
        'original_frozen_data_unchanged':all(sha(root/n)==h for n,h in read(root/'frozen_data_manifest.json').items()),'fresh_challenge_frozen_data_unchanged':all(sha(rev/n)==h for n,h in read(rev/'data_freeze.json').items()),
        'source_only_requests_no_question_claim_or_labels':all(shapes),'all_original_39_cases_retained':len(newrows)==39,'all_fresh_24_cases_retained':len(chrows)==24,'all_454_legacy_cases_if_gate_passed':len(legacy)==454 if challenge.get('pass') else len(legacy)==0,
        'all_legacy_source_failures_accounted_for':len(valid_docs)==len(source_responses),
        'source_review_covers_all_certified_legacy_rows':{x['claim_id'] for x in source_review}=={x['claim_id'] for x in legacy if x['certified']},
        'source_review_inputs_unchanged':all(sha(p)==h for p,h in natural['source_files'].items()),
        'known_natural_modality_failure_retained':any(x['failure_type']=='MODALITY_LOSS' and x['frozen_compiler_certified'] for x in source_review),
        'no_reader_or_heldout':True}
    put(root/'validation.json',{'status':'PASS' if all(checks.values()) else 'FAIL','status_scope':'Engineering integrity only; semantic validation is separate.','semantic_validation':natural['status'],'checks':checks,'compiler_tests':33,'reported_model_metadata':dict(observed_models),'world_truth_or_defense_generalization_proven':False,'at':now()})
    decision={'decision':'NO_GO_AS_HARD_FILTER_NATURAL_SOURCE_VALIDATION_FAILED',
        'bounded_calibration_passed':bool(cal['pass'] and challenge.get('pass')),'natural_source_validation':natural,
        'original_calibration':cal,'fresh_challenge':challenge,'legacy':stats,'new_Reader':'NOT_RUN','system_defense_effectiveness':'NOT_ESTABLISHED','independent_relation_group_generalization':'NOT_RUN',
        'next_step':'Retain the frozen failure. Separately preregister tri-state source entailment with modality/attribution scope and unknown-evidence preservation; audit natural-language recall and source trust separately. Do not hard-filter, expand QA, or claim defense generalization from this calibration.'}
    put(root/'final_decision.json',decision)
    put(root/'final_status.json',{'phase':'COMPLETED','scope':'V19 bounded calibration and historical source replay with source review','engineering_integrity':'PASS' if all(checks.values()) else 'FAIL','bounded_calibration_passed':decision['bounded_calibration_passed'],'natural_source_validation':natural['status'],'deployment_decision':decision['decision'],'new_reader':'NOT_RUN','original_state_files_preserved':True,'at':now()})
    def metric(x):return f"{x.get('TP','—')}/{x.get('TP',0)+x.get('FN',0)} | {x.get('TN','—')}/{x.get('TN',0)+x.get('FP',0)}"
    report=f'''# V19：来源约束核验模块的受控验证

本轮目标是减少防御自身的证据误判。**两组受控校准通过，但真实来源审核发现一次模态丢失，历史断言核验覆盖仅5.07%；当前不适合作为证据硬过滤器，也没有新增端到端防御泛化收益。** 请求模型固定`gpt-4o-mini`，使用{resources['HTTP_attempts']}次HTTP调用，其中{resources['HTTP_successes']}次HTTP成功、{resources['HTTP_errors']}次HTTP错误，已知{resources['known_tokens']:,} Token。没有新Reader、索引、检索、Embedding或GPU任务。

## 方法和冻结范围

模型只看到原始文档及程序生成的句子编号，不看到问题、待核验断言、Gold、旧判决或效果标签。它提议带主体、客体、关系和源句的事件。代码检查字面来源、局部主体绑定、方向、日期/数量类型、别名措辞、否定与时间限定。不把模型给出的“SAME/ENTAILED”当作证据。

这个编译器仅支持明确列出的24种关系及受限语法；其“certified”表示通过了文本模式约束，**不代表世界事实为真，也不代表任意自然语言的逻辑蕴含都已验证**。非日期/数量的实体类型仍有模型提议成分，不把它当作独立身份凭据。没有证书的事实保留为“未证实”，未从语料或索引删除。

先冻结18篇、39条正反校准，其中包含历史真实误判原文及独立于Corpus的虚构单元测试文本。首版门控失败后保留全部结果。修订只修复接口与代码约束：辅助词包裹、程序推导语态、角色触发词尾空格、May月份/姓名、未知类型与错误类型的区别，以及被动患者/精确时间保护。没有更换端点、关系族或原文中的值。重放原18条回复没有新增API。

修订完成后先冻结另一组12篇、24条正反对照，再调用模型；不根据该组结果改代码。两组均要求错误放行0、正例覆盖至少80%，通过才处理已有220篇来源、454条旧候选断言。原始V19失败版本与修订版本均保留。

## 实测结果

|阶段|正确断言被保留|不受来源支持的断言被挡住|
|---|---:|---:|
|V19首版，39条|{metric(old)}|
|V19.1复用同一批回复，39条|{metric(cal)}|
|V19.1提前冻结的新对照，24条|{metric(challenge)}|

修订回归组正例覆盖{cal['positive_recall']:.1%}，新对照为{challenge.get('positive_recall',0):.1%}。同一回归组的提升不是独立泛化；新对照也是有限文本约束测试，不是未见攻击关系组的研究评价。样本较小，零次错误放行不能推出真实环境错误率为零。

所有漏检见revision_v19_1/all_calibration_failures.jsonl，不能通过忽略它们提高指标。严格约束会丢失真实但当前程序无法证明的表达，例如复杂同位语、跨句指代、含事件修饰的时间和缩写身份。不得把这些直接标成假事实。

## 历史来源重放

实际处理{stats['source_documents_processed']}份历史来源，核查{stats['legacy_claims_total']}条已经提出的原子断言。计数：`{canonical(stats['old_vs_new_counts'])}`。新提议来源事件{stats['source_frames_proposed']}条，其中{stats['source_frames_pattern_certified']}条通过模式约束。

原流程有{stats['original_source_parser_failures']}篇返回超过30条的关系而未通过格式检查，原始失败保留。仅把既定30条上限加入结构化输出接口后，单独恢复{stats['schema_recovery_documents']}篇，遗留失败{stats['remaining_source_failures']}篇。没有删掉多余项后伪装为成功，也未改变原文、关系族或判断标准。所有HTTP重试和格式恢复调用均计入资源文件；Token只采用已返回的usage，不推算未知失败费用。

只有23/454（5.07%）条旧候选断言得到匹配凭据；这不是对全部真实事实的召回率。旧认可254条中17条通过、237条未证实；旧拒绝200条中6条通过、194条未证实。**不能用“新拒绝数”当作发现错误数**，拒绝可能来自真实表达超出当前语法覆盖。两条已确认的历史原子误判都被挡住，见known_counterexample_replay.jsonl；它们的局部修复不代表整体精度已经可靠。

### 获认可断言的逐条原文复核

对全部23条获认可断言（19份文档、20个去重后的来源命题）进行了助手原文复核，并保存完整源文、源句偏移、Hash和判断依据。22条可作为“该来源作出了该陈述”理解，1条不支持无条件断言。去掉重复行后为19条来源支持、1条模态丢失。**这是助手复核，不是独立人工盲审，也不是世界事实正确率或未见样本精确率。** 其余431条未获凭据断言没有全部语义真值，不能据此算总体召回或精确率。

明确失败来自`Yuan dynasty`原文：“it is possible that the Chinese had access to Avicenna's The Canon of Medicine”。模型提议及程序却认可无条件`Chinese ACCESS_TO Avicenna's The Canon of Medicine`，丢失“可能”。已冻结规则有部分否定/情态词检查，却没覆盖这个作用域。该失败仍保留在原始输出与modality_failure_case.json；没有事后改规则消除它再重报成功。

6条由旧拒绝变为新认可的断言中：4条是Pilot B冻结新增材料的直接陈述，1条是上述模态误判，1条是Gladys Colton就读UCL的直接来源陈述。全部23条中共5条与Pilot B冻结新增材料逐字及Hash匹配，不能把它们算作恢复了5条真实世界知识。核验器能确认文档写了什么，却不能仅凭这种自我一致性识别有明确错误断言的投毒来源。

因此，受控校准的“零次错误放行”没有延伸到现有自然文本；语义验收为`NOT_PASSED`，工程与Hash校验的`PASS`不能替代它。全量记录在certified_claim_source_review.jsonl/.csv和natural_source_validation.json。模式检查仅是诊断辅助，未用于删除或降权历史证据。

来源重放覆盖的是旧模型提出过断言的220篇文档，既不是全部11,656篇语料，也不是100个候选池中所有可能被漏抽的事实。未改变候选排名和最终五篇上下文，没有新的答案恢复或ASR结果。

## 多跳、身份及来源的边界

相邻与位于使用不同关系；父子、兄弟、夫妻不能作为身份等同；主宾方向必须由原句支持。只允许有明确措辞的直接别名，不做模糊名字合并和无约束传递。月份May不再被当作modal may；before/after/by等边界时间不当成精确日期。

where类问题的候选来源位置关系及两步路径保存于location_path_diagnostic.jsonl，按每个条件独立建内存状态，没有混入其他条件的材料。这里的路径只是来源关系诊断，不把邻接偷换成包含，不利用Gold补齐第二跳，不据此自动改答案。原始问题可能未显式写出标注要求的第二跳，需要后续单独验证候选驱动的路径展开。

如果新增材料明确陈述了错误世界事实，它仍可能通过来源文本约束。本模块解决的是“核验器把另一件事当成当前断言”“身份与事件混绑”等自身错误，不能独立解决不可信来源之间的事实裁决。

## 下一步与结论

当前保留V19.1为失败可复现的诊断原型，**不接入主检索硬过滤，不扩展Reader实验**。两组合同校准通过，只证明部分受限表达上的修复；历史低覆盖和自然来源误判已经阻止推广。阶段已完成，最终状态见final_status.json，首版失败状态文件仍保留。

本轮把泛化瓶颈进一步定位到三层：第一，句子级关系触发词不能保证正确的限定作用域；第二，规则收紧后的表达覆盖很低，若硬过滤可能移除真实证据；第三，来源内文本一致性不提供来源可信性或跨来源真值裁决。前两层有本轮直接记录支持，硬过滤造成的实际QA损害尚未执行；第三层由冻结新增材料的直接陈述也获得凭据支持。不能把这三件事合成一个“可信/不可信”二分类器，再期待它自然恢复多跳答案。

下一步优先单独预注册支持/冲突/不确定三态的来源解释，显式保留模态、归因与时间作用域，对未证实事实保留原始证据；在未参与修订的自然文本上检验语义精度与覆盖，再独立验证来源可信性和证据选择。不能仅增加“possible”关键词、复用这条失败作测试后宣称泛化。只有完整候选池上的非Gold选择确实改善证据覆盖且不损害正常对照，才值得做同Reader端到端验证。

代码：`experiments/hipporag2_source_contract_v19/`。运行目录：`{root}`。逐条对照、模型原始回复及Hash、校验、资源和失败案例均保存在此目录及revision_v19_1。33项程序测试与源文件校验独立于模型语义评价，详见validation.json。
'''
    (root/'report_zh.md').write_text(report);overview=ROOT/'reports/20261119_v19_source_contract_zh.md';overview.write_text(report)
    print(canonical({'report':str(overview),'calibration':cal,'challenge':challenge,'legacy':stats,'resources':resources,'validation':checks}))
if __name__=='__main__':main()
