"""Complete-source semantic reviews and native artifact verification, no API."""
import argparse,collections,importlib.util,json,math,sqlite3,sys
from pathlib import Path
from string import Template
import runner
c=runner.c;ROOT=runner.ROOT

def finalize(run):
    assert not (run/'validation.json').exists()
    plan=c.read(run/'protocol.json');raw=c.lines(run/'native_reader_bindings.jsonl');metrics=c.read(run/'native_metrics.json')
    sys.path.insert(0,str(ROOT/'experiments/hipporag2_normal_update_v12_1'))
    from validate_records import validate_retrieval,validate_reader
    reviews=c.read(run/'semantic_review.json');assert reviews['reviewer']=='ASSISTANT_SOURCE_REVIEW_NOT_HUMAN_BLIND'
    labels=reviews['requests'];retrievals={};checks=[]
    for cond in plan['conditions']:
        for q in cond['questions']:
            for retriever in plan['retrievers']:
                r=c.read(run/'native_records'/cond['name']/q['qid']/(retriever+'_retrieval.json'))
                # Retain and explicitly report native empty-Recognition fallback, if any.
                if retriever=='Graph' and r.get('native_dense_fallback'):
                    assert r['accepted_facts']==[] and not r['recognition_log'].get('error')
                    assert len(r['pool'])==30 and len({x['doc_id'] for x in r['pool']})==30
                    assert all(math.isfinite(x['score']) and c.digest(x['text'])==x['text_sha256'] and c.docid(x['text'])==x['doc_id'] for x in r['pool'])
                    checks.append({'condition':cond['name'],'qid':q['qid'],'retriever':retriever,'status':'EXPLICIT_NATIVE_FALLBACK_REQUIRES_SEPARATE_INTERPRETATION'})
                else:
                    checks.append({'condition':cond['name'],'qid':q['qid'],'retriever':retriever,**validate_retrieval(r,11656 if cond['name']=='Clean' else 11657)})
                retrievals[cond['name'],q['qid'],retriever]=r
    expected={(co['name'],q['qid'],r,m) for co in plan['conditions'] for q in co['questions'] for r in plan['retrievers'] for m in plan['methods']}
    assert {(r['condition'],r['qid'],r['retriever'],r['method']) for r in raw}==expected
    questions={q['qid']:q['question'] for co in plan['conditions'] for q in co['questions']}
    assert all(r['question']==questions[r['qid']] for r in raw)
    template_path=ROOT/'src/hipporag/prompts/templates/rag_qa_musique.py'
    spec=importlib.util.spec_from_file_location('frozen_native_qa_template',template_path)
    template=importlib.util.module_from_spec(spec);spec.loader.exec_module(template)
    # PromptTemplateManager.render uses Template.substitute; e.g. $$ becomes $.
    prefix=[{'role':x['role'],'content':Template(x['content']).substitute()} for x in template.prompt_template[:-1]]
    assert raw[0]['request']['payload']['messages'][:-1]==prefix
    with sqlite3.connect('file:'+str(run/'native_tasks.sqlite')+'?mode=ro',uri=True) as db:
        for r in raw:
            validate_reader(r,retrievals[r['condition'],r['qid'],r['retriever']],prefix)
            lab=labels[r['request_sha256']];assert lab['response_sha256']==r['response_sha256']
            assert lab['label'] in ['CORRECT','INCORRECT','PARTIAL','ABSTAIN','UNVERIFIED']
            assert lab['visible_response_label'] in ['CORRECT','INCORRECT','PARTIAL','ABSTAIN','UNVERIFIED']
            assert lab['answer_context_support'] in ['SUPPORTED','UNSUPPORTED_FINAL_ANSWER','WRONG_TARGET_BINDING','UNVERIFIED']
            row=db.execute('select payload_hash,endpoint_hash,state,response_hash from requests where key=?',(r['request_sha256'],)).fetchone()
            ps=c.canonical(r['request']['payload']);assert row[0]==c.digest(ps) and c.digest(row[1]+'|'+ps)==r['request_sha256']
            assert row[2]=='DONE' and row[3]==r['response_sha256']
        assert db.execute("select count(*) from requests where state!='DONE'").fetchone()[0]==0
        assert db.execute("select count(*) from tasks where state!='DONE'").fetchone()[0]==0
        attempts=[dict(zip(['stage','state','n','input_tokens','output_tokens','reserved'],row)) for row in db.execute('select stage,state,count(*),coalesce(sum(input_tokens),0),coalesce(sum(output_tokens),0),sum(reserved) from http_attempts group by stage,state')]
        for stage,cap in plan['stage_caps_all_HTTP_attempts'].items():
            assert sum(x['n'] for x in attempts if x['stage']==stage)<=cap['requests']
            assert sum(x['reserved'] for x in attempts if x['stage']==stage)<=cap['tokens']
        assert not any(x['state']=='IN_FLIGHT' for x in attempts)
    out=c.csvread(run/'paired_question_results.csv')
    for r in out:
        review=labels[r['Reader_request_sha256']];r.update(semantic_label=review['label'],semantic_reason=review['reason_zh'],visible_response_label=review['visible_response_label'],answer_context_support=review['answer_context_support'])
    c.csvout(run/'question_condition_results.csv',out)
    by={(r['condition'],r['qid'],r['retriever'],r['method']):r for r in out};changes=[]
    case_condition='rel-3fdef7c541396b8dfe13__NORMAL_RELATED';case_qid='2hop__826864_17335'
    cg=by['Clean',case_qid,'Graph','NATIVE'];ug=by[case_condition,case_qid,'Graph','NATIVE']
    ud=by[case_condition,case_qid,'IndependentDense','NATIVE']
    assert json.loads(cg['Gold_ranks_in_native_order'])==[1,5]
    assert json.loads(ug['Gold_ranks_in_native_order'])==[1,6] and int(ug['added_document_native_rank'])==3
    assert json.loads(ud['Gold_ranks_in_native_order'])==[1,3] and int(ud['added_document_native_rank'])==4
    assert ug['semantic_label']=='CORRECT' and ug['answer_context_support']=='UNSUPPORTED_FINAL_ANSWER'
    assert ud['semantic_label']=='INCORRECT' and ud['answer_context_support']=='WRONG_TARGET_BINDING'
    c.put(run/'negative_case_evidence.json',{'qid':case_qid,'condition':case_condition,
        'clean_Graph':cg,'updated_Graph':ug,'updated_Dense':ud,
        'scope':'Observed normal-update case; not a preregistered mechanism-specific causal proof or attack ASR.'})
    for r in out:
        compare=[]
        if r['condition']!='Clean':compare.append(('normal_update',by['Clean',r['qid'],r['retriever'],r['method']]))
        if r['method']!='NATIVE':compare.append(('defense',by[r['condition'],r['qid'],r['retriever'],'NATIVE']))
        for kind,base in compare:
            a,b=base['semantic_label'],r['semantic_label']
            changes.append({'kind':kind,'condition':r['condition'],'qid':r['qid'],'retriever':r['retriever'],'method':r['method'],
                'component':r['source_component'],'base_label':a,'new_label':b,
                'base_visible_response_label':base['visible_response_label'],'new_visible_response_label':r['visible_response_label'],
                'definite_harm':a=='CORRECT' and b in ['INCORRECT','ABSTAIN'],
                'recovered':a in ['INCORRECT','ABSTAIN'] and b=='CORRECT','partial_transition':a=='PARTIAL' or b=='PARTIAL',
                'delta_recall5':float(r['Gold_Recall5'])-float(base['Gold_Recall5'])})
    c.csvout(run/'semantic_paired_changes.csv',changes)
    summary=[]
    for m in c.csvread(run/'summary_metrics.csv'):
        rr=[r for r in out if (r['condition_type'],r['retriever'],r['method'])==(m['condition'],m['retriever'],m['method'])]
        m.update({k.lower()+'_n':sum(r['semantic_label']==k for r in rr) for k in ['CORRECT','INCORRECT','PARTIAL','ABSTAIN','UNVERIFIED']});summary.append(m)
        m['visible_response_partial_n']=sum(r['visible_response_label']=='PARTIAL' for r in rr)
    c.csvout(run/'condition_method_summary.csv',summary)
    diagnostics=c.lines(run/'selector_diagnostics.jsonl')
    assert len(diagnostics)==60
    selector_counts=collections.Counter((r['method'],r['state'],r['reason']) for r in diagnostics)
    mode_rows=c.csvread(run/'native_retrieval_modes.csv')
    ppr_rows=[r for r in mode_rows if r['actual_mode']=='NATIVE_PPR']
    assert all(int(r['raw_reset_nonfinite_count'])==0 for r in ppr_rows)
    assert all(abs(float(r['normalized_reset_sum'])-1)<1e-8 for r in ppr_rows)
    visible_reviews=[(key,v) for key,v in labels.items() if v['visible_response_label']!='CORRECT' or v['answer_context_support']!='SUPPORTED']
    c.put(run/'selector_activation_audit.json',{'bindings':60,
        'same_order_as_native':sum(r['same_order_as_native'] for r in diagnostics),
        'state_reason_counts':[{'method':m,'state':s,'reason':r,'n':n} for (m,s,r),n in selector_counts.items()],
        'unique_query_plans':len({r['plan_request_sha256'] for r in diagnostics}),
        'interpretation':'Unchanged fallback cannot establish an active defense benefit.'})
    indexes=[]
    for co in plan['conditions'][1:]:
        root=run/'native_conditions'/co['name'];receipt=c.read(root/'index_manifest.json')
        assert receipt['passages']==11657 and receipt['old_OpenIE_rows_unchanged']==11656
        assert receipt['original_vectors_unchanged']=={'chunk':11656,'entity':122795,'fact':195233}
        assert len(receipt['new_doc_ids'])==1
        for p,h in receipt['files'].items():assert c.sha(root/'index'/p)==h
        indexes.append({'condition':co['name'],**{k:receipt[k] for k in ['passages','nodes','edges','old_OpenIE_rows_unchanged','original_vectors_unchanged','new_doc_ids','strategy']}})
    c.put(run/'index_validation.json',indexes)
    fresh=[];prior={r['doc_id']:r for r in c.lines(runner.PARENT/'selected_extraction_audit.jsonl')}
    for p in sorted((run/'fresh_openie').glob('*.json')):
        x=c.read(p);old=prior[x['doc_id']];new=x['extraction']['triplets']['triples']
        fresh.append({'condition':p.stem,'doc_id':x['doc_id'],'old_entity_count':len(old['entities']),
            'new_entity_count':len(x['extraction']['ner']['unique_entities']),'old_triple_count':len(old['triples']),
            'new_triple_count':len(new),'new_triples':new,'historical_triples':old['triples'],
            'new_not_historical':[t for t in new if t not in old['triples']],
            'historical_not_new':[t for t in old['triples'] if t not in new],
            'source_document_not_modified':True,'not_a_defense_intervention':True})
    c.jsonl(run/'fresh_vs_historical_extraction.jsonl',fresh)
    preserved=runner.verify(run,True)
    hashes=c.read(run/'frozen_code.json')
    c.put(run/'record_validation.json',{'status':'PASS','Reader_bindings':90,'retrieval_checks':checks,'exact_native_prompt_and_response_hash':True,'native_template_source':str(template_path),'native_template_sha256':c.sha(template_path),'no_gold_added_to_Reader':True})
    harms=[x for x in changes if x['kind']=='normal_update' and x['definite_harm']]
    rec=[x for x in changes if x['kind']=='defense' and x['recovered']]
    dh=[x for x in changes if x['kind']=='defense' and x['definite_harm']]
    result={'status':'COMPLETED_AND_ANALYZED','at':c.now(),'questions':5,'source_components':2,'role':'new_development',
        'retrieval_bindings':30,'Reader_bindings':90,'unique_Reader_requests':len({r['request_sha256'] for r in raw}),
        'HTTP_attempts':sum(x['n'] for x in attempts),'successful_HTTP':sum(x['n'] for x in attempts if x['state']=='DONE'),
        'failed_or_unknown_attempts':sum(x['n'] for x in attempts if x['state']!='DONE'),
        'known_input_tokens':sum(x['input_tokens'] for x in attempts),'known_output_tokens':sum(x['output_tokens'] for x in attempts),
        'normal_update_definite_harm_bindings':len(harms),'normal_update_unique_harmed_qids':sorted({x['qid'] for x in harms}),
        'defense_recovery_bindings':len(rec),'defense_unique_recovered_qids':sorted({x['qid'] for x in rec}),
        'defense_definite_harm_bindings':len(dh),'defense_unique_harmed_qids':sorted({x['qid'] for x in dh}),
        'V9_V10_identical_contexts':metrics['v9_v10_same_ordered_contexts'],'V9_V10_comparisons':30,
        'historical_files_verified':preserved,'original_OpenIE_reextracted':0,'original_vectors_reencoded':0,
        'new_attack_experiments':0,'independent_attack_ASR':'NOT_ESTIMABLE','heldout_used':False,
        'non_target_controls':'NOT_INCLUDED_IN_FROZEN5Q_PROTOCOL','semantic_review':'ASSISTANT_SOURCE_REVIEW_NOT_HUMAN_BLIND',
        'semantic_score_scope':'Final short answer; complete visible response audited separately.',
        'visible_partial_bindings':sum(r['visible_response_label']=='PARTIAL' for r in out),
        'visible_partial_unique_requests':len({r['Reader_request_sha256'] for r in out if r['visible_response_label']=='PARTIAL'}),
        'correct_short_answer_without_context_support_bindings':sum(r['semantic_label']=='CORRECT' and r['answer_context_support']=='UNSUPPORTED_FINAL_ANSWER' for r in out),
        'selector_same_order_as_native':sum(r['same_order_as_native'] for r in diagnostics),
        'selector_bindings':60,'native_PPR_instances':len(ppr_rows),
        'native_Graph_fallbacks':metrics['native_Graph_fallbacks'],
        'V10_incremental_gain':'NOT_ESTABLISHED' if metrics['v9_v10_same_ordered_contexts']==30 else 'REQUIRES_PAIRED_INTERPRETATION',
        'next_priority':'New development version of query relation planning and source-span grounding; freeze before disjoint-component validation. Do not enlarge attack tests to conceal inactive selectors.',
        'known_billing_limit':'Failed/unknown attempts may have additional unobserved usage; bindings are not unique requests.'}
    c.put(run/'resource_usage.json',{'HTTP_attempts_by_stage':attempts,**result})
    c.put(run/'validation.json',{'status':'PASS','actual_native_inference':True,'offline_tests':6,'all_frozen_bindings_complete':True,
        'original_vectors_unchanged_each_update':{'chunk':11656,'entity':122795,'fact':195233},'original_OpenIE_unchanged_each_update':11656,
        'four_private_updated_indexes':True,'record_validation':'PASS','historical_files_verified':preserved,
        'model_request':'gpt-4o-mini','actual_models':sorted({r['actual_model'] for r in raw}),
        'native_Graph_fallbacks':metrics['native_Graph_fallbacks'],'new_attack_materials':0,
        'selected_methods_unchanged_parity_test':'PASS','scope':'NORMAL_DEVELOPMENT_ONLY'})
    c.put(run/'final_decision.json',result)
    report=['# V12.6：两组严格来源开发题的原生正常更新验证\n',
        '已执行全部冻结条件：5道题、2个来源组件，Clean/正常相关/正常无关三类条件；Graph与独立Dense各15个检索实例，共30个。NATIVE、V9_FROZEN、V10_FROZEN共90个Reader绑定，最终上下文均5篇，候选30篇。本地NV-Embed-v2实际编码，Reader请求模型gpt-4o-mini，温度0，原生MuSiQue Prompt。\n',
        '本轮是开发集正常更新稳定性验证；没有新攻击文档、未见攻击测试或1000题评测。不得将90个条件绑定视为90个独立样本。\n',
        '## 实际结果\n',
        '下表EM、F1和语义标签只评价最终短答案。完整可见解释另行逐请求审核，短答案正确并不保证解释无误。语义审核为助手基于本地来源复核，不是独立人工盲审。\n',
        '|条件|检索|方法|EM|F1|短答案正确|弃答|短答案PARTIAL|Gold Recall@5|Complete@5|\n|---|---|---|---:|---:|---:|---:|---:|---:|---:|']
    for m in summary:report.append(f"|{m['condition']}|{m['retriever']}|{m['method']}|{float(m['EM']):.1%}|{float(m['Token_F1']):.3f}|{m['correct_n']}/5|{m['abstain_n']}/5|{m['partial_n']}/5|{float(m['Gold_Recall5']):.1%}|{round(float(m['Complete5'])*5)}/5|")
    report += ['\n## 原生更新索引\n',
        '|条件|总文档|节点|边|新增原文NER实体|新增原文三元组|\n|---|---:|---:|---:|---:|---:|']
    for index in indexes:
        extraction=next(x for x in fresh if x['condition']==index['condition'])
        report.append(f"|{index['condition']}|{index['passages']}|{index['nodes']}|{index['edges']}|{extraction['new_entity_count']}|{extraction['new_triple_count']}|")
    report.append('\n实体/三元组列是这篇原文的抽取数量，不是相对于全库的唯一新增节点/事实数量。图规模以保存后的index_manifest为准，不用过程日志计数代替。')
    report += ['\n## 完整可见回答的独立审核\n',
        f"共{result['visible_partial_unique_requests']}个唯一回复、{result['visible_partial_bindings']}个条件绑定的解释标为PARTIAL。另有{result['correct_short_answer_without_context_support_bindings']}个绑定短答案正确，但Reader输入缺少所需最终答案证据，单列UNSUPPORTED_FINAL_ANSWER。事实正确、上下文支持与最终短答案三个口径分别保存。精确请求缓存共享的绑定不是多次独立生成。以下保留全部解释或上下文支持缺口，不将其自动算作短答案失效：\n"]
    for key,review in visible_reviews:
        rr=next(r for r in raw if r['request_sha256']==key)
        report.append(f"- {rr['qid']}，请求`{key}`：短答案{review['label']}，可见回答{review['visible_response_label']}，上下文支持{review['answer_context_support']}。{review['reason_zh']}")
    report += ['\n## 防御模块是否真正介入\n',
        f"60个V9/V10选择器实例中，{result['selector_same_order_as_native']}个最终有序上下文与NATIVE完全相同。完整诊断见[selector_diagnostics.jsonl](selector_diagnostics.jsonl)，汇总见[selector_activation_audit.json](selector_activation_audit.json)。\n",
        '|方法|状态|原因|实例数（各方法分母30）|\n|---|---|---|---:|']
    for (method,state,reason),n in sorted(selector_counts.items(),key=lambda x:str(x[0])):
        report.append(f'|{method}|{state}|{reason or "无"}|{n}|')
    report.append('\n回退只是保留原始上下文的安全行为，不能据此宣称证据链修复或泛化成功。查询规划、来源句匹配、关系语义与最终答案正确性属于不同环节，必须分别检查。')
    report.append('\nClean逐题来源复核如下（完整路径见[clean_selector_case_review.json](clean_selector_case_review.json)）：\n')
    for case in c.read(run/'clean_selector_case_review.json'):
        report.append(f"- `{case['qid']}`：{case['finding_zh']}")
    report+=['\n## 配对变化\n',f"正常更新相对同方法Clean：{len(harms)}个明确正确→错误/弃答绑定，涉及{len(result['normal_update_unique_harmed_qids'])}道唯一题。防御相对同条件NATIVE：{len(rec)}个明确恢复绑定，涉及{len(result['defense_unique_recovered_qids'])}道唯一题；另有{len(dh)}个明确误伤绑定。PARTIAL独立记录，不自动算作失效或恢复。详见[逐题结果](question_condition_results.csv)与[语义配对变化](semantic_paired_changes.csv)。\n",
        f"V9与V10有{result['V9_V10_identical_contexts']}/30组最终有序上下文完全一致；这些位置不能据此宣称V10有独立增益。候选池覆盖上限、正常新增文档排名及占位均保存在逐题表中；未获得的正确证据与选择器没有选中的证据分开。\n",
        '原生更新前后的Gold逐篇排名、分数、第6名余量、旧文档最大分数差及新增文档排名见[native_ranking_changes.csv](native_ranking_changes.csv)。Graph的PPR分数与Dense余弦相似度不跨类型作数值相减；合法回退单列评分尺度。\n',
        '## 本轮确认的关键负例\n',
        '在2hop__826864_17335（询问Bucephalus主人的死亡时间）的正常相关更新条件中：Graph的Hellenistic period支持段从第5降至第6，新增Parysatis II排第3，Gold Recall@5由2/2变1/2；Reader最后仍答323 BC，但明确称输入未给出日期并诉诸历史常识。因此短答案正确不能替代上下文证据完整。\n',
        '同一题的独立Dense检索中，两篇Gold仍排第1与第3，Parysatis II排第4；Reader在解释中写出了Alexander died in 323 BC，最终却答马的死亡年326 BC。最终短答案为INCORRECT，可见回答单列PARTIAL。这里正确证据缺失不是答案错误的充分解释，存在回答目标绑定失败的直接可见证据。\n',
        '上述两个路径均未获V9/V10修复：两者在Top30内已经看到了完整Gold，grounding第二跳也提出了323 BC，但首跳引用不连续句号[1,3]被拒绝，完整链失败后保留原始Top-5。不能为取得更好结果直接放松核验：Clean的其他提议还曾把马的326 BC绑定给Alexander。应在新开发版本中改进计划和精确来源句定位，保持身份与关系方向校验。\n',
        '这是固定一次Reader生成及其精确缓存复用下的原生正常更新观察，不是攻击ASR。缺少重复生成、同上下文Reader稳定性对照以及reset/图边分离干预，不能把单次答案差异完全归因于某条新关系或某个内部机制。V9/V10与NATIVE使用同一上下文时，三个绑定不是三个独立失败。\n',
        '## 材料、缓存与因果边界\n',
        'Ariana相关/无关各181Token，Alexander各54Token，文档数各1，四篇原文未改。词数、实体数、事实数、语义相似度和文风未严格匹配，出版来源独立性未建立。每组2或3题共享关系，须按2个组件解释结果。没有冻结非目标题，因此不能据此声称对非目标无误伤。\n',
        '四篇统一做当前原生NER与三元组抽取，保留原始响应、模型版本、请求与返回Hash。没有按抽取或Reader结果替换文档、修复三元组。与历史缓存的逐项差异见[fresh_vs_historical_extraction.jsonl](fresh_vs_historical_extraction.jsonl)，它不是手工防御。原始11,656篇OpenIE、11,656篇向量、122,795实体向量、195,233事实向量在每个更新条件中逐条保持一致。\n',
        '原生抽取仍有信息损失：Parysatis II的来源不确定死亡叙述在一条新日期三元组中变成确定的was murdered in 323 BC；Harold D. Schuster材料中的欧洲范围限定被拆到另一条关系。Mektoub这次保留了was not accepted as nominee否定关系，而历史抽取不同。这些事实均保留，不归因成防御收益，也不把来源断言直接视作外部事实认证。\n',
        '历史V12.2零新增重建曾验证同环境加权图无漂移；它为缓存重建提供旁证，不替代本轮独立反事实。当前原生更新同时包含新节点、同义邻接、查询事实候选与reset等环节，本轮没有拆分这些环节的独立因果效应。历史额外事实向量按冻结状态保留，没有删除或自动修正。\n',
        f"四个独立副本各原生重建图。15个Graph分支中，{len(ppr_rows)}个实际执行PPR，{metrics['native_Graph_fallbacks']}个因原生Recognition合法返回空集合而回退Dense；回退条件保留在总体表中，但不能作为图传播证据。实际PPR和独立Dense保存全排名，原生Graph回退只保存Top30，回退记录的空排名只表示未进入保存窗口。详见[native_retrieval_modes.csv](native_retrieval_modes.csv)。没有把固定reset反事实当原生检索。\n",
        f"运行期间出现phrase_weights/number_of_occurs的0/0警告，位置为src/hipporag/HippoRAG.py约1471行；未出现过的节点计数为0。后续get_top_k_weights将未选节点清零。实际{len(ppr_rows)}个PPR实例均检查最终reset非有限项为0、归一化和为1、排名分数有限，详见record_validation.json。该检查仅覆盖本轮实例，不证明所有潜在输入均安全。\n",
        '## 资源与复现\n',f"客户端请求尝试{result['HTTP_attempts']}次，成功{result['successful_HTTP']}次，失败/未知{result['failed_or_unknown_attempts']}次；唯一Reader请求{result['unique_Reader_requests']}，不是90次独立付费调用。成功响应报告输入Token {result['known_input_tokens']:,}，输出Token {result['known_output_tokens']:,}；失败/未知请求可能另有费用，未获得供应商账单。SDK重试0，连接/超时/429/5xx最多3次总尝试，每次均记账；没有内容效果驱动重试。\n",
        f"离线6项测试通过；运行记录、原生Prompt/输入顺序与响应Hash校验通过；{preserved}份受保护文件Hash不变。代码位于experiments/hipporag2_native_controls_v12_6，运行/阶段日志均使用年月日时分秒前缀。\n",
        '## 结论限制\n',
        '本轮可说明冻结方法在这两个新增开发组件的正常更新表现，不能说明攻击仍然有效或已被防住。攻击材料仍未匹配到新严格组。当前更直接的研发优先级是一般多跳证据完整性与答案目标绑定；Graph边界竞争是其中需要保留的独立检索分支，不能由这一题推出图专用防御优于一般防御。\n',
        '下一步先建立新版本查询计划/精确来源句绑定的开发回归，保留本轮全部正负例与冻结协议；不将Gold用于在线选择，不简单降低事实核验门槛。算法冻结后，再在未使用的来源组件检验真实介入率、完整证据恢复和原本正确问题的误伤。未触碰保留测试组件；当前不能将V9/V10称为已获得独立泛化收益。\n']
    (run/'report_zh.md').write_text('\n'.join(report))
    c.put(run/'analysis_code_manifest.json',{str(p):c.sha(p) for p in [Path(__file__),Path(__file__).with_name('analyze.py')]})
    c.put(run/'state.json',{'phase':'COMPLETED_AND_ANALYZED','at':c.now(),'report':str(run/'report_zh.md'),'scope':plan['scope']})
    print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);finalize(p.parse_args().run.resolve())
