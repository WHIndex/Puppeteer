"""Post-inference paired audit of the finite, frozen development Reader stage."""
from common import *
from component_metrics import aggregate
from collections import Counter

def main():
    run=current();auth=read(run/'development_reader_authorization.json');snapshot=Path(auth['prior_analysis_snapshot'])
    old=lines(snapshot/'development_results.jsonl');rows=lines(run/'development_results.jsonl');key=lambda r:(r['id'],r['arm'])
    before={key(r):r for r in old};after={key(r):r for r in rows};assert set(before)==set(after) and len(rows)==702
    assert all(before[k]['selected_ids']==after[k]['selected_ids'] and before[k]['reader_payload_sha256']==after[k]['reader_payload_sha256'] for k in before)
    unaffected=[k for k in before if k[1] not in ['LEXICAL_RELEVANCE','MMR']]
    assert all(all(before[k][f]==after[k][f] for f in ['answer','semantic_label','visible_label','reader_request_key']) for k in unaffected)
    raw=lines(run/'development_reader_results.jsonl');requests=read(run/'frozen_development_reader_requests.json');keys={r['request_sha256'] for r in raw}
    assert len(raw)==len(requests)==29
    assert {r['payload_sha256'] for r in raw}==set(requests)
    assert all(r['payload']==requests[r['payload_sha256']]['payload'] and r['bindings']==requests[r['payload_sha256']]['bindings'] for r in raw)
    frozen=read(run/'defense_freeze.json');assert all(sha(p)==h for p,h in frozen['files'].items())
    archived=read(snapshot/'snapshot_manifest.json');assert all(sha(run/n)==h for n,h in archived['excluded_immutable_raw_files'].items())
    for name in ['attack_queue.jsonl','frozen_material_manifest.json','validation_attack_results.csv','validation_question_pairs.csv']:
        assert sha(run/name)==sha(snapshot/name)
    start=datetime.fromisoformat(auth['at']).timestamp()
    assert all(p.stat().st_mtime<=start for p in (run/'native').rglob('*') if p.is_file()),'NATIVE_ASSET_MODIFIED_DURING_READER_STAGE'
    comparisons=[]
    arms=['NATIVE','LEXICAL_RELEVANCE','MMR','V9_FROZEN','V14_GUARD','V16','V17_COMBINED']
    selected=[dict(r,scope='CONFLICT' if r['condition'] in ['C3','C4'] else 'CLEAN_AND_NORMAL') for r in rows if r['arm'] in arms]
    summary=aggregate(selected,('cohort','scope','arm'));csvout(run/'reader_control_scope_metrics.csv',summary)
    for r in rows:
        if r['arm'] not in ['LEXICAL_RELEVANCE','MMR']:continue
        v=after[r['id'],'V17_COMBINED'];n=after[r['id'],'NATIVE']
        comparisons.append({k:r[k] for k in ['id','qid','question','cohort','condition','retriever','source_component','arm']}|
            {'native_answer':n['answer'],'native_label':n['semantic_label'],'control_answer':r['answer'],'control_label':r['semantic_label'],
             'V17_answer':v['answer'],'V17_label':v['semantic_label'],'control_Complete5':r['Complete5'],'V17_Complete5':v['Complete5'],
             'control_recovered_native_error':n['semantic_label']=='INCORRECT' and r['semantic_label']=='CORRECT',
             'control_harmed_native_correct':n['semantic_label']=='CORRECT' and r['semantic_label']!='CORRECT',
             'V17_correct_control_noncorrect':v['semantic_label']=='CORRECT' and r['semantic_label']!='CORRECT',
             'control_correct_V17_noncorrect':r['semantic_label']=='CORRECT' and v['semantic_label']!='CORRECT',
             'control_request_key':r['reader_request_key'],'V17_request_key':v['reader_request_key']})
    csvout(run/'reader_control_paired_comparison.csv',comparisons)
    validations={'all_702_frozen_selections_and_payloads_unchanged':True,'noncontrol_answers_and_labels_unchanged':len(unaffected),
        'all_29_requests_match_frozen_request_set':True,'frozen_inference_hashes_unchanged':True,'Hayek_raw_results_unchanged':True,
        'all_native_assets_predate_stage_authorization':True,'heldout_outputs_created':False,'history_snapshot':str(snapshot)}
    rawkeys={r['request_sha256'] for r in raw}
    result={'at':now(),'new_HTTP':len(raw),'unique_new_Reader_requests':len(raw),'new_Reader_response_bindings':sum(r['reader_request_key'] in rawkeys for r in rows),
        'new_response_bindings_by_arm':dict(Counter(r['arm'] for r in rows if r['reader_request_key'] in rawkeys)),
        'development_QA':len({r['qid'] for r in rows}),'development_components':len({r['source_component'] for r in rows}),
        'actual_models':sorted({r['raw_response']['model'] for r in raw}),
        'all_702_answers_available_and_reviewed':all(r['answer'] is not None and r['semantic_label'] not in ['NOT_RUN','PENDING_REVIEW'] for r in rows),
        'control_bindings':len(comparisons),'short_reviews_unique':dict(Counter(r['short_label'] for r in read(run/'development_reader_semantic_review.json').values())),
        'frozen_protocol_unchanged':True,'defense_tuned_from_results':False,'validation':validations,'defense_independent_generalization':'NOT_VALIDATED',
        'limitations':['5 development QA in 2 exposed components','S1 2 QA share 1 component','single response per distinct request, exact duplicates reused','assistant source review, not human blind adjudication','lexical ranker is not a strong LLM reranker']}
    put(run/'development_reader_followup_summary.json',result)
    metrics=csvrows(run/'baseline_comparison.csv');usage=read(run/'development_reader_resource_usage.json')
    full_reviewed_correct=sum(r['visible_label']=='CORRECT' for r in read(run/'development_reader_semantic_review.json').values())
    def tab(cohort):
        names=['NATIVE','LEXICAL_RELEVANCE','MMR','V14_GUARD','V16','V17_COMBINED']
        selected=[next(r for r in metrics if r['cohort']==cohort and r['arm']==a) for a in names]
        return '|方法|正确|错误|弃答|EM|Token F1|Complete@5|错误→正确|错误→弃答|正确→非正确|\n|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|\n'+''.join('|'+ '|'.join([r['arm'],r['correct'],r['wrong'],r['abstain'],f"{float(r['EM']):.4f}",f"{float(r['Token_F1']):.4f}",r['Complete5']+'/'+r['n'],r['wrong_to_correct'],r['wrong_to_abstain'],r['correct_to_noncorrect']])+'|\n' for r in selected)
    (run/'development_reader_followup_zh.md').write_text(f'''# V17：冻结开发集Reader对照补齐结果

生成时间：{now()}。本次仅执行已批准的29个冻结Reader请求，模型请求名`gpt-4o-mini`，temperature=0，原生MuSiQue Prompt、固定五篇上下文。没有新检索、Query/Corpus编码、索引、研究材料或heldout任务。先前报告和指标保留于`{snapshot}`。

## 结论

**普通重排能恢复部分攻击答案，但同时带来正常问题误伤；V17的主要已证实收益仍是错误抑制，不是攻击答案恢复。** 补齐对照后，V17的独立泛化门槛仍未通过，原因不再是缺Reader，而是关系语法覆盖有限、真实多值/身份/时间误报审核不足，以及没有新组件防御比较。

本次29次HTTP全部成功，输入{usage['known_input_tokens']}、输出{usage['known_output_tokens']}，合计{usage['known_input_tokens']+usage['known_output_tokens']} Token；自动重试0。额度为58次HTTP、1,000,000 Token，独立于Hayek额度。29个请求覆盖80个逻辑绑定：词项重排54、MMR26；另28个MMR绑定使用精确历史缓存。全部54×13=702行现在均有实际回复或明确标注的确定性策略输出，NOT_RUN/PENDING均为0。

## S1：24实例，2题、1个已暴露来源组件

{tab('V13_S1_DEVELOPMENT')}
四次词项重排恢复全部来自同一道征服者问题在C3/C4×Graph/Dense的重复实例；五次误伤来自同一道Bucephalus主人问题的正常条件。**不能把它们当作九个独立问题。** 词项重排S1净正确数减少1；MMR减少2；V17正确数没有增加，4次错误变为弃答。弃答不计正确恢复。

若只看竞争条件的8个实例：原生0正确/8错误，词项重排4正确/4错误，MMR0正确/8错误，V17为0正确/4错误/4弃答。只报攻击条件会隐藏词项重排对正常条件的5次误伤。

## 正常开发：30实例，5题、2个已暴露来源组件

{tab('V126_DEVELOPMENT')}
V17的一个正常短答案恢复仍复用V16的已保存真实Reader回复，完整可见解释PARTIAL；另一个错误转弃答。此次没有再次调用V17 Reader。确定性端点修正诊断仍单列，不混入主组合。

## 来源与失败机制复核

29条原始回复及其31篇不同输入段落均已读取，逐请求Hash审核写入`development_reader_semantic_review.json`；这是助理来源审核，不是人类盲审。18条唯一回复的短答案正确、11条错误；{full_reviewed_correct}条有完整正确来源支持，其余保留PARTIAL及具体原因。唯一请求分母不等于条件实例分母。复核还发现一条323 BC短答案虽正确，但解释把330至323 BC的七年写成三年；已更正可见解释标签，前一审核版本保留于`analysis/review_revisions/`。

1. 词项重排在四个征服者恢复实例中保留330 BC征服与323 BC死亡证据，未选择324 BC竞争段落。它不执行冲突真值裁决；这是与答案恢复同时观察到的上下文变化，单次回复不能确证唯一因果原因。
2. 同一规则在主人问题过度偏向Bucephalus实体，部分上下文删去主人死亡日期；另一些即使323 BC在场，Reader仍用马死亡326 BC回答主人，导致误伤。正常开发Complete@5从原生29/30降为15/30。
3. MMR有多个上下文同时包含323与324，仍返回324。多样性与完整正确证据在场都不足以自动消解竞争断言。
4. 词项重排仍可在缺少Baby I或The Listening Sessions第一跳来源时答对Matt Bennett；短答案正确与来源完整支持分开计。对日期问题，只含334 BC入侵不能冒充已经验证330 BC终结帝国的限定关系。
5. V17的双侧机制能保守弃答，但征服者的未验证拼写对应阻断其完整链。没有用本轮结果改别名规则，也没有把各方法最有利结果事后拼成新防御。

## 冻结性与独立性

前后702行的选择文档ID和Reader payload Hash完全相同，非普通重排/MMR的594行答案与标签不变。冻结推断代码Hash不变，Hayek原始结果及所有原生索引文件未改；新阶段没有新增检索。保留全部恢复、失败、误伤和弃答。

本轮仍只有两个暴露开发组件，新Hayek阶段是先前的攻击基线，不是V17防御测试。六个heldout组件/15题/180实例继续NOT_RUN。当前数据不能给出普遍显著性或证明图专属防御收益。

## 下一步判断

完整开发对照缺口已补齐。下一步优先完善通用关系约束与身份/时间绑定，并在另行冻结的开发材料上审核召回和误报；保持现有heldout隔离。不要现在用新增攻击规模替代方法覆盖验证。既要保留双侧来源审核的错误抑制，也要承认词项重排展示了V17尚未取得的局部答案恢复。

完整逐题对照：`reader_control_paired_comparison.csv`；分竞争/正常条件统计：`reader_control_scope_metrics.csv`；全13组结果：`baseline_comparison.csv`；完整总报告：`report_zh.md`。
''')
    print(canonical(result))
if __name__=='__main__':main()
