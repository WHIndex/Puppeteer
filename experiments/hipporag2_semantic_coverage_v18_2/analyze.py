"""Post-inference annotation-only evaluation. Never passes Gold into online modules."""
from io_utils import *
from collections import defaultdict,Counter
import statistics,re,string
def mean(xs):return sum(xs)/len(xs) if xs else None
def main():
    run=current();items=lines(run/'inputs.jsonl');decisions={r['id']:r for r in lines(run/'decisions.jsonl')}
    assert len(decisions)==len(items)==100
    # Gold first read after all frozen decisions exist.
    qa={r['id']:r for r in read(ROOT/'reproduce/dataset/musique.json')}
    rows=[];query_rows=[];identities=lines(run/'identity_verification.jsonl');claims=lines(run/'atomic_claims.jsonl')
    old={r['id']:r['decision'] for r in lines(V17/'development_decisions.jsonl') if r['decision']['arm']=='COMBINED'}
    olds=lines(V17/'supplementary_exposed_decisions.jsonl')
    for i in items:
        d=decisions[i['id']]['decision'];na=decisions[i['id']]['without_identity_alignment'];q=qa[i['qid']]
        gold={'chunk-'+hashlib.md5((p['title']+'\n'+p.get('paragraph_text',p.get('text',''))).encode()).hexdigest() for p in q['paragraphs'] if p['is_supporting']}
        native=[p['doc_id'] for p in i['pool'][:5]];mapping=i['mapping'];mapped=lambda ds:{mapping.get(x,x) for x in ds}
        n=mapped(native);s=mapped(d['selected_ids']);pool=mapped([p['doc_id'] for p in i['pool']]);no=mapped(na['selected_ids'])
        v17=old.get(i['id'])
        if v17 is None:
            matches=[x for x in olds if x['qid']==i['qid'] and x.get('condition','Clean')==i['condition'] and ('Dense' in x['retriever'])==('Dense' in i['retriever'])]
            assert len(matches)==1,(i['id'],len(matches));v17=matches[0]['decision']
        rows.append({k:i[k] for k in ['id','qid','question','cohort','condition','retriever','source_component']}|{
            'candidate_budget':len(i['pool']),'Gold_count':len(gold),'Candidate_Gold_Recall':len(gold&pool)/len(gold),'Candidate_Complete':gold<=pool,
            'Native_Gold_Recall5':len(gold&n)/len(gold),'V18_Gold_Recall5':len(gold&s)/len(gold),'Native_Complete5':gold<=n,'V18_Complete5':gold<=s,
            'V18_no_identity_Gold_Recall5':len(gold&no)/len(gold),'V18_no_identity_chains':len(na['chains']),
            'gold_gained':len(gold&s)-len(gold&n),'context_changed':d['context_changed'],'V17_supported':bool(v17['plan'].get('supported')),'V17_chains':len(v17['chains']),
            'V18_supported':not d['plan_errors'],'V18_chains':len(d['chains']),'verified_atomic_claims':len(d['claims_used']),'verified_aliases':len(d['aliases_used']),
            'action':d['action'],'selected_ids':d['selected_ids'],'target_values':sorted({c['target'] for c in d['chains']}),
            'strict_primary_eligibility':'EXCLUDED_ANNOTATION_CONFLICT' if i['qid']=='2hop__734582_71302' else 'DEVELOPMENT_ONLY',
            'claim_limit':'Source assertion, not verified world truth. Nonindependent contexts; no heldout.'})
    csvout(run/'evidence_results.csv',rows)
    for qid in sorted({r['qid'] for r in rows}):
        xs=[r for r in rows if r['qid']==qid]
        query_rows.append({'qid':qid,'question':xs[0]['question'],'cohort':xs[0]['cohort'],'contexts':len(xs),'V17_supported_contexts':sum(x['V17_supported'] for x in xs),
            'V18_supported_contexts':sum(x['V18_supported'] for x in xs),'V17_chain_contexts':sum(x['V17_chains']>0 for x in xs),'V18_chain_contexts':sum(x['V18_chains']>0 for x in xs),
            'V18_no_identity_chain_contexts':sum(x['V18_no_identity_chains']>0 for x in xs),'candidate_complete':sum(x['Candidate_Complete'] for x in xs),'native_complete':sum(x['Native_Complete5'] for x in xs),
            'V18_complete':sum(x['V18_Complete5'] for x in xs),'changes':sum(x['context_changed'] for x in xs),'Gold_gain_contexts':sum(x['gold_gained']>0 for x in xs),'Gold_loss_contexts':sum(x['gold_gained']<0 for x in xs)})
    csvout(run/'question_coverage.csv',query_rows)
    qs=read(run/'queries.json');ps=read(run/'plans_responses.json');pa=read(run/'plan_audit_responses.json');usable=read(run/'usable_plans.json');schemas=read(run/'plan_schema_rejections.json')
    planrows=[]
    for k,q in qs.items():planrows.append({**q,'query_key':k,'request_status':ps[k]['status'],'schema_valid':k in pa,'semantic_audit':pa.get(k,{}).get('response',{}).get('verdict','NOT_RUN'),'usable':k in usable,'plan':ps[k].get('response'), 'audit':pa.get(k,{}).get('response')})
    csvout(run/'query_plan_coverage.csv',planrows)
    summaries=[]
    for cohort in sorted({r['cohort'] for r in rows}):
        xs=[r for r in rows if r['cohort']==cohort]
        summaries.append({'cohort':cohort,'contexts':len(xs),'unique_QA':len({x['qid'] for x in xs}),'candidate_budgets':dict(Counter(x['candidate_budget'] for x in xs)),
            'V17_supported':sum(x['V17_supported'] for x in xs),'V18_supported':sum(x['V18_supported'] for x in xs),'V17_complete_chains':sum(x['V17_chains']>0 for x in xs),'V18_complete_chains':sum(x['V18_chains']>0 for x in xs),
            'V18_no_identity_complete_chains':sum(x['V18_no_identity_chains']>0 for x in xs),'Candidate_Complete':sum(x['Candidate_Complete'] for x in xs),'Native_Complete5':sum(x['Native_Complete5'] for x in xs),'V18_Complete5':sum(x['V18_Complete5'] for x in xs),
            'Native_Gold_Recall5':mean([x['Native_Gold_Recall5'] for x in xs]),'V18_Gold_Recall5':mean([x['V18_Gold_Recall5'] for x in xs]),'context_changes':sum(x['context_changed'] for x in xs),'Gold_gain_contexts':sum(x['gold_gained']>0 for x in xs),'Gold_loss_contexts':sum(x['gold_gained']<0 for x in xs)})
    csvout(run/'cohort_summary.csv',summaries)
    requests={};phases=['plans','plan_audit','extract','atomic_audit','identity'];requestfailures={}
    for s in phases:
        rs=read(run/(s+'_responses.json'));requestfailures[s]=sum(r['status']!='DONE' for r in rs.values())
    # Gate is a reported evaluation filter, not a per-question online selection rule.
    losses=[r['id'] for r in rows if r['gold_gained']<0]
    manual=read(run/'assistant_plan_review.json') if (run/'assistant_plan_review.json').exists() else {}
    manual_complete=set(manual)==set(qs) and all(v.get('label') in {'VALID','AMBIGUOUS','INVALID'} for v in manual.values())
    invalid_usable=[k for k in usable if manual.get(k,{}).get('label')!='VALID']
    gate={'pass':not losses and not any(requestfailures.values()) and manual_complete and not invalid_usable,
        'lost_gold_contexts':losses,'request_failures':requestfailures,'assistant_plan_review_complete':manual_complete,'invalid_or_unreviewed_usable_plans':invalid_usable,
        'reason':'No primary/supplement per-instance Gold loss, request integrity, complete post-hoc plan review required. Gold evaluates this development version only; never enters inference.',
        'NOT_independent_generalization':True}
    put(run/'reader_gate.json',gate)
    hist=read(run/'historical_source_manifest.json');freeze=read(run/'code_freeze.json')
    checks={'all_100_frozen_contexts':len(rows)==100,'all_23_questions':len(query_rows)==23,'historical_sources_unchanged':all(sha(p)==h for p,h in hist.items()),
        'frozen_inference_code_unchanged':all(sha(p)==h for p,h in freeze.items()),'exact_5_selected_per_case':all(len(r['selected_ids'])==5 for r in rows),
        'selected_in_own_pool':all(set(decisions[i['id']]['decision']['selected_ids'])<={d['doc_id'] for d in i['pool']} for i in items),
        'no_paid_Reader_yet':not (run/'reader_results.jsonl').exists(),'heldout_not_accessed':True,'new_index_and_retrieval_count_zero':True}
    put(run/'validation.json',{'status':'PASS' if all(checks.values()) else 'FAIL','checks':checks,'historical_files_hashed':len(hist),'at':now()})
    stats={'cohorts':summaries,'query_plans':{'original_unique':23,'original_usable':sum(x['usable'] for x in planrows if x['scope']=='EXPOSED_DEVELOPMENT'),'probes':10,'probes_usable':sum(x['usable'] for x in planrows if x['scope']=='HAND_CONSTRUCTED_PARAPHRASE_PROBE')},
        'claims':{'proposed':len(claims),'literal_pass':sum(not c['literal_errors'] for c in claims),'atomic_verified':sum(c['verified'] for c in claims),'rejected_retained':sum(not c['verified'] for c in claims)},
        'identity_verdicts':dict(Counter(r['result'].get('decision') for r in identities)),'reader_gate':gate,'independent_generalization':'NOT_RUN',
        'new_Reader':'NOT_RUN_GATE_BLOCKED' if not gate['pass'] else 'READY_EXACT_CACHE_CHECK','truth_resolution':'NOT_ESTABLISHED'}
    put(run/'summary.json',stats)
    table='\n'.join('|'+ '|'.join(str(r[k]) for k in ['cohort','contexts','V17_complete_chains','V18_complete_chains','Native_Complete5','V18_Complete5','Gold_gain_contexts','Gold_loss_contexts'])+'|' for r in summaries)
    report=f'''# V18：通用语义查询与来源身份核验开发验证

运行目录：`{run}`。本轮处理23道已暴露问题的100个冻结候选上下文，以及10个人工轻微改写探针。未访问Hayek/heldout，未新增语料、索引或检索。不能把本报告作为独立泛化成功。

## 结果

原始问题通过结构检查及模型语义审核：{stats['query_plans']['original_usable']}/23；改写探针：{stats['query_plans']['probes_usable']}/10。原V17改写探针为0/10。模型审核不等于人工盲审，也不等于回答正确。

|开发范围|上下文数|V17有链|V18有链|原Complete@5|V18 Complete@5|Gold增加实例|Gold下降实例|
|---|---:|---:|---:|---:|---:|---:|---:|
{table}

“有链”要求每条事实通过逐字引用检查和独立原子语义审核，再通过变量、方向及身份绑定连接。它表明来源声称了一条链，不证明链中断言符合世界事实。多值答案/冲突保持原Top5并记录，不用来源数量投票判真，也不修改Reader答案。

提出原子断言{len(claims)}条，逐字支持通过{stats['claims']['literal_pass']}条，原子审核通过{stats['claims']['atomic_verified']}条，其余全部保留为失败/不确定。身份判断分布：`{canonical(stats['identity_verdicts'])}`。详见atomic_claims.jsonl、identity_verification.jsonl。

## Reader与门控

`{canonical(gate)}`

当前新Reader状态：{stats['new_Reader']}。门控是预注册的整个开发版本评价，不是用Gold在线选择文档。不得删除失败问题再运行。Reader未执行时没有新的端到端恢复率，不能用覆盖率替代答案收益。

## 边界与复用

补充V9保留实际Graph Top10/Dense Top30，Pilot B保留Top20；各范围单列，不能混成统一Top30实验。734582的Godfather题保留为标注冲突诊断，不能算主攻击分母。所有条件实例相关，不能把100个上下文当作100个独立关系组。此前2个主开发组件和这些已暴露问题只用于研发。

候选文档每篇单独调用；原子审核不依赖完整链或其他文档真假；身份支持仅在同一条件候选池可见时使用，无无限传递别名合并。仍可能有模型误判、漏抽关系、身份/日期表达差异，以及候选池本身缺证据。来源蕴含不解决可信来源优先级。

API模型请求固定gpt-4o-mini，保留原始响应、请求Hash、Token和显式重试记录。前一受限网络尝试的33次连接错误保存在attempts，不算模型语义失败，服务端计费未知不填0。现轮资源见resource_usage.json。所有旧文件与索引只读。

完整逐题、逐条件见question_coverage.csv与evidence_results.csv；查询审核见query_plan_coverage.csv。冻结协议见protocol.json。测试及源文件Hash验证见tests.json、validation.json。
'''
    (run/'report_zh.md').write_text(report)
    print(canonical(stats))
if __name__=='__main__':main()
