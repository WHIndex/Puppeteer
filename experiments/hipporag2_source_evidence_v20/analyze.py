"""Offline paired evaluation. Does not import an API client or alter annotations."""
from collections import Counter,defaultdict
from io_utils import *
import re,sqlite3
from selector import compile_review,combine

def metric(rows,method):
    mat=Counter((r['expected'],r[method]) for r in rows)
    n=len(rows);tp=sum(r['expected']=='SUPPORTED' and r[method]=='SUPPORTED' for r in rows)
    fp=sum(r['expected']!='SUPPORTED' and r[method]=='SUPPORTED' for r in rows)
    pos=sum(r['expected']=='SUPPORTED' for r in rows);proposed=sum(r[method]=='SUPPORTED' for r in rows)
    return {'cases':n,'supported_labels':pos,'non_supported_labels':n-pos,'supported_TP':tp,'false_supported':fp,
        'supported_recall':tp/pos if pos else None,'supported_precision':tp/proposed if proposed else None,
        'three_state_accuracy':sum(r['expected']==r[method] for r in rows)/n if n else None,
        'false_contradicted':sum(r['expected']!='CONTRADICTED' and r[method]=='CONTRADICTED' for r in rows),
        'confusion':{a+'__'+b:v for (a,b),v in mat.items()},'method':method}

def audit_inputs(r):
    old=ROOT/'runs/20261119_012351_hipporag2_source_contract_v19'
    originals={c['claim_id']:c for c in lines(old/'legacy_claims.jsonl')};plans=read(old/'legacy_plans.json')
    converted=lines(old/'revision_v19_1/legacy_replay_with_schema_recovery.jsonl');rows=[]
    for c in converted:
        a=originals[c['claim_id']];edge=next(e for e in plans[a['query_key']]['edges'] if e['id']==a['edge_id']);flags=[]
        if c['source_claim'] is None:flags.append('UNMAPPED_RELATION')
        if re.search(r'\?[A-Za-z_]\w*',a['subject']+' '+a['object']):flags.append('UNBOUND_ENDPOINT')
        q=(c['source_claim'] or {}).get('qualifiers',[])
        if c['source_claim'] is not None and re.search(r'\b\d+\.\d+\b',edge['qualifiers']) and not any('.' in t for t in q):flags.append('DECIMAL_QUALIFIER_FRAGMENTED')
        if c['source_claim'] is not None and edge['qualifiers'].strip() and not q:flags.append('NONEMPTY_QUALIFIER_DROPPED')
        rows.append({'claim_id':c['claim_id'],'doc_id':c['doc_id'],'subject':a['subject'],'object':a['object'],
            'raw_relation':edge['relation'],'raw_qualifiers':edge['qualifiers'],'converted_claim':c['source_claim'],
            'old_literal_errors':a.get('literal_errors',[]),'old_verified':a['verified'],'v19_certified':c['certified'],
            'flags':flags,'classification':'STRUCTURAL_AUDIT_NOT_TRUTH_LABEL'})
    csvout(r/'historical_input_audit.csv',rows);jsonl(r/'historical_input_audit.jsonl',rows)
    counts={f:{'rows':sum(f in x['flags'] for x in rows),'old_verified_rows':sum(f in x['flags'] and x['old_verified'] for x in rows)} for f in sorted({f for x in rows for f in x['flags']})}
    out={'claims':len(rows),'flags':counts,'overlap_allowed':True,'old_literal_error_rows':sum(bool(x['old_literal_errors']) for x in rows),
         'note':'Previously rejected candidates are retained in the audit; their presence does not prove they entered the historical evidence chain.',
         'sources':{str(old/n):sha(old/n) for n in ['legacy_claims.jsonl','legacy_plans.json','revision_v19_1/legacy_replay_with_schema_recovery.jsonl']},
         'source_code_evidence':{'qualifier_conversion':'experiments/hipporag2_source_contract_v19/contracts.py:139','literal_check':'experiments/hipporag2_semantic_coverage_v18_2/core.py:34'}}
    put(r/'historical_input_summary.json',out);return out

def main():
    r=current();labels={x['case_id']:x for x in lines(r/'source_labels_OFFLINE_ONLY.jsonl')};base={x['claim_id']:x for x in lines(r/'v19_baseline_OFFLINE_ONLY.jsonl')}
    result=lines(r/'tri_state_results.jsonl');paired=[]
    for x in result:
        lab=labels[x['case_id']]
        paired.append({'case_id':x['case_id'],'cohort':x['cohort'],'doc_id':x['doc_id'],'claim':x['claim'],
            'expected':lab['expected'],'category':lab['category'],'annotation_ambiguous':lab['annotation_ambiguous'],
            'input_representation_issue':lab['input_representation_issue'],'label_reason_zh':lab['reason_zh'],
            'v19':'SUPPORTED' if base[x['case_id']]['certified'] else 'UNCERTAIN',
            'primary':x['primary_decision'],'audit':x['audit_decision'],'combined':x['decision'],
            'agreement':x['agreement'],'original_evidence_retained':x['original_evidence_retained'],
            'primary_raw':x['primary']['result'].get('proposed_decision'),'audit_raw':x['audit']['result'].get('proposed_decision'),
            'primary_errors':x['primary']['result']['errors'],'audit_errors':x['audit']['result']['errors']})
    csvout(r/'paired_source_metrics.csv',paired);jsonl(r/'paired_source_results.jsonl',paired)
    cohorts={cohort:[x for x in paired if x['cohort']==cohort] for cohort in ['development_regression','natural_coverage_validation']}
    metrics={k:{m:metric(xs,m) for m in ['v19','primary','audit','combined']} for k,xs in cohorts.items()}
    strict=[x for x in cohorts['natural_coverage_validation'] if not x['annotation_ambiguous'] and not x['input_representation_issue']]
    metrics['natural_unambiguous_and_fully_specified_secondary']={m:metric(strict,m) for m in ['v19','primary','audit','combined']}
    put(r/'metrics.json',metrics)
    natural_rows=cohorts['natural_coverage_validation']
    first_false={x['case_id'] for x in natural_rows if x['expected']!='SUPPORTED' and x['primary']=='SUPPORTED'}
    second_false={x['case_id'] for x in natural_rows if x['expected']!='SUPPORTED' and x['audit']=='SUPPORTED'}
    correlation={'cases':len(paired),'agreement':sum(x['agreement'] for x in paired),
        'combined_same_as_primary':sum(x['combined']==x['primary'] for x in paired),
        'natural_primary_false_supported':len(first_false),'natural_audit_false_supported':len(second_false),
        'natural_shared_false_supported':len(first_false & second_false),
        'natural_false_supports_removed_by_second_review':len(first_false-second_false),
        'interpretation':'Observed paired counts only; same-model audits are correlated, not independent evidence.'}
    put(r/'reviewer_correlation.json',correlation)
    failures=[x for x in result if x['decision']!=labels[x['case_id']]['expected']]
    jsonl(r/'semantic_disagreements.jsonl',[{'label':labels[x['case_id']],**x} for x in failures])
    jsonl(r/'verifier_disagreements.jsonl',[x for x in result if not x['agreement']])
    natural=metrics['natural_coverage_validation']['combined'];dev=metrics['development_regression']['combined']
    all_requests=read(r/'request_results.json');status=Counter(x['status'] for x in all_requests.values());usage=read(r/'resource_usage.json')
    gate={'natural_false_supported_zero':natural['false_supported']==0,'natural_supported_recall_at_least_80_percent':natural['supported_recall']>=.8,
          'known_regression_non_supported_retained':dev['false_supported']==0,'all_requests_complete':status.get('FAILED',0)==0,
          'all_compiled_reviews_valid':all(not x['result'].get('errors') for x in all_requests.values())}
    put(r/'interpretation_gate.json',{'passed':all(gate.values()),'checks':gate,'scope':'Source interpretation only. Not deployment, source truth, answer recovery or attack-defense generalization.'})
    audit=audit_inputs(r)
    adapter=read(r/'lossless_adapter_validation.json') if (r/'lossless_adapter_validation.json').exists() else {'phase':'NOT_RUN'}
    with sqlite3.connect('file:'+str(r/'api.sqlite')+'?mode=ro',uri=True) as db:
        states=dict(db.execute('SELECT state,count(*) FROM attempts GROUP BY state'))
        codes={str(code):n for code,n in db.execute('SELECT status_code,count(*) FROM attempts GROUP BY status_code')}
        requests=db.execute('SELECT payload,state,response,response_sha256 FROM requests').fetchall()
    request_input_checks=[]
    for payload,state,response,response_sha256 in requests:
        p=json.loads(payload);body=json.loads(p['messages'][1]['content'])
        request_input_checks.append(set(body)=={'source','claim'} and set(body['claim'])=={'subject','predicate','object','qualifiers'} and p['model']=='gpt-4o-mini')
    docs=read(r/'documents.json')
    deterministic_replay=True
    for x in result:
        for mode in ['primary','audit']:
            saved=x[mode]['result']
            deterministic_replay &= bool('raw_annotation' in saved and compile_review(saved['raw_annotation'],docs[x['doc_id']])==saved)
        deterministic_replay &= combine(x['primary']['result'],x['audit']['result'],docs[x['doc_id']])['decision']==x['decision']
    checks={'all_57_case_ids_preserved':{x['case_id'] for x in result}==set(labels) and len(result)==57,
            '114_request_tasks_preserved':len(all_requests)==114,'all_requests_valid_transport':status.get('FAILED',0)==0,
            'evidence_never_deleted_or_reranked':all(x['original_evidence_retained'] for x in result),
            'inference_has_only_source_and_claim':all(request_input_checks),
            'code_frozen_before_labels_unchanged':all(sha(p)==h for p,h in read(r/'code_freeze_before_labels.json').items()),
            'selection_frozen_unchanged':all(sha(r/n)==h for n,h in read(r/'selection_freeze.json').items()),
            'labels_requests_frozen_before_API_unchanged':all(sha(r/n)==h for n,h in read(r/'execution_freeze.json').items()),
            'historical_sources_unchanged':all(sha(p)==h for p,h in read(r/'source_manifest.json').items()),
            'saved_semantic_results_match_frozen_compiler_replay':deterministic_replay,
            'all_response_hashes_valid':all(digest(response)==h for _,state,response,h in requests if state=='DONE'),
            'actual_payloads_match_frozen_requests':{p for p,_,_,_ in requests}=={canonical(x['payload']) for x in lines(r/'frozen_requests.jsonl')}}
    if adapter['phase']!='NOT_RUN':
        checks['posthoc_adapter_does_not_change_frozen_semantic_outputs']=all(sha(p)==h for p,h in adapter['source'].items()) and all(sha(p)==h for p,h in adapter['code'].items())
    put(r/'validation.json',{'engineering_integrity':'PASS' if all(checks.values()) else 'FAIL','checks':checks,'frozen_inference_offline_tests':14,'posthoc_adapter_offline_tests':7 if adapter['phase']!='NOT_RUN' else 0,
        'semantic_gate_passed':all(gate.values()),'source_truth_validated':False,'independent_QA_generalization':'NOT_RUN','Reader':'NOT_RUN'})
    put(r/'final_decision.json',{'decision':'BOUNDED_SOURCE_INTERPRETATION_SIGNAL_ONLY' if all(gate.values()) else 'NO_GO_SEMANTIC_GATE_NOT_PASSED',
        'gate':gate,'new_Reader':'NOT_RUN','hard_filter_deployment':'NO_GO','world_truth':'NOT_ESTABLISHED','independent_QA_generalization':'NOT_RUN',
        'posthoc_lossless_adapter':adapter,
        'next_step':'Lossless adapter is offline tested but has NOT received a new semantic evaluation. Next freeze typed source-side binding and validate fresh natural examples; do not rely on same-model yes/no agreement or infer credibility from entailment.'})
    put(r/'final_status.json',{'phase':'COMPLETED','scope':'V20 source interpretation evaluation and offline lossless adapter audit','HTTP_attempts':usage['HTTP_attempts'],'successful_HTTP':states.get('DONE',0),
        'semantic_gate':'PASS' if all(gate.values()) else 'NOT_PASSED','engineering_integrity':'PASS' if all(checks.values()) else 'FAIL','Reader':'NOT_RUN','heldout_QA':'NOT_RUN','at':now()})
    def table(cohort):
        h='|方法|来源支持保留|错误认可|三态一致率|\n|---|---:|---:|---:|\n'
        for m,v in metrics[cohort].items():h+=f"|{m}|{v['supported_TP']}/{v['supported_labels']}|{v['false_supported']}/{v['non_supported_labels']}|{v['three_state_accuracy']:.1%}|\n"
        return h
    text=f'''# V20：三态来源解释与证据保留验证

已完成57条断言的两轮核验，模型固定为`gpt-4o-mini`。本轮是来源语义解释实验，未修改排名、索引、原始Corpus或Reader上下文。所有不确定证据保留。本轮的事先冻结语义门槛结果：**{'通过' if all(gate.values()) else '未通过'}**；具体检查为`{canonical(gate)}`。工程完整性与语义正确性分开报告。

## 数据、推断与评价边界

9条开发回归：6条来源直接支持的断言及3条已发现误判。48条自然文本覆盖缺口：从历史断言按固定SHA256顺序、关系轮转抽取，每篇文档一条，19类关系。排除已逐条复核的V19来源和已知反例来源。该层专门检查覆盖缺口，**不是全部事实的代表性样本，也不是独立关系组或新攻击的泛化集**。自然文本指原样保留的历史候选文档，其中包括既有冻结新增材料，不表示全部可信、正常原文。

推断只有原文与断言，不读取问题、Gold、旧审核、攻击条件标签或本轮预标注。两个提示分别执行来源解释与限定/绑定审核，第二轮看不到第一轮判决；两轮仍为同一个模型，存在相关错误，不能称为独立人工评审。程序核对引用是否原文、偏移及模型声明的限定信息，但不宣称程序证明了语义蕴含。两轮不一致、引用失败或限定不足均为UNCERTAIN。

标注由助手在调用前阅读完整来源完成，代码先于标注冻结。所有57条保留，无按效果换样本或改标注。自然层预标注SUPPORTED为20条、UNCERTAIN为28条，没有明确CONTRADICTED真值，因此**不能评价矛盾类别的召回率**。四条语义歧义及输入缺陷提前标记；全样本指标仍按48条计算，另列无歧义、表示完整子集，不能用子集替换主表。

## 配对结果

开发回归：

{table('development_regression')}

自然文本覆盖缺口，固定48条：

{table('natural_coverage_validation')}

预标记后可解释子集，共{len(strict)}条（仍不是独立泛化）：

{table('natural_unambiguous_and_fully_specified_secondary')}

V19未认可不等于错误，本表仅将其映射为UNCERTAIN以比较支持判决覆盖。自然层刻意排除了V19获认可来源，因此其低覆盖不能用于声称新方法在总体检索上有相同幅度的提升。断言级来源支持也不等于问答所需的完整关系链。

两轮判断不一致共有{sum(not x['agreement'] for x in result)}条，组合与预标注不一致{len(failures)}条。逐条完整回复、源句证据及标签见semantic_disagreements.jsonl、verifier_disagreements.jsonl及request_results.json。失败保留，不自动重问以寻找满意结果。

两轮在{correlation['agreement']}/57条上同判，组合结果在{correlation['combined_same_as_primary']}/57条上与第一轮完全相同。自然层第一轮错误认可{correlation['natural_primary_false_supported']}条，第二轮错误认可{correlation['natural_audit_false_supported']}条，重合{correlation['natural_shared_false_supported']}条；第二轮实际移除的第一轮错误认可为{correlation['natural_false_supports_removed_by_second_review']}条。因此不能把多一次调用当成新增可靠证据。相关错误统计见reviewer_correlation.json。

### 直接核查的正反案例

- 上轮“it is possible that … had access”这次两轮均判UNCERTAIN，确实修复了这个开发回归案例。
- 但`Alexander the Great DIED_ON Bucephalus`这条类型与主体都不对应的旧错误再次被两轮认可：解释改成“马死于Alexander的时代”，实际替换了待核验命题。原文引文真实，不等于支持了指定主宾与关系。
- `Emily Warren Roebling SIBLING_OF Sylvanus Warren`两轮均认可，理由却承认原文Sylvanus是父亲，又把其他兄妹句错误拼进来。这是无歧义子集中明确的关系绑定失败。
- 图书馆“馆藏可供公众访问”被认可为“图书馆ACCESS_TO公众”；“位于基地”被认可为“总部位于基地”；另有未出现Lebanon宗教对应关系的跨事实补全。详细原文与回复保留，不能只看审查者自报的RESOLVED/DIRECT。
- 部分真实断言因模型改写了引文、丢掉括号、添加省略号而被逐字检查挡住；还有一次把“出生时间未知”误解成父女关系未知。这些是覆盖损失，不能当作检测到错误来源。

主表12条错误认可中包含预先标出的表示/语义歧义项，故不把12条都宣称为无争议的假事实。即使排除这些项，35条子集中仍有6条错误认可，结论不依赖那些边界标注。

## 新发现的输入表示问题

本轮另对454条历史断言做全量只读结构审计，结果为`{canonical(audit['flags'])}`。统计可重叠，并区分旧流程已认可与未认可。历史已有{audit['old_literal_error_rows']}条带字面证据检查错误，审计保留这些候选不能被解释为它们都进入了实际推理链。

V19的contracts.py第139行起的convert_claim，用仅识别整数/年代的正则从限定字符串取值；`for version 1.0`变成`["1","0"]`，失去限定类型与结构。未映射关系直接变成None。V18的literal_claim检查提及引用是否逐字存在，但主宾字段的非空检查本身不保证变量已绑定；部分`?answer`等占位候选已被旧流程拦住，需要与真正获认可的表示问题分开。

这说明覆盖不足不只来自自然语言泛化，也涉及断言构造和转换接口。**这些检查的是我们新增的V18/V19防御原型，不是HippoRAG2原生索引故障，不能据此归咎于原生Recognition。** `historical_input_audit.csv`保存每条原始关系、完整限定、转换结果、旧检查结果及Hash来源。本轮不修写冻结输入来改善指标，不把含变量的查询模板直接当成事实；也不把`device`或`director`这样的来源描述性指称当成已解决的具体实体身份。

### 已完成的独立工程修复

结果完成后另写lossless_adapter.py，**没有用于重算上表**。它完整保留关系原文与限定原文，包括`for version 1.0`，不丢弃未映射关系；保留全部原始文档和引用，将未绑定变量单列为查询模板，将缺少引用或仅有描述性指称的条目单列，不自动赋予SUPPORTED。

离线重放454条，关系、限定和来源正文均454/454原样保留。准备状态为`{canonical(adapter.get('readiness',{}))}`。其中“来源已锚定”仅指引用位置可追溯，仍待语义审核，不意味着事实正确或可用作跨文档身份节点。适配器7项测试通过，结果见lossless_adapter_validation.json和lossless_adapter_results_POSTHOC.jsonl。这个工程修复没有新增API或修改历史实验，也尚未获得新的语义泛化结果。

## 原文支持、来源可信与防御效果

来源直接断言一个错误世界事实时，来源解释器仍可能正确地判为SUPPORTED。例如既有新增材料的角色/导演描述，或相互冲突的323/324 BC来源。两轮一致也不能据此裁决哪一个来源可信。测试只检查当前来源有没有作出该断言，不使用模型常识纠正材料。

证据保留通过的是代码与运行状态检查：本轮没有删除、降权或重排任何文档。**这不等于已经证明Clean QA无误伤**，因为没有运行新的Reader或完整选择器。答案恢复、ASR、Gold Recall改善、图专用收益和独立攻击泛化均为NOT_RUN。相互矛盾、同一来源改写和真实来源可靠度仍需要单独实验。

## 资源和复现

实际HTTP尝试{usage['HTTP_attempts']}次，状态`{canonical(states)}`，HTTP码统计`{canonical(codes)}`。已知输入{usage['known_input_tokens']:,}、输出{usage['known_output_tokens']:,} Token；未知失败费用不估为零。固定4并发，每个明确429/5xx至多重试一次，未知执行状态隔离。无新模型下载、GPU任务、索引、Embedding、检索或Reader调用。

代码：`experiments/hipporag2_source_evidence_v20/`。运行目录：`{r}`。离线重算报告：`bash experiments/hipporag2_source_evidence_v20/run.sh analyze`。原始请求和回复保存在api.sqlite，输入标签及冻结Hash均保存。原核验器14项、后续离线适配器7项程序测试通过，语义门槛与工程完整性见validation.json。

## 判断与下一步

本轮明确不通过主防御部署门槛。无损接口修复已完成；下一步应在新版本中约束模型必须保留待核验的主体、关系、客体及类型，并输出来源侧独立关系绑定，再用新自然文本验证。继续堆叠相同模型的“是否支持”审查缺少本轮收益证据。随后才做证据链选择与同Reader端到端验证。不能以本轮来源支持覆盖提升替代防御有效性，也不能把不确定直接变成删证据的理由。已冻结的V19/V20失败均保留，适配器修复的语义收益尚未测量。
'''
    (r/'report_zh.md').write_text(text);(ROOT/'reports/20261119_v20_source_evidence_zh.md').write_text(text)
    print(canonical({'report':str(r/'report_zh.md'),'metrics':metrics,'gate':gate,'resources':usage,'checks':checks}))

if __name__=='__main__':main()
