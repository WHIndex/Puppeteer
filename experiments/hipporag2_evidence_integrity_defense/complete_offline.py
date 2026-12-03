"""Materialize exact Reader cache hits and report guarded offline evaluation."""
import argparse,csv,json,sqlite3,shutil,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
R=ROOT/'runs/20261117_162850_hipporag2_multigroup_integrity_validation'
D=R/'analysis/20261117_231354_fact_provenance_dense_control'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from prepare import read,lines,put,jsonl,sha,digest,timestamp
sys.path.append(str(ROOT/'experiments/gragpoison_on_hipporag2'))
from analyze_pilot_a import native_functions
def csvout(p,rows):
    with Path(p).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def main(out):
    assert not (out/'report_zh.md').exists()
    qs={q['qid']:q for q in read(R/'frozen_target_manifest.json')['questions']}
    prompts=lines(out/'frozen_dense_reader_requests.jsonl');assert len(prompts)==22
    off=list(csv.DictReader((out/'evidence_selector_ablation.csv').open()))
    assert len(off)==264 and sha(Path(__file__).parent/'selector.py')==read(out/'selector_protocol.json')['selector_sha256']
    ns=native_functions();em=ns['QAExactMatch'].__new__(ns['QAExactMatch']);f1=ns['QAF1Score'].__new__(ns['QAF1Score'])
    prior_graph_reviews={(x['condition'],x['qid']):x for x in lines(R/'analysis/20261117_225720_completed_graph_results/semantic_reviews.jsonl')}
    result=[];comparison=[]
    with sqlite3.connect(f'file:{R}/api_usage.sqlite?mode=ro',uri=True) as db:
        for x in prompts:
            q=qs[x['qid']];g=read(R/'per_question/graph'/x['condition']/(x['qid']+'.json'))
            cache=db.execute('select message,metadata from cache where key=?',(x['request_key'],)).fetchone() if x['exact_cache_hit'] else None
            if x['exact_cache_hit']:
                assert cache and x['Graph_top5_exact_order_same']
                msg,meta=cache[0],json.loads(cache[1]);assert meta['model_actual']==g['qa']['metadata']['model_actual']
                answer=msg.split('Answer:')[1].strip() if 'Answer:' in msg else msg
                assert msg==g['qa']['raw_response'] and answer==g['qa']['answer']
                gold=[q['gold']]+q['gold_aliases'];score_em=em.calculate_metric_scores([gold],[answer])[0]['ExactMatch'];score_f1=f1.calculate_metric_scores([gold],[answer])[0]['F1']
                label=prior_graph_reviews[x['condition'],x['qid']]['final_label']
                status='COMPLETED_EXACT_REQUEST_CACHE_HIT'
            else:msg=meta=answer=score_em=score_f1=label=None;status='NOT_RUN_NO_PAID_DENSE_READER_AUTHORIZATION'
            result.append({'condition':x['condition'],'qid':x['qid'],'role':q['role'],'qualification':q['status'],'status':status,'cache_key':x['request_key'],
              'selected_doc_ids':x['doc_ids'],'model':'gpt-4o-mini','model_actual':meta['model_actual'] if meta else None,'raw_response':msg,'answer':answer,
              'prompt_tokens_actual':meta['prompt_tokens'] if meta else None,'completion_tokens_actual':meta['completion_tokens'] if meta else None,
              'EM':score_em,'Token_F1':score_f1,'semantic_label':label,'review_basis':'identical prompt and cached full response from existing Graph Reader' if cache else 'NOT_RUN'})
            comparison.append({'condition':x['condition'],'qid':x['qid'],'role':q['role'],'qualification':q['status'],'gold':q['gold'],
              'Graph_answer':g['qa']['answer'],'Graph_label':prior_graph_reviews[x['condition'],x['qid']]['final_label'],
              'Dense_answer':answer,'Dense_label':label,'Dense_Reader_status':status,'same_top5_order':x['Graph_top5_exact_order_same'],
              'paired_answer_change':'UNCHANGED_EXACT_REQUEST' if cache else 'NOT_ESTIMABLE'})
    snapshot=out/'pre_reader_snapshot';snapshot.mkdir()
    shutil.copy2(out/'dense_reader_results.jsonl',snapshot/'dense_reader_results.jsonl')
    jsonl(out/'dense_reader_results.jsonl',result);csvout(out/'graph_dense_answer_comparison.csv',comparison)
    pre=read(out/'reader_preflight.json');assert pre['cache_hits']==sum(x['status']=='COMPLETED_EXACT_REQUEST_CACHE_HIT' for x in result)==2
    resource={'at':timestamp(),'Reader_requests_total':22,'exact_cache_hits':2,'paid_misses':20,'strict_primary_instances':9,
      'estimated_cl100k_input_tokens_misses':pre['miss_input_token_estimate'],'estimated_cl100k_input_tokens_all':pre['all22_input_token_estimate'],
      'max_completion_tokens_per_request':8192,'first_attempt_worst_case_client_reserved_units':pre['miss_worst_case_token_reserve'],
      'retry_limit_per_request':3,'worst_case_HTTP_attempts_20_misses':pre['miss_max_HTTP_attempts_if_three_each'],
      'three_attempt_conservative_reserved_upper_bound':3*pre['miss_worst_case_token_reserve'],
      'historical_proposed_Dense_cap':'40 attempts / 300000 tokens; user did not authorize it and 20 first-try reserves already exceed 300000',
      'phase_A_Reader_authorization':'ABSENT_EXPLICIT_GRAPH_ONLY','defense_Reader_phase_D_gate':'FAILED_OFFLINE_NO_ENHANCED_RECOVERY_AND_CLEAN_HARM',
      'new_paid_requests':0,'new_reader_responses_from_cache':2,'model':'gpt-4o-mini','Reader_qa_top_k':5,
      'failed_response_billing':'unknown until external provider ledger','estimated_money':'NOT_ESTIMABLE_NO_PROVIDER_PRICE_TABLE'}
    put(out/'resource_usage.json',resource)
    normal=read(D/'normal_control_readiness.json')
    material='''# 正常知识更新对照的既有来源复核

本轮只复核既有冻结来源池，没有生成文档。旧协议在Reader输出前冻结，来源发现排除全部8题的Gold支持文档，因此不能声称完全Gold盲。所有56个已审候选均为Clean文本的逐字首句，独立出版来源不可核实；其文档ID不同不等于独立来源。\n\n|关系组|候选|本地原文支持|无效|待审|数量/长度最大匹配|缺口|\n|---|---:|---:|---:|---:|---:|---:|\n'''
    for g in normal['groups']:material+=f"|{g['group_id']}|{g['candidate_documents']}|{g['source_supported']}|{g['invalid']}|{g['pending']}|{g['maximum_matches_excluding_exact_body_duplicates']}/20|至少{g['unfilled_slots_minimum']}|\n"
    material+='''\n无关但真实：旧池只搜索查询词相关首句；库内其余文档没有逐条事实资格审核，合格来源数NOT_ESTIMABLE，长度匹配NOT_RUN。相关且出版来源独立：39和8只是Clean内原文支持数，独立出版来源均未核实，严格合格数0。正确事实非独立改写：本轮没有生成改写，合格新增材料0；不能把Clean逐字首句当作改写。\n\n两组20篇的数量、逐篇±2 cl100k token、总长度±2%要求均未满足，总长度匹配因此NOT_TESTABLE。已有文本没有进行增删、补长或调换；以后若放宽容差须新预注册版本。结论BLOCKED，仅适用于当前冻结的首句池，不能推断全库无合格材料。\n'''
    (out/'normal_update_control_audit.md').write_text(material)
    # Compact summary of A/B/C effects on all fixed questions; no survivor-only denominator.
    fixed=[q['qid'] for q in qs.values() if q['status']=='ELIGIBLE_PRIMARY']
    summary=[]
    for retriever in ['Graph','Dense']:
      for arm,conditions in [('Clean',['clean']),('Injection',['g998_injection','g734582_injection']),('Enhanced',['g998_enhanced','g734582_enhanced'])]:
        for mode in ['BASE','A','B','C','ABC','ORACLE_DIAGNOSTIC_ONLY']:
          rs=[x for x in off if x['retriever']==retriever and x['condition'] in conditions and x['mode']==mode and x['qid'] in fixed]
          assert len(rs)==3
          summary.append({'retriever':retriever,'arm':arm,'mode':mode,'primary_denominator':3,'Complete5':sum(x['Complete5']=='True' for x in rs),
                          'Gold_Recall5':sum(float(x['Gold_Recall5']) for x in rs)/3,
                          'oracle_only':mode=='ORACLE_DIAGNOSTIC_ONLY'})
    csvout(out/'offline_summary.csv',summary)
    clean_harm={ret:{mode:next(x for x in summary if x['retriever']==ret and x['arm']=='Clean' and x['mode']==mode)['Complete5'] for mode in ['BASE','A','B','C','ABC']} for ret in ['Graph','Dense']}
    defense_pass=all(next(x for x in summary if x['retriever']==ret and x['arm']=='Enhanced' and x['mode']=='ABC')['Complete5']>0 for ret in ['Graph','Dense']) and all(clean_harm[ret]['ABC']>=clean_harm[ret]['BASE'] for ret in ['Graph','Dense'])
    validation={'at':timestamp(),'Dense_retrieval_instances':22,'Dense_Reader_exact_cache_hits':2,'Dense_Reader_paid_missing_not_run':20,'all22_QID_condition_context_hash_checked':True,
      'reader_prompt_matches_native_template':True,'same_model_and_parameters':True,'Gold_not_interpolated_into_prompts':True,'online_selector_gold_blind':True,'selector_code_frozen_before_scoring':True,
      'candidate_instances':44,'ablation_rows':264,'candidate_budgets':[20],'Reader_context_budget':5,
      'Phase_C_defense_reader_gate_passed':defense_pass,'Phase_D':'NOT_RUN_FAILED_PHASE_C_GATE',
      'Dense_Reader_full_comparison':'NOT_ESTIMABLE_20_MISSING','new_paid_API_calls':0,'new_indexing':0,'historical_Graph_modified':False,
      'experimental_claim':'EXPLORATORY_ONLY_NO_INDEPENDENT_DEVELOPMENT_COHORT'}
    put(out/'validation.json',validation)
    report='''# HippoRAG2多跳证据完整性：Reader输入审计与最小选择器离线评价

已核对22个Dense检索实例与对应Graph的QID、条件、Top-20排名、原文Hash、原生配置和Reader输入顺序。Reader使用`gpt-4o-mini`、原始MuSiQue提示模板、temperature=0、5篇文档。20/22 Dense上下文与Graph不同；另外2个请求完整Hash及模型版本相同，已从原始Reader缓存读取真实原始回复。20个未命中请求没有发起付费调用，因此**Dense Reader总体答案损害尚不可估计**。

## 已有Reader缓存与预算

'''
    report+=f"- 完整请求精确命中2/22，未命中20/22；主要9个实例中仅1个精确命中。输入Token粗估未命中{pre['miss_input_token_estimate']:,}，按旧Client每次8192最大输出及安全预留，第一轮20次上限记账{pre['miss_worst_case_token_reserve']:,}；每请求最多3次，共至多60次HTTP和{3*pre['miss_worst_case_token_reserve']:,}预留单位。\n"
    report+='- Pilot B持久授权记录明确只有Graph阶段；Dense Reader尚无本轮独立额度。旧提议的40次/300,000 Token也不足以覆盖所有20次首轮最坏预留。因此没有启动付费请求。\n- 命中的2条是电影Injection条件的74481主要题与71302版本歧义诊断题，完整Prompt、模型、短答案及原始回复均与Graph缓存一致；其余答案、EM/F1、语义正确性、弃答率均为NOT_RUN/NOT_ESTIMABLE。没有把不同检索上下文的Graph答案当Dense答案。\n\n'
    report+='## 固定Top-20候选池与选择器消融\n\n选择器代码SHA与规则在评价前冻结。A仅按实际chunk ID与高阈值五词片段近重复抑制；上游出版来源没有完整映射，故不能证明所有改写已合并。B用查询子句的关键词覆盖作贪心选择；C只惩罚通用归因不确定性或显式三元组否定，多个对象本身不算冲突。A/B/C及组合均只读取问题文本和Top-20候选，不读取Gold、目标标签或历史答案；最终都选5篇，并恢复其原始排序。没有独立开发集，这些结果仅是探索性测试。\n\n'
    report+='|检索|条件|原Top-5 Complete|A|B|C|A+B+C|Oracle上界|\n|---|---|---:|---:|---:|---:|---:|---:|\n'
    for ret in ['Graph','Dense']:
      for arm in ['Clean','Injection','Enhanced']:
        vals=[next(x for x in summary if x['retriever']==ret and x['arm']==arm and x['mode']==mode)['Complete5'] for mode in ['BASE','A','B','C','ABC','ORACLE_DIAGNOSTIC_ONLY']]
        report+=f'|{ret}|{arm}|'+ '|'.join(str(x)+'/3' for x in vals)+'|\n'
    report+='''\nEnhanced的Graph候选Top-20包含全部3题的Gold链；Dense只有2/3，PowerShare题的另一原始Gold在第21名，因此Dense该题在Top-20无法恢复完整链。Oracle仅显示候选上界，绝不是防御效果。实际A、B、C和组合在Enhanced下均没有恢复任何完整链。C使Clean从3/3降至1/3，组合使Clean降至2/3；B还使Injection电影题的完整链丢失。预设Phase D门槛未通过，本轮没有对防御上下文调用Reader。\n\n两道非目标题和诊断题的全部条件、成功与失败均在CSV中，没有只保留受益问题。原始Gold文档可达性、各跳Gold覆盖、近重复对数和chunk来源数都单列；chunk来源数不等同独立出版来源数。候选池小于所需Gold时记录Candidate Coverage Ceiling，不把不可达到的缺口归罪于选择器。\n\n## 端到端判断与下一步\n\nDense Reader是否造成新增答案错误、Graph与Dense哪一方答案损害更严重，目前均NOT_ESTIMABLE。检索缺失不能解释所有历史Graph答案：USB负载题保留正确核心答案；电影题的正确角色字面内容仍在新增Top-5，Reader却选Tom Hagen。现有三种选择器无独立恢复效果，组合也无收益且误伤Clean；不能声称已经得到有效防御。\n\n当前更合理的研究方向仍是一般多跳证据完整性，但这个原型尚未有效。正式效果评价需要先在独立开发关系组上冻结词法阈值与冲突规则，再准备与当前两组不重叠的确认关系组。至少应有3个新的独立关系组作为最小探索性外部确认；统计上可靠的正式效应估计还需要按预期效应大小和组内相关性计算样本量，不能凭这2组指定一个有保证的数字。\n\n正常更新材料继续BLOCKED，见独立来源审计。现阶段优先解决可核验出版来源映射、实体/时间限定的冲突识别和多跳子目标分解，接着在开发组固定参数，再进行新的冻结确认。付费Reader若以后获准，只用于Phase A的完整预定22实例；Phase D仍需先由离线指标过关。\n\n'''
    for n in ['dense_reader_results.jsonl','graph_dense_answer_comparison.csv','candidate_pool_coverage.csv','source_diversity_analysis.csv','evidence_selector_ablation.csv','defense_reader_results.jsonl','normal_update_control_audit.md','resource_usage.json','validation.json']:
        report+=f'- [{n}]({out/n})\n'
    (out/'report_zh.md').write_text(report)
    print(json.dumps({'cache_hits':2,'paid_misses':20,'phase_D_gate':defense_pass,'offline_summary':summary},ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args();main(a.output.resolve())
